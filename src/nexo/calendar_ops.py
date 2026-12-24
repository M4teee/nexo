"""Every change a calendar accepts, applied in memory: its inputs, what happened, and edits of the active plan."""

import re
from datetime import date

from . import focus_time, records, study_load, study_time, timetable
from .calendar_model import (
    CHANGE_ACTIONS, COLLECTIONS, FINAL_STATUSES, INPUT_ACTIONS, LOG_ACTIONS, LOG_STATUSES, SESSION_TYPES, _Check,
    active_version, all_sessions, latest_records, normalize_inputs, session_lookup)
from .errors import ValidationError


def _find(inputs, collection, ident):
    for n, entry in enumerate(inputs[collection]):
        if entry["id"] == ident:
            return n, entry
    return None, None


def _history_refs(log, plan):
    """Ids that the log or any plan version refers to: they can be archived but never removed."""
    refs = set()
    for rec in log["records"]:
        refs.update(v for v in (rec.get("item"), rec.get("subject")) if v)
    for version in plan["versions"]:
        for sess in version["sessions"]:
            refs.update(v for v in (sess.get("item"), sess.get("subject"), sess.get("exam")) if v)
    return refs


# What a new entry cannot do without: an id that is not known and lacks this is a mistyped id.
NEEDED = {"subject": ("name",), "item": ("subject", "title"), "class": ("subject", "day", "start", "end"),
          "exam": ("subject", "date"), "event": ("title", "date"), "exception": ("from",)}


def _apply_input(inputs, plan, log, op, result):
    action = op["action"]
    if action == "settings":
        fields = {k: v for k, v in op.items() if k != "action"}
        if isinstance(fields.get("pomodoro"), dict):
            fields["pomodoro"] = dict(inputs["settings"].get("pomodoro") or {}, **fields["pomodoro"])
        merged = dict(inputs["settings"], **fields)
        inputs["settings"] = merged
        result["changed"] = sorted(fields)
        return
    if action == "availability":
        if "week" in op:
            if not isinstance(op["week"], dict):
                raise ValidationError("\"week\" must map mon..sun to windows.")
            for day, windows in op["week"].items():
                inputs["availability"][day] = windows
        elif op.get("day") in study_time.DAYS:
            inputs["availability"][op["day"]] = op.get("windows") or []
        else:
            raise ValidationError("availability needs \"day\" (mon..sun) and \"windows\", or \"week\".")
        return
    if action in ("remove", "archive"):
        what, ident = op.get("what"), op.get("id")
        if what not in COLLECTIONS:
            raise ValidationError("\"what\" must be one of " + ", ".join(COLLECTIONS))
        collection = COLLECTIONS[what]
        index, entry = _find(inputs, collection, ident)
        if entry is None:
            raise ValidationError("No {} {!r}.".format(what, ident))
        if action == "archive":
            if what not in ("subject", "item"):
                raise ValidationError("Only subjects and items are archived; remove the others.")
            entry["archived"] = op.get("archived", True) is not False
            result["archived"] = entry["archived"]
            return
        refs = _history_refs(log, plan)
        if what in ("subject", "item") and ident in refs:
            raise ValidationError("{} {} has study history or planned sessions; archive it instead "
                                  "({{\"action\": \"archive\", \"what\": \"{}\", \"id\": \"{}\"}}).".format(
                                      what.capitalize(), ident, what, ident))
        if what == "subject":
            users = [e["id"] for name in ("items", "classes", "exams", "events") for e in inputs[name]
                     if e.get("subject") == ident]
            if users:
                raise ValidationError("Subject {} still has {}; remove or move them first, or archive the subject."
                                      .format(ident, ", ".join(users[:8])))
        if what == "item":
            users = [i["id"] for i in inputs["items"] if ident in i["after"]] + \
                    [e["id"] for e in inputs["exams"] if ident in (e["covers"] or ())]
            if users:
                raise ValidationError("Item {} is named by {}; change them first, or archive it.".format(
                    ident, ", ".join(users[:8])))
        del inputs[collection][index]
        result["removed"] = ident
        return
    collection = COLLECTIONS[action]
    fields = {k: v for k, v in op.items() if k != "action"}
    ident = fields.get("id")
    if type(ident) is not str:
        raise ValidationError("{} needs an \"id\".".format(action))
    index, entry = _find(inputs, collection, ident)
    if entry is None:
        missing = [key for key in NEEDED[action] if fields.get(key) in (None, "")]
        if missing:
            known = ", ".join(e["id"] for e in inputs[collection][:12]) or "none yet"
            raise ValidationError("No {0} {1!r} (known: {2}). To add a new {0}, give also: {3}.".format(
                action, ident, known, ", ".join(missing)))
        inputs[collection].append(fields)
        result["created"] = ident
    else:
        merged = dict(entry)
        merged.update(fields)
        inputs[collection][index] = merged
        result["updated"] = ident


