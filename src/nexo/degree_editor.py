"""The plan editor of the degree graph: one change at a time on a draft, applied as a new plan version."""

import hashlib
import json
import re
from datetime import date

from .degree import (
    MAX_FILE_BYTES, PLANS, Workspace, canonical_plan, editable_draft, migrate, read_document, read_state, revision,
    write_progress)
from .degree_plan import ID, LEVELS, MAX_SUBJECTS, PLAN_ID, SCHEMA, fold, normalize_plan
from .degree_record import resolve_subject
from .errors import ConflictError, ValidationError
from .paths import checked_target
from .records import dump_json
from .transaction import apply_transaction, recover_unfinished, vault_lock
from .vault import validate_vault

EDIT_ACTIONS = ("create", "revise", "meta", "subject", "every", "remove", "link", "unlink", "reset", "apply")
EVERY_FIELDS = ("promotion", "final_exam", "free_exam")
META_FIELDS = ("degree", "institution", "version", "duration_years", "terms_per_year", "credit_unit", "notes")
SUBJECT_FIELDS = ("code", "name", "year", "term", "credits", "hours", "kind", "group", "promotion", "final_exam",
                  "free_exam", "requires", "notes")
_REVISION = re.compile(r"-r(\d+)$")


def _slug(text):
    return re.sub(r"\s+", "-", fold(text))[:60].strip("-") or "plan"


def _load_draft(ws, pid):
    if type(pid) is not str or not PLAN_ID.match(pid):
        raise ValidationError("Say which draft plan to edit.")
    relative = ws.rel(PLANS, pid + ".json")
    path = checked_target(ws.root, relative)
    if not path.exists():
        raise ValidationError("No plan {}.".format(pid))
    raw, data = read_document(path, relative)
    plan, errors, _ = normalize_plan(raw, structure_only=True)
    if errors:
        raise ValidationError("Plan {} has errors the editor cannot fix ({}); ask your agent to correct the file.".format(
            pid, "; ".join(errors[:3])))
    if plan["status"] != "draft":
        raise ValidationError("Plan {} is confirmed and never changes; edit a revision of it instead.".format(pid))
    return plan, data, relative


def _check_subject(plan, subject):
    """A subject validated alone (fields, groups, requirement syntax); raises with what is wrong."""
    doc = {"schema": SCHEMA, "id": "check", "degree": "check", "groups": plan["groups"],
           "conditions": plan["conditions"], "subjects": [subject]}
    checked, errors, _ = normalize_plan(doc, structure_only=True)
    if errors:
        raise ValidationError("; ".join(e.replace("subjects[0]", "the subject") for e in errors))
    return checked["subjects"][0]


def _add_ref(req, node):
    if req is None:
        return node
    items = list(req["all"]) if "all" in req else [req]
    if node in items:
        raise ValidationError("That requirement is already there.")
    return {"all": items + [node]}


def _strip_ref(req, sid, level=None):
    """req without its references to sid (only those at level when given); None when nothing is left."""
    if req is None:
        return None
    if "all" in req or "any" in req:
        key = "all" if "all" in req else "any"
        items = [r for r in (_strip_ref(item, sid, level) for item in req[key]) if r is not None]
        if not items:
            return None
        return items[0] if len(items) == 1 else {key: items}
    if "subject" in req:
        return None if req["subject"] == sid and level in (None, req["level"]) else req
    if "count" in req and req.get("from") and sid in req["from"] and level in (None, req["level"]):
        pool = [item for item in req["from"] if item != sid]
        return dict(req, **{"from": pool, "count": min(req["count"], len(pool))}) if pool else None
    return req


def _history_of(ws, progress, sid):
    """Events that count for sid of the active plan (none without an active plan)."""
    active = progress["active_plan"]
    if not active:
        return []
    return [e["id"] for i, e in enumerate(progress["events"])
            if not e.get("void") and resolve_subject(progress, e, active, i) == sid]


