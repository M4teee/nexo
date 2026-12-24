"""The study timer: what a pomodoro records, how it counts in the study plan, and the time that adds up.

Pure, like the scheduler: it works on the calendar's inputs, plan and log in memory. A pomodoro is an entry of
``pomodoros`` in ``Log.json`` with the minutes of focus and what they were for (a planned session, a content item, a
subject or a project). What it was for decides what the plan credits:

- **A session** gets one log record, kept by the timer: ``in-progress`` with the minutes so far, ``completed`` when they
  reach the planned ones. A record that a person made is never touched, and later pomodoros only add time.
- **A content item** without a session gets a ``study`` record, as study outside the plan always does.
- **A subject or a project** adds time to the statistics and says nothing about the content.

The plan counts sessions with their short breaks, so a pomodoro credits its focus and its share of the break.
"""

from datetime import date, timedelta

from . import study_load, study_time
from .calendar_model import FINAL_STATUSES, active_version, all_sessions, latest_records, session_lookup
from .errors import ValidationError

FIELDS = ("action", "session", "item", "subject", "project", "minutes", "count", "complete", "date", "start", "note", "key")
MAX_AT_ONCE = 24


def credit(minutes, settings):
    """Minutes of a planned session that some minutes of focus are worth."""
    timer = study_time.pomodoro(settings)
    return int(minutes * (timer["focus"] + timer["short_break"]) / timer["focus"] + 0.5)


def pomodoros_in(minutes, settings):
    """How many pomodoros a planned session takes."""
    timer = study_time.pomodoro(settings)
    return max(1, int(minutes / (timer["focus"] + timer["short_break"]) + 0.5)) if minutes else 0


def rows(log):
    return [p for p in log.get("pomodoros", ()) if not p.get("voided")]


# ---------------------------------------------------------------- recording

def record(inputs, plan, log, op, today, check, new_id, result):
    """Apply a ``pomodoro`` change: one or several blocks of focus, and what the plan credits for them."""
    check.unknown(op, FIELDS, "pomodoro")
    settings, timer = inputs["settings"], study_time.pomodoro(inputs["settings"])
    minutes = check.integer(op.get("minutes", timer["focus"]), "minutes", 1, 240, nullable=False)
    count = check.integer(op.get("count", 1), "count", 1, MAX_AT_ONCE, nullable=False)
    day = check.day(op.get("date") or today.isoformat(), "date")
    start, note = check.time(op.get("start"), "start"), check.text(op.get("note"), "note", limit=500)
    key, complete = check.text(op.get("key"), "key", limit=64), check.flag(op.get("complete"), "complete", True)
    if day and day > today.isoformat():
        check.fail("date", "{} is in the future".format(day))
    given = [k for k in ("session", "item", "subject", "project") if op.get(k) is not None]
    if len(given) > 1:
        check.fail("pomodoro", "give only one of session, item, subject or project")
    if check.errors:
        raise ValidationError("; ".join(check.errors))
    if key and any(p.get("key") == key for p in log.get("pomodoros", ())):
        result["already"] = True  # the timer sent it again because it did not hear the answer
        return
    target = _target(inputs, plan, op)
    made = []
    for _ in range(count):
        entry = dict({"id": new_id(log.setdefault("pomodoros", []), "p"), "date": day, "minutes": minutes, "complete": complete}, **target)
        entry.update({k: v for k, v in (("start", start), ("note", note), ("key", key)) if v})
        log["pomodoros"].append(entry)
        made.append(entry)
    result["pomodoros"] = made
    if target.get("session"):
        result["record"] = _keep_session(settings, plan, log, target["session"], day, today, new_id)
        if result["record"] is None:
            result["warnings"].append("Session {} was already recorded, so this only adds time.".format(target["session"]))
    elif target.get("item"):
        item, pace = next(i for i in inputs["items"] if i["id"] == target["item"]), _pace(inputs, plan, log, target["item"])
        rec = {"id": new_id(log["records"], "l"), "session": None, "version": None, "item": item["id"], "subject": item["subject"],
               "type": item["kind"], "status": "completed", "planned": None, "date": day, "minutes": credit(minutes * count, settings),
               "timer": True, "recorded": today.isoformat()}
        if pace != 1:
            rec["pace"] = pace
        log["records"].append(rec)
        for entry in made:
            entry["record"] = rec["id"]
        result["record"] = rec


