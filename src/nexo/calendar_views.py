"""Read-only answers about a calendar: what it shows on each day, its status, why it needs a revision, and their text form."""

import hashlib
from datetime import date, timedelta
from pathlib import Path

from . import focus_time, ics, study_load, study_time
from .calendar_model import (
    AGENDA, Workspace, active_version, all_sessions, as_date, inputs_revision, latest_records, planning_settings,
    session_lookup)
from .errors import ConflictError, ValidationError
from .osfiles import is_link
from .paths import checked_target
from .records import dump_json, generated_note, note_untouched
from .transaction import atomic_write_new


def visible_sessions(plan, log, version=None):
    """The sessions the calendar shows: each version for the dates it was active, plus every logged session.

    version=N shows that version alone, as it was planned (with its edits)."""
    versions = plan["versions"]
    records = latest_records(log)
    if version is not None:
        if not 1 <= version <= len(versions):
            raise ValidationError("No plan version {}; there are {}.".format(version, len(versions)))
        return [(version, s) for s in versions[version - 1]["sessions"]]
    if plan["active"] is None:
        chosen = versions
    else:
        chosen = versions[:plan["active"]]
    out, seen = [], set()
    for n, ver in enumerate(chosen):
        until = chosen[n + 1]["from"] if n + 1 < len(chosen) else None
        for sess in ver["sessions"]:
            logged = sess["id"] in records and records[sess["id"]].get("version", ver["id"]) == ver["id"]
            if (sess["date"] >= ver["from"] and (until is None or sess["date"] < until)) or logged:
                out.append((ver["id"], sess))
    # a session listed in two versions appears once: the latest listing wins unless an older one is the logged one
    result = {}
    for vid, sess in out:
        rec = records.get(sess["id"])
        if sess["id"] in result and rec is not None and rec.get("version") == result[sess["id"]][0]:
            continue
        result[sess["id"]] = (vid, sess)
        seen.add(sess["id"])
    return sorted(result.values(), key=lambda vs: (vs[1]["date"], vs[1]["start"], vs[1]["id"]))


def _status(sess, rec, today, replaced):
    if rec is not None:
        if rec["status"] in ("missed", "cancelled", "deferred") and sess["id"] in replaced:
            return "rescheduled"
        if rec["status"] == "in-progress" and rec.get("minutes") and sess["date"] < today:
            return "partial"  # the day is over and the timer says how much of it was done
        return rec["status"]
    if sess["date"] < today:
        return "rescheduled" if sess["id"] in replaced else "overdue"
    return "planned"


def entries(ws, first, last, today, version=None):
    """Everything the calendar shows between two dates: fixed events and study sessions with their status."""
    inputs, plan, log = ws.inputs, ws.plan, ws.log
    subjects = {s["id"]: s for s in inputs["subjects"]}
    items = {i["id"]: i for i in inputs["items"]}
    records = latest_records(log)
    shown = visible_sessions(plan, log, version)
    # a past session whose work was planned again later (a catch-up of the same item) counts as rescheduled
    catch_up_from = {}
    for _, sess in shown:
        if sess.get("catch_up") and sess.get("item"):
            catch_up_from[sess["item"]] = min(catch_up_from.get(sess["item"], "9999"), sess["date"])
    replaced = {s["id"] for _, s in shown if s.get("item") in catch_up_from and s["date"] < catch_up_from[s["item"]]
                and s.get("type") not in ("review", "exam-prep")}
    out = [dict(e, fixed=True) for e in study_time.fixed_events(inputs, first, last)]
    for entry in out:
        if entry["type"] in ("exam", "final") and entry["date"] < today and entry.get("status") is None:
            entry["status"] = "past"
    lo, hi = first.isoformat(), last.isoformat()
    for vid, sess in shown:
        if not lo <= sess["date"] <= hi:
            continue
        rec = records.get(sess["id"])
        item = items.get(sess.get("item")) or {}
        entry = dict(sess, version=vid, fixed=False, status=_status(sess, rec, today, replaced),
                     subject_name=subjects.get(sess["subject"], {}).get("name"),
                     unit=item.get("unit"), source=item.get("source"), topics=item.get("topics") or [])
        if sess.get("moved_from") and entry["status"] == "planned":
            entry["rescheduled"] = True
        if rec is not None:
            entry["record"] = rec
        out.append(entry)
    out.sort(key=lambda e: (e["date"], e.get("start") or "", 0 if e["fixed"] else 1, e["id"]))
    return out