# One function per editor action: each receives the draft and returns it changed.
def _edit_meta(ws, progress, plan, op, result):
    doc = dict(plan)
    for key in META_FIELDS:
        if key in op:
            doc[key] = op[key] if op[key] != "" else None
    checked, errors, _ = normalize_plan(doc, structure_only=True)
    if errors:
        raise ValidationError("; ".join(errors))
    return checked


def _edit_subject(ws, progress, plan, op, result):
    by_id = {x["id"]: x for x in plan["subjects"]}
    raw = op.get("subject")
    if not isinstance(raw, dict):
        raise ValidationError("Give the subject's fields.")
    sid = raw.get("id")
    current = by_id.get(sid)
    if current and op.get("new"):
        raise ValidationError("There is already a subject {} ({}); use another code.".format(sid, current["name"]))
    merged = dict(current or {}, **{k: v for k, v in raw.items() if k in SUBJECT_FIELDS or k == "id"})
    group = merged.get("group")
    if group and group not in {g["id"] for g in plan["groups"]}:
        if type(group) is not str or not ID.match(group):
            raise ValidationError("A group id uses letters, digits, '.', '_' or '-'.")
        plan["groups"].append({"id": group, "name": group, "min_subjects": None, "min_credits": None,
                               "source": ""})
        result["warnings"].append("new elective group {}: set how many subjects or credits it needs".format(group))
    subject = _check_subject(plan, merged)
    if current:
        plan["subjects"][plan["subjects"].index(current)] = subject
    else:
        if len(plan["subjects"]) >= MAX_SUBJECTS:
            raise ValidationError("A plan has at most {} subjects.".format(MAX_SUBJECTS))
        plan["subjects"].append(subject)
    result["subject"] = subject
    return plan


def _edit_every(ws, progress, plan, op, result):
    by_id = {x["id"]: x for x in plan["subjects"]}
    fields = {k: op[k] for k in EVERY_FIELDS if k in op}
    if not fields:
        raise ValidationError("Say which of {} to set.".format(", ".join(EVERY_FIELDS)))
    if any(v is not None and type(v) is not bool for v in fields.values()):
        raise ValidationError("promotion, final_exam and free_exam are true, false or null.")
    ids = op.get("subjects")
    if ids is None:
        ids = [x["id"] for x in plan["subjects"]]
    if not isinstance(ids, list) or any(i not in by_id for i in ids):
        raise ValidationError("subjects must list ids of {}.".format(plan["id"]))
    changed = 0
    for sid in ids:
        current = by_id[sid]
        subject = _check_subject(plan, dict(current, **fields))
        if subject != current:
            changed += 1
        plan["subjects"][plan["subjects"].index(current)] = subject
    result["changed"] = changed
    return plan


def _edit_remove(ws, progress, plan, op, result):
    by_id = {x["id"]: x for x in plan["subjects"]}
    warnings = result["warnings"]
    sid = op.get("subject")
    if sid not in by_id:
        raise ValidationError("{} is not a subject of {}.".format(sid, plan["id"]))
    plan["subjects"].remove(by_id[sid])
    for other in plan["subjects"]:
        for which in ("enroll", "final"):
            before = other["requires"][which]
            other["requires"][which] = _strip_ref(before, sid)
            if before != other["requires"][which]:
                warnings.append("{} no longer requires {} ({})".format(other["id"], sid, which))
    history = _history_of(ws, progress, sid)
    if history:
        warnings.append("{} has {} record(s); once applied they stay in your history, outside the plan".format(
            sid, len(history)))
    return plan


