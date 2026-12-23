"""Deterministic study scheduler: academic content, constraints and history in, dated study sessions out.

This module is pure: no files, no clock, no network. ``academic_calendar.py`` validates the inputs, reads the vault
and writes the result; this module only computes. The same inputs and the same start date always give the same plan.

The algorithm, in the order it runs (``build``):

1. **Time.** For every day from the start date to the horizon, the free intervals are the availability windows of
   that weekday (or of an exception covering the day), minus classes (with their buffer), timed exams and blocking
   events, minus sessions that stay where they are (locked, already logged, or kept by a repair). A day's capacity is
   its free time, capped by the daily maximum.
2. **Work.** Every pending content item of a subject that takes part in automatic planning becomes a task with the
   minutes it still needs (estimate, adjusted by measured pace, minus what the log credits), a deadline (its due
   date or the first exam that covers it, minus a margin; or a soft target), a release date and prerequisites.
   A prerequisite inherits the deadline of what waits for it (``pass_deadlines_back``). Reviews follow finished theory,
   and exam preparation precedes each exam; both are optional work.
3. **Pace.** Each day gets a budget: the smallest share of capacity that still meets every deadline ahead
   (the maximum, over each deadline D, of the work due by D over the capacity until D), plus a buffer. Work is
   therefore spread progressively instead of being packed into the first days or the last ones.
4. **Choice.** Within the budget, the next session goes to the group (subject and deadline) that is furthest behind
   the pace its own deadline requires, weighted by priority; inside a group, syllabus order, prerequisites and the
   subject's theory/practice balance decide. Time that a nearer deadline still needs is not given to other work, and
   a subject with content left gets a turn at least every ``MAX_IDLE_DAYS`` when nothing is urgent. Sessions are cut to
   the preferred length (one a day per item, unless that would not finish it in time), placed in the subject's
   preferred windows when possible, with breaks and a limit on consecutive study.
5. **Rescue and report.** Mandatory work that is still unplaced is placed earliest-deadline-first in any spare
   capacity before its deadline. What still does not fit is reported as a conflict with its shortfall and
   alternatives; it is never silently dropped, and optional work is dropped first and said so. Before reporting it,
   tighter plans are tried (``Tight``), each giving up more comfort: nearest deadline first, sessions as long as the free
   time allows, moving unlocked sessions of the previous plan, and the safety margin. The first that misses least is used.
"""

import math
from datetime import date, timedelta
from typing import NamedTuple

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
PRACTICE = ("practice", "exercises", "assignment", "project")
THEORY = ("theory", "reading")
ITEM_KINDS = THEORY + PRACTICE + ("custom",)
REVIEWED = THEORY  # kinds that get spaced reviews
DIFFICULTY_FACTOR = {1: 0.8, 2: 0.9, 3: 1.0, 4: 1.2, 5: 1.4}
MAX_HORIZON_DAYS = 400
STEP = 5  # session lengths are multiples of five minutes
MAX_IDLE_DAYS = 7  # a subject with content left does not go longer than this without study, if nothing is urgent
MAX_SETTLING = 12  # rounds of repair after which a plan that still moves is accepted as it is

DEFAULT_SETTINGS = {
    "session_minutes": 60, "min_session_minutes": 30, "max_session_minutes": 120,
    "break_minutes": 10, "max_consecutive_minutes": 120, "long_break_minutes": 30,
    "max_daily_minutes": 240, "max_subject_minutes_per_day": 180,
    "buffer": 0.15, "horizon_days": 56, "deadline_margin_days": 1,
    "exam_prep_days": 3, "exam_prep_ratio": 0.2, "review": "spaced",
    "class_buffer_minutes": 0, "adapt_estimates": True, "auto_replan": False,
    "default_minutes": {"theory": 90, "reading": 60, "practice": 90, "exercises": 60, "assignment": 180,
                        "project": 360, "custom": 60},
}
KEPT = "Kept where it was: still valid in this revision."
REVIEW_POLICIES = {"none": (), "light": (2,), "spaced": (1, 7)}


# ---------------------------------------------------------------- time helpers

DAY_END = 24 * 60


def to_minutes(text):
    hours, _, mins = text.partition(":")
    return int(hours) * 60 + int(mins)


def to_hhmm(value):
    return "{:02d}:{:02d}".format(value // 60, value % 60)


def weekday(day):
    return DAYS[day.weekday()]


def subtract(intervals, start, end):
    """Intervals [s, e) minus [start, end)."""
    out = []
    for s, e in intervals:
        if end <= s or start >= e:
            out.append((s, e))
            continue
        if s < start:
            out.append((s, start))
        if end < e:
            out.append((end, e))
    return out


def _merge(intervals):
    out = []
    for s, e in sorted(intervals):
        if out and s <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], e))
        elif e > s:
            out.append((s, e))
    return out


def _floor(value):
    return int(value) // STEP * STEP


def _ceil(value):
    return int(math.ceil(value / STEP)) * STEP


# ---------------------------------------------------------------- fixed events

def class_occurs(cls, day):
    iso = day.isoformat()
    if cls["day"] != weekday(day):
        return False
    if cls.get("from") and iso < cls["from"]:
        return False
    if cls.get("until") and iso > cls["until"]:
        return False
    return iso not in (cls.get("cancelled") or ())


def fixed_events(inputs, first, last):
    """Classes, exams, deadlines and personal events between two dates (inclusive), as calendar entries."""
    subjects = {s["id"]: s for s in inputs["subjects"]}
    out = []
    day = first
    while day <= last:
        iso = day.isoformat()
        for cls in inputs["classes"]:
            if class_occurs(cls, day):
                out.append({"id": "{}@{}".format(cls["id"], iso), "source": cls["id"], "type": "class",
                            "subject": cls["subject"], "title": cls.get("title") or "Class", "date": iso,
                            "start": cls["start"], "end": cls["end"], "location": cls.get("location") or "",
                            "fixed": True})
            elif (cls["day"] == weekday(day) and iso in (cls.get("cancelled") or ())):
                out.append({"id": "{}@{}".format(cls["id"], iso), "source": cls["id"], "type": "class",
                            "subject": cls["subject"], "title": cls.get("title") or "Class", "date": iso,
                            "start": cls["start"], "end": cls["end"], "status": "cancelled", "fixed": True})
        day += timedelta(days=1)
    lo, hi = first.isoformat(), last.isoformat()
    for exam in inputs["exams"]:
        if lo <= exam["date"] <= hi:
            out.append({"id": exam["id"], "source": exam["id"], "type": "final" if exam["kind"] == "final" else "exam",
                        "kind": exam["kind"], "subject": exam["subject"], "title": exam.get("title") or exam["kind"],
                        "date": exam["date"], "start": exam.get("start"), "end": exam.get("end"),
                        "covers": exam.get("covers"), "fixed": True})
    for item in inputs["items"]:
        if item.get("due") and lo <= item["due"] <= hi and not item.get("archived"):
            out.append({"id": item["id"] + "@due", "source": item["id"], "type": "deadline", "kind": item["kind"],
                        "subject": item["subject"], "title": item["title"], "date": item["due"],
                        "start": item.get("due_time"), "end": None, "fixed": True})
    for event in inputs["events"]:
        if lo <= event["date"] <= hi:
            out.append({"id": event["id"], "source": event["id"], "type": event["kind"], "subject": event.get("subject"),
                        "title": event["title"], "date": event["date"], "start": event.get("start"),
                        "end": event.get("end"), "fixed": True})
    for entry in out:
        entry["subject_name"] = subjects.get(entry.get("subject"), {}).get("name")
    out.sort(key=lambda e: (e["date"], e.get("start") or "", e["id"]))
    return out


def day_windows(inputs, day):
    """Availability windows of a day (minutes), before fixed events: the weekday's, or a covering exception's."""
    iso = day.isoformat()
    windows = inputs["availability"].get(weekday(day)) or []
    for exc in inputs["exceptions"]:
        if exc["from"] <= iso <= exc["to"]:
            windows = exc["windows"]  # the last matching exception wins
    return _merge([(to_minutes(a), to_minutes(b)) for a, b in windows])


def blocked_intervals(inputs, day):
    """Times of a day taken by classes (with buffer), timed exams and blocking events."""
    iso = day.isoformat()
    buffer = inputs["settings"]["class_buffer_minutes"]
    out = []
    for cls in inputs["classes"]:
        if class_occurs(cls, day):
            extra = cls["buffer_minutes"] if cls.get("buffer_minutes") is not None else buffer
            out.append((to_minutes(cls["start"]) - extra, to_minutes(cls["end"]) + extra))
    for exam in inputs["exams"]:
        if exam["date"] == iso and exam.get("start"):
            end = to_minutes(exam["end"]) if exam.get("end") else to_minutes(exam["start"]) + 120
            out.append((to_minutes(exam["start"]) - buffer, end + buffer))
    for event in inputs["events"]:
        if event["date"] == iso and event.get("start") and event.get("blocks", True):
            end = to_minutes(event["end"]) if event.get("end") else to_minutes(event["start"]) + 60
            out.append((to_minutes(event["start"]), end))
    return out


def daily_limit(settings, day):
    limit = settings["max_daily_minutes"]
    if isinstance(limit, dict):
        return limit.get(weekday(day), DEFAULT_SETTINGS["max_daily_minutes"])
    return limit


# ---------------------------------------------------------------- progress and estimates

def pace_factors(log, sessions_by_id, inputs):
    """Measured pace per (subject, activity kind): actual over planned minutes of completed sessions.

    Needs two sessions with an actual duration; clamped to 0.5-2.0 so one bad day does not distort the plan."""
    sums = {}
    for rec in log["records"]:
        if rec.get("voided") or rec.get("status") != "completed" or not rec.get("minutes"):
            continue
        planned = rec.get("planned") or (sessions_by_id.get(rec.get("session")) or {}).get("minutes")
        if not planned:
            continue
        key = (rec.get("subject"), rec.get("type"))
        total = sums.setdefault(key, [0, 0, 0])
        total[0] += rec["minutes"]
        total[1] += planned
        total[2] += 1
    factors = {}
    for key, (actual, planned, count) in sums.items():
        if count >= 2 and planned:
            factors[key] = (round(min(2.0, max(0.5, actual / planned)), 2), count)
    return factors