def _next_id(rows, letter):
    numbers = [int(m.group(1)) for r in rows for m in [re.match("^" + letter + r"(\d+)$", r["id"])] if m]
    return "{}{:05d}".format(letter, max(numbers, default=0) + 1)


LOG_FIELDS = ("action", "session", "item", "status", "minutes", "remaining", "item_done", "understanding",
              "difficulty", "note", "topics", "exercises", "until", "date")


def _apply_log(inputs, plan, log, op, today, result):
    check = _Check()
    action = op["action"]
    if action == "pomodoro":
        focus_time.record(inputs, plan, log, op, today, check, _next_id, result)
        return
    if action == "void" and any(p["id"] == op.get("record") for p in log.get("pomodoros", ())):
        reason = check.text(op.get("reason"), "reason", True, 300)
        if check.errors:
            raise ValidationError("; ".join(check.errors))
        focus_time.void(inputs, plan, log, op, today, reason, _next_id, result)
        return
    if action in ("amend", "void"):
        target = next((r for r in log["records"] if r["id"] == op.get("record")), None)
        if target is None:
            raise ValidationError("No log record {!r}.".format(op.get("record")))
        reason = check.text(op.get("reason"), "reason", True, 300)
        if check.errors:
            raise ValidationError("; ".join(check.errors))
        if target.get("voided"):
            raise ValidationError("Record {} is voided; record the session again instead.".format(target["id"]))
        if action == "void":
            target["voided"] = {"date": today.isoformat(), "reason": reason}
            result["record"] = target
            return
        allowed = ("status", "minutes", "remaining", "item_done", "understanding", "difficulty", "note", "topics",
                   "exercises", "until", "date")
        fields = {k: v for k, v in op.items() if k in allowed}
        extra = set(op) - set(allowed) - {"action", "record", "reason"}
        if extra or not fields:
            raise ValidationError("amend takes record, reason and any of: " + ", ".join(allowed))
        candidate = dict(target, **fields)
        _check_record(candidate, check, today, None)
        if check.errors:
            raise ValidationError("; ".join(check.errors))
        previous = {k: target.get(k) for k in fields}
        target.update(fields)
        target.pop("timer", None)  # from here on it says what the user said
        target.setdefault("amended", []).append({"date": today.isoformat(), "reason": reason, "previous": previous})
        result["record"] = target
        return
    check.unknown(op, LOG_FIELDS, "log")
    if action == "study":
        item_id = op.get("item")
        items = {i["id"]: i for i in inputs["items"]}
        if item_id not in items:
            raise ValidationError("No content item {!r}.".format(item_id))
        rec = {"session": None, "version": None, "item": item_id, "subject": items[item_id]["subject"],
               "type": items[item_id]["kind"], "status": "completed", "planned": None,
               "date": op.get("date") or today.isoformat()}
        pace = study_load.item_progress(inputs, log, {sid: s for sid, (_, s) in all_sessions(plan).items()})[item_id]["pace"]
        if pace != 1:
            rec["pace"] = pace
    else:
        vid, sess = session_lookup(plan, op.get("session"))
        records = latest_records(log)
        previous = records.get(sess["id"])
        if previous is not None and previous["status"] in FINAL_STATUSES:
            raise ValidationError("Session {} is already recorded as {} ({}); correct it with "
                                  "{{\"action\": \"amend\", \"record\": \"{}\", \"reason\": ...}}.".format(
                                      sess["id"], previous["status"], previous["id"], previous["id"]))
        status = op.get("status")
        if status not in LOG_STATUSES:
            raise ValidationError("status must be one of " + ", ".join(LOG_STATUSES))
        rec = {"session": sess["id"], "version": vid, "item": sess.get("item"), "subject": sess["subject"],
               "type": sess.get("type"), "status": status, "planned": sess["minutes"],
               "date": op.get("date") or sess["date"]}
        if sess.get("pace"):
            rec["pace"] = sess["pace"]
        if status == "partial" and previous is not None and op.get("minutes") is None and op.get("remaining") is None and previous.get("minutes"):
            rec["minutes"] = previous["minutes"]  # the timer knows how long it was
    for key in ("minutes", "remaining", "item_done", "understanding", "difficulty", "note", "topics", "exercises", "until"):
        if op.get(key) is not None:
            rec[key] = op[key]
    _check_record(rec, check, today, op.get("session"))
    if check.errors:
        raise ValidationError("; ".join(check.errors))
    rec = dict({"id": _next_id(log["records"], "l")}, **rec, recorded=today.isoformat())
    log["records"].append(rec)
    result["record"] = rec