def _edit_link(ws, progress, plan, op, result):
    by_id = {x["id"]: x for x in plan["subjects"]}
    sid, ref = op.get("subject"), op.get("requires")
    which, level = op.get("which", "enroll"), op.get("level", "course")
    if sid not in by_id or ref not in by_id:
        raise ValidationError("Both subjects must be in {}.".format(plan["id"]))
    if which not in ("enroll", "final") or level not in LEVELS:
        raise ValidationError("which is enroll or final; level is course or passed.")
    if sid == ref:
        raise ValidationError("A subject cannot require itself.")
    req = by_id[sid]["requires"][which]
    if op["action"] == "link":
        by_id[sid]["requires"][which] = _add_ref(req, {"subject": ref, "level": level})
    else:
        stripped = _strip_ref(req, ref, level)
        if stripped == req:
            raise ValidationError("{} does not have that requirement.".format(sid))
        by_id[sid]["requires"][which] = stripped
    return plan


def _edit_reset(ws, progress, plan, op, result):
    base_id = plan["supersedes"]
    if not base_id or base_id not in ws.plan_ids():
        raise ValidationError("{} does not revise another plan.".format(plan["id"]))
    base, errors, _, _ = ws.plan(base_id)
    if errors:
        raise ValidationError("Plan {} has errors.".format(base_id))
    return dict(base, id=plan["id"], status="draft", confirmed=None, supersedes=base_id,
                imported=plan["imported"])


_EDITS = {"meta": _edit_meta, "subject": _edit_subject, "every": _edit_every, "remove": _edit_remove, "link": _edit_link,
          "unlink": _edit_link, "reset": _edit_reset}


def edit_plan(op, vault=None, yes=False, expected=None, today=None):
    """Change the degree plan from the editor. Without yes, only validates and previews.

    Only drafts change; a confirmed plan is revised as a new draft (`revise`) that `apply` confirms and makes active,
    moving the history to it as `nexo degree use` does. op is a dict with "action":
      create    degree, institution, version, duration_years (no active plan yet)
      revise    (none) a draft copy of the active plan, or the existing one
      meta      plan, any of degree, institution, version, duration_years, terms_per_year, credit_unit, notes
      subject   plan, subject {id, name, year, ...}; replaces the subject with that id or adds it (new: true
                refuses an id already in use)
      every     plan, any of promotion, final_exam, free_exam (true, false or null), optionally subjects (a list
                of ids; default every subject): sets those fields on all of them at once ("every subject can be
                promoted")
      remove    plan, subject
      link      plan, subject, requires, which (enroll|final), level (course|passed)
      unlink    plan, subject, requires, which, level
      reset     plan (a revision): back to the plan it revises
      apply     plan: confirm it and make it the active plan
    expected, when given, is the draft's revision as last read.
    """
    if not isinstance(op, dict) or op.get("action") not in EDIT_ACTIONS:
        raise ValidationError("Unknown plan change; actions: {}.".format(", ".join(EDIT_ACTIONS)))
    for key in ("plan", "subject", "requires", "which", "level"):
        if key in op and op[key] is not None and type(op[key]) is not str and not (key == "subject" and isinstance(op[key], dict)):
            raise ValidationError("{} must be text.".format(key))
    ws = Workspace(vault)
    stamp = (today or date.today()).isoformat()
    action = op["action"]
    with vault_lock(ws.root):
        recover_unfinished(ws.root)
        progress, progress_data = ws.progress()
        result = {"ok": True, "action": action, "applied": False, "vault": str(ws.root), "warnings": []}
        if action in ("create", "revise"):
            plan, relative, state = _new_draft(ws, progress, op, stamp, result)
            if plan is None:
                return result
        elif action == "apply":
            return _apply_draft(ws, progress, progress_data, op.get("plan"), yes, expected, stamp, result)
        else:
            plan, data, relative = _load_draft(ws, op.get("plan"))
            state = ws.state(relative)
            if state["sha256"] != hashlib.sha256(data).hexdigest() or (expected is not None and expected != revision(data)):
                raise ConflictError("The plan changed since it was read (another window, the agent or an editor); "
                                    "reload and try again.")
            plan = _EDITS[action](ws, progress, plan, op, result)
        full, issues, plan_warnings = normalize_plan(json.loads(dump_json(plan)))
        result.update(plan=plan["id"], issues=issues, plan_warnings=plan_warnings)
        if not yes:
            result["status"] = "planned"
            return result
        content = dump_json(canonical_plan(json.loads(dump_json(plan))))
        result["transaction"] = apply_transaction(ws.root, {relative: content}, "degree",
                                                  validator=lambda: validate_vault(ws.root), expected={relative: state})
        result["applied"], result["status"] = True, "saved"
        result["revision"] = revision(content)
    return result


