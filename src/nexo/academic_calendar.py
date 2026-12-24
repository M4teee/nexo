"""Academic study calendar and adaptive study planner (`nexo calendar`).

The calendar folder of a vault (``calendar`` in ``.nexo/config.toml``, ``25-Courses/Calendar`` by default on
standard vaults) holds three JSON files with different owners and lifetimes:

- ``Inputs.json``: what the plan is made from. Subjects (and whether each takes part in automatic planning), their
  content items (theory units, practical work, assignments, projects, readings, exercises, custom tasks), recurring
  classes, exams and deadlines, personal events, weekly availability with exceptions, and the planning settings.
  Edited through validated changes (``change``); records that history refers to are archived, never removed.
- ``Plan.json``: the generated schedule as numbered versions. Each accepted plan is a new version that starts on a
  date; earlier versions stay as they were, so the original plan and every revision can still be inspected. Manual
  changes to the active version (move, lock, add) are applied in place and listed in its ``edits`` with the
  previous values.
- ``Log.json``: what actually happened, append-only: completed, partial, missed, cancelled, deferred or in-progress
  sessions with actual minutes, understanding, difficulty, notes and remaining work. Corrections keep the previous
  values; mistakes are voided with a reason; nothing is deleted.

``Agenda.md`` is a generated Markdown agenda for reading in any editor; Nexo leaves it alone once edited by hand.

The format of the files is in ``calendar_model``, the changes in ``calendar_ops`` and the read-only answers in
``calendar_views``; this module writes. The schedule itself is computed by ``scheduler.py`` (pure, deterministic). Every write takes the vault lock and is
one journaled transaction whose expected states are the files as read. Nothing here reads the network or runs a
model; extracting topics from a syllabus or estimating workload is the agent's work under the ``nexo-calendar``
skill, and it reaches the vault only through these validated changes.
"""

import json
from datetime import date, datetime

from . import records, scheduler
from .calendar_model import (
    AGENDA, DEFAULT_FOLDER, INPUTS, LOG, MAX_BATCH, MAX_FILE_BYTES, PLAN, README, SESSION_CORE, Workspace,
    active_version, all_sessions, as_date, empty_inputs, empty_log, empty_plan, inputs_revision, latest_records,
    normalize_log, normalize_plan, revision_of)
from .calendar_ops import apply_change
from .calendar_views import (
    agenda_note_state, input_changes, log_state, projects, render_agenda_note, replan_reasons, snapshot_of, visible_sessions)
from .config import is_custom
from .errors import ConflictError, ValidationError
from .extensions import resolve_vault
from .paths import checked_target, safe_relative
from .records import dump_json
from .transaction import apply_transaction, file_state, recover_unfinished, vault_lock
from .vault import CONFIG_PATH, config_bytes, validate_vault


# ---------------------------------------------------------------- init

README_TEXT = """# Study calendar

This folder holds your academic calendar and study plan, kept by Nexo (`nexo calendar`).

- `Inputs.json` — what the plan is made from: subjects (and which ones take part in automatic planning), their
  content (theory units, practical work, assignments, projects), classes, exams and deadlines, your availability
  and your planning settings.
- `Plan.json` — the study plan as numbered versions. A new version starts each time a plan is accepted; earlier
  versions are never rewritten, so your original plan and every revision stay visible.
- `Log.json` — what actually happened: completed, partial, missed, cancelled or deferred sessions, actual minutes
  and notes. Nothing in it is ever deleted: corrections keep the previous values and mistakes are voided with a
  reason.
- `Agenda.md` — the coming days in plain Markdown, regenerated after each change. If you edit it by hand, Nexo
  stops updating it.

Ask your agent ("plan my study for the Calculus midterm", "I missed yesterday's session", "move Physics to
Saturday") or open the calendar with `nexo calendar open` (or *Nexo: Study calendar* in Obsidian). Back up this
folder with the rest of your vault.
"""