def _check_record(rec, check, today, session_id):
    day = check.day(rec.get("date"), "date", True)
    status = rec.get("status")
    if status not in LOG_STATUSES:
        check.fail("status", "must be one of " + ", ".join(LOG_STATUSES))
    if day and status in ("completed", "partial", "missed", "in-progress") and day > today.isoformat():
        check.fail("date", "{} is in the future: only cancel or defer sessions that have not happened yet".format(day))
    check.integer(rec.get("minutes"), "minutes", 1, 1440)
    check.integer(rec.get("remaining"), "remaining", 0, 10000)
    check.integer(rec.get("understanding"), "understanding", 1, 5)
    check.integer(rec.get("difficulty"), "difficulty", 1, 5)
    check.integer(rec.get("exercises"), "exercises", 0, 10000)
    check.text(rec.get("note"), "note", limit=2000, multiline=True)
    check.text(rec.get("topics"), "topics", limit=500)
    if rec.get("item_done") is not None and type(rec["item_done"]) is not bool:
        check.fail("item_done", "must be true or false")
    if rec.get("until") is not None:
        check.day(rec["until"], "until")
        if status != "deferred":
            check.fail("until", "is only for deferred sessions")
    if status == "partial" and rec.get("minutes") is None and rec.get("remaining") is None:
        check.fail("partial", "say how long you studied (minutes) or how much is left (remaining)")
    if rec.get("session") is None and status == "completed" and all(rec.get(key) is None for key in ("minutes", "remaining", "item_done")):
        check.fail("study", "say how long you studied (minutes), how much is left (remaining) or that it is finished (item_done)")


def _check_edit_day(version, day, today):
    """A session placed where the active plan does not show it would disappear with its work."""
    if day and day < today.isoformat():
        raise ValidationError("{} is already past. If you studied then, record it (`nexo calendar log`, or the \"study\" action); "
                              "otherwise give a date from today on.".format(day))
    if day and day < version["from"]:
        raise ValidationError("The active plan starts on {}: give a date from then on.".format(version["from"]))


def _apply_edit(inputs, plan, log, op, today, result):
    version = active_version(plan)
    if version is None:
        raise ValidationError("There is no accepted plan yet: run `nexo calendar plan` first.")
    action = op["action"]
    check = _Check()
    stamp = today.isoformat()
    if action == "add":
        subjects = {s["id"] for s in inputs["subjects"]}
        items = {i["id"]: i for i in inputs["items"]}
        subject = op.get("subject")
        item = op.get("item")
        if item is not None:
            if item not in items:
                raise ValidationError("No content item {!r}.".format(item))
            subject = subject or items[item]["subject"]
        if subject not in subjects:
            raise ValidationError("add needs a known \"subject\" (or an \"item\").")
        day = check.day(op.get("date"), "date", True)
        start = check.time(op.get("start"), "start", True)
        minutes = check.integer(op.get("minutes"), "minutes", 5, 720, nullable=False)
        title = check.text(op.get("title"), "title", limit=200) or (items[item]["title"] if item else "Study")
        kind = op.get("type") or (items[item]["kind"] if item else "custom")
        if kind not in SESSION_TYPES:
            check.fail("type", "must be one of " + ", ".join(SESSION_TYPES))
        if check.errors:
            raise ValidationError("; ".join(check.errors))
        _check_edit_day(version, day, today)
        used = timetable.ids_in_use(list(all_sessions(plan)))
        base = item or subject
        number = used.get((base, "m"), 0) + 1
        begin = study_time.to_minutes(start)
        if begin + minutes > 24 * 60:
            raise ValidationError("The session would end after midnight.")
        sess = {"id": "{}@m{}".format(base, number), "item": item, "subject": subject, "type": kind, "title": title,
                "date": day, "start": start, "end": study_time.to_hhmm(begin + minutes), "minutes": minutes,
                "deadline": None, "hard": False, "optional": False, "locked": True, "manual": True, "exam": None,
                "why": ["Added by you."]}
        version["sessions"].append(sess)
        version["sessions"].sort(key=lambda s: (s["date"], s["start"], s["id"]))
        version.setdefault("edits", []).append({"date": stamp, "action": "add", "session": sess["id"]})
        result["session"] = sess
        result["warnings"].extend(_placement_warnings(inputs, version, sess))
        return
    sess = next((s for s in version["sessions"] if s["id"] == op.get("session")), None)
    if sess is None:
        raise ValidationError("Session {!r} is not in the active plan (version {}).".format(op.get("session"), version["id"]))
    rec = latest_records(log).get(sess["id"])
    if rec is not None and rec["status"] in FINAL_STATUSES:
        raise ValidationError("Session {} is already recorded as {}; its history is kept as it is.".format(
            sess["id"], rec["status"]))
    previous = {k: sess.get(k) for k in ("date", "start", "end", "minutes", "locked")}
    if action == "unlock" and sess.get("manual") and not sess.get("item"):
        raise ValidationError("You added {} yourself and it is not the work of any content item, so no plan would place it: move it, or "
                              "record it as cancelled.".format(sess["id"]))
    if action in ("lock", "unlock"):
        sess["locked"] = action == "lock"
    else:
        day = check.day(op.get("date") or sess["date"], "date", True)
        start = check.time(op.get("start"), "start")
        minutes = check.integer(op.get("minutes", sess["minutes"]), "minutes", 5, 720, nullable=False)
        if check.errors:
            raise ValidationError("; ".join(check.errors))
        _check_edit_day(version, day, today)
        if start is None:
            start = _first_free(inputs, version, day, minutes, sess["id"])
            if start is None:
                raise ValidationError("No free time of {} min on {}: give a start time.".format(minutes, day))
        begin = study_time.to_minutes(start)
        if begin + minutes > 24 * 60:
            raise ValidationError("The session would end after midnight.")
        sess.update(date=day, start=start, end=study_time.to_hhmm(begin + minutes), minutes=minutes,
                    locked=op.get("lock", True) is not False, moves=(sess.get("moves") or 0) + 1,
                    moved_from="{} {}".format(previous["date"], previous["start"]))
        sess["why"] = list(sess.get("why") or []) + ["Moved by you on {}.".format(stamp)]
        version["sessions"].sort(key=lambda s: (s["date"], s["start"], s["id"]))
        result["warnings"].extend(_placement_warnings(inputs, version, sess))
        if sess.get("deadline") and day > sess["deadline"] and sess.get("hard"):
            result["warnings"].append("{} is now after its deadline {}.".format(sess["title"], sess["deadline"]))
    version.setdefault("edits", []).append({"date": stamp, "action": action, "session": sess["id"], "previous": previous})
    result["session"] = sess