def _new_draft(ws, progress, op, stamp, result):
    active = progress["active_plan"]
    existing = editable_draft(ws, progress)
    if op["action"] == "revise":
        if not active:
            raise ValidationError("There is no active plan to revise yet.")
        if existing:
            result.update(status="exists", plan=existing)
            return None, None, None
        base, errors, _, _ = ws.plan(active)
        if errors:
            raise ValidationError("The active plan {} has errors.".format(active))
        stem = _REVISION.sub("", active)
        number = int(_REVISION.search(active).group(1)) + 1 if _REVISION.search(active) else 2
        while "{}-r{}".format(stem, number) in ws.plan_ids():
            number += 1
        plan = dict(json.loads(dump_json(base)), id="{}-r{}".format(stem, number), status="draft", confirmed=None,
                    supersedes=active, imported=stamp)
    else:
        if active:
            raise ValidationError("You already follow plan {}; change it with a revision instead.".format(active))
        doc = {"schema": SCHEMA, "status": "draft", "subjects": [], "imported": stamp,
               "sources": [{"title": "Entered by hand in the degree graph"}]}
        for key in META_FIELDS:
            if op.get(key) not in (None, ""):
                doc[key] = op[key]
        base_id = _slug("{} {}".format(op.get("degree") or "", op.get("version") or ""))
        pid, number = base_id, 2
        while pid in ws.plan_ids():
            pid, number = "{}-{}".format(base_id, number), number + 1
        doc["id"] = pid
        plan, errors, _ = normalize_plan(doc, structure_only=True)
        if errors:
            raise ValidationError("; ".join(errors))
    relative = ws.rel(PLANS, plan["id"] + ".json")
    return plan, relative, ws.state(relative)


def _apply_draft(ws, progress, progress_data, pid, yes, expected, stamp, result):
    progress_state = read_state(ws, progress_data)
    plan, data, relative = _load_draft(ws, pid)
    if expected is not None and expected != revision(data):
        raise ConflictError("The plan changed since it was read; reload and try again.")
    full, issues, plan_warnings = normalize_plan(json.loads(data))
    result.update(plan=pid, issues=issues, plan_warnings=plan_warnings)
    if issues:
        result.update(ok=False, status="invalid",
                      next="Fix these issues in the plan first: {}".format("; ".join(issues[:5])))
        return result
    active = progress["active_plan"]
    if active and full["supersedes"] != active:
        raise ValidationError("{} does not revise the active plan {}.".format(pid, active))
    full["status"], full["confirmed"] = "confirmed", stamp
    if active:
        old, errors, _, _ = ws.plan(active)
        if errors:
            raise ValidationError("The active plan {} has errors.".format(active))
        moved = migrate(progress, old, full, {}, date.fromisoformat(stamp), "edited in the degree graph")
        result.update(moved)
        for sid in moved["unmapped_with_history"]:
            result["warnings"].append("{} is no longer in the plan: its records stay in your history, outside the "
                                      "plan".format(sid))
    else:
        progress["active_plan"] = pid
    if not yes:
        result["status"] = "planned"
        return result
    extra = {relative: dump_json(canonical_plan(full), MAX_FILE_BYTES)}
    result["transaction"], result["report"] = write_progress(ws, progress, progress_state, extra,
                                                     {relative: ws.state(relative)})
    result["applied"], result["status"] = True, "active"
    return result