def item_estimate(item, subject, settings, factors, started=None):
    """(effective minutes, how it was obtained, the pace in it). Content already started keeps the pace of its first session:
    the minutes studied and the ones left are then of the same kind."""
    if item.get("minutes"):
        base, source = item["minutes"], "given"
    else:
        default = settings["default_minutes"].get(item["kind"], 60)
        base = default * DIFFICULTY_FACTOR.get(subject.get("difficulty") or 3, 1.0)
        source = "default"
    if started is not None:
        return _ceil(base * started), source if started == 1 else "{} x{} (the pace when it was started)".format(source, started), started
    factor = factors.get((item["subject"], item["kind"])) if settings["adapt_estimates"] else None
    if factor:
        return _ceil(base * factor[0]), "{} x{} (measured over {} sessions)".format(source, factor[0], factor[1]), factor[0]
    return _ceil(base), source, 1


def _studied(rec, sessions_by_id):
    """Minutes that a record credits: the ones it states, or the planned ones (half of them when it was partial)."""
    if rec.get("voided") or rec.get("status") not in ("completed", "partial"):
        return 0
    if rec.get("minutes") is not None:
        return rec["minutes"]
    planned = rec.get("planned") or (sessions_by_id.get(rec.get("session")) or {}).get("minutes") or 0
    return planned if rec["status"] == "completed" else planned // 2


def _credited(rec, sessions_by_id):
    """Minutes of an item's estimate that a record takes off: a completed session did what was planned for it, however long it
    took (the time it took measures the pace); a partial one, and study without a plan, what they say."""
    planned = rec.get("planned") or (sessions_by_id.get(rec.get("session")) or {}).get("minutes")
    studied = _studied(rec, sessions_by_id)
    if not planned or not studied or rec["status"] != "completed":
        return studied
    return min(planned, studied) if rec.get("item_done") is False else planned


def item_progress(inputs, log, sessions_by_id, factors=None):
    """For every item: estimate, credited minutes, remaining minutes, done flag, last study date."""
    factors = pace_factors(log, sessions_by_id, inputs) if factors is None else factors
    subjects = {s["id"]: s for s in inputs["subjects"]}
    out = {}
    for item in inputs["items"]:
        out[item["id"]] = {"estimate": 0, "estimate_source": "", "pace": None, "credited": 0, "remaining": 0, "done": False,
                           "unfinished": False, "reported": None, "last": None, "sessions": 0, "done_date": None}
    for rec in sorted(log["records"], key=lambda r: r.get("date") or ""):  # as it happened: a day can be recorded late
        if rec.get("voided"):
            continue
        state = out.get(rec.get("item"))
        if state is None:
            continue
        if rec.get("status") not in ("completed", "partial"):
            continue  # nothing was studied, also when the record said something else before it was corrected
        if rec.get("type") != "review":  # going over it again is not new content
            minutes = _credited(rec, sessions_by_id)
            state["credited"] += minutes
            if minutes and state["pace"] is None:
                state["pace"] = rec.get("pace") or 1
            state["unfinished"] = rec.get("item_done") is False
            state["sessions"] += 1
            state["last"] = max(state["last"] or "", rec["date"])
            if state["reported"] is not None:
                state["reported"] = max(0, state["reported"] - minutes)
        elif rec.get("item_done") is False:
            state["unfinished"] = True
        if rec.get("remaining") is not None and rec.get("type") != "review":
            state["reported"] = rec["remaining"]
        if rec.get("item_done") is True:
            state["done"], state["done_date"] = True, rec["date"]
        elif rec.get("item_done") is False:
            state["done"], state["done_date"] = False, None
    for item in inputs["items"]:
        state = out[item["id"]]
        state["estimate"], state["estimate_source"], state["pace"] = item_estimate(
            item, subjects.get(item["subject"], {}), inputs["settings"], factors, state["pace"])
        if state["done"]:
            state["remaining"] = 0
        else:
            left = state["estimate"] - state["credited"] if state["reported"] is None else state["reported"]
            state["remaining"] = max(0, _ceil(left))
            if state["unfinished"] and not state["remaining"]:  # nothing should be left and the student says there is more
                state["remaining"] = inputs["settings"]["min_session_minutes"]
            if state["remaining"] == 0 and state["credited"]:
                state["done_date"] = state["last"]
        del state["reported"], state["unfinished"]
    return out


# ---------------------------------------------------------------- tasks

class Task:
    __slots__ = ("key", "item", "subject", "type", "title", "remaining", "deadline", "hard", "optional", "release",
                 "after", "order", "exam", "deadline_why", "catch_up", "placed", "spawned", "seq", "cutoff", "limit")

    def __init__(self, **values):
        for name in self.__slots__:
            setattr(self, name, values.get(name))
        self.placed = self.placed or 0
        self.after = self.after or ()
        self.cutoff = DAY_END if self.cutoff is None else self.cutoff  # the minute of the deadline day when it is due

    @property
    def due(self):
        return self.deadline, self.cutoff


def _exam_deadlines(inputs):
    """item id -> earliest exam that covers it (exam dict); an exam without `covers` covers its whole subject."""
    out = {}
    for exam in sorted(inputs["exams"], key=lambda e: (e["date"], e["id"])):
        covered = exam.get("covers")
        ids = covered if covered else [i["id"] for i in inputs["items"] if i["subject"] == exam["subject"]]
        for item_id in ids:
            out.setdefault(item_id, []).append(exam)
    return out


def _deadline(item, subject, exams_of, settings, start, first=None, margin=True, last=None):
    """(deadline date or None, hard?, why) for an item's own work, on or after start; ``first`` is the first day when it
    can be studied, and ``last`` the last one before it is due, when that is not the due date itself.

    The margin before a due date or an exam shrinks when there is no longer time for it: what is due today is planned
    today, not given up."""
    margin = timedelta(days=settings["deadline_margin_days"] if margin else 0)

    def with_margin(day, last):
        return min(last, max(day - margin, first or start)) if last >= start else last
    options = []
    if item.get("due"):
        due = date.fromisoformat(item["due"])
        options.append((with_margin(due, last or due), True, "due {}".format(" ".join(filter(None, (item["due"], item.get("due_time")))))))
    for exam in exams_of.get(item["id"], ()):
        day = date.fromisoformat(exam["date"])
        if day > start:
            options.append((with_margin(day, day - timedelta(days=1)), True, "before {} on {}".format(exam.get("title") or exam["kind"], exam["date"])))
            break
    target = subject.get("target")
    if target and date.fromisoformat(target) < start:
        target = None  # already past: it cannot be met, so only the hard limits count (the plan warns about it)
    said = "subject target {}".format(target)
    if target and subject.get("asked_target", target) != target:
        said = "soon after the subject target {}, which cannot be met".format(subject["asked_target"])
    if target:
        options.append((date.fromisoformat(target), False, said))
    if not options:
        return None, False, None
    hard = [o for o in options if o[1]]
    chosen = min(hard or options, key=lambda o: o[0])
    if hard and target:
        soft = date.fromisoformat(target)
        if soft < chosen[0]:
            return soft, True, "{} (hard limit {})".format(said, chosen[0])
    return chosen


def _limit(item, exams_of, start):
    """(date, minute, why) of the moment after which study of the item no longer helps: when it is due or when the next
    exam that covers it begins, whichever comes first, without any margin. None without either."""
    limits = []
    if item.get("due"):
        limits.append((date.fromisoformat(item["due"]), to_minutes(item["due_time"]) if item.get("due_time") else DAY_END,
                       "it is due on {}".format(" ".join(filter(None, (item["due"], item.get("due_time")))))))
    for exam in exams_of.get(item["id"], ()):
        if exam["date"] > start.isoformat():
            limits.append(_exam_limit(exam))
            break
    return min(limits, default=None)


def _exam_limit(exam):
    return (date.fromisoformat(exam["date"]), to_minutes(exam["start"]) if exam.get("start") else 0,
            "{} is on {}".format(exam.get("title") or exam["kind"], " ".join(filter(None, (exam["date"], exam.get("start"))))))


# ---------------------------------------------------------------- the engine

class Day:
    __slots__ = ("date", "free", "cap", "used", "placed", "items", "kept")

    def __init__(self, day, free, cap):
        self.date, self.free, self.cap, self.used = day, free, cap, 0
        self.placed, self.items = [], set()
        self.kept = 0  # minutes of sessions that stay where they are (kept, locked or logged)


def _ids_in_use(history_sessions):
    used = {}
    for sid in history_sessions:
        base, sep, suffix = sid.rpartition("@")
        if not sep:
            continue
        letters = "".join(ch for ch in suffix if not ch.isdigit())
        digits = "".join(ch for ch in suffix if ch.isdigit())
        if digits:
            key = (base, letters)
            used[key] = max(used.get(key, 0), int(digits))
    return used


def build(inputs, log, start, previous=None, history_ids=(), mode="repair", today=None, now=None):
    """Plan every session from `start`. Pure and deterministic.

    inputs       normalized inputs (academic_calendar.normalize_inputs)
    log          normalized study log ({"records": [...]})
    start        first date to plan
    previous     sessions of the active version (and logged ones of older versions), or None for a first plan
    history_ids  every session id of every version, so a new session never reuses an old id
    mode         "repair" keeps the sessions of `previous` that are still valid and places only the rest;
                 "full" re-places everything that is not locked or logged
    now          minutes since midnight, when `start` is today: nothing new is placed in the hours already gone

    The plan is settled: planning again with the same inputs changes nothing. Placing the missing work changes how much
    each day needs, so a repair of the new plan could still move something; it is repaired until nothing moves.
    """
    previous = list(previous or [])
    logged = {rec["session"] for rec in log["records"] if rec.get("session") and not rec.get("voided")}
    history = [s for s in previous if s["date"] < start.isoformat() or s["id"] in logged]
    original = {s["id"]: s for s in previous}
    result = _build_with_targets(inputs, log, start, previous, history_ids, mode, today, now)
    for _ in range(MAX_SETTLING):
        before = result
        result = _build_with_targets(inputs, log, start, history + before["sessions"], history_ids, "repair", today, now)
        if {_place_of(s) for s in result["sessions"]} == {_place_of(s) for s in before["sessions"]}:
            break
    for sess in result["sessions"]:
        _compare(sess, original.get(sess["id"]))
    if mode == "repair":
        result["warnings"] += _against_their_order(inputs, previous, result)
    del result["unplanned"], result["due"]
    return result


