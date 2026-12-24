"""Pure: the work that is left. What the log credits, the pace it shows, and the deadline and limits of each task."""

from datetime import date, timedelta

from .study_time import DAY_END, ceil_step, to_minutes

PRACTICE = ("practice", "exercises", "assignment", "project")
THEORY = ("theory", "reading")
ITEM_KINDS = THEORY + PRACTICE + ("custom",)
DIFFICULTY_FACTOR = {1: 0.8, 2: 0.9, 3: 1.0, 4: 1.2, 5: 1.4}


# ---------------------------------------------------------------- what the log credits, and estimates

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
        return ceil_step(base * started), source if started == 1 else "{} x{} (the pace when it was started)".format(source, started), started
    factor = factors.get((item["subject"], item["kind"])) if settings["adapt_estimates"] else None
    if factor:
        return ceil_step(base * factor[0]), "{} x{} (measured over {} sessions)".format(source, factor[0], factor[1]), factor[0]
    return ceil_step(base), source, 1


def counted(log):
    """The records that say what was studied: without the voided ones, nor "in progress" once the session has a later one."""
    last = {r["session"]: r.get("id") for r in log["records"] if r.get("session") and not r.get("voided")}
    return [r for r in log["records"] if not r.get("voided") and (r.get("status") != "in-progress" or last.get(r.get("session")) == r.get("id"))]


def studied_minutes(rec, sessions_by_id):
    """Minutes that a record credits: the ones it states, or the planned ones (half of them when it was partial)."""
    if rec.get("voided") or rec.get("status") not in ("completed", "partial", "in-progress"):
        return 0
    if rec["status"] == "in-progress":
        return rec.get("minutes") or 0  # what the timer counted so far
    if rec.get("minutes") is not None:
        return rec["minutes"]
    planned = rec.get("planned") or (sessions_by_id.get(rec.get("session")) or {}).get("minutes") or 0
    return planned if rec["status"] == "completed" else planned // 2


def _credited(rec, sessions_by_id):
    """Minutes of an item's estimate that a record takes off: a completed session did what was planned for it, however long it
    took (the time it took measures the pace); a partial one, and study without a plan, what they say."""
    planned = rec.get("planned") or (sessions_by_id.get(rec.get("session")) or {}).get("minutes")
    studied = studied_minutes(rec, sessions_by_id)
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
    for rec in sorted(counted(log), key=lambda r: r.get("date") or ""):  # as it happened: a day can be recorded late
        state = out.get(rec.get("item"))
        if state is None:
            continue
        if rec.get("status") not in ("completed", "partial") and not (rec.get("status") == "in-progress" and rec.get("minutes")):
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
            state["remaining"] = max(0, ceil_step(left))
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


def exam_deadlines(inputs):
    """item id -> earliest exam that covers it (exam dict); an exam without `covers` covers its whole subject."""
    out = {}
    for exam in sorted(inputs["exams"], key=lambda e: (e["date"], e["id"])):
        covered = exam.get("covers")
        ids = covered if covered else [i["id"] for i in inputs["items"] if i["subject"] == exam["subject"]]
        for item_id in ids:
            out.setdefault(item_id, []).append(exam)
    return out


def deadline_of(item, subject, exams_of, settings, start, first=None, margin=True, last=None):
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


def limit_of(item, exams_of, start):
    """(date, minute, why) of the moment after which study of the item no longer helps: when it is due or when the next
    exam that covers it begins, whichever comes first, without any margin. None without either."""
    limits = []
    if item.get("due"):
        limits.append((date.fromisoformat(item["due"]), to_minutes(item["due_time"]) if item.get("due_time") else DAY_END,
                       "it is due on {}".format(" ".join(filter(None, (item["due"], item.get("due_time")))))))
    for exam in exams_of.get(item["id"], ()):
        if exam["date"] > start.isoformat():
            limits.append(exam_limit(exam))
            break
    return min(limits, default=None)


def exam_limit(exam):
    return (date.fromisoformat(exam["date"]), to_minutes(exam["start"]) if exam.get("start") else 0,
            "{} is on {}".format(exam.get("title") or exam["kind"], " ".join(filter(None, (exam["date"], exam.get("start"))))))