FILTER_TYPES = {"classes": ("class",), "exams": ("exam", "final"), "finals": ("final",), "deadlines": ("deadline",),
                "study": study_load.ITEM_KINDS + ("review", "exam-prep"), "theory": study_load.THEORY,
                "practice": study_load.PRACTICE, "reviews": ("review", "exam-prep"),
                "events": ("personal", "milestone", "other")}
FILTER_STATUS = {"completed": ("completed",), "pending": ("planned", "in-progress", "overdue"),
                 "missed": ("missed", "overdue"), "partial": ("partial",), "rescheduled": ("rescheduled",)}


def apply_filters(items, subjects=None, types=None, statuses=None, search=None, priority=None, auto_only=False,
                  subject_rows=None):
    """Filtering never changes data: it only selects what to show. Each filter group combines with AND; values
    inside a group combine with OR."""
    wanted_types = set()
    for name in types or ():
        if name not in FILTER_TYPES:
            raise ValidationError("Unknown type filter {!r}; use {}.".format(name, ", ".join(FILTER_TYPES)))
        wanted_types.update(FILTER_TYPES[name])
    wanted_status = set()
    for name in statuses or ():
        if name not in FILTER_STATUS:
            raise ValidationError("Unknown status filter {!r}; use {}.".format(name, ", ".join(FILTER_STATUS)))
        wanted_status.update(FILTER_STATUS[name])
    rows = {s["id"]: s for s in subject_rows or ()}
    needle = (search or "").casefold().strip()
    out = []
    for entry in items:
        if subjects and entry.get("subject") not in subjects:
            continue
        if wanted_types and entry["type"] not in wanted_types:
            continue
        if wanted_status and (entry["fixed"] or entry.get("status") not in wanted_status):
            continue
        if auto_only and not rows.get(entry.get("subject"), {}).get("auto"):
            continue
        if priority and (rows.get(entry.get("subject"), {}).get("priority") or 3) < priority:
            continue
        if needle and needle not in " ".join(str(entry.get(k) or "") for k in ("title", "subject_name", "unit", "id")).casefold():
            continue
        out.append(entry)
    return out


# ---------------------------------------------------------------- status

def snapshot_of(inputs):
    return {"exams": {e["id"]: e["date"] for e in inputs["exams"]},
            "due": {i["id"]: i["due"] for i in inputs["items"] if i["due"] and not i["archived"]},
            "auto": sorted(s["id"] for s in inputs["subjects"] if s["auto"] and not s["archived"]),
            "items": sorted(i["id"] for i in inputs["items"] if not i["archived"]),
            "availability": hashlib.sha256(dump_json([inputs["availability"], inputs["exceptions"], inputs["classes"],
                                                  planning_settings(inputs)])).hexdigest()[:12]}