def void(inputs, plan, log, op, today, reason, new_id, result):
    """Take back a pomodoro, and what the plan credited for it."""
    entry = next(p for p in log["pomodoros"] if p["id"] == op["record"])
    if entry.get("voided"):
        raise ValidationError("Pomodoro {} is already voided.".format(entry["id"]))
    stamp = {"date": today.isoformat(), "reason": reason}
    entry["voided"], result["record"] = stamp, entry
    if entry.get("session"):
        _keep_session(inputs["settings"], plan, log, entry["session"], None, today, new_id, stamp)
    elif entry.get("record"):
        rec = next(r for r in log["records"] if r["id"] == entry["record"])
        left = sum(p["minutes"] for p in rows(log) if p.get("record") == rec["id"])
        if left:
            rec["minutes"] = credit(left, inputs["settings"])
        else:
            rec["voided"] = stamp


def _target(inputs, plan, op):
    subjects, items = {s["id"] for s in inputs["subjects"]}, {i["id"]: i for i in inputs["items"]}
    if op.get("session") is not None:
        _, sess = session_lookup(plan, op["session"])
        return {"session": sess["id"], "item": sess.get("item"), "subject": sess["subject"]}
    if op.get("item") is not None:
        if op["item"] not in items:
            raise ValidationError("No content item {!r}.".format(op["item"]))
        return {"item": op["item"], "subject": items[op["item"]]["subject"]}
    if op.get("subject") is not None:
        if op["subject"] not in subjects:
            raise ValidationError("No subject {!r}.".format(op["subject"]))
        return {"subject": op["subject"]}
    return {"project": op["project"]} if op.get("project") is not None else {}


def _pace(inputs, plan, log, item_id):
    sessions = {sid: s for sid, (_, s) in all_sessions(plan).items()}
    return study_load.item_progress(inputs, log, sessions)[item_id]["pace"]


def _keep_session(settings, plan, log, session_id, day, today, new_id, voided=None):
    """The timer's record of a session, made to say what its pomodoros add up to. None if a person recorded the session."""
    version, sess = session_lookup(plan, session_id)
    rec = latest_records(log).get(session_id)
    if rec is not None and not rec.get("timer"):
        if rec["status"] in FINAL_STATUSES:
            return None
        rec = None  # started by hand: the timer's record says more, and takes its place
    done = credit(sum(p["minutes"] for p in rows(log) if p.get("session") == session_id), settings)
    if not done:
        if rec is not None:
            rec["voided"] = voided
        return rec
    if rec is None:
        rec = {"id": new_id(log["records"], "l"), "session": sess["id"], "version": version, "item": sess.get("item"), "subject": sess["subject"],
               "type": sess.get("type"), "planned": sess["minutes"], "timer": True, "recorded": today.isoformat()}
        if sess.get("pace"):
            rec["pace"] = sess["pace"]
        log["records"].append(rec)
    rec.update(status="completed" if done >= sess["minutes"] else "in-progress", minutes=min(done, 1440), date=day or rec["date"])
    return rec


# ---------------------------------------------------------------- what adds up