def init(vault=None, folder=None, yes=False):
    """Create the calendar folder and record it as `calendar` in the vault configuration."""
    root = resolve_vault(vault)
    with vault_lock(root):
        recover_unfinished(root)
        config = validate_vault(root)["config"]
        current = config.get("calendar")
        if folder is not None:
            folder = safe_relative(str(folder).strip().strip("/")).as_posix()
        if current and folder and folder != current:
            raise ConflictError("The study calendar is already set up in {}; move it by hand and edit `calendar` in "
                                ".nexo/config.toml.".format(current))
        chosen = folder or current or (None if is_custom(config) else DEFAULT_FOLDER)
        if chosen is None:
            raise ValidationError("This vault keeps its own layout: choose a folder with --folder.")
        new_config = dict(config, calendar=chosen)
        from .config import validate_vault_config
        validate_vault_config(new_config)
        target = checked_target(root, chosen)
        if target.exists() and not target.is_dir():
            raise ValidationError("Not a folder: {}".format(chosen))
        changes, expected, kept = {}, {}, []
        wanted = {README: README_TEXT.encode("utf-8"), INPUTS: dump_json(empty_inputs()), PLAN: dump_json(empty_plan()),
                  LOG: dump_json(empty_log())}
        for name, data in wanted.items():
            relative = "{}/{}".format(chosen, name)
            if checked_target(root, relative).exists():
                kept.append(relative)
                continue
            changes[relative] = data
            expected[relative] = {"exists": False, "sha256": None, "mode": None}
        if current != chosen:
            changes[CONFIG_PATH] = config_bytes(new_config, version=config["product_version"])
            expected[CONFIG_PATH] = file_state(root, CONFIG_PATH)
        result = {"ok": True, "vault": str(root), "folder": chosen,
                  "create": sorted(p for p in changes if p != CONFIG_PATH), "keep": kept,
                  "config": CONFIG_PATH in changes, "applied": False, "transaction": None}
        if not changes:
            result["status"] = "already_set_up"
            return result
        if not yes:
            result["status"] = "planned"
            result["next"] = "Review this plan with the user, then run the same command with --yes."
            return result
        result["transaction"] = apply_transaction(root, changes, "calendar", validator=lambda: validate_vault(root),
                                                  expected=expected)
        result["applied"], result["status"] = True, "set_up"
    return result


# ---------------------------------------------------------------- changes

def _differences(ws, inputs, plan, log):
    """What a change does, in lines; sessions only when it edits the active plan, not when it makes a new version."""
    before, after = active_version(ws.plan), active_version(plan)
    lines = records.differences(ws.inputs, inputs) + records.differences(ws.log, log)
    if before and after and before["id"] == after["id"]:
        lines += records.differences({"session": before["sessions"]}, {"session": after["sessions"]}, skip=("why", "moves", "moved_from"))
    return lines


def _write(ws, inputs, plan, log, today, operation="calendar", summary=""):
    try:  # what Nexo cannot read back would leave the calendar closed
        normalize_plan(json.loads(json.dumps(plan)))
        normalize_log(json.loads(json.dumps(log)))
    except ValidationError as exc:
        raise ValidationError("Nexo made a calendar that it could not open again, so nothing was written. This is a defect of Nexo: "
                              "please report it. ({})".format(exc)) from exc
    changes, expected = {}, {}
    for name, data in ((INPUTS, inputs), (PLAN, plan), (LOG, log)):
        payload = dump_json(data, MAX_FILE_BYTES)
        if payload != ws.raw.get(name):
            changes[ws.rel(name)] = payload
            expected[ws.rel(name)] = ws.states[name]
    agenda_rel = ws.rel(AGENDA)
    agenda_state = file_state(ws.root, agenda_rel)
    note = agenda_note_state(ws)
    if note is None and changes:
        view = Workspace.__new__(Workspace)
        view.data = {INPUTS: inputs, PLAN: plan, LOG: log}
        text = render_agenda_note(view, today)
        changes[agenda_rel] = text.encode("utf-8")
        expected[agenda_rel] = agenda_state
    if not changes:
        return None, note
    txn = apply_transaction(ws.root, changes, operation, validator=lambda: validate_vault(ws.root), expected=expected, summary=summary,
                            derived=(agenda_rel,))
    return txn, note


def _start(ws, expected, today):
    recover_unfinished(ws.root)
    ws.load()
    if expected is not None and expected != ws.revision():
        raise ConflictError("Your calendar changed since it was read (another window, the agent or an editor); "
                            "reload and try again.")
    return json.loads(json.dumps(ws.inputs)), json.loads(json.dumps(ws.plan)), json.loads(json.dumps(ws.log))


def _clock(today, now):
    """Today and the minutes gone since midnight; a caller that sets the date sets the time too, or plans the whole day."""
    if today is not None:
        return today, now
    current = datetime.now()
    return current.date(), current.hour * 60 + current.minute


def _check_project(ws, op):
    """A pomodoro may be for a project, which only the workspace knows."""
    if isinstance(op, dict) and op.get("action") == "pomodoro" and op.get("project") is not None:
        known = [p["id"] for p in projects(ws)]
        if op["project"] not in known:
            raise ValidationError("No project {!r} (projects: {}).".format(op["project"], ", ".join(known) or "none yet"))


def change(op, vault=None, yes=False, expected=None, today=None):
    """One change: inputs (subjects, items, classes, exams, events, availability, exceptions, settings, remove,
    archive), the log (log, study, amend, void, pomodoro) or the active plan (move, lock, unlock, add). Preview without yes."""
    return change_batch([op], vault, yes, expected, today, single=True)