def input_changes(old, new):
    """Readable differences between two snapshots: why a revision was needed."""
    if not old:
        return []
    out = []
    for key, label in (("exams", "exam"), ("due", "deadline")):
        for ident, day in sorted(new[key].items()):
            before = old[key].get(ident)
            if before is None:
                out.append("new {} {} on {}".format(label, ident, day))
            elif before != day:
                out.append("{} {} moved from {} to {}".format(label, ident, before, day))
        for ident in sorted(set(old[key]) - set(new[key])):
            out.append("{} {} removed".format(label, ident))
    for sid in sorted(set(new["auto"]) - set(old["auto"])):
        out.append("subject {} now planned automatically".format(sid))
    for sid in sorted(set(old["auto"]) - set(new["auto"])):
        out.append("subject {} paused".format(sid))
    added = sorted(set(new["items"]) - set(old["items"]))
    if added:
        out.append("{} new content item{}".format(len(added), "s" if len(added) > 1 else ""))
    removed = sorted(set(old["items"]) - set(new["items"]))
    if removed:
        out.append("{} content item{} archived".format(len(removed), "s" if len(removed) > 1 else ""))
    if old["availability"] != new["availability"]:
        out.append("availability, classes or settings changed")
    return out


def replan_reasons(ws, today):
    version = active_version(ws.plan)
    if version is None:
        return ["no plan yet"] if any(s["auto"] for s in ws.inputs["subjects"]) else []
    reasons = []
    if version.get("inputs") != inputs_revision(ws.inputs):
        reasons.extend(input_changes(version.get("snapshot"), snapshot_of(ws.inputs)) or ["inputs changed"])
    records = latest_records(ws.log)
    iso = today.isoformat()
    # a day that is over needs a record; today's sessions count as soon as they are recorded as not done
    behind = [s for s in version["sessions"] if version["from"] <= s["date"]
              and (records[s["id"]]["status"] in ("missed", "cancelled", "deferred", "partial")
                   or records[s["id"]].get("item_done") is False
                   if s["id"] in records and records[s["id"]]["status"] != "in-progress" else s["date"] < iso)]
    if behind:
        reasons.append("{} session{} missed, partial or not recorded".format(len(behind), "s" if len(behind) > 1 else ""))
    seen = version.get("log")
    if seen:  # versions of an earlier Nexo do not say
        if log_state(ws.log["records"][:seen["records"]]) != seen:
            reasons.append("what was recorded before this plan was corrected")
        ahead = {s["id"]: s for s in version["sessions"] if s["date"] >= version["from"]}
        pending = {s.get("item") for s in ahead.values() if s["id"] not in records and s.get("type") != "review"}
        extra = [r for r in ws.log["records"][seen["records"]:] if not r.get("voided") and r["status"] in ("completed", "partial") and r.get("type") != "review"
                 and (r.get("session") not in ahead or r.get("remaining") is not None or r.get("item_done") and r["item"] in pending)]
        if extra:
            reasons.append("{} record{} that this plan does not count yet".format(len(extra), "s" if len(extra) > 1 else ""))
    return reasons


def log_state(records):
    """What the first records of the log say, to notice later that one was corrected. The one that the timer keeps for a
    session grows while it is studied, and the plan already counts with it."""
    said = [[r.get("id"), "timer"] if r.get("timer") and r.get("session") else
            [r.get(key) for key in ("id", "status", "minutes", "remaining", "item_done", "date")] + [bool(r.get("voided"))] for r in records]
    return {"records": len(records), "hash": hashlib.sha256(dump_json(said)).hexdigest()[:12]}