def _against_their_order(inputs, previous, result):
    """`order` is a preference: a repair keeps what was planned, so Practical 1 can end after Practical 2. Said once, in the
    repair that does it, and not when a date or a prerequisite is what asks for it."""
    def begins(sessions):
        first = {}
        for sess in sessions:
            if sess.get("item") and sess.get("type") not in ("review", "exam-prep"):
                first[sess["item"]] = min(first.get(sess["item"], "9"), sess["date"] + " " + sess["start"])
        return first
    now, was, due, groups, found = begins(result["sessions"]), begins(previous), result["due"], {}, []
    for item in inputs["items"]:
        if item.get("order") is not None and item["id"] in now and item["id"] in due:
            groups.setdefault((item["subject"], item["kind"]), []).append(item)
    names = {s["id"]: s["name"] for s in inputs["subjects"]}
    for (sid, _), group in sorted(groups.items()):
        group.sort(key=lambda i: i["order"])
        for before, after in zip(group, group[1:]):
            one, two = before["id"], after["id"]
            if before["order"] == after["order"] or now[one] < now[two] or (one in was and two in was and was[two] < was[one]):
                continue
            if not before.get("start") and not before.get("after") and due[one] <= due[two]:
                found.append("{}: {} starts on {}, after {} ({}), against their order. If the second needs the first, say it with "
                             "`after`; a full plan (`--full`) places everything again.".format(
                                 names[sid], before["title"], now[one][:10], after["title"], now[two][:10]))
                break  # one for each kind of a subject is enough to look at it
    return found


def _place_of(sess):
    return sess["id"], sess["date"], sess["start"], sess["minutes"], bool(sess.get("over_cap"))


def _compare(sess, old):
    """What to say of a session next to the version the user has: that it stays, or how many times it has moved."""
    sess.pop("moved_from", None)
    sess["why"] = [w for w in sess["why"] if w != KEPT]
    if old is None:
        return
    moved = (old["date"], old["start"]) != (sess["date"], sess["start"])
    sess["moves"] = (old.get("moves") or 0) + (1 if moved else 0)
    if moved:
        sess["moved_from"] = "{} {}".format(old["date"], old["start"])
    elif not sess.get("locked"):
        sess["why"].append(KEPT)


def _build_with_targets(inputs, log, start, *rest):
    """A target is a wish: when required work does not fit before it, the target gives way (twice as far, four times, none)
    and the plan says so, instead of leaving out work that has time before its real deadline."""
    def missing(result):
        return sum(c["missing_minutes"] for c in result["conflicts"] if c["type"] != "suggestion"), sum(m for _, m in result["unplanned"])
    asked = {s["id"]: date.fromisoformat(s["target"]) for s in inputs["subjects"]
             if s.get("target") and s.get("auto") and s["target"] >= start.isoformat()}
    best, moved = _build_in_order(inputs, log, start, *rest), {}
    for times in (2, 4, None, None):
        late = {sid for sid, _ in best["unplanned"]}
        if not late or not asked:
            break
        if late.isdisjoint(asked) or None in moved.values():  # the target of one subject can take the time of another
            late = set(asked)
        for sid in late & set(asked):
            moved[sid] = (start + ((asked[sid] - start).days + 1) * times * timedelta(days=1)).isoformat() if times else None
        subjects = [dict(s, target=moved[s["id"]], asked_target=s["target"]) if s["id"] in moved else s for s in inputs["subjects"]]
        result = _build_in_order(dict(inputs, subjects=subjects), log, start, *rest)
        if missing(result) < missing(best):
            best = result
    for subject in inputs["subjects"]:
        after = sum(s["minutes"] for s in best["sessions"] if s["subject"] == subject["id"] and s["type"] not in ("review", "exam-prep")
                    and not s.get("locked") and subject["id"] in moved and s["date"] > subject["target"])
        if after:
            best["warnings"].append("{}: its target {} cannot be met: {} min are planned after it.".format(
                subject["name"], subject["target"], after))
    return best


def _build_in_order(inputs, log, start, previous, history_ids, mode, today, now):
    """A repair can keep a session whose prerequisite then ends up later (the prerequisite's missed work is placed
    again); such sessions are released and the plan is built again. When work with a deadline does not fit, tighter plans
    are tried, each one giving up more comfort than the one before; the first one that misses the least is used."""
    def attempt(tight=None):
        excluded = set()
        while True:
            result, violations = _Planner(inputs, log, start, previous, history_ids, mode, today or start, now, excluded,
                                          tight).build()
            if not violations - excluded:  # each round releases at least one session more, so this ends
                return result
            excluded |= violations

    def short(result):
        return {c["item"]: c["missing_minutes"] for c in result["conflicts"] if c["type"] in ("deadline", "blocked")}
    def trouble(result):
        """The last deadline of the work that does not fit."""
        return max((date.fromisoformat(c["deadline"]) for c in result["conflicts"] if c.get("item") in short(result)), default=start)
    best = attempt()
    if not short(best):
        return best
    until, no_margin, margin = trouble(best), frozenset(), timedelta(days=inputs["settings"]["deadline_margin_days"])
    for step in ("even", "fill", "release", "margin", "every margin"):
        if step == "every margin":
            no_margin = frozenset(i["id"] for i in inputs["items"])
        for best_fit in (False, True) if step != "even" else (False,):
            while True:
                result = attempt(Tight(until, step != "even", step not in ("even", "fill"), no_margin, best_fit))
                if sum(short(result).values()) < sum(short(best).values()):
                    best = result
                if not short(best):
                    return best
                # what gave way can leave other work, due later, in trouble; and only that work gives up its margin
                seen = until, no_margin
                until = max(until, trouble(result))
                if step == "margin":
                    no_margin |= set(short(result))
                    until = max(until, trouble(best) + margin)
                if seen == (until, no_margin):
                    break
    return best


class Tight(NamedTuple):
    """How a plan makes room for work that does not fit in a comfortable one."""
    until: date                       # the last deadline in trouble: work due by then goes first
    fill: bool = False                # its sessions are as long as the free time allows, not the preferred length
    release: bool = False             # unlocked sessions of the previous plan in those days can move
    no_margin: frozenset = frozenset()  # items planned up to their own deadline, without the safety margin
    best_fit: bool = False            # among work due the same day, first what uses the free time best