def _busy(inputs, version, day, skip=None):
    when = date.fromisoformat(day)
    busy = list(study_time.blocked_intervals(inputs, when))
    for sess in version["sessions"]:
        if sess["date"] == day and sess["id"] != skip:
            busy.append((study_time.to_minutes(sess["start"]), study_time.to_minutes(sess["end"])))
    return busy


def _first_free(inputs, version, day, minutes, skip):
    free = study_time.day_windows(inputs, date.fromisoformat(day))
    for s, e in _busy(inputs, version, day, skip):
        free = study_time.subtract(free, s, e)
    for s, e in free:
        if e - s >= minutes:
            return study_time.to_hhmm(s)
    return None


def _placement_warnings(inputs, version, sess):
    s, e = study_time.to_minutes(sess["start"]), study_time.to_minutes(sess["end"])
    out = []
    if any(not (e <= bs or s >= be) for bs, be in _busy(inputs, version, sess["date"], sess["id"])):
        out.append("{} on {} {} overlaps a class, exam, event or another session.".format(sess["title"], sess["date"], sess["start"]))
    windows = study_time.day_windows(inputs, date.fromisoformat(sess["date"]))
    if not any(ws <= s and e <= we for ws, we in windows):
        out.append("{} on {} {} is outside your study availability.".format(sess["title"], sess["date"], sess["start"]))
    return out


def _check_change_op(op):
    if not isinstance(op, dict) or op.get("action") not in CHANGE_ACTIONS:
        raise ValidationError("A change is a JSON object whose \"action\" is one of: " + ", ".join(CHANGE_ACTIONS))
    records.check_references(op, ("id", "subject", "item", "session", "record", "kind", "exam"))


def apply_change(inputs, plan, log, op, today, result):
    _check_change_op(op)
    action = op["action"]
    if action in INPUT_ACTIONS:
        _apply_input(inputs, plan, log, op, result)
        when = op.get({"exam": "date", "item": "due"}.get(action))
        if type(when) is str and when < today.isoformat():
            result["warnings"].append("{} {}: {} is already past, so nothing is planned for it. Check the date with the "
                                      "user.".format(action, op.get("id"), when))
        normalized, errors = normalize_inputs(inputs)
        if errors:
            raise ValidationError("; ".join(errors[:10]))
        inputs.clear()
        inputs.update(normalized)
    elif action in LOG_ACTIONS:
        _apply_log(inputs, plan, log, op, today, result)
    else:
        _apply_edit(inputs, plan, log, op, today, result)