def _elsewhere(ws, today):
    """What the degree and the projects of the vault say and this calendar does not know yet: [{message, change}].

    Read-only, and never a reason to fail: the calendar works without them."""
    out, inputs = [], ws.inputs
    active = [s for s in inputs["subjects"] if not s["archived"]]
    if ws.config.get("degree"):
        from . import degree
        try:
            info = degree.status(ws.root)
        except Exception:  # damaged or missing: `nexo degree status` says why
            info = {}
        states, names = info.get("subjects") or {}, {s["id"]: s["name"] for s in (info.get("plan") or {}).get("subjects", ())}
        linked = {s["degree_subject"]: s for s in inputs["subjects"] if s["degree_subject"]}
        for sid, state in sorted(states.items()):
            subject = linked.get(sid)
            if state["state"] == "in-progress" and subject is None:
                out.append({"message": "{} is in progress in your degree and is not in the calendar.".format(names.get(sid, sid)),
                            "change": {"action": "subject", "id": sid, "name": names.get(sid, sid), "degree_subject": sid}})
            elif state["state"] == "passed" and subject in active:
                out.append({"message": "{} is passed in your degree; archive it here if you finished with it.".format(subject["name"]),
                            "change": {"action": "archive", "what": "subject", "id": subject["id"]}})
    found = projects(ws)
    if found:
        dates = {i["due"] for i in inputs["items"]} | {e["date"] for e in inputs["events"]}
        for project in found:
            target = project.get("target")
            if target and target >= today.isoformat() and project.get("status") == "active" and target not in dates:
                out.append({"message": "Project {} is due on {} and nothing in the calendar has that date.".format(project["name"], target),
                            "change": {"action": "event", "id": "project-" + project["id"], "title": project["name"] + ": due",
                                       "date": target, "kind": "milestone"}})
    return out


def status(vault=None, today=None):
    """Overview (read-only): subjects, upcoming exams and deadlines, today's agenda, plan version, what needs attention."""
    today = today or date.today()
    ws = Workspace(vault, required=False)
    result = {"ok": True, "vault": str(ws.root), "folder": ws.folder, "set_up": ws.folder is not None,
              "today": today.isoformat()}
    if ws.folder is None:
        result["next"] = "Set it up with `nexo calendar init` (preview), then --yes."
        return result
    ws.load()
    inputs, plan, log = ws.inputs, ws.plan, ws.log
    version = active_version(plan)
    sessions = {sid: s for sid, (_, s) in all_sessions(plan).items()}
    progress = study_load.item_progress(inputs, log, sessions)
    subjects = []
    for subject in inputs["subjects"]:
        own = [i for i in inputs["items"] if i["subject"] == subject["id"] and not i["archived"]]
        total = sum(progress[i["id"]]["estimate"] for i in own)
        left = sum(progress[i["id"]]["remaining"] for i in own)
        subjects.append({"id": subject["id"], "name": subject["name"], "auto": subject["auto"],
                         "archived": subject["archived"], "priority": subject["priority"], "items": len(own),
                         "done": sum(1 for i in own if progress[i["id"]]["remaining"] <= 0),
                         "minutes": total, "remaining": left, "color": subject["color"],
                         "degree_subject": subject["degree_subject"]})
    horizon = today + timedelta(days=60)
    upcoming = [e for e in study_time.fixed_events(inputs, today, horizon) if e["type"] in ("exam", "final", "deadline")]
    agenda = entries(ws, today, today, today.isoformat())
    result.update(revision=ws.revision(), subjects=subjects, upcoming=upcoming[:20], today_agenda=agenda,
                  versions=len(plan["versions"]), active=plan["active"], settings=inputs["settings"],
                  availability=inputs["availability"], exceptions=inputs["exceptions"],
                  counts={k: len(inputs[k]) for k in ("subjects", "items", "classes", "exams", "events")},
                  records=len(log["records"]))
    if version is not None:
        result["plan"] = {"id": version["id"], "from": version["from"], "to": version.get("to"),
                          "created": version["created"], "reason": version.get("reason"),
                          "conflicts": version.get("conflicts", []), "warnings": version.get("warnings", []),
                          "accepted_conflicts": version.get("accepted_conflicts", False)}
    iso = today.isoformat()
    result["overdue"] = [{"id": i["id"], "title": i["title"], "subject": i["subject"], "due": i["due"], "remaining": progress[i["id"]]["remaining"]}
                         for i in sorted(inputs["items"], key=lambda i: (i["due"] or "", i["id"]))
                         if i["due"] and i["due"] < iso and not i["archived"] and progress[i["id"]]["remaining"] > 0]
    first = plan["versions"][0]["from"] if version else iso  # also the ones that a revision left behind
    past = entries(ws, as_date(first, "from"), today - timedelta(days=1), iso) if first < iso else []
    result["unrecorded"] = [{k: e[k] for k in ("id", "title", "subject", "date", "start", "minutes", "status")}
                            for e in past if e.get("status") in ("overdue", "in-progress")]
    result["suggestions"] = _elsewhere(ws, today)
    result["agenda_note"] = agenda_note_state(ws)
    reasons = replan_reasons(ws, today)
    result["replan"] = {"suggested": bool(reasons), "reasons": reasons}
    if not inputs["subjects"]:
        result["next"] = ("Add subjects, their content, classes, exams and your availability (`nexo calendar change`, "
                          "or `nexo calendar batch` for many at once), then `nexo calendar plan`.")
    elif not any(inputs["availability"].values()):
        result["next"] = "Set your weekly study availability (change action \"availability\"), then plan."
    elif reasons:
        result["next"] = "Preview a revised plan with `nexo calendar plan` and accept it with --yes."
    return result


