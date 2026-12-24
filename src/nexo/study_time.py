"""Pure: the time a student has. Hours and days, classes and exams on a date, availability windows and daily limits."""

import math
from datetime import timedelta

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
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

# How the study timer runs. Only what the user changed is stored, and a change never asks for a new plan.
POMODORO = {"focus": 25, "short_break": 5, "long_break": 15, "rounds": 4, "auto": False, "sound": True}


def pomodoro(settings):
    return dict(POMODORO, **(settings.get("pomodoro") or {}))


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


def floor_step(value):
    return int(value) // STEP * STEP


def ceil_step(value):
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