def change_batch(ops, vault=None, yes=False, expected=None, today=None, single=False, now=None):
    """Many changes in order, all or nothing (an imported syllabus, a semester's classes and exams)."""
    if not isinstance(ops, list) or not ops:
        raise ValidationError("Give a non-empty JSON list of changes.")
    if len(ops) > MAX_BATCH:
        raise ValidationError("At most {} changes at once; split the list.".format(MAX_BATCH))
    today, now = _clock(today, now)
    ws = Workspace(vault)
    with vault_lock(ws.root):
        inputs, plan, log = _start(ws, expected, today)
        items, refused = [], 0
        for index, op in enumerate(ops):
            item = {"index": index, "action": op.get("action") if isinstance(op, dict) else None, "warnings": []}
            try:
                _check_project(ws, op)
                apply_change(inputs, plan, log, op, today, item)
                item["ok"] = True
            except ValidationError as exc:
                item.update(ok=False, error=str(exc))
                refused += 1
            items.append(item)
        if single:
            result = dict(items[0], vault=str(ws.root), applied=False)
            result.pop("index")
            if not result["ok"]:
                raise ValidationError(result["error"])
        else:
            result = {"ok": not refused, "action": "batch", "changes": items, "count": len(items), "refused": refused,
                      "applied": False, "vault": str(ws.root),
                      "errors": ["change {}: {}".format(i["index"] + 1, i["error"]) for i in items if not i["ok"]],
                      "warnings": ["change {}: {}".format(i["index"] + 1, w) for i in items for w in i["warnings"]]}
            if refused:
                result.update(status="refused", next="Nothing was written. Fix the changes with errors and run the whole "
                                                     "list again.")
                return result
        result["difference"] = _differences(ws, inputs, plan, log)
        summary = records.summary_of(result["difference"])
        reasons = None
        if inputs["settings"]["auto_replan"] and plan["active"] is not None:
            begin = max(today, date.fromisoformat(active_version(plan)["from"]))
            proposal = _propose(inputs, plan, log, begin, today, "repair", now)
            if proposal["feasible"] and (proposal["diff"]["moved"] or proposal["diff"]["added"] or proposal["diff"]["removed"]):
                _accept(plan, proposal, today, "automatic revision after a change", inputs, log, False)
                reasons = proposal["changes"]
                result["replanned"] = {"version": plan["active"], "diff": proposal["diff"], "because": reasons}
            elif not proposal["feasible"]:
                result.setdefault("warnings", []).append("Automatic revision skipped: it has conflicts; preview it with "
                                                         "`nexo calendar plan`.")
        if not yes:
            result["status"] = "planned"
            result["next"] = "Review this with the user, then repeat with --yes."
            return result
        result["transaction"], result["agenda"] = _write(ws, inputs, plan, log, today, summary=summary)
        result["applied"], result["status"] = True, "applied"
        result["revision"] = revision_of(inputs, plan, log)
    return result


# ---------------------------------------------------------------- plans

def _propose(inputs, plan, log, start, today, mode, now=None):
    version = active_version(plan)
    logged = set(latest_records(log))
    previous = version["sessions"] if version else []
    # what was studied today under an earlier version still takes its time
    own = {s["id"] for s in previous}
    previous = previous + [s for sid, (_, s) in all_sessions(plan).items()
                           if sid in logged and sid not in own and s["date"] >= start.isoformat()]
    if not version:
        mode = "full"  # nothing to repair: the first plan is built from scratch
    history_ids = list(all_sessions(plan))
    result = scheduler.build(inputs, log, start, previous, history_ids, mode, today, now)
    result["mode"] = mode
    if mode == "repair" and not result["feasible"] and previous:
        full = scheduler.build(inputs, log, start, previous, history_ids, "full", today, now)
        missing = lambda r: sum(c.get("missing_minutes", 0) for c in r["conflicts"] if c["type"] != "suggestion")
        if missing(full) < missing(result):
            full["mode"] = "full"
            full["warnings"].insert(0, "Rebuilt the whole plan: keeping the current sessions would miss more work.")
            result = full
    result["diff"] = scheduler.diff(previous, result["sessions"], start, logged)
    result["changes"] = input_changes(version.get("snapshot") if version else None, snapshot_of(inputs))
    for sess in result["sessions"]:
        if (sess.get("moves") or 0) >= 3 and not sess.get("locked"):
            result["warnings"].append("{} has been moved {} times: consider splitting it, changing its estimate or "
                                      "locking a time you will keep.".format(sess["title"], sess["moves"]))
    return result