def agenda(vault=None, first=None, last=None, days=None, today=None, version=None, **filters):
    """Calendar entries between two dates (read-only), filtered."""
    today = today or date.today()
    ws = Workspace(vault).load()
    first = as_date(first, "from") or today
    if days is not None and days < 1:
        raise ValidationError("--days must be 1 or more.")
    if last is None:
        last = first + timedelta(days=(7 if days is None else days) - 1)
    else:
        last = as_date(last, "to")
    if last < first:
        raise ValidationError("--to is before --from.")
    if (last - first).days > 400:
        raise ValidationError("Ask for at most 400 days at once.")
    items = apply_filters(entries(ws, first, last, today.isoformat(), version), subject_rows=ws.inputs["subjects"],
                          **filters)
    return {"ok": True, "from": first.isoformat(), "to": last.isoformat(), "today": today.isoformat(),
            "entries": items, "count": len(items), "revision": ws.revision()}


def export(vault=None, output=None, first=None, last=None, days=None, today=None):
    """The classes, exams, deadlines and pending sessions between two dates (60 days by default) as an iCalendar file, to
    import in a phone. ``output`` replaces a file only when it is an earlier export."""
    found = agenda(vault, first, last, 60 if days is None else days, today)
    entries_ = [e for e in found["entries"] if e.get("status") not in ("cancelled", "missed", "deferred", "rescheduled", "completed")]
    text = ics.render(entries_, found["today"])
    result = {"ok": True, "from": found["from"], "to": found["to"], "events": len(entries_)}
    if output is None:
        return dict(result, ics=text)
    target = Path(output).expanduser().absolute()
    if is_link(target) or target.exists():
        if is_link(target) or not target.is_file() or "PRODID:" + ics.PRODUCT not in target.read_text(encoding="utf-8", errors="replace"):
            raise ConflictError("{} already exists and is not a calendar exported by Nexo; choose another name.".format(target))
        target.unlink()
    atomic_write_new(target.parent, target.name, text.encode("utf-8"))
    return dict(result, path=str(target), next="Import the file in the phone's calendar. It is a copy: export it again after the plan changes.")


def agenda_note_state(ws):
    """Why the Markdown agenda is no longer kept up to date, or None."""
    path = checked_target(ws.root, ws.rel(AGENDA))
    if path.exists() and not note_untouched(path):
        return ("{} was edited by hand, so Nexo leaves it alone and it no longer follows the plan; delete or rename it to get "
                "it back".format(ws.rel(AGENDA)))
    return None


def history(vault=None):
    """Plan versions (without their sessions), with why each was made and what it changed (read-only)."""
    ws = Workspace(vault).load()
    versions = []
    for version in ws.plan["versions"]:
        entry = {k: v for k, v in version.items() if k not in ("sessions", "snapshot", "log")}
        entry["sessions"] = len(version["sessions"])
        entry["minutes"] = sum(s["minutes"] for s in version["sessions"])
        versions.append(entry)
    return {"ok": True, "active": ws.plan["active"], "versions": versions, "records": len(ws.log["records"])}


