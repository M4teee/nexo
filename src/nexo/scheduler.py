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
   Reviews follow finished theory, and exam preparation precedes each exam; both are optional work.
3. **Pace.** Each day gets a budget: the smallest share of capacity that still meets every deadline ahead
   (the maximum, over each deadline D, of the work due by D over the capacity until D), plus a buffer. Work is
   therefore spread progressively instead of being packed into the first days or the last ones.
4. **Choice.** Within the budget, the next session goes to the group (subject and deadline) that is furthest behind
   the pace its own deadline requires, weighted by priority; inside a group, syllabus order, prerequisites and the
   subject's theory/practice balance decide. Sessions are cut to the preferred length, placed in the subject's
   preferred windows when possible, with breaks and a limit on consecutive study.
5. **Rescue and report.** Mandatory work that is still unplaced is placed earliest-deadline-first in any spare
   capacity before its deadline. What still does not fit is reported as a conflict with its shortfall and
   alternatives; it is never silently dropped, and optional work is dropped first and said so.
"""

import math
from datetime import date, timedelta

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
PRACTICE = ("practice", "exercises", "assignment", "project")
THEORY = ("theory", "reading")
ITEM_KINDS = THEORY + PRACTICE + ("custom",)
REVIEWED = THEORY  # kinds that get spaced reviews
DIFFICULTY_FACTOR = {1: 0.8, 2: 0.9, 3: 1.0, 4: 1.2, 5: 1.4}
MAX_HORIZON_DAYS = 400
STEP = 5  # session lengths are multiples of five minutes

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
REVIEW_POLICIES = {"none": (), "light": (2,), "spaced": (1, 7)}


# ---------------------------------------------------------------- time helpers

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

def session_status(log, session_id):
    """Latest non-voided log record of a session, or None."""
    found = None
    for rec in log["records"]:
        if rec.get("session") == session_id and not rec.get("voided"):
            found = rec
    return found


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


def item_estimate(item, subject, settings, factors):
    """(effective minutes, how it was obtained)."""
    if item.get("minutes"):
        base, source = item["minutes"], "given"
    else:
        default = settings["default_minutes"].get(item["kind"], 60)
        base = default * DIFFICULTY_FACTOR.get(subject.get("difficulty") or 3, 1.0)
        source = "default"
    factor = None
    if settings["adapt_estimates"]:
        factor = factors.get((item["subject"], item["kind"]))
    if factor:
        return _ceil(base * factor[0]), "{} x{} (measured over {} sessions)".format(source, factor[0], factor[1])
    return _ceil(base), source


def item_progress(inputs, log, sessions_by_id, factors=None):
    """For every item: estimate, credited minutes, remaining minutes, done flag, last study date."""
    factors = pace_factors(log, sessions_by_id, inputs) if factors is None else factors
    subjects = {s["id"]: s for s in inputs["subjects"]}
    out = {}
    for item in inputs["items"]:
        estimate, source = item_estimate(item, subjects.get(item["subject"], {}), inputs["settings"], factors)
        base, base_source = item_estimate(item, subjects.get(item["subject"], {}), inputs["settings"], {})
        out[item["id"]] = {"estimate": estimate, "estimate_source": source, "credited": 0, "remaining": estimate,
                           "done": False, "reported": None, "last": None, "sessions": 0, "done_date": None,
                           "base": (base, base_source)}
    for rec in log["records"]:
        if rec.get("voided"):
            continue
        state = out.get(rec.get("item"))
        if state is None:
            continue
        status = rec.get("status")
        if status in ("completed", "partial"):
            planned = rec.get("planned") or (sessions_by_id.get(rec.get("session")) or {}).get("minutes") or 0
            minutes = rec.get("minutes")
            if minutes is None:
                minutes = planned if status == "completed" else (planned // 2)
            state["credited"] += minutes
            state["sessions"] += 1
            state["last"] = max(state["last"] or "", rec["date"])
            if state["reported"] is not None:
                state["reported"] = max(0, state["reported"] - minutes)
        if rec.get("remaining") is not None:
            state["reported"] = rec["remaining"]
        if rec.get("item_done") is True:
            state["done"], state["done_date"] = True, rec["date"]
        elif rec.get("item_done") is False:
            state["done"], state["done_date"] = False, None
    for item_id, state in out.items():
        base = state.pop("base")
        if state["credited"] and state["estimate"] != base[0]:
            # the measured pace adjusts content not started yet; content in progress keeps its own estimate
            state["estimate"], state["estimate_source"] = base
        if state["done"]:
            state["remaining"] = 0
        elif state["reported"] is not None:
            state["remaining"] = _ceil(state["reported"])
        else:
            state["remaining"] = max(0, state["estimate"] - state["credited"])
            if state["remaining"] == 0 and state["credited"]:
                state["done_date"] = state["last"]
        state.pop("reported")
    return out


# ---------------------------------------------------------------- tasks

class Task:
    __slots__ = ("key", "item", "subject", "type", "title", "remaining", "deadline", "hard", "optional", "release",
                 "after", "order", "exam", "deadline_why", "catch_up", "placed", "spawned", "seq")

    def __init__(self, **values):
        for name in self.__slots__:
            setattr(self, name, values.get(name))
        self.placed = self.placed or 0
        self.after = self.after or ()


def _exam_deadlines(inputs):
    """item id -> earliest exam that covers it (exam dict); an exam without `covers` covers its whole subject."""
    out = {}
    for exam in sorted(inputs["exams"], key=lambda e: (e["date"], e["id"])):
        covered = exam.get("covers")
        ids = covered if covered else [i["id"] for i in inputs["items"] if i["subject"] == exam["subject"]]
        for item_id in ids:
            out.setdefault(item_id, []).append(exam)
    return out


def _deadline(item, subject, exams_of, settings, start):
    """(deadline date or None, hard?, why) for an item's own work, on or after start."""
    margin = timedelta(days=settings["deadline_margin_days"])
    options = []
    if item.get("due"):
        options.append((date.fromisoformat(item["due"]) - margin, True, "due {}".format(item["due"])))
    for exam in exams_of.get(item["id"], ()):
        day = date.fromisoformat(exam["date"])
        if day > start:
            options.append((day - margin, True, "before {} on {}".format(exam.get("title") or exam["kind"], exam["date"])))
            break
    if subject.get("target"):
        options.append((date.fromisoformat(subject["target"]), False, "subject target {}".format(subject["target"])))
    if not options:
        return None, False, None
    hard = [o for o in options if o[1]]
    chosen = min(hard or options, key=lambda o: o[0])
    if hard and subject.get("target"):
        soft = date.fromisoformat(subject["target"])
        if soft < chosen[0]:
            chosen = (soft, False, "subject target {} (hard limit {})".format(subject["target"], chosen[0]))
            return chosen[0], True, chosen[2]
    return chosen