class _Planner:
    """One attempt at a plan. ``build`` runs the phases in order; each one reads what the earlier ones left:
    tasks for the work still needed, days with their free time, sessions that stay, optional work (reviews and exam
    preparation), the daily loop, a rescue for mandatory work without a place, and the report of what does not fit."""

    def __init__(self, inputs, log, start, previous, history_ids, mode, today, now, excluded, tight=None):
        self.inputs, self.log, self.start, self.mode, self.today, self.excluded = inputs, log, start, mode, today, excluded
        self.now, self.tight = now, tight
        self.previous = list(previous or [])
        self.settings = self.inputs["settings"]
        self.subjects = {s["id"]: s for s in self.inputs["subjects"]}
        self.auto = {sid for sid, s in self.subjects.items() if s.get("auto") and not s.get("archived")}
        self.items = {i["id"]: i for i in self.inputs["items"] if not i.get("archived")}
        self.prev_by_id = {s["id"]: s for s in self.previous}
        self.factors = pace_factors(self.log, self.prev_by_id, self.inputs)
        self.progress = item_progress(self.inputs, self.log, self.prev_by_id, self.factors)
        self.logged = {}
        for rec in self.log["records"]:
            if rec.get("session") and not rec.get("voided"):
                self.logged[rec["session"]] = rec
        self.warnings, self.conflicts = [], []
        self.exams_of = _exam_deadlines(self.inputs)
        self.iso_start = self.start.isoformat()
        # what the phases build
        self.tasks, self.by_item, self.sessions, self.end = [], {}, [], start
        self.days, self.day_list, self.day_index = {}, [], {}
        self.stay, self.prep_kept, self.reusable, self.planned_ids = {}, {}, {}, set()
        self.idle = set()  # locked sessions that are too late to help, or of finished work: nothing waits for them
        self.item_ends = {}  # item: [(date, minute its session ends)], from the start date on
        self.subject_minutes, self.mix = {}, {}  # minutes per (subject, day) and per (subject, ISO week)
        # items whose work is done: None when done before the start (or outside automatic planning), else a date
        self.finished = {iid: None for iid, st in self.progress.items() if st["remaining"] <= 0}
        for item in self.items.values():
            if item["subject"] not in self.auto and item["id"] not in self.finished:
                self.finished[item["id"]] = None  # prerequisites nobody plans do not block
        self.used_ids = _ids_in_use(list(history_ids) + list(self.prev_by_id))
        self.weight = {sid: 1 + ((s.get("priority") or 3) - 3) * 0.15 for sid, s in self.subjects.items()}

    def build(self):
        """The plan, and the ids of kept sessions that turned out to be out of order."""
        self.warn_past_targets()
        self.warn_past_exams()
        self.collect_tasks()
        self.lay_out_days()
        self.count_studied()
        self.keep_sessions()
        self.remember_ids()
        self.add_reviews()
        self.add_exam_preparation()
        for n, day in enumerate(self.day_list):
            if self.tight and self.tight.fill and day.date <= self.tight.until:
                self.fill_whole(day)
            if any(t.remaining > 0 for t in self.tasks):
                self.fill(n, day)
        self.rescue()
        self.order_ids()
        self.report_missing()
        self.warn_locked_out_of_order()
        self.sessions.sort(key=lambda x: (x["date"], x["start"], x["id"]))
        for sess in self.sessions:
            sess.setdefault("why", [])
            sess.pop("pace", None)
            pace = self.progress[sess["item"]]["pace"] if sess.get("item") in self.items and sess.get("type") != "review" else 1
            if pace != 1:
                sess["pace"] = pace  # what its minutes are worth when it is recorded
        return {
            "from": self.iso_start, "to": self.end.isoformat(), "sessions": self.sessions, "conflicts": self.conflicts,
            "warnings": self.warnings, "feasible": not any(c["type"] != "suggestion" for c in self.conflicts),
            "progress": self.progress, "factors": {"{}/{}".format(*k): v[0] for k, v in sorted(self.factors.items(), key=str)},
            "summary": summarize(self.sessions, self.subjects),
            "due": {iid: task.due for iid, task in self.by_item.items()},
            "unplanned": [(t.subject, t.remaining) for t in self.tasks if t.remaining > 0 and not t.optional],
        }, self.violations()

    # ---------------------------------------------------------------- phases

    def warn_past_targets(self):
        """A target date that already passed does not limit the plan: say it."""
        for sid in sorted(self.auto):
            target = self.subjects[sid].get("target")
            if target and date.fromisoformat(target) < self.start:
                self.warnings.append("{}: its target {} has passed, so it no longer limits the plan; set a new one or remove "
                                     "it.".format(self.subjects[sid]["name"], target))

    def warn_past_exams(self):
        """Work left over from exams that are all over is still planned, without a deadline: the user may not want it."""
        for sid in sorted(self.auto):
            exams = [x["date"] for x in self.inputs["exams"] if x["subject"] == sid]
            left = [i for i in self.items.values() if i["subject"] == sid and self.progress[i["id"]]["remaining"] > 0]
            if exams and left and max(exams) == self.iso_start:
                self.warnings.append("{}: its last exam is today and {} item{} of content {} not finished; what is left is "
                                     "planned without a deadline.".format(
                                         self.subjects[sid]["name"], len(left), *(("", "is") if len(left) == 1 else ("s", "are"))))
            if exams and left and max(exams) < self.iso_start:
                self.warnings.append("{}: its last exam was on {} and {} item{} of content {} still planned; archive the subject "
                                     "or what you no longer need.".format(self.subjects[sid]["name"], max(exams), len(left),
                                                                          "" if len(left) == 1 else "s", "is" if len(left) == 1 else "are"))

    def collect_tasks(self):
        """A task for each item with work left, and the last day of the plan."""
        given = {iid: n for n, iid in enumerate(self.items)}  # without `order`: theory first, then as the user listed it
        for item in sorted(self.items.values(), key=lambda i: (i["subject"], i.get("order") if i.get("order") is not None else 10**6,
                                                               i["kind"] not in THEORY, given[i["id"]])):
            task = self.task_for(item) if item["subject"] in self.auto else None
            if task is not None:
                self.tasks.append(task)
                self.by_item[item["id"]] = task
        self.pass_deadlines_back()
        soft_end = self.start + timedelta(days=self.settings["horizon_days"] - 1)
        self.end = max([soft_end] + [task.deadline for task in self.tasks if task.hard])
        if (self.end - self.start).days >= MAX_HORIZON_DAYS:
            self.end = self.start + timedelta(days=MAX_HORIZON_DAYS - 1)
            self.warnings.append("Planning stops at {} ({} days ahead); later deadlines are planned in a later revision."
                                 .format(self.end.isoformat(), MAX_HORIZON_DAYS))
        for task in self.tasks:
            if task.deadline is None or task.deadline > self.end:
                task.hard = bool(task.hard and task.deadline is not None and task.deadline <= self.end)
                task.deadline = task.deadline if task.deadline and task.deadline <= self.end else self.end
                task.deadline_why = task.deadline_why or "no deadline: planned within {} days".format(self.settings["horizon_days"])

    def pass_deadlines_back(self):
        """What a deadline waits for is due by then too, however far back the chain of prerequisites goes."""
        pending = [t for t in self.tasks if t.hard and not t.optional]
        while pending:
            task = pending.pop()
            for before in (self.by_item[a] for a in task.after if a in self.by_item):
                in_time = before.release <= task.deadline  # otherwise it cannot help, and a deadline of its own stays
                later = not before.hard or (in_time and before.due > task.due)
                if later or before.optional:
                    if later:
                        before.deadline, before.cutoff = task.due if in_time else (before.release, DAY_END)
                        before.deadline_why = "{} waits for it: {}".format(task.title, task.deadline_why)
                    before.hard, before.optional = True, False
                    if before.release <= task.deadline:
                        pending.append(before)
        pending = [t for t in self.tasks if t.limit and not t.optional]
        while pending:
            task = pending.pop()
            for before in (self.by_item[a] for a in task.after if a in self.by_item):
                if before.release <= task.limit[0] and (before.limit is None or before.limit[:2] > task.limit[:2]):
                    before.limit = (*task.limit[:2], "{} waits for it and {}".format(task.title, task.limit[2]))
                    pending.append(before)

    def last_day(self, item):
        """The last day with time to study an item before it is due, when it is due at an hour: work for noon is not
        planned that evening."""
        if not item.get("due") or not item.get("due_time"):
            return None
        due = date.fromisoformat(item["due"])
        free = subtract(day_windows(self.inputs, due), to_minutes(item["due_time"]), DAY_END)
        if self.now is not None and due == self.start == self.today:
            free = subtract(free, 0, _ceil(self.now))
        for blocked in blocked_intervals(self.inputs, due):
            free = subtract(free, *blocked)
        return due if any(e - s >= self.settings["min_session_minutes"] for s, e in free) else due - timedelta(days=1)

    def task_for(self, item):
        """The task that plans what is left of an item, or None when nothing can be planned."""
        state = self.progress[item["id"]]
        if state["remaining"] <= 0:
            return None
        given_up = any(rec.get("item") == item["id"] and rec["status"] == "cancelled" and rec["date"] == self.iso_start
                       for rec in self.logged.values())
        first = self.start + timedelta(days=1 if given_up else 0)  # "I can't tonight" is not an invitation to try later tonight
        possible = max(first, date.fromisoformat(item["start"])) if item.get("start") else first
        deadline, hard, why = _deadline(item, self.subjects[item["subject"]], self.exams_of, self.settings, self.start, possible,
                                        margin=not (self.tight and item["id"] in self.tight.no_margin), last=self.last_day(item))
        if deadline is not None and deadline < self.start:
            if hard:
                self.conflicts.append({"type": "past-deadline", "item": item["id"], "subject": item["subject"],
                                       "deadline": deadline.isoformat(), "missing_minutes": state["remaining"],
                                       "message": "{}: {} with {} min of work left. Record it as done, give it a new due date, "
                                                  "or archive it.".format(item["title"], "there is no study time before it is due today at "
                                                  + item["due_time"] if item.get("due") == self.iso_start and item.get("due_time")
                                                  else "its deadline ({}) has passed".format(deadline.isoformat()), state["remaining"])})
                item = dict(item, due=None, due_time=None)
                if item["kind"] in ("assignment", "project") or not _limit(item, self.exams_of, self.start):
                    return None  # to hand in late or not is the user's decision; what a later exam asks is still studied
                deadline, hard, why = _deadline(item, self.subjects[item["subject"]], self.exams_of, self.settings, self.start, possible)
            else:
                deadline, hard, why = None, False, None
        missed = [s for s in self.previous if s.get("item") == item["id"] and s["date"] < self.iso_start
                  and s.get("type") not in ("review", "exam-prep")
                  and (s["id"] not in self.logged or self.logged[s["id"]]["status"] in ("missed", "cancelled", "deferred"))]
        release = first if deadline is None else min(first, deadline)  # unless it is due today
        if item.get("start") and date.fromisoformat(item["start"]) > release:
            release = date.fromisoformat(item["start"])
        for rec in self.logged.values():
            if rec.get("item") == item["id"] and rec["status"] == "deferred" and rec.get("until"):
                release = max(release, date.fromisoformat(rec["until"]))
        # what is left is planned as at least one minimum-length session: no five-minute crumbs
        remaining = max(_ceil(state["remaining"]), min(self.settings["min_session_minutes"], state["estimate"]))
        task = Task(key=item["id"], item=item["id"], subject=item["subject"], type=item["kind"], title=item["title"],
                    remaining=remaining, deadline=deadline, hard=hard, optional=bool(item.get("optional")),
                    release=release, after=tuple(a for a in item.get("after") or () if a in self.items),
                    order=item.get("order") if item.get("order") is not None else 10**6, deadline_why=why,
                    limit=_limit(item, self.exams_of, self.start),
                    catch_up=missed[-1]["id"] if missed else None, seq=len(self.tasks),
                    cutoff=to_minutes(item["due_time"]) if item.get("due_time") and deadline is not None
                    and item.get("due") == deadline.isoformat() else None)
        task.spawned = state["credited"] > 0  # already started: finish it before opening the next one
        return task

    def lay_out_days(self):
        """Each day's free time: availability without classes, exams and events, up to the daily limit."""
        self.days, self.day_list = {}, []
        cursor = self.start
        while cursor <= self.end:
            free = day_windows(self.inputs, cursor)
            for s, e in blocked_intervals(self.inputs, cursor):
                free = subtract(free, s, e)
            cap = min(sum(e - s for s, e in free), daily_limit(self.settings, cursor))
            day = Day(cursor, free, cap)
            self.days[cursor] = day
            self.day_list.append(day)
            cursor += timedelta(days=1)
        self.day_index = {d.date: n for n, d in enumerate(self.day_list)}

    def count_studied(self):
        """Study already recorded counts for the subject's caps (keep_sessions adds the planned sessions from today on)."""
        for rec in self.log["records"]:
            planned = self.prev_by_id.get(rec.get("session"))
            minutes = _studied(rec, self.prev_by_id)
            if minutes and not (planned and planned["date"] >= self.iso_start and not self.studied_another_day(rec, planned)):
                when = date.fromisoformat(rec["date"])
                self.count(when, rec.get("subject"), minutes)
                if when in self.days:  # studied today outside the plan: it is part of the day's maximum
                    self.days[when].used += minutes

    @staticmethod
    def studied_another_day(rec, planned):
        """A session planned for one day and studied on another: its time counts on the day it was studied."""
        return rec["status"] in ("completed", "partial") and rec["date"] != planned["date"]

    def keep_sessions(self):
        """Sessions that stay: logged ones occupy their time, locked ones stay, and a repair keeps the valid ones."""
        # what already happened takes its time first, then what the user locked, then the rest
        own = lambda x: x.get("locked") or (x.get("manual") and not x.get("item"))  # noqa: E731 - nothing else would plan it
        first = lambda x: 0 if x["id"] in self.logged else 1 if own(x) else 2  # noqa: E731
        for sess in sorted(self.previous, key=lambda x: (first(x), x["date"], x["start"], x["id"])):
            if sess["date"] < self.iso_start:
                continue
            day = self.days.get(date.fromisoformat(sess["date"]))
            rec = self.logged.get(sess["id"])
            s, e = to_minutes(sess["start"]), to_minutes(sess["end"])
            if rec is not None:
                if self.studied_another_day(rec, sess):
                    continue
                if day is not None and rec["status"] in ("completed", "partial", "in-progress"):
                    self.occupy(day, s, e, sess["subject"], sess["minutes"], kept=True)
                    task = self.by_item.get(sess.get("item")) if sess.get("type") not in ("review", "exam-prep") else None
                    if rec["status"] == "in-progress" and task is not None:
                        self.credit(task, day, e, sess["minutes"])  # being studied now: it is not planned twice
                elif day is not None:
                    day.free = subtract(day.free, s, e)  # the user could not study at that time: not offered again
                continue  # logged sessions are history: they stay in their version and are not copied
            task = self.by_item.get(sess.get("item")) if sess.get("type") not in ("review", "exam-prep") else None
            if own(sess):
                self.keep_locked(sess, task, day, s, e)
            elif self.tight and self.tight.release and sess["date"] <= self.tight.until.isoformat():
                pass  # it is placed again, after what is due first
            elif self.mode == "repair" and day is not None and sess["id"] not in self.excluded and sess["subject"] in self.auto:
                self.keep_valid(sess, task, day, s)
        for task in self.tasks:
            if 0 < task.remaining < self.settings["min_session_minutes"] and task.placed:
                self.absorb_leftover(task)
            if task.remaining <= 0:
                self.finished[task.item] = self.finish_day(task.item)
        if self.now is not None and self.start == self.today:
            first = self.day_list[0]
            first.free = subtract(first.free, 0, _ceil(self.now))

    def credit(self, task, day, end, minutes):
        """A session of the task that stays on ``day`` until ``end``."""
        task.remaining = max(0, task.remaining - minutes)
        task.placed += 1
        day.items.add(task.key)
        self.item_ends.setdefault(task.item, []).append((day.date, end))

    def finish_day(self, item_id):
        return max(self.item_ends[item_id])[0]

    def absorb_leftover(self, task):
        """Less than a session is left after the ones that stay (it took a bit longer than planned): the last one is
        extended if there is room; otherwise a session of the minimum length is planned, never a crumb."""
        last = max((s for s in self.sessions if s.get("item") == task.item and self.stay.get(s["id"]) == "kept"
                    and s.get("type") not in ("review", "exam-prep")), key=lambda s: (s["date"], s["start"]), default=None)
        extra, settings = task.remaining, self.settings
        if last is not None:
            day = self.days[date.fromisoformat(last["date"])]
            s, e = to_minutes(last["start"]), to_minutes(last["end"])
            free = day_windows(self.inputs, day.date)
            for blocked in blocked_intervals(self.inputs, day.date):
                free = subtract(free, *blocked)
            others = [p for p in day.placed if p != (s, e)]
            placed, day.placed = day.placed, others
            fits = (e + extra <= self.not_after(task, day) and any(fs <= s and e + extra <= fe for fs, fe in free)
                    and all(pe <= s or ps >= e + extra + settings["break_minutes"] for ps, pe in others)
                    and last["minutes"] + extra <= settings["max_session_minutes"] and day.used + extra <= day.cap
                    and extra <= self.cap_room(day, task.subject, task.hard) and self.chain_ok(day, s, e + extra - s))
            day.placed = placed
            if fits:
                day.placed = others
                day.used, day.kept = day.used - last["minutes"], day.kept - last["minutes"]
                self.count(day.date, task.subject, -last["minutes"])
                last.update(minutes=last["minutes"] + extra, end=to_hhmm(e + extra))
                last["why"].append("{} min longer: the content is taking more time than planned.".format(extra))
                self.occupy(day, s, e + extra, task.subject, last["minutes"], kept=True)
                self.item_ends[task.item].append((day.date, e + extra))
                task.remaining = 0
                return
        task.remaining = settings["min_session_minutes"]

    def keep_locked(self, sess, task, day, s, e):
        """The user put it there: it stays, even over a class (with a warning). After the moment it was for, it does not
        count as work done in time."""
        exam = next((x for x in self.inputs["exams"] if x["id"] == sess.get("exam")), None) if sess.get("type") == "exam-prep" else None
        limit = task.limit if task is not None else _exam_limit(exam) if exam else None
        if sess.get("type") == "review" and sess.get("item") in self.items:
            limit = _limit(self.items[sess["item"]], self.exams_of, self.start)
            limit = limit if limit and limit[0] >= self.start else None
        if day is not None and any(not (e <= ps or s >= pe) for ps, pe in day.placed):
            limit = (day.date, -1, "another session is at the same time")
        elif sess.get("exam") and exam is None:
            limit = (date.min, 0, "its exam is no longer in the calendar")
        if limit and (date.fromisoformat(sess["date"]), e) > limit[:2]:
            what = "does not count" if limit[1] < 0 or limit[0] == date.min else "is too late"
            self.warnings.append("Locked session {} on {} {} {}: {}. It stays where you put it, but the work is planned "
                                 "as if it were not there.".format(sess["title"], sess["date"], sess["start"], what, limit[2]))
            self.idle.add(sess["id"])
            task = exam = None
        elif sess.get("item") in self.items and sess.get("type") != "review" and self.progress[sess["item"]]["remaining"] <= 0:
            self.warnings.append("Locked session {} on {} {} is for work that is already finished; it stays where you put it. "
                                 "Record it as cancelled if you do not need it.".format(sess["title"], sess["date"], sess["start"]))
            self.idle.add(sess["id"])
        if exam:
            self.prep_kept[exam["id"]] = self.prep_kept.get(exam["id"], 0) + sess["minutes"]
        if day is not None:
            inside = any(fs <= s and e <= fe for fs, fe in day_windows(self.inputs, day.date))
            clash = any(not (e <= bs or s >= be) for bs, be in blocked_intervals(self.inputs, day.date))
            if clash or not inside:
                self.warnings.append("Locked session {} on {} {} {}; it stays where you put it.".format(
                         sess["title"], sess["date"], sess["start"],
                         "overlaps a class, exam or event" if clash else "is outside your availability"))
            self.occupy(day, s, e, sess["subject"], sess["minutes"], kept=True)
            if task is not None:
                self.credit(task, day, e, sess["minutes"])
        else:  # after the last day of the plan
            self.count(date.fromisoformat(sess["date"]), sess["subject"], sess["minutes"])
            if task is not None:
                task.remaining = max(0, task.remaining - sess["minutes"])
                self.item_ends.setdefault(task.item, []).append((date.fromisoformat(sess["date"]), e))
        self.sessions.append(dict(sess))
        self.stay[sess["id"]] = "locked"

    def keep_valid(self, sess, task, day, s):
        """Keep a session of the previous version where it was, unless it no longer makes sense there."""
        kind = sess.get("type")
        if kind == "review":
            if sess.get("item") not in self.items or not self.fits(day, sess):
                return
        elif kind == "exam-prep":
            exam = next((x for x in self.inputs["exams"] if x["id"] == sess.get("exam")), None)
            if exam is None or exam["date"] <= sess["date"] or not self.fits(day, sess):
                return
            self.prep_kept[exam["id"]] = self.prep_kept.get(exam["id"], 0) + sess["minutes"]
        else:
            if task is None or task.remaining <= 0:
                return
            if day.date > task.deadline or day.date < task.release or not self.fits(day, sess) \
                    or to_minutes(sess["end"]) > self.not_after(task, day):
                return
        # a session with little left to do stays, shorter but never under the minimum
        minutes = sess["minutes"] if task is None else min(sess["minutes"], max(task.remaining, self.settings["min_session_minutes"]))
        if minutes < self.settings["min_session_minutes"] and task is not None and task.remaining > minutes:
            return
        if minutes > self.cap_room(day, sess["subject"]) and not sess.get("over_cap"):
            return  # the cap is new, or other study took its place
        kept = dict(sess, why=list(sess.get("why") or []))
        if minutes < sess["minutes"]:
            kept.update(minutes=minutes, end=to_hhmm(s + minutes))
        self.occupy(day, s, s + minutes, sess["subject"], minutes, kept=True)
        if task is not None:
            self.credit(task, day, s + minutes, minutes)
        self.sessions.append(kept)
        self.stay[sess["id"]] = "kept"

    def remember_ids(self):
        """Ids of dropped sessions, to give them to the ones that replace them."""
        self.reusable = {}
        for sess in sorted(self.previous, key=lambda x: (x["date"], x["start"], x["id"])):
            if sess["date"] >= self.iso_start and sess["id"] not in self.logged and sess["id"] not in self.stay:
                if sess.get("type") == "exam-prep":
                    self.reusable.setdefault((sess.get("exam") or "") + "@p", []).append(sess["id"])
                elif sess.get("type") != "review":
                    self.reusable.setdefault(sess.get("item"), []).append(sess["id"])

    def order_ids(self):
        """The new sessions of the same work take their ids in the order they happen, so that planning again does not
        exchange them."""
        groups = {}
        for sess in self.sessions:
            if sess["id"] not in self.stay and sess["type"] != "review":
                groups.setdefault((sess["type"] == "exam-prep", sess["exam"] or sess["item"]), []).append(sess)
        before = {s["id"]: (0, s["date"], s["start"]) for s in self.previous}
        for group in groups.values():
            ids = sorted((s["id"] for s in group), key=lambda i: before.get(i, (1, int(i.rpartition("@")[2].lstrip("p")))))
            for sess, sid in zip(sorted(group, key=lambda s: (s["date"], s["start"])), ids):
                sess["id"] = sid

    def add_reviews(self):
        """Spaced reviews of what is finished already or by a session that stays."""
        self.planned_ids = {s["id"] for s in self.sessions}
        for item_id, state in sorted(self.progress.items()):
            item = self.items.get(item_id)
            if item and item["subject"] in self.auto and state["remaining"] <= 0 and state.get("done_date"):
                self.spawn_reviews(item_id, date.fromisoformat(state["done_date"]))
        for task in list(self.tasks):
            if task.type not in ("review", "exam-prep") and task.remaining <= 0 and self.finished.get(task.item):
                self.spawn_reviews(task.item, self.finished[task.item])

    def spawn_reviews(self, item_id, finish_day):
        """Add the spaced reviews of an item that is finished on ``finish_day``."""
        item, policy = self.items[item_id], REVIEW_POLICIES.get(self.settings["review"], ())
        if item["kind"] not in REVIEWED or not policy:
            return
        minutes = max(self.settings["min_session_minutes"], min(60, _ceil(self.progress[item_id]["estimate"] * 0.25)))
        for n, offset in enumerate(policy, 1):
            rid = "{}@r{}".format(item_id, n)
            if rid in self.logged or rid in self.planned_ids:
                continue
            release = max(self.start, finish_day + timedelta(days=offset))
            if finish_day + timedelta(days=offset) < self.start - timedelta(days=3):
                continue  # long overdue: a review that late is not a spaced review any more
            deadline = release + timedelta(days=3)
            exam = next((x for x in self.exams_of.get(item_id, ()) if date.fromisoformat(x["date"]) > release), None)
            if exam is not None:
                deadline = min(deadline, date.fromisoformat(exam["date"]) - timedelta(days=1))
            elif self.after_the_final(item_id, finish_day, release):
                continue
            if deadline < release or release > self.end:
                continue
            self.planned_ids.add(rid)
            self.tasks.append(Task(key=rid, item=item_id, subject=item["subject"], type="review",
                                   title="Review · " + item["title"], remaining=minutes, deadline=min(deadline, self.end),
                                   hard=False, optional=True, release=release, order=-1,
                                   deadline_why="spaced review {} day{} after finishing it".format(offset, "s" if offset > 1 else ""),
                                   seq=len(self.tasks)))

    def after_the_final(self, item_id, finish_day, day):
        """Whether what was finished on ``finish_day`` has had its final by ``day`` and no other exam is left."""
        exams = [(date.fromisoformat(x["date"]), x["kind"]) for x in self.exams_of.get(item_id, ())]
        finish_day = date.fromisoformat(str(finish_day))
        return any(kind == "final" and finish_day <= when <= day for when, kind in exams) and all(when <= day for when, _ in exams)

    def add_exam_preparation(self):
        """Time to prepare each exam, in proportion to what it covers and in the days before it."""
        if self.settings["exam_prep_ratio"] > 0:
            for exam in sorted(self.inputs["exams"], key=lambda x: (x["date"], x["id"])):
                day = date.fromisoformat(exam["date"])
                if exam["subject"] not in self.auto or day <= self.start or day > self.end + timedelta(days=1):
                    continue
                covered = exam.get("covers") or [i for i in self.items if self.items[i]["subject"] == exam["subject"]]
                minutes = _ceil(sum(self.progress[i]["estimate"] for i in covered if i in self.progress) * self.settings["exam_prep_ratio"])
                done = sum(r.get("minutes") or r.get("planned") or 0 for r in self.logged.values()
                           if (r.get("session") or "").startswith(exam["id"] + "@p") and r["status"] in ("completed", "partial"))
                minutes = _ceil(max(0, minutes - done - self.prep_kept.get(exam["id"], 0)))
                if minutes < self.settings["min_session_minutes"]:
                    if minutes and not done and exam["id"] not in self.prep_kept:
                        self.warnings.append("No preparation time for {} ({}): it covers too little for a session of {} min; add "
                                             "one yourself if you want it.".format(exam.get("title") or exam["kind"], exam["date"],
                                                                                   self.settings["min_session_minutes"]))
                    continue
                self.tasks.append(Task(key=exam["id"] + "@p", item=None, subject=exam["subject"], type="exam-prep",
                                       title="Prepare · " + (exam.get("title") or exam["kind"]), remaining=minutes,
                                       deadline=day - timedelta(days=1), hard=False, optional=True,
                                       release=max(self.start, day - timedelta(days=self.settings["exam_prep_days"])), order=-2,
                                       exam=exam["id"], seq=len(self.tasks),
                                       deadline_why="preparation for {} on {}".format(exam.get("title") or exam["kind"], exam["date"])))

    def fill(self, n, day):
        """Place the day's study: the budget is the share of its free time that meets every deadline ahead."""
        capacity = self.free_minutes(day)
        if capacity <= 0:
            return
        prefix, level, mandatory_level = self.pace(n)
        overloaded = mandatory_level > 1
        # the budget covers the whole day's study: sessions that stay where they are already use part of it
        total = capacity + day.kept
        budget = total if overloaded or level > 1 else min(total, _ceil(level * (1 + self.settings["buffer"]) * total))
        if any(self.ready(t, day) for t in self.tasks):
            budget = max(budget, min(total, self.settings["session_minutes"]))
        spent, guard = day.kept, 0
        while spent < budget and guard < 96:
            guard += 1
            budget_left = budget - spent
            gone = capacity - self.free_minutes(day)
            left = [p - gone for p in prefix]
            spare = self.spare(n, left)
            candidates = self.candidates(n, day, left, capacity, overloaded, spare)
            if not candidates:
                break
            placed = False
            # time that a nearer deadline needs is not given to other work, unless that work cannot use it today
            for protect, (rank, ready_tasks, need) in [(p, c) for p in (True, False) for c in candidates]:
                for task in ready_tasks:
                    room = self.cap_room(day, task.subject, rank[0] < 0 and task.hard)
                    if protect:
                        room = min(room, self.not_needed_before(task, spare))
                    length = self.length_for(task, budget_left, room)
                    if length <= 0:
                        continue
                    share_text = "{:.0%}".format(min(need, 1)) if need != math.inf else "all"
                    why = ["{} needs {} of your free time until {} ({}).".format(
                        self.subjects[task.subject]["name"], share_text, task.deadline.isoformat(), task.deadline_why)]
                    if task.catch_up:
                        why.append("Catches up on {} (missed or not recorded).".format(task.catch_up))
                    why.append("Overloaded period: the day's whole free time is used." if overloaded else
                               "Day budget {} of {} free min (pace {:.0%} + {:.0%} buffer).".format(
                                   budget, total, min(level, 1), self.settings["buffer"]))
                    if self.place(task, day, length, why):
                        spent += length
                        placed = True
                        break
                if placed:
                    break
            if not placed:
                break

    def fill_whole(self, day):
        """Give the day's free time to the work due by the date in trouble, nearest deadline first, leaving no useless gaps."""
        settings = self.settings
        longest = min(settings["max_session_minutes"], settings["max_consecutive_minutes"])
        while True:
            options = []
            for task in self.tasks:
                if not task.hard or task.optional or task.deadline > self.tight.until or not self.ready(task, day):
                    continue
                place = self.longest_place(task, day, longest)
                if place is not None:
                    begin, length, wasted = place
                    fit = (wasted, -length) if self.tight.best_fit else ()
                    last_day = task.item in self.tight.no_margin  # the others due that day still have their margin
                    options.append(((begin, task.due, not last_day, fit, task.order, task.seq), task, begin, length))
            if not options:
                return
            _, task, begin, length = min(options, key=lambda o: o[0])
            self.put(task, day, begin, length, ["The time until {} is tight: this uses all the free time there is ({}).".format(
                task.deadline.isoformat(), task.deadline_why)])

    def longest_place(self, task, day, longest):
        """(start, minutes, minutes of the gap that no session can use afterwards) of the earliest place for a task."""
        least, rest = self.settings["min_session_minutes"], self.settings["long_break_minutes"]
        for s, e in subtract(subtract(day.free, 0, self.not_before(task, day)), self.not_after(task, day), DAY_END):
            for begin in [s] + sorted(pe + rest for _, pe in day.placed if s < pe + rest < e):
                room = _floor(min(e - begin, day.cap - day.used))
                length = self.trim(min(room, longest, task.remaining), task.remaining)
                while length > 0 and not self.chain_ok(day, begin, length):
                    length = self.trim(length - STEP, task.remaining)
                if length > 0:
                    after = e - begin - length
                    return begin, length, 0 if after - self.settings["break_minutes"] >= least else after
        return None

    def spare(self, n, prefix):
        """For each hard deadline from day n on: (its day, the minutes until then that the work due by then leaves free)."""
        hard = {}
        for task in self.tasks:
            if task.hard and not task.optional and task.remaining > 0 and self.day_index.get(task.deadline, -1) >= n:
                hard.setdefault(self.day_index[task.deadline], []).append(task)
        out, needed = [], 0
        for key in sorted(hard):
            for task in hard[key]:
                first = self.day_index.get(task.release, 0)
                before = prefix[first - 1 - n] if first > n else 0     # it cannot use the time before its release
                needed += min(task.remaining, max(0, prefix[key - n] - before))
            out.append((key, prefix[key - n] - needed))
        return out

    def not_needed_before(self, task, spare):
        """Minutes the task can take, with a break, without using the time of work due before it."""
        own = self.day_index[task.deadline] if task.hard and not task.optional else math.inf
        others = [free for key, free in spare if key < own]
        if others and self.tight:
            return 0
        return max(0, _floor(min(others) - self.settings["break_minutes"])) if others else math.inf

    def candidates(self, n, day, prefix, capacity, overloaded, spare):
        """What could be studied now, best first: (rank, the subject's tasks in order, share of the time they need)."""
        groups = {}
        # the days to prepare an exam are few: what has no deadline waits
        preparing = any(t.type == "exam-prep" and self.ready(t, day) for t in self.tasks)
        for task in self.tasks:
            if task.remaining > 0 and not task.optional:
                groups.setdefault(task.subject, []).append(task)
        candidates = []
        for sid, group in groups.items():
            ready_tasks = [t for t in group if self.ready(t, day)]
            if preparing:
                ready_tasks = [t for t in ready_tasks if t.hard] or ([] if overloaded else ready_tasks)
            if not ready_tasks:
                continue
            can_wait = preparing and not ready_tasks[0].hard
            need = self._level(group, n, prefix)
            due = min((self.day_index[t.deadline] for t in ready_tasks if t.hard), default=None)
            another = self.settings["min_session_minutes"] + self.settings["break_minutes"]
            critical = due is not None and (need >= 0.9 or (self.tight and due == spare[0][0])
                                            or any(key == due and free < another for key, free in spare))
            if not critical:  # one sitting per item and day, if the days left are enough for the rest
                ready_tasks = [t for t in ready_tasks if t.key not in day.items or self.behind(t, n)]
                if not ready_tasks:
                    continue
            subject = self.subjects[sid]
            if not critical and subject.get("days") and weekday(day.date) not in subject["days"]:
                continue
            share = self.subject_minutes.get((sid, day.date), 0) / max(capacity, 1)
            score = (need if need != math.inf else 10.0) * self.weight.get(sid, 1) - share
            ready_tasks.sort(key=lambda t: (t.due, 0 if (t.placed or t.spawned or t.catch_up) else 1,
                                            self.balance_rank(t), t.order, t.seq))
            soonest = min(t.deadline for t in ready_tasks)
            pressing = critical or need >= 0.5 or (soonest - day.date).days <= 2
            idle = self.idle_days(sid, day)
            turn = (3, 0) if can_wait else (0, 0) if pressing else (1, -idle) if idle >= MAX_IDLE_DAYS else (2, 0)
            candidates.append(((-1 if critical else 0, turn, -round(score, 6), soonest, sid), ready_tasks, need))
        if not overloaded:
            for task in self.tasks:
                if task.optional and task.remaining > 0 and self.ready(task, day):
                    need = self._level([task], n, prefix)
                    urgency = (need if need != math.inf else 10.0) * 0.5 + (0.5 if task.deadline <= day.date else 0)
                    turn = (0, 1) if task.type == "exam-prep" else (2, 0)
                    candidates.append(((0, turn, -round(urgency, 6), task.deadline, task.key), [task], need))
        return sorted(candidates, key=lambda c: c[0])

    def behind(self, task, n):
        """Whether one sitting on each of the days after day n is not enough for what is left of the task."""
        if not task.hard:
            return False
        least, sitting = self.settings["min_session_minutes"], self.sitting(task.subject)
        days = sum(1 for d in self.day_list[n + 1:self.day_index[task.deadline] + 1] if self.free_minutes(d) >= least)
        return task.remaining > sitting * days

    def idle_days(self, sid, day):
        """Days since the subject was last studied (or since a week before the start, when it was not), up to four weeks."""
        first = (day.date - self.start).days + MAX_IDLE_DAYS
        return next((n for n in range(min(first, 28)) if self.subject_minutes.get((sid, day.date - timedelta(days=n)))), min(first, 28))

    def rescue(self):
        """Mandatory work still unplaced goes into spare time before its deadline (EDF), as late as possible so it stays
        in syllabus order, or as early as possible when other unplaced work waits for it. Then exam preparation, work without
        a deadline and the rest of the optional work: what the budget of a day left out still fits in its free time."""
        rank = lambda t: 0 if t.hard and not t.optional else 1 if t.type == "exam-prep" else 2 if not t.optional else 3  # noqa: E731
        for task in sorted((t for t in self.tasks if t.remaining > 0), key=lambda t: (rank(t), t.due, t.order, t.seq)):
            waited_for = any(other.remaining > 0 and task.item in other.after for other in self.tasks)
            for day in (self.day_list if waited_for else reversed(self.day_list)):
                if task.remaining <= 0:
                    break
                while self.ready(task, day) and self.free_minutes(day) >= min(task.remaining, self.settings["min_session_minutes"]):
                    length = self.trim(min(task.remaining, self.settings["max_session_minutes"], self.settings["max_consecutive_minutes"],
                                           _floor(self.free_minutes(day)), self.cap_room(day, task.subject, task.hard)), task.remaining)
                    if length <= 0 or not self.place(task, day, length, ["Placed in spare time so that it is done by {} ({}).".format(
                            task.deadline.isoformat(), task.deadline_why)], rescue=True):
                        break

    def report_missing(self):
        """What does not fit: a conflict when it had to, a warning when it was optional or had no deadline."""
        for task in sorted(self.tasks, key=lambda t: not (t.hard and t.release > t.deadline)):  # what cannot begin in time goes first
            if task.remaining <= 0:
                continue
            name = self.subjects[task.subject]["name"]
            if task.optional and task.placed and task.remaining < self.settings["min_session_minutes"]:
                continue  # a crumb of what is planned
            if task.optional:
                self.warnings.append("{}: {} min of {} did not fit before {} and were left out.".format(
                         name, task.remaining, "review" if task.type == "review" else "exam preparation"
                         if task.type == "exam-prep" else "optional work ({})".format(task.title), task.deadline.isoformat()))
            elif task.hard:
                if task.release > task.deadline:
                    self.conflicts.append({"type": "release-after-deadline", "item": task.item, "subject": task.subject,
                                           "deadline": task.deadline.isoformat(), "missing_minutes": task.remaining,
                                           "message": "{} becomes available on {} but is due by {}.".format(
                                               task.title, task.release.isoformat(), task.deadline.isoformat())})
                    continue
                late = (self.finished.get(a, date.max) for a in task.after)  # None: finished before the start
                blocked = [a for a, when in zip(task.after, late) if when is not None and when > task.deadline]
                self.conflicts.append({
                         "type": "blocked" if blocked else "deadline", "item": task.item, "subject": task.subject,
                         "deadline": task.deadline.isoformat(), "missing_minutes": task.remaining,
                         "message": ("{}: waits for {}, which is not finished before {}.".format(
                             task.title, ", ".join(blocked), task.deadline.isoformat()) if blocked else
                             "{} ({}): {} min do not fit before {} ({}).".format(
                                 task.title, name, task.remaining, task.deadline.isoformat(), task.deadline_why))})
            else:
                self.warnings.append("{} ({}): {} min are not planned within the next {} days (no deadline).".format(
                         task.title, name, task.remaining, (self.end - self.start).days + 1))
        if self.conflicts:
            self.conflicts.extend(_overload_report(self.conflicts, self.subjects, self.day_list))

    def first_and_last(self):
        """When the first and the last session of each item begin."""
        first, last = {}, {}
        for sess in self.sessions:
            if sess.get("item") and sess.get("type") not in ("review", "exam-prep") and sess["id"] not in self.idle:
                when = sess["date"] + " " + sess["start"]
                first[sess["item"]] = min(first.get(sess["item"], when), when)
                last[sess["item"]] = max(last.get(sess["item"], when), when)
        return first, last

    def warn_locked_out_of_order(self):
        """A locked session is not moved, not even when what it needs is studied later: say it."""
        last = self.first_and_last()[1]
        for sess in self.sessions:
            item = self.items.get(sess.get("item"))
            if self.stay.get(sess["id"]) != "locked" or item is None:
                continue
            if item.get("start") and sess["date"] < item["start"] and sess["id"] not in self.idle:
                self.warnings.append("Locked session {} on {} {} is before its content is available ({}); it stays where you put "
                                     "it.".format(sess["title"], sess["date"], sess["start"], item["start"]))
            for other in [item["id"]] if sess.get("type") == "review" else item.get("after") or ():
                if other in self.items and (other not in self.finished or last.get(other, "") > sess["date"] + " " + sess["start"]):
                    self.warnings.append("Locked session {} on {} {} comes before {} is finished; it stays where you put it.".format(
                        sess["title"], sess["date"], sess["start"], self.items[other]["title"]))

    def violations(self):
        """Kept sessions whose order is no longer valid: a prerequisite or the reviewed item now ends later, or earlier
        content of the subject (by its ``order``) would begin more than a week after it. And content without a deadline in the
        days of an exam's preparation that found no room."""
        first, last = self.first_and_last()
        least = self.settings["min_session_minutes"]
        short = [t for t in self.tasks if t.type == "exam-prep" and t.remaining >= least]
        gives_room = lambda s, day: day and any(t.release <= day.date <= t.deadline and self.cap_room(day, t.subject) >= least for t in short)  # noqa: E731
        violations = {s["id"] for s in self.sessions if short and self.stay.get(s["id"]) == "kept" and not s.get("hard") and s.get("type") in ITEM_KINDS
                      and s["minutes"] >= least and gives_room(s, self.days.get(date.fromisoformat(s["date"])))}
        for sess in self.sessions:
            if self.stay.get(sess["id"]) != "kept":
                continue
            when = sess["date"] + " " + sess["start"]
            if sess.get("type") == "review":
                needed = [sess["item"]]
                done = self.finished.get(sess["item"]) or self.progress[sess["item"]]["done_date"]  # today's plan or the log
                if done and self.after_the_final(sess["item"], done, date.fromisoformat(sess["date"])):
                    violations.add(sess["id"])
            elif sess.get("item") in self.items:
                needed = [a for a in self.items[sess["item"]].get("after") or () if a in self.items]
                late = (date.fromisoformat(sess["date"]) + timedelta(days=MAX_IDLE_DAYS)).isoformat()
                if any(first[other][:10] > late for other in self.studied_before(sess["item"], when) if other in first):
                    violations.add(sess["id"])
            else:
                needed = []
            for other in needed:
                if other not in self.finished or (other in last and last[other] > when):
                    violations.add(sess["id"])
        return violations

    def studied_before(self, item_id, when):
        """Content of the same subject and kind that comes before an item not started yet and could begin by then."""
        task = self.by_item.get(item_id)
        if task is None or task.spawned:
            return []
        return [t.item for t in self.by_item.values()
                if t.subject == task.subject and t.order < task.order and (t.type in THEORY) == (task.type in THEORY)
                and t.deadline <= task.deadline and t.release.isoformat() <= when[:10]]

    # ---------------------------------------------------------------- time and places

    def new_id(self, base, letters=""):
        self.used_ids[(base, letters)] = self.used_ids.get((base, letters), 0) + 1
        return "{}@{}{}".format(base, letters, self.used_ids[(base, letters)])

    def occupy(self, day, s, e, subject, minutes, kept=False):
        """Take [s, e) of a day, with a break on both sides."""
        brk = self.settings["break_minutes"]
        day.free = subtract(day.free, s - brk, e + brk)
        day.used += minutes
        if kept:
            day.kept += minutes
        self.count(day.date, subject, minutes)
        day.placed.append((s, e))
        day.placed.sort()

    def count(self, when, subject, minutes):
        for key in ((subject, when), (subject, when.isocalendar()[:2])):
            self.subject_minutes[key] = self.subject_minutes.get(key, 0) + minutes

    def cap_room(self, day, sid, at_risk=False):
        """Minutes that the daily and weekly caps of a subject still allow; a deadline at risk goes over them."""
        if at_risk:
            return math.inf
        subject = self.subjects.get(sid, {})
        room = ((subject.get("max_daily_minutes") or self.settings["max_subject_minutes_per_day"])
                - self.subject_minutes.get((sid, day.date), 0))
        if subject.get("weekly_minutes"):
            room = min(room, subject["weekly_minutes"] - self.subject_minutes.get((sid, day.date.isocalendar()[:2]), 0))
        return max(0, _floor(room))

    def chain_ok(self, day, begin, length):
        """Whether [begin, begin + length) keeps every run of study (breaks shorter than the long break do not end a
        run) within the maximum consecutive minutes."""
        rest, total = self.settings["long_break_minutes"], length
        edge = begin
        for ps, pe in reversed([p for p in day.placed if p[1] <= begin]):
            if edge - pe >= rest:
                break
            total, edge = total + pe - ps, ps
        edge = begin + length
        for ps, pe in [p for p in day.placed if p[0] >= begin + length]:
            if ps - edge >= rest:
                break
            total, edge = total + pe - ps, pe
        return total <= self.settings["max_consecutive_minutes"]

    def fits(self, day, sess):
        s, e = to_minutes(sess["start"]), to_minutes(sess["end"])
        return any(fs <= s and e <= fe for fs, fe in day.free) and day.used + sess["minutes"] <= day.cap

    def free_minutes(self, day):
        return max(0, min(sum(e - s for s, e in day.free), day.cap - day.used))

    def pace(self, n):
        """Capacity ahead from day n and the share of it that meets every deadline (all work; mandatory only)."""
        prefix, total = [], 0
        for d in self.day_list[n:]:
            total += self.free_minutes(d)
            prefix.append(total)
        levels = []
        for mandatory in (False, True):
            levels.append(self._level([t for t in self.tasks if not (mandatory and t.optional)], n, prefix))
        return prefix, levels[0], levels[1]

    def _level(self, group, n, prefix):
        demand = {}
        for task in group:
            if task.remaining <= 0:
                continue
            key = self.day_index.get(task.deadline)
            if key is not None and key >= n:
                demand[key] = demand.get(key, 0) + task.remaining
        worst, acc = 0.0, 0
        for key in sorted(demand):
            acc += demand[key]
            available = prefix[key - n]
            worst = max(worst, math.inf if available <= 0 else acc / available)
        return worst

    def ready(self, task, day):
        if task.remaining <= 0 or task.release > day.date or task.deadline < day.date:
            return False
        for prerequisite in task.after:
            if prerequisite not in self.finished:
                return False
            when = self.finished[prerequisite]
            if when is not None and when > day.date:
                return False
        if task.type == "review" and task.item in self.by_item and self.by_item[task.item].remaining > 0:
            return False
        return True

    def not_before(self, task, day):
        """The minute of ``day`` when what this task waits for ends there: its prerequisites."""
        return max((end for item_id in task.after for when, end in self.item_ends.get(item_id, ()) if when == day.date), default=0)

    def not_after(self, task, day):
        """The minute of ``day`` by which the task has to be finished: the hour it is due, on its last day."""
        return task.cutoff if day.date == task.deadline else DAY_END

    def slot_for(self, day, subject, length, not_before=0, not_after=DAY_END):
        """(start, room) of the best free interval: the subject's preferred windows first, then the earliest; never
        extending a run of study beyond the maximum consecutive minutes."""
        prefs = [(to_minutes(a), to_minutes(b)) for a, b in (self.subjects[subject].get("windows") or [])]
        least = min(length, self.settings["min_session_minutes"])
        best = None
        for s, e in subtract(subtract(day.free, 0, not_before), not_after, DAY_END):
            if e - s < least:
                continue
            overlap = [ps for ps, pe in prefs if not (e <= ps or s >= pe)]
            first = max(s, min(max(overlap), e - min(length, e - s))) if overlap else s
            starts = [first] + sorted({pe + self.settings["long_break_minutes"] for _, pe in day.placed
                                       if first < pe + self.settings["long_break_minutes"] < e})
            for begin in starts:
                room = e - begin
                if room < least or not self.chain_ok(day, begin, min(length, room)):
                    continue
                rank = (0 if overlap and begin < max(pe for _, pe in prefs) else 1, 0 if room >= length else 1, begin)
                if best is None or rank < best[0]:
                    best = (rank, begin, room)
                break
        return (best[1], best[2]) if best else (None, 0)

    def place(self, task, day, length, why, rescue=False):
        begin, room = self.slot_for(day, task.subject, length, self.not_before(task, day), self.not_after(task, day))
        if begin is None:
            return False
        length = self.trim(min(length, _floor(room), _floor(max(0, day.cap - day.used))), task.remaining)
        if length <= 0 or (task.type == "review" and length < task.remaining and day.date < task.deadline):
            return False  # a review is one session: a short one only when there is no other day for it
        self.put(task, day, begin, length, why, rescue)
        return True

    def put(self, task, day, begin, length, why, rescue=False):
        """Write down a session of the task that starts at ``begin``."""
        if task.type == "review":
            sid = task.key
        elif self.reusable.get(task.key):
            sid = self.reusable[task.key].pop(0)
        elif task.type == "exam-prep":
            sid = self.new_id(task.exam, "p")
        else:
            sid = self.new_id(task.item)
        entry = {"id": sid, "item": task.item, "subject": task.subject, "type": task.type, "title": task.title,
                 "date": day.date.isoformat(), "start": to_hhmm(begin), "end": to_hhmm(begin + length),
                 "minutes": length, "deadline": task.deadline.isoformat(), "hard": bool(task.hard),
                 "optional": bool(task.optional), "locked": False, "exam": task.exam, "why": why}
        if task.catch_up:
            entry["catch_up"] = task.catch_up
        if rescue:
            entry["rescue"] = True
        if length > self.cap_room(day, task.subject):
            entry["over_cap"] = True
            why.append("Goes over the time limit of this subject because the deadline is at risk.")
        self.occupy(day, begin, begin + length, task.subject, length)
        day.items.add(task.key)
        self.sessions.append(entry)
        task.remaining = 0 if task.type == "review" else task.remaining - length
        task.placed += 1
        side = "theory" if task.type in THEORY else "practice" if task.type in PRACTICE else None
        if side:
            self.mix.setdefault(task.subject, {"theory": 0, "practice": 0})[side] += length
        if task.type not in ("review", "exam-prep"):
            self.item_ends.setdefault(task.item, []).append((day.date, begin + length))
            if task.remaining <= 0:
                self.finished[task.item] = self.finish_day(task.item)
                self.spawn_reviews(task.item, self.finished[task.item])

    def trim(self, length, remaining):
        """A length that never leaves less than a minimum session of the item behind (0 when impossible)."""
        least = self.settings["min_session_minutes"]
        if length >= remaining:
            return remaining
        if remaining - length >= least:
            return length if length >= least else 0
        shorter = remaining - least
        return shorter if shorter >= least and shorter <= length else 0

    def sitting(self, sid):
        """The preferred length of a session of the subject."""
        return min(self.subjects[sid].get("session_minutes") or self.settings["session_minutes"],
                   self.settings["max_session_minutes"], self.settings["max_consecutive_minutes"])

    def length_for(self, task, budget_left, room=math.inf):
        target = self.sitting(task.subject)
        least = self.settings["min_session_minutes"]
        if task.remaining <= min(self.settings["max_session_minutes"], self.settings["max_consecutive_minutes"]) \
                and task.remaining - target < least \
                and task.remaining <= min(budget_left + least, room):
            return task.remaining  # finish it in one sitting rather than leave a crumb
        length = min(task.remaining, target, room, _floor(budget_left) if budget_left >= least else 0)
        return self.trim(length, task.remaining) if length > 0 else 0

    def balance_rank(self, task):
        balance = self.subjects[task.subject].get("balance")
        if balance is None or task.type not in THEORY + PRACTICE:
            return 0
        done = self.mix.get(task.subject, {"theory": 0, "practice": 0})
        total = done["theory"] + done["practice"]
        wants_theory = (done["theory"] / total if total else balance) <= balance
        return 0 if (task.type in THEORY) == wants_theory else 1