def focus(vault=None, days=None, today=None):
    """The time studied with the timer, by subject and project, and what the timer can be set to (read-only)."""
    today = today or date.today()
    if days is not None and not 1 <= days <= 400:
        raise ValidationError("--days must be from 1 to 400.")
    ws = Workspace(vault, required=False)
    if ws.folder is None:
        return {"ok": True, "set_up": False, "next": "Set it up with `nexo calendar init` (preview), then --yes."}
    ws.load()
    result = dict(focus_time.summary(ws.inputs, ws.plan, ws.log, today, projects(ws), days or 28), set_up=True, folder=ws.folder,
                  revision=ws.revision())
    reasons = replan_reasons(ws, today)
    if reasons and ws.plan["active"] is not None:
        result.update(replan=reasons, next="Preview a revised plan with `nexo calendar plan`: it spreads what is left over the days before "
                                           "each date.")
    return result


def projects(ws):
    """[{id, name, status, target}] of the vault's projects, or nothing: the calendar works without them."""
    if not ws.config.get("work"):
        return []
    from . import work_views
    try:
        return [p for p in work_views.status(ws.root).get("projects", ()) if not p.get("error")]
    except Exception:  # `nexo work status` says why
        return []


def explain(session_id, vault=None, today=None):
    """Why a session is where it is, its deadline, item progress, versions that listed it and its log (read-only)."""
    today = today or date.today()
    ws = Workspace(vault).load()
    vid, sess = session_lookup(ws.plan, session_id)
    listed = [v["id"] for v in ws.plan["versions"] if any(s["id"] == session_id for s in v["sessions"])]
    sessions = {sid: s for sid, (_, s) in all_sessions(ws.plan).items()}
    progress = study_load.item_progress(ws.inputs, ws.log, sessions)
    item = next((i for i in ws.inputs["items"] if i["id"] == sess.get("item")), None)
    edits = [e for v in ws.plan["versions"] for e in v.get("edits", []) if e.get("session") == session_id]
    records = [r for r in ws.log["records"] if r.get("session") == session_id]
    return {"ok": True, "session": sess, "version": vid, "listed_in": listed, "why": sess.get("why") or [],
            "item": item, "progress": progress.get(sess.get("item")), "edits": edits, "records": records,
            "status": _status(sess, latest_records(ws.log).get(session_id), today.isoformat(), set())}


def sources(vault=None):
    """Academic data already in the vault that a calendar can start from (read-only): subjects the degree roadmap
    shows as in progress or planned, and course folders."""
    ws = Workspace(vault, required=False)
    result = {"ok": True, "vault": str(ws.root), "degree": None, "courses": []}
    if ws.config.get("degree"):
        from . import degree
        try:
            info = degree.status(ws.root)
        except Exception as exc:  # the calendar never depends on the degree roadmap
            result["degree"] = {"error": str(exc)}
        else:
            subjects = []
            for sid, item in sorted((info.get("subjects") or {}).items()):
                if item.get("state") == "in-progress" or item.get("planning") == "planned":
                    name = next((s["name"] for s in info["plan"]["subjects"] if s["id"] == sid), sid)
                    subjects.append({"id": sid, "name": name, "state": item.get("state"),
                                     "period": item.get("period")})
            result["degree"] = {"plan": info.get("active_plan"), "subjects": subjects}
    courses_root = "25-Courses"
    root = checked_target(ws.root, courses_root) if not ws.config.get("layout") == "custom" else None
    if root is not None and root.is_dir():
        skip = {(ws.config.get(k) or "").split("/")[-1] for k in ("degree", "calendar")}
        for child in sorted(root.iterdir()):
            if child.is_dir() and not is_link(child) and not child.name.startswith(".") and child.name not in skip:
                result["courses"].append("{}/{}".format(courses_root, child.name))
    return result