# ---------------------------------------------------------------- the engine

class Day:
    __slots__ = ("date", "free", "cap", "used", "placed", "subject_minutes", "items", "kept")

    def __init__(self, day, free, cap):
        self.date, self.free, self.cap, self.used = day, free, cap, 0
        self.placed, self.subject_minutes, self.items = [], {}, set()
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


def build(inputs, log, start, previous=None, history_ids=(), mode="repair", today=None):
    """Plan every session from `start`. Pure and deterministic.

    inputs       normalized inputs (academic_calendar.normalize_inputs)
    log          normalized study log ({"records": [...]})
    start        first date to plan
    previous     sessions of the active version, or None for a first plan
    history_ids  every session id of every version, so a new session never reuses an old id
    mode         "repair" keeps the sessions of `previous` that are still valid and places only the rest;
                 "full" re-places everything that is not locked or logged

    A repair can keep a session whose prerequisite then ends up later (the prerequisite's missed work is placed
    again); such sessions are released and the plan is built again, at most a few times.
    """
    excluded = set()
    for _ in range(6):
        result, violations = _build_once(inputs, log, start, previous, history_ids, mode, today or start, excluded)
        if not violations - excluded:
            break
        excluded |= violations
    return result


def _build_once(inputs, log, start, previous, history_ids, mode, today, excluded):
    settings = inputs["settings"]
    subjects = {s["id"]: s for s in inputs["subjects"]}
    auto = {sid for sid, s in subjects.items() if s.get("auto") and not s.get("archived")}
    items = {i["id"]: i for i in inputs["items"] if not i.get("archived")}
    previous = list(previous or [])
    prev_by_id = {s["id"]: s for s in previous}
    factors = pace_factors(log, prev_by_id, inputs)
    progress = item_progress(inputs, log, prev_by_id, factors)
    logged = {}
    for rec in log["records"]:
        if rec.get("session") and not rec.get("voided"):
            logged[rec["session"]] = rec
    warnings, conflicts = [], []
    exams_of = _exam_deadlines(inputs)
    iso_start = start.isoformat()

    # ---- tasks for the work still needed
    tasks, by_item = [], {}
    soft_end = start + timedelta(days=settings["horizon_days"] - 1)
    hard_dates = []
    for item in sorted(items.values(), key=lambda i: (i["subject"], i.get("order") if i.get("order") is not None else 10**6, i["id"])):
        if item["subject"] not in auto:
            continue
        state = progress[item["id"]]
        if state["remaining"] <= 0:
            continue
        deadline, hard, why = _deadline(item, subjects[item["subject"]], exams_of, settings, start)
        if deadline is not None and deadline < start:
            if hard:
                conflicts.append({"type": "past-deadline", "item": item["id"], "subject": item["subject"],
                                  "deadline": deadline.isoformat(), "missing_minutes": state["remaining"],
                                  "message": "{}: its deadline ({}) has passed with {} min of work left. Record it as "
                                             "done, give it a new due date, or archive it.".format(
                                                 item["title"], deadline.isoformat(), state["remaining"])})
                continue
            deadline, hard, why = None, False, None
        if hard:
            hard_dates.append(deadline)
        missed = [s for s in previous if s.get("item") == item["id"] and s["date"] < iso_start
                  and s.get("type") not in ("review", "exam-prep")
                  and (s["id"] not in logged or logged[s["id"]]["status"] in ("missed", "cancelled", "deferred"))]
        release = start
        if item.get("start") and date.fromisoformat(item["start"]) > release:
            release = date.fromisoformat(item["start"])
        for rec in logged.values():
            if rec.get("item") == item["id"] and rec["status"] == "deferred" and rec.get("until"):
                release = max(release, date.fromisoformat(rec["until"]))
        # what is left is planned as at least one minimum-length session: no five-minute crumbs
        remaining = max(state["remaining"], min(settings["min_session_minutes"], state["estimate"]))
        task = Task(key=item["id"], item=item["id"], subject=item["subject"], type=item["kind"], title=item["title"],
                    remaining=remaining, deadline=deadline, hard=hard, optional=bool(item.get("optional")),
                    release=release, after=tuple(a for a in item.get("after") or () if a in items),
                    order=item.get("order") if item.get("order") is not None else 10**6, deadline_why=why,
                    catch_up=missed[-1]["id"] if missed else None, seq=len(tasks))
        task.spawned = state["credited"] > 0  # already started: finish it before opening the next one
        tasks.append(task)
        by_item[item["id"]] = task
    end = max([soft_end] + hard_dates)
    if (end - start).days >= MAX_HORIZON_DAYS:
        end = start + timedelta(days=MAX_HORIZON_DAYS - 1)
        warnings.append("Planning stops at {} ({} days ahead); later deadlines are planned in a later revision."
                        .format(end.isoformat(), MAX_HORIZON_DAYS))
    for task in tasks:
        if task.deadline is None or task.deadline > end:
            task.hard = bool(task.hard and task.deadline is not None and task.deadline <= end)
            task.deadline = task.deadline if task.deadline and task.deadline <= end else end
            task.deadline_why = task.deadline_why or "no deadline: planned within {} days".format(settings["horizon_days"])
        if task.release > task.deadline and task.hard:
            conflicts.append({"type": "release-after-deadline", "item": task.item, "subject": task.subject,
                              "deadline": task.deadline.isoformat(), "missing_minutes": task.remaining,
                              "message": "{} becomes available on {} but is due by {}.".format(
                                  task.title, task.release.isoformat(), task.deadline.isoformat())})

    # items whose work is done: None when done before the start (or outside automatic planning), else a date
    finished = {iid: None for iid, st in progress.items() if st["remaining"] <= 0}
    for item in items.values():
        if item["subject"] not in auto and item["id"] not in finished:
            finished[item["id"]] = None  # prerequisites nobody plans do not block

    # ---- days and their free time
    days, day_list = {}, []
    cursor = start
    while cursor <= end:
        free = day_windows(inputs, cursor)
        for s, e in blocked_intervals(inputs, cursor):
            free = subtract(free, s, e)
        cap = min(sum(e - s for s, e in free), daily_limit(settings, cursor))
        day = Day(cursor, free, cap)
        days[cursor] = day
        day_list.append(day)
        cursor += timedelta(days=1)
    day_index = {d.date: n for n, d in enumerate(day_list)}

    sessions = []
    used_ids = _ids_in_use(list(history_ids) + list(prev_by_id))

    def new_id(base, letters=""):
        used_ids[(base, letters)] = used_ids.get((base, letters), 0) + 1
        return "{}@{}{}".format(base, letters, used_ids[(base, letters)])

    def occupy(day, s, e, subject, minutes, kept=False):
        """Take [s, e) of a day, with a break after it (and before it, for sessions placed earlier)."""
        brk = settings["break_minutes"]
        day.free = subtract(day.free, s - brk if kept else s, e + brk)
        day.used += minutes
        if kept:
            day.kept += minutes
        day.subject_minutes[subject] = day.subject_minutes.get(subject, 0) + minutes
        day.placed.append((s, e))
        day.placed.sort()

    def chain_ok(day, begin, length):
        """Whether [begin, begin + length) keeps every run of study (breaks shorter than the long break do not end a
        run) within the maximum consecutive minutes."""
        rest, total = settings["long_break_minutes"], length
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
        return total <= settings["max_consecutive_minutes"]

    def fits(day, sess):
        s, e = to_minutes(sess["start"]), to_minutes(sess["end"])
        return any(fs <= s and e <= fe for fs, fe in day.free) and day.used + sess["minutes"] <= day.cap

    # ---- sessions that stay: logged ones occupy their time; locked ones stay; a repair keeps valid ones
    stay = {}
    prep_kept = {}
    for sess in sorted(previous, key=lambda x: (x["date"], x["start"], x["id"])):
        if sess["date"] < iso_start:
            continue
        day = days.get(date.fromisoformat(sess["date"]))
        rec = logged.get(sess["id"])
        s, e = to_minutes(sess["start"]), to_minutes(sess["end"])
        if rec is not None:
            if day is not None and rec["status"] in ("completed", "partial", "in-progress"):
                occupy(day, s, e, sess["subject"], sess["minutes"], kept=True)
            continue  # logged sessions are history: they stay in their version and are not copied
        kind = sess.get("type")
        task = by_item.get(sess.get("item")) if kind not in ("review", "exam-prep") else None
        if sess.get("locked") or sess.get("manual"):
            if day is not None:
                inside = any(fs <= s and e <= fe for fs, fe in day_windows(inputs, day.date))
                clash = any(not (e <= bs or s >= be) for bs, be in blocked_intervals(inputs, day.date))
                if clash or not inside:
                    warnings.append("Locked session {} on {} {} {}; it stays where you put it.".format(
                        sess["title"], sess["date"], sess["start"],
                        "overlaps a class, exam or event" if clash else "is outside your availability"))
                occupy(day, s, e, sess["subject"], sess["minutes"], kept=True)
                if task is not None:
                    day.items.add(task.key)
            sessions.append(dict(sess))
            stay[sess["id"]] = "locked"
            if task is not None:
                task.remaining = max(0, task.remaining - sess["minutes"])
            continue
        if mode != "repair" or day is None or sess["id"] in excluded or sess["subject"] not in auto:
            continue
        if kind == "review":
            if sess.get("item") not in items or not fits(day, sess):
                continue
        elif kind == "exam-prep":
            exam = next((x for x in inputs["exams"] if x["id"] == sess.get("exam")), None)
            if exam is None or exam["date"] <= sess["date"] or not fits(day, sess):
                continue
            prep_kept[exam["id"]] = prep_kept.get(exam["id"], 0) + sess["minutes"]
        else:
            if task is None or task.remaining < min(sess["minutes"], settings["min_session_minutes"]):
                continue
            if day.date > task.deadline or day.date < task.release or not fits(day, sess):
                continue
        minutes = sess["minutes"] if task is None else min(sess["minutes"], task.remaining)
        if minutes < settings["min_session_minutes"] and task is not None and task.remaining > minutes:
            continue
        kept = dict(sess, why=[w for w in sess.get("why") or [] if not w.startswith("Kept")])
        kept["why"].append("Kept where it was: still valid in this revision.")
        if minutes < sess["minutes"]:
            kept.update(minutes=minutes, end=to_hhmm(s + minutes))
        occupy(day, s, s + minutes, sess["subject"], minutes, kept=True)
        if task is not None:
            task.remaining -= minutes
            task.placed += 1
            day.items.add(task.key)
        sessions.append(kept)
        stay[sess["id"]] = "kept"
    for task in tasks:
        if task.remaining <= 0:
            finished[task.item] = max(date.fromisoformat(s["date"]) for s in sessions if s.get("item") == task.item)

    reusable = {}
    for sess in sorted(previous, key=lambda x: (x["date"], x["start"], x["id"])):
        if sess["date"] >= iso_start and sess["id"] not in logged and sess["id"] not in stay:
            if sess.get("type") == "exam-prep":
                reusable.setdefault((sess.get("exam") or "") + "@p", []).append(sess["id"])
            elif sess.get("type") != "review":
                reusable.setdefault(sess.get("item"), []).append(sess["id"])

    # ---- reviews and exam preparation (optional work)
    policy = REVIEW_POLICIES.get(settings["review"], ())
    planned_ids = {s["id"] for s in sessions}

    def spawn_reviews(item_id, finish_day):
        item = items[item_id]
        if item["kind"] not in REVIEWED or not policy:
            return
        minutes = max(settings["min_session_minutes"], min(60, _ceil(progress[item_id]["estimate"] * 0.25)))
        for n, offset in enumerate(policy, 1):
            rid = "{}@r{}".format(item_id, n)
            if rid in logged or rid in planned_ids:
                continue
            release = max(start, finish_day + timedelta(days=offset))
            if finish_day + timedelta(days=offset) < start - timedelta(days=3):
                continue  # long overdue: a review that late is not a spaced review any more
            deadline = release + timedelta(days=3)
            exam = next((x for x in exams_of.get(item_id, ()) if date.fromisoformat(x["date"]) > release), None)
            if exam is not None:
                deadline = min(deadline, date.fromisoformat(exam["date"]) - timedelta(days=1))
            if deadline < release or release > end:
                continue
            planned_ids.add(rid)
            tasks.append(Task(key=rid, item=item_id, subject=item["subject"], type="review",
                              title="Review · " + item["title"], remaining=minutes, deadline=min(deadline, end),
                              hard=False, optional=True, release=release, order=-1,
                              deadline_why="spaced review {} day{} after finishing it".format(offset, "s" if offset > 1 else ""),
                              seq=len(tasks)))

    for item_id, state in sorted(progress.items()):
        item = items.get(item_id)
        if item and item["subject"] in auto and state["remaining"] <= 0 and state.get("done_date"):
            spawn_reviews(item_id, date.fromisoformat(state["done_date"]))
    for task in list(tasks):
        if task.type not in ("review", "exam-prep") and task.remaining <= 0 and finished.get(task.item):
            spawn_reviews(task.item, finished[task.item])
    if settings["exam_prep_ratio"] > 0:
        for exam in sorted(inputs["exams"], key=lambda x: (x["date"], x["id"])):
            day = date.fromisoformat(exam["date"])
            if exam["subject"] not in auto or day <= start or day > end + timedelta(days=1):
                continue
            covered = exam.get("covers") or [i for i in items if items[i]["subject"] == exam["subject"]]
            minutes = _ceil(sum(progress[i]["estimate"] for i in covered if i in progress) * settings["exam_prep_ratio"])
            done = sum(r.get("minutes") or r.get("planned") or 0 for r in logged.values()
                       if (r.get("session") or "").startswith(exam["id"] + "@p") and r["status"] in ("completed", "partial"))
            minutes = max(0, minutes - done - prep_kept.get(exam["id"], 0))
            if minutes < settings["min_session_minutes"]:
                continue
            tasks.append(Task(key=exam["id"] + "@p", item=None, subject=exam["subject"], type="exam-prep",
                              title="Prepare · " + (exam.get("title") or exam["kind"]), remaining=minutes,
                              deadline=day - timedelta(days=1), hard=False, optional=True,
                              release=max(start, day - timedelta(days=settings["exam_prep_days"])), order=-2,
                              exam=exam["id"], seq=len(tasks),
                              deadline_why="preparation for {} on {}".format(exam.get("title") or exam["kind"], exam["date"])))

    # ---- pace
    def free_minutes(day):
        return max(0, min(sum(e - s for s, e in day.free), day.cap - day.used))

    def pace(n):
        """Capacity ahead from day n and the share of it that meets every deadline (all work; mandatory only)."""
        prefix, total = [], 0
        for d in day_list[n:]:
            total += free_minutes(d)
            prefix.append(total)
        levels = []
        for mandatory in (False, True):
            levels.append(_level([t for t in tasks if not (mandatory and t.optional)], n, prefix))
        return prefix, levels[0], levels[1]

    def _level(group, n, prefix):
        demand = {}
        for task in group:
            if task.remaining <= 0:
                continue
            key = day_index.get(task.deadline)
            if key is not None and key >= n:
                demand[key] = demand.get(key, 0) + task.remaining
        worst, acc = 0.0, 0
        for key in sorted(demand):
            acc += demand[key]
            available = prefix[key - n]
            worst = max(worst, math.inf if available <= 0 else acc / available)
        return worst

    def ready(task, day):
        if task.remaining <= 0 or task.release > day.date or task.deadline < day.date:
            return False
        for prerequisite in task.after:
            if prerequisite not in finished:
                return False
            when = finished[prerequisite]
            if when is not None and when > day.date:
                return False
        if task.type == "review" and task.item in by_item and by_item[task.item].remaining > 0:
            return False
        return True

    def slot_for(day, subject, length):
        """(start, room) of the best free interval: the subject's preferred windows first, then the earliest; never
        extending a run of study beyond the maximum consecutive minutes."""
        prefs = [(to_minutes(a), to_minutes(b)) for a, b in (subjects[subject].get("windows") or [])]
        least = min(length, settings["min_session_minutes"])
        best = None
        for s, e in day.free:
            if e - s < least:
                continue
            overlap = [ps for ps, pe in prefs if not (e <= ps or s >= pe)]
            first = max(s, min(max(overlap), e - min(length, e - s))) if overlap else s
            starts = [first] + sorted({pe + settings["long_break_minutes"] for _, pe in day.placed
                                       if first < pe + settings["long_break_minutes"] < e})
            for begin in starts:
                room = e - begin
                if room < least or not chain_ok(day, begin, min(length, room)):
                    continue
                rank = (0 if overlap and begin < max(pe for _, pe in prefs) else 1, 0 if room >= length else 1, begin)
                if best is None or rank < best[0]:
                    best = (rank, begin, room)
                break
        return (best[1], best[2]) if best else (None, 0)

    week_minutes, mix = {}, {}

    def place(task, day, length, why, rescue=False):
        begin, room = slot_for(day, task.subject, length)
        if begin is None:
            return False
        length = trim(min(length, _floor(room)), task.remaining)
        if length <= 0:
            return False
        if task.type == "review":
            sid = task.key
        elif reusable.get(task.key):
            sid = reusable[task.key].pop(0)
        elif task.type == "exam-prep":
            sid = new_id(task.exam, "p")
        else:
            sid = new_id(task.item)
        entry = {"id": sid, "item": task.item, "subject": task.subject, "type": task.type, "title": task.title,
                 "date": day.date.isoformat(), "start": to_hhmm(begin), "end": to_hhmm(begin + length),
                 "minutes": length, "deadline": task.deadline.isoformat(), "hard": bool(task.hard),
                 "optional": bool(task.optional), "locked": False, "exam": task.exam, "why": why}
        if task.catch_up:
            entry["catch_up"] = task.catch_up
        old = prev_by_id.get(sid)
        if old is not None:
            moved = (old["date"], old["start"]) != (entry["date"], entry["start"])
            entry["moves"] = (old.get("moves") or 0) + (1 if moved else 0)
            if moved:
                entry["moved_from"] = "{} {}".format(old["date"], old["start"])
        if rescue:
            entry["rescue"] = True
        occupy(day, begin, begin + length, task.subject, length)
        day.items.add(task.key)
        sessions.append(entry)
        task.remaining -= length
        task.placed += 1
        week = day.date.isocalendar()[:2]
        week_minutes[(task.subject, week)] = week_minutes.get((task.subject, week), 0) + length
        side = "theory" if task.type in THEORY else "practice" if task.type in PRACTICE else None
        if side:
            mix.setdefault(task.subject, {"theory": 0, "practice": 0})[side] += length
        if task.remaining <= 0 and task.type not in ("review", "exam-prep"):
            finished[task.item] = day.date
            spawn_reviews(task.item, day.date)
        return True

    def trim(length, remaining):
        """A length that never leaves less than a minimum session of the item behind (0 when impossible)."""
        least = settings["min_session_minutes"]
        if length >= remaining:
            return remaining
        if remaining - length >= least:
            return length if length >= least else 0
        shorter = remaining - least
        return shorter if shorter >= least and shorter <= length else 0

    def length_for(task, budget_left):
        target = min(subjects[task.subject].get("session_minutes") or settings["session_minutes"],
                     settings["max_session_minutes"], settings["max_consecutive_minutes"])
        least = settings["min_session_minutes"]
        if task.remaining <= min(settings["max_session_minutes"], settings["max_consecutive_minutes"]) \
                and task.remaining - target < least \
                and task.remaining <= budget_left + least:
            return task.remaining  # finish it in one sitting rather than leave a crumb
        length = min(task.remaining, target, _floor(budget_left) if budget_left >= least else 0)
        return trim(length, task.remaining) if length > 0 else 0

    def balance_rank(task):
        balance = subjects[task.subject].get("balance")
        if balance is None or task.type not in THEORY + PRACTICE:
            return 0
        done = mix.get(task.subject, {"theory": 0, "practice": 0})
        total = done["theory"] + done["practice"]
        wants_theory = (done["theory"] / total if total else balance) <= balance
        return 0 if (task.type in THEORY) == wants_theory else 1

    weight = {sid: 1 + ((s.get("priority") or 3) - 3) * 0.15 for sid, s in subjects.items()}

    # ---- the daily loop
    for n, day in enumerate(day_list):
        capacity = free_minutes(day)
        if capacity <= 0:
            continue
        if not any(t.remaining > 0 for t in tasks):
            break
        prefix, level, mandatory_level = pace(n)
        overloaded = mandatory_level > 1
        # the budget covers the whole day's study: sessions that stay where they are already use part of it
        total = capacity + day.kept
        budget = total if overloaded or level > 1 else min(total, _ceil(level * (1 + settings["buffer"]) * total))
        if any(ready(t, day) for t in tasks):
            budget = max(budget, min(total, settings["session_minutes"]))
        spent, guard = day.kept, 0
        while spent < budget and guard < 96:
            guard += 1
            budget_left = budget - spent
            groups = {}
            for task in tasks:
                if task.remaining > 0 and not task.optional:
                    groups.setdefault(task.subject, []).append(task)
            candidates = []
            for sid, group in groups.items():
                ready_tasks = [t for t in group if ready(t, day)]
                if not ready_tasks:
                    continue
                need = _level(group, n, prefix)
                critical = need >= 0.9 and any(t.hard for t in ready_tasks)
                if not critical:  # one sitting per item and day: the rest of it goes to another day
                    ready_tasks = [t for t in ready_tasks if t.key not in day.items] or []
                    if not ready_tasks:
                        continue
                subject = subjects[sid]
                if not critical:
                    if subject.get("days") and weekday(day.date) not in subject["days"]:
                        continue
                    if day.subject_minutes.get(sid, 0) >= (subject.get("max_daily_minutes")
                                                           or settings["max_subject_minutes_per_day"]):
                        continue
                    weekly = subject.get("weekly_minutes")
                    if weekly and week_minutes.get((sid, day.date.isocalendar()[:2]), 0) >= weekly:
                        continue
                share = day.subject_minutes.get(sid, 0) / max(capacity, 1)
                score = (need if need != math.inf else 10.0) * weight.get(sid, 1) - share
                ready_tasks.sort(key=lambda t: (t.deadline, 0 if (t.placed or t.spawned or t.catch_up) else 1,
                                                balance_rank(t), t.order, t.seq))
                soonest = min(t.deadline for t in ready_tasks)
                pressing = critical or need >= 0.5 or (soonest - day.date).days <= 2
                candidates.append(((-1 if critical else 0, 0 if pressing else 1, -round(score, 6), soonest, sid),
                                   ready_tasks, need))
            if not overloaded:
                for task in tasks:
                    if task.optional and task.remaining > 0 and ready(task, day):
                        if day.subject_minutes.get(task.subject, 0) >= settings["max_subject_minutes_per_day"]:
                            continue
                        need = _level([task], n, prefix)
                        urgency = (need if need != math.inf else 10.0) * 0.5 + (0.5 if task.deadline <= day.date else 0)
                        candidates.append(((0, 1, -round(urgency, 6), task.deadline, task.key), [task], need))
            if not candidates:
                break
            candidates.sort(key=lambda c: c[0])
            placed = False
            for _, ready_tasks, need in candidates:
                for task in ready_tasks:
                    length = length_for(task, budget_left)
                    if length <= 0:
                        continue
                    share_text = "{:.0%}".format(min(need, 1)) if need != math.inf else "all"
                    why = ["{} needs {} of your free time until {} ({}).".format(
                        subjects[task.subject]["name"], share_text, task.deadline.isoformat(), task.deadline_why)]
                    if task.catch_up:
                        why.append("Catches up on {} (missed or not recorded).".format(task.catch_up))
                    why.append("Overloaded period: the day's whole free time is used." if overloaded else
                               "Day budget {} of {} free min (pace {:.0%} + {:.0%} buffer).".format(
                                   budget, total, min(level, 1), settings["buffer"]))
                    if place(task, day, length, why):
                        spent += length
                        placed = True
                        break
                if placed:
                    break
            if not placed:
                break

    # ---- rescue: mandatory work still unplaced goes into spare time before its deadline (EDF), as late as
    # possible so it stays in syllabus order, or as early as possible when other unplaced work waits for it
    for task in sorted((t for t in tasks if t.remaining > 0 and not t.optional), key=lambda t: (t.deadline, t.order, t.seq)):
        waited_for = any(other.remaining > 0 and task.item in other.after for other in tasks)
        for day in (day_list if waited_for else reversed(day_list)):
            if task.remaining <= 0:
                break
            while ready(task, day) and free_minutes(day) >= min(task.remaining, settings["min_session_minutes"]):
                length = trim(min(task.remaining, settings["max_session_minutes"], settings["max_consecutive_minutes"],
                                  _floor(free_minutes(day))), task.remaining)
                if length <= 0 or not place(task, day, length, ["Placed in spare time so that it is done by {} ({}).".format(
                        task.deadline.isoformat(), task.deadline_why)], rescue=True):
                    break

    # ---- what does not fit
    for task in tasks:
        if task.remaining <= 0:
            continue
        name = subjects[task.subject]["name"]
        if task.optional and task.remaining < settings["min_session_minutes"]:
            continue
        if task.optional:
            warnings.append("{}: {} min of {} did not fit before {} and were left out.".format(
                name, task.remaining, "review" if task.type == "review" else
                "exam preparation" if task.type == "exam-prep" else "optional work", task.deadline.isoformat()))
        elif task.hard:
            blocked = [a for a in task.after if a not in finished]
            conflicts.append({
                "type": "blocked" if blocked else "deadline", "item": task.item, "subject": task.subject,
                "deadline": task.deadline.isoformat(), "missing_minutes": task.remaining,
                "message": ("{}: waits for {}, which is not finished before {}.".format(
                    task.title, ", ".join(blocked), task.deadline.isoformat()) if blocked else
                    "{} ({}): {} min do not fit before {} ({}).".format(
                        task.title, name, task.remaining, task.deadline.isoformat(), task.deadline_why))})
        else:
            warnings.append("{} ({}): {} min are not planned within the next {} days (no deadline).".format(
                task.title, name, task.remaining, (end - start).days + 1))
    if conflicts:
        conflicts.extend(_overload_report(conflicts, subjects, day_list))

    # ---- kept sessions whose order is no longer valid (a prerequisite or the reviewed item now ends later)
    last = {}
    for sess in sessions:
        if sess.get("item") and sess.get("type") not in ("review", "exam-prep"):
            last[sess["item"]] = max(last.get(sess["item"], ""), sess["date"] + " " + sess["start"])
    violations = set()
    for sess in sessions:
        if stay.get(sess["id"]) != "kept":
            continue
        when = sess["date"] + " " + sess["start"]
        if sess.get("type") == "review":
            needed = [sess["item"]]
        elif sess.get("item") in items:
            needed = [a for a in items[sess["item"]].get("after") or () if a in items]
        else:
            needed = []
        for other in needed:
            if other not in finished or (other in last and last[other] > when):
                violations.add(sess["id"])

    sessions.sort(key=lambda x: (x["date"], x["start"], x["id"]))
    for sess in sessions:
        sess.setdefault("why", [])
    return {
        "from": iso_start, "to": end.isoformat(), "sessions": sessions, "conflicts": conflicts,
        "warnings": warnings, "feasible": not any(c["type"] != "suggestion" for c in conflicts),
        "progress": progress, "factors": {"{}/{}".format(*k): v[0] for k, v in sorted(factors.items(), key=str)},
        "summary": summarize(sessions, subjects),
    }, violations


def _overload_report(conflicts, subjects, day_list):
    """Alternatives for the user when mandatory work does not fit."""
    missing = sum(c.get("missing_minutes", 0) for c in conflicts)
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