def _accept(plan, proposal, today, reason, inputs, log, accepted_conflicts):
    version = {"id": len(plan["versions"]) + 1, "created": today.isoformat(), "from": proposal["from"],
               "to": proposal["to"], "mode": proposal["mode"], "reason": reason, "because": proposal["changes"],
               "inputs": inputs_revision(inputs), "snapshot": snapshot_of(inputs), "log": log_state(log["records"]),
               "conflicts": [c for c in proposal["conflicts"]], "warnings": proposal["warnings"],
               "accepted_conflicts": bool(accepted_conflicts), "diff": {k: (v if isinstance(v, int) else len(v))
                                                                        for k, v in proposal["diff"].items()},
               "sessions": proposal["sessions"], "edits": []}
    # The first plan stays whole. The revisions between it and the active one keep when each session was, but its reasons
    # only once, in the latest version that lists it: with a revision a day, the file would grow without end.
    listed = {s["id"] for s in version["sessions"]}
    for older in plan["versions"][1:]:
        older["sessions"] = [{k: v for k, v in s.items() if k in SESSION_CORE} if s["id"] in listed else s for s in older["sessions"]]
    plan["versions"].append(version)
    plan["active"] = version["id"]
    return version


def plan(vault=None, yes=False, start=None, full=False, reason=None, allow_conflicts=False, expected=None, today=None, now=None):
    """Generate the study plan from `start` (default today) and preview it; with yes, accept it as a new version."""
    today, now = _clock(today, now)
    ws = Workspace(vault)
    with vault_lock(ws.root):
        inputs, plan_data, log = _start(ws, expected, today)
        if not any(s["auto"] and not s["archived"] for s in inputs["subjects"]):
            raise ValidationError("No subject takes part in automatic planning: add one, or set \"auto\": true on a "
                                  "subject.")
        if not any(inputs["availability"].values()) and not inputs["exceptions"]:
            raise ValidationError("No study availability yet: set it first (change action \"availability\").")
        version = active_version(plan_data)
        active_from = date.fromisoformat(version["from"]) if version else today
        start = as_date(start, "from") or max(today, active_from)
        if version is not None and start < active_from:
            raise ValidationError("A revision cannot start before the active version ({}).".format(version["from"]))
        done = latest_records(log)
        between = [s for _, s in visible_sessions(plan_data, log) if today.isoformat() <= s["date"] < start.isoformat() and s["id"] not in done]
        if between:
            raise ValidationError("{} session{} of the active plan {} between today and {}, and a plan from then on would repeat that work. "
                                  "Revise from today (without --from); to keep a session where it is, lock it; to keep days free, add an "
                                  "exception.".format(len(between), *(("", "is") if len(between) == 1 else ("s", "are")), start.isoformat()))
        proposal = _propose(inputs, plan_data, log, start, today, "full" if full else "repair", now)
        result = {"ok": True, "vault": str(ws.root), "applied": False, "from": proposal["from"], "to": proposal["to"],
                  "mode": proposal["mode"], "feasible": proposal["feasible"], "conflicts": proposal["conflicts"],
                  "warnings": proposal["warnings"], "summary": proposal["summary"], "diff": proposal["diff"],
                  "because": proposal["changes"], "sessions": proposal["sessions"],
                  "subject_names": {s["id"]: s["name"] for s in ws.inputs["subjects"]}, "factors": proposal["factors"],
                  "removed": [{k: s[k] for k in ("id", "subject", "title", "date", "start")} for s in (version or {}).get("sessions", ())
                              if s["id"] in proposal["diff"]["removed"]],
                  "version": (version["id"] + 1) if version else 1, "revision": ws.revision()}
        unchanged = (version is not None and not proposal["diff"]["moved"] and not proposal["diff"]["added"]
                     and not proposal["diff"]["removed"] and not replan_reasons(ws, today))
        if unchanged:
            result.update(status="unchanged", next="The active plan is already up to date.")
            return result
        if not proposal["feasible"] and not allow_conflicts:
            result.update(ok=yes is False, status="conflicts",
                          next="Some required work does not fit. Discuss the options with the user; accept anyway "
                               "only with --allow-conflicts (the conflicts are kept with the version).")
            if yes:
                return result
        if not yes:
            result.setdefault("status", "planned")
            result.setdefault("next", "Show the user this plan; accept it with --yes (same options).")
            return result
        _accept(plan_data, proposal, today, reason or ("initial plan" if version is None else "revision"), inputs, log,
                allow_conflicts and not proposal["feasible"])
        summary = "plan version {}: {} kept, {} moved, {} new, {} removed".format(
            plan_data["active"], proposal["diff"]["kept"], *(len(proposal["diff"][k]) for k in ("moved", "added", "removed")))
        result["transaction"], result["agenda"] = _write(ws, inputs, plan_data, log, today, summary=summary)
        result.update(applied=True, status="accepted", version=plan_data["active"],
                      revision=revision_of(inputs, plan_data, log))
    return result