# ---------------------------------------------------------------- text

def render_agenda_note(ws, today, days=14):
    first, last = today, today + timedelta(days=days - 1)
    items = entries(ws, first, last, today.isoformat())
    version = active_version(ws.plan)
    lines = ["# Study agenda", "",
             "Generated by Nexo from this folder's data on {}. Plan version: {}. Edit your plan with your agent or "
             "the calendar, and tell your agent what you studied; this file is rewritten after each change.".format(
                 today.isoformat(), version["id"] if version else "none"), ""]
    exams = [e for e in study_time.fixed_events(ws.inputs, today, today + timedelta(days=60)) if e["type"] in ("exam", "final")]
    if exams:
        lines += ["## Upcoming exams", ""]
        lines += ["- {} · {} · {}".format(e["date"], e.get("subject_name") or e["subject"], e["title"]) for e in exams]
        lines.append("")
    current = None
    for entry in items:
        if entry["date"] != current:
            if current is not None:
                lines.append("")
            current = entry["date"]
            label = date.fromisoformat(current).strftime("%a")
            lines += ["## {} {}".format(label, current), ""]
        when = entry.get("start") or "--:--"
        if entry.get("end"):
            when += "–" + entry["end"]
        # no checkboxes: ticking one in Obsidian would edit this file, not record the session
        state = entry["type"] if entry["fixed"] else entry.get("status")
        lines.append("- {} · {} · {}{}".format(when, entry.get("subject_name") or entry.get("subject") or "", entry["title"],
                                               "" if state == "planned" else " ({})".format(state)))
    if current is None:
        lines += ["Nothing planned in the next {} days.".format(days)]
    body = "\n".join(lines).rstrip() + "\n"
    return generated_note(body)


def render_status(result):
    if not result.get("set_up"):
        return "Study calendar: not set up. {}".format(result.get("next", ""))
    lines = ["Study calendar ({})".format(result["folder"])]
    plan_info = result.get("plan")
    lines.append("Plan: " + ("version {} from {} ({})".format(plan_info["id"], plan_info["from"], plan_info["reason"])
                             if plan_info else "none yet"))
    for subject in result["subjects"]:
        lines.append("  {} {:<28} {:>3}/{:<3} items  {:>5} min left{}".format(
            "*" if subject["auto"] else "-", subject["name"][:28], subject["done"], subject["items"],
            subject["remaining"], "  (archived)" if subject["archived"] else ""))
    if result["upcoming"]:
        lines.append("Upcoming:")
        for event in result["upcoming"][:8]:
            lines.append("  {}  {:<9} {} · {}".format(event["date"], event["type"], event.get("subject_name") or "",
                                                      event["title"]))
    if result.get("overdue"):
        names = {s["id"]: s["name"] for s in result["subjects"]}
        lines.append("Overdue:")
        lines += ["  {}  {} · {} ({} min left)".format(i["due"], names.get(i["subject"], i["subject"]), i["title"], i["remaining"])
                  for i in result["overdue"][:8]]
    if result.get("unrecorded"):
        lines.append("What happened with:")
        lines += ["  {} {}  {} ({} min, {})".format(s["date"], s["start"], s["title"], s["minutes"],
                                                    "still open" if s["status"] == "in-progress" else "no record")
                  for s in result["unrecorded"][-8:]]
    missing = [c for c in (plan_info or {}).get("conflicts", ()) if c.get("type") != "suggestion"]
    if missing:
        lines.append("Does not fit in this plan{}:".format(" (you accepted it)" if plan_info.get("accepted_conflicts") else ""))
        lines += ["  " + c["message"] for c in missing[:8]]
    lines.append("Today:")
    if not result["today_agenda"]:
        lines.append("  nothing planned")
    for entry in result["today_agenda"]:
        lines.append("  {}-{}  {:<10} {} · {}".format(entry.get("start") or "", entry.get("end") or "",
                                                       entry.get("status") or entry["type"], entry.get("subject_name") or "",
                                                       entry["title"]))
    if result.get("agenda_note"):
        lines.append("Note: " + result["agenda_note"])
    lines += ["Suggestion: " + s["message"] for s in result.get("suggestions", ())]
    if result["replan"]["suggested"]:
        lines.append("Revision suggested: " + "; ".join(result["replan"]["reasons"]))
    if result.get("next"):
        lines.append("Next: " + result["next"])
    return "\n".join(lines)