def summary(inputs, plan, log, today, projects=(), days=28):
    """The time studied: today, this week and in total, by subject and by project, next to what the plan expected."""
    settings, iso = inputs["settings"], today.isoformat()
    monday = (today - timedelta(days=today.weekday())).isoformat()
    sunday = (today + timedelta(days=6 - today.weekday())).isoformat()
    sessions = {sid: s for sid, (_, s) in all_sessions(plan).items()}
    progress, done, latest = study_load.item_progress(inputs, log, sessions), rows(log), latest_records(log)
    active = active_version(plan)
    current = [s for s in (active["sessions"] if active else ())]
    open_ = [s for s in current if s["date"] >= iso and (latest.get(s["id"]) or {}).get("status") not in FINAL_STATUSES]
    dates = study_time.fixed_events(inputs, today, today + timedelta(days=120))

    def total(entries):
        return {"minutes": sum(p["minutes"] for p in entries), "pomodoros": sum(1 for p in entries if p["complete"])}

    def spans(entries):
        return {"today": total([p for p in entries if p["date"] == iso]), "week": total([p for p in entries if monday <= p["date"] <= sunday]),
                "total": total(entries)}

    def of_session(sess):
        mine = [p for p in done if p.get("session") == sess["id"]]
        return {"session": sess["id"], "subject": sess["subject"], "title": sess["title"], "date": sess["date"], "start": sess["start"],
                "done": total(mine)["pomodoros"], "needed": pomodoros_in(sess["minutes"], settings)}

    # versions before the active one still say what this week expected on the days that are gone
    week = {s["id"]: s for v in plan["versions"] for s in v["sessions"] if monday <= s["date"] <= sunday and (s["date"] >= iso) <= (v is active)}
    subjects = []
    for subject in inputs["subjects"]:
        sid = subject["id"]
        mine = [p for p in done if p.get("subject") == sid]
        if subject["archived"] and not mine:
            continue
        left = [i for i in inputs["items"] if i["subject"] == sid and not i["archived"] and progress[i["id"]]["remaining"] > 0]
        planned = [s for s in week.values() if s["subject"] == sid and (latest.get(s["id"]) or {}).get("status") not in ("cancelled", "deferred")]
        expected = sum(pomodoros_in(s["minutes"], settings) for s in planned if s["date"] < iso)
        row = dict(spans(mine), id=sid, name=subject["name"], color=subject["color"], archived=subject["archived"])
        row["planned_week"] = sum(pomodoros_in(s["minutes"], settings) for s in planned)
        row["behind"] = max(0, expected - row["week"]["pomodoros"])
        row["left"] = pomodoros_in(sum(progress[i["id"]]["remaining"] for i in left), settings)
        event = next((e for e in dates if e["subject"] == sid and e["type"] in ("exam", "final", "deadline")), None)
        row["next_date"] = {"title": event["title"], "date": event["date"], "days": (date.fromisoformat(event["date"]) - today).days} if event else None
        session = next((s for s in open_ if s["subject"] == sid), None)
        content = min(left, key=lambda i: (i["order"] is None, i["order"] or 0), default=None)
        row["next"] = of_session(session) if session else {"item": content["id"], "title": content["title"]} if content else None
        subjects.append(row)
    names = {p["id"]: p for p in projects}
    timed = {p["project"] for p in done if p.get("project")}
    listed = [dict(spans([p for p in done if p.get("project") == pid]), id=pid, name=names.get(pid, {}).get("name", pid),
                   active=names.get(pid, {}).get("status") == "active")
              for pid in [*names, *sorted(timed - set(names))] if pid in timed or names[pid].get("status") == "active"]
    first = today - timedelta(days=days - 1)
    calendar = []
    for n in range(days):
        day = (first + timedelta(days=n)).isoformat()
        those = [p for p in done if p["date"] == day]
        by = {}
        for p in those:
            name = p.get("subject") or ("project:" + p["project"] if p.get("project") else "")
            by[name] = by.get(name, 0) + p["minutes"]
        calendar.append(dict(total(those), date=day, by=by))
    return dict(spans(done), ok=True, date=iso, timer=study_time.pomodoro(settings), streak=_streak(done, today), subjects=subjects,
                projects=listed, days=calendar, sessions=[of_session(s) for s in open_ if s["date"] == iso], recent=done[:-21:-1])


def _streak(done, today):
    """Days in a row with a pomodoro, up to today; a day that is not over does not break it."""
    studied, day, count = {p["date"] for p in done if p["complete"]}, today, 0
    if day.isoformat() not in studied:
        day -= timedelta(days=1)
    while day.isoformat() in studied:
        count, day = count + 1, day - timedelta(days=1)
    return count


def hours(minutes):
    return "{} h {:02d}".format(minutes // 60, minutes % 60) if minutes >= 60 else "{} min".format(minutes)


def render(result):
    if not result.get("set_up", True):
        return "Study time: the study calendar is not set up. {}".format(result.get("next", ""))
    said = lambda s: "{} ({})".format(hours(s["minutes"]), s["pomodoros"])  # noqa: E731
    lines = ["Study time (pomodoros): today {}, this week {}, total {}. Days in a row: {}.".format(
        said(result["today"]), said(result["week"]), said(result["total"]), result["streak"])]
    for row in result["subjects"]:
        soon = row["next_date"]
        lines.append("  {:<28} week {}/{} pomodoros{} · total {} · {} left{}".format(
            row["name"][:28], row["week"]["pomodoros"], row["planned_week"], ", {} behind".format(row["behind"]) if row["behind"] else "",
            hours(row["total"]["minutes"]), row["left"], " · {} on {}".format(soon["title"], soon["date"]) if soon else ""))
    lines += ["  {:<28} week {} · total {}".format("Project " + row["name"][:20], said(row["week"]), hours(row["total"]["minutes"]))
              for row in result["projects"] if row["total"]["minutes"]]
    if result.get("next"):
        lines.append("Next: " + result["next"])
    return "\n".join(lines)