def _overload_report(conflicts, subjects, day_list):
    """Alternatives for the user when mandatory work does not fit."""
    worst = {}
    for c in conflicts:  # what passed its due date and does not fit before the exam either is the same work
        key = c.get("item") or id(c)
        worst[key] = max(worst.get(key, 0), c.get("missing_minutes", 0))
    missing = sum(worst.values())
    latest = max(c["deadline"] for c in conflicts if c.get("deadline"))
    days_with_time = max(1, sum(1 for d in day_list if d.date.isoformat() <= latest and d.cap > 0))
    short = {c["subject"] for c in conflicts if c.get("subject")}
    others = sorted((s for s in subjects.values() if s.get("auto") and s["id"] not in short and not s.get("archived")),
                    key=lambda s: (s.get("priority") or 3, s["id"]))
    options = ["Add about {} min of study time per available day until {} (availability or daily maximum).".format(
        _ceil(missing / days_with_time), latest)]
    if others:
        options.append("Pause or lower the priority of {} so the nearest deadlines get their time.".format(
            ", ".join(s["name"] for s in others[:3])))
    options.append("Lower estimates you know are too high, mark content as optional, or archive it.")
    options.append("Ask whether a deadline can move, or accept the plan knowing that {} min are missing.".format(missing))
    return [{"type": "suggestion", "missing_minutes": missing, "until": latest, "options": options,
             "message": "{} min of required work do not fit before their deadlines.".format(missing)}]