def render_agenda(result):
    lines, current = [], None
    for entry in result["entries"]:
        if entry["date"] != current:
            current = entry["date"]
            lines.append(date.fromisoformat(current).strftime("%a ") + current)
        lines.append("  {:>5}-{:<5} {:<11} {:<10} {} · {}{}".format(
            entry.get("start") or "", entry.get("end") or "", entry["type"],
            "" if entry["fixed"] else entry.get("status", ""), entry.get("subject_name") or "", entry["title"],
            "" if entry["fixed"] else "  [{}]".format(entry["id"])))
    return "\n".join(lines) if lines else "Nothing in {} .. {}.".format(result["from"], result["to"])


def _render_changes(diff, sessions, names, removed=(), limit=10):
    """The sessions that a revision moves, adds and removes, one per line."""
    def title(sid):
        sess = sessions.get(sid)
        return "{} · {}".format(names.get(sess["subject"], sess["subject"]), sess["title"]) if sess else sid

    changes = ["  moved    {}: {} → {}".format(title(m["id"]), m["from"], m["to"]) if m["from"] != m["to"] else
               "  resized  {}: {} → {} min, {}".format(title(m["id"]), *m["minutes"], m["to"]) for m in diff["moved"]]
    changes += ["  new      {}: {} {}".format(title(sid), sessions[sid]["date"], sessions[sid]["start"]) for sid in diff["added"]]
    changes += ["  removed  {} · {}: {} {}".format(names.get(s["subject"], s["subject"]), s["title"], s["date"], s["start"]) for s in removed]
    more = ["  ... {} more changes (use --json)".format(len(changes) - limit)] if len(changes) > limit else []
    return ["Changes:"] + changes[:limit] + more + ["The whole plan:"] if changes else []


def render_plan(result):
    lines = ["Plan {} from {} to {} ({}): {} sessions, {} min.".format(
        "version {}".format(result["version"]), result["from"], result["to"], result["mode"],
        result["summary"]["sessions"], result["summary"]["minutes"])]
    diff = result["diff"]
    lines.append("Compared with the active plan: {} kept, {} moved, {} new, {} removed.".format(
        diff["kept"], len(diff["moved"]), len(diff["added"]), len(diff["removed"])))
    if result["because"]:
        lines.append("Because: " + "; ".join(result["because"]))
    for conflict in result["conflicts"]:
        lines.append("CONFLICT: " + conflict["message"])
        for option in conflict.get("options", ()):
            lines.append("  - " + option)
    for warning in result["warnings"]:
        lines.append("Note: " + warning)
    current = None
    names = result.get("subject_names") or {}
    if diff["kept"]:
        lines += _render_changes(diff, {s["id"]: s for s in result["sessions"]}, names, result.get("removed", ()))
    for sess in result["sessions"][:60]:
        if sess["date"] != current:
            current = sess["date"]
            lines.append(date.fromisoformat(current).strftime("%a ") + current)
        lines.append("  {}-{}  {:<9} {} · {}".format(sess["start"], sess["end"], sess["type"],
                                                     names.get(sess["subject"], sess["subject"]), sess["title"]))
    if len(result["sessions"]) > 60:
        lines.append("  ... {} more (use --json)".format(len(result["sessions"]) - 60))
    if result.get("agenda"):
        lines.append("Note: " + result["agenda"])
    lines.append("Status: {}. {}".format(result["status"], result.get("next", "")))
    return "\n".join(lines)