def summarize(sessions, subjects):
    per_subject, per_week, per_day = {}, {}, {}
    for sess in sessions:
        per_subject[sess["subject"]] = per_subject.get(sess["subject"], 0) + sess["minutes"]
        year, week, _ = date.fromisoformat(sess["date"]).isocalendar()
        key = "{}-W{:02d}".format(year, week)
        per_week[key] = per_week.get(key, 0) + sess["minutes"]
        per_day[sess["date"]] = per_day.get(sess["date"], 0) + sess["minutes"]
    return {"sessions": len(sessions), "minutes": sum(per_subject.values()),
            "subjects": {k: per_subject[k] for k in sorted(per_subject)},
            "weeks": {k: per_week[k] for k in sorted(per_week)},
            "busiest_day": max(sorted(per_day.items()), key=lambda kv: kv[1])[0] if per_day else None}


def diff(previous, sessions, start, logged_ids=()):
    """How a new plan differs from the active one, from `start` on: kept, moved, added and removed sessions."""
    iso = start.isoformat()
    before = {s["id"]: s for s in previous if s["date"] >= iso and s["id"] not in logged_ids}
    after = {s["id"]: s for s in sessions}
    kept, moved, added, removed = [], [], [], []
    for sid, sess in after.items():
        old = before.get(sid)
        if old is None:
            added.append(sid)
        elif (old["date"], old["start"], old["minutes"]) == (sess["date"], sess["start"], sess["minutes"]):
            kept.append(sid)
        else:
            moved.append({"id": sid, "from": "{} {}".format(old["date"], old["start"]),
                          "to": "{} {}".format(sess["date"], sess["start"]),
                          "minutes": [old["minutes"], sess["minutes"]]})
    removed = sorted(sid for sid in before if sid not in after)
    return {"kept": len(kept), "moved": moved, "added": sorted(added), "removed": removed}
