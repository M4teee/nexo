"""Degree plan, personal roadmap and academic history (`nexo degree`).

The degree folder of a vault (``degree`` in ``.nexo/config.toml``, ``25-Courses/Degree`` by default on standard vaults) holds:

- ``Plans/<plan-id>.json``: official curriculum versions. A plan is imported as a ``draft`` the user reviews and
  corrects, then ``confirmed``; a confirmed plan is never rewritten (a corrected or newer curriculum is a new plan).
- ``Progress.json``: the student's own data, kept apart from every plan: the active plan, personal planning per
  subject, conditions met, subjects outside the plan, plan migrations, and the academic history as a list of
  events (course attempts, final exams, equivalences). Events are never deleted: a correction amends an event and
  keeps the previous values, a mistake is voided with a reason.
- ``Roadmap.md``: a generated summary readable in Obsidian or any editor; Nexo leaves it alone once edited by hand.

The format and checks of a plan are in ``degree_plan``, the evaluation of the history in ``degree_record`` and the plan
editor in ``degree_editor``; this module reads and writes the vault. Nothing here reads the network or runs a model;
extracting a plan from a PDF or a web page is the agent's work under the ``nexo-degree`` skill.
"""

import hashlib
import json
import re
from datetime import date
from pathlib import Path

from .config import is_custom
from .degree_plan import (
    ID, PLAN_ID, clean_date, clean_number, clean_text, describe_requirement, fold, natural_key, normalize_plan,
    plan_from_table, plan_summary, starts_in, term_label, year_key, year_label, year_order)
from .degree_record import (
    Evaluation, PLANNING, check_event, clean_event, describe_missing, empty_progress, evaluate, event_order,
    normalize_progress, resolve_subject)
from .errors import ConflictError, ValidationError
from .extensions import resolve_vault
from .osfiles import is_link
from .paths import checked_target, safe_relative
from .records import differences, dump_json, generated_note, note_untouched, read_json, summary_of
from .transaction import apply_transaction, file_state, naming_the_previous_version, recover_unfinished, vault_lock
from .vault import CONFIG_PATH, config_bytes, validate_vault

DEFAULT_FOLDER = "25-Courses/Degree"
PLANS = "Plans"
PROGRESS = "Progress.json"
REPORT = "Roadmap.md"
README = "README.md"
MAX_FILE_BYTES = 8 * 1024 * 1024
EDITABLE = ("outcome", "grade", "period", "date", "free", "source", "note")


# ---------------------------------------------------------------- vault files

def read_document(path, relative):
    return read_json(path, relative, MAX_FILE_BYTES)


def read_plan_file(path):
    """A plan document from any path (the draft an agent wrote); JSON only."""
    path = Path(path).expanduser()
    if path.suffix.lower() in (".csv", ".tsv"):
        raise ValidationError("Convert tables first: `nexo degree convert {} --id ... --degree ...`.".format(path.name))
    raw, _ = read_document(path, str(path))
    return raw


class Workspace:
    """A vault's degree folder, loaded under the vault lock or for reading."""

    def __init__(self, vault, *, required=True):
        self.root = resolve_vault(vault)
        self.config = validate_vault(self.root)["config"]
        self.folder = self.config.get("degree")
        if self.folder is None and required:
            raise ValidationError("The degree roadmap is not set up in this vault; run `nexo degree init` first.")

    def rel(self, *parts):
        return "/".join((self.folder,) + parts)

    def plan_ids(self):
        if self.folder is None:
            return []
        directory = checked_target(self.root, self.rel(PLANS))
        if not directory.is_dir():
            return []
        return sorted(p.stem for p in directory.iterdir() if p.suffix == ".json" and PLAN_ID.match(p.stem)
                      and not is_link(p))

    def plan(self, plan_id):
        if type(plan_id) is not str or not PLAN_ID.match(plan_id):
            raise ValidationError("Not a plan id: {!r}".format(plan_id))
        relative = self.rel(PLANS, plan_id + ".json")
        path = checked_target(self.root, relative)
        if not path.exists():
            raise ValidationError("No plan {} in {}; available: {}".format(plan_id, self.rel(PLANS), ", ".join(self.plan_ids()) or "none"))
        raw, data = read_document(path, relative)
        plan, errors, warnings = normalize_plan(raw)
        if plan and plan["id"] != plan_id:
            errors.append("the plan's id {} does not match its file name".format(plan["id"]))
        return plan, errors, warnings, data

    def progress(self):
        relative = self.rel(PROGRESS)
        path = checked_target(self.root, relative)
        if not path.exists():
            return empty_progress(), None
        with naming_the_previous_version(self.root, relative):
            raw, data = read_document(path, relative)
            return normalize_progress(raw), data

    def state(self, relative):
        return file_state(self.root, relative)


def revision(data):
    return hashlib.sha256(data or b"").hexdigest()[:16]


# ---------------------------------------------------------------- commands

README_TEXT = """# Degree roadmap

This folder holds your degree plan and your academic history, kept by Nexo (`nexo degree`).

- `Plans/` — official curriculum versions, one JSON file each. A confirmed plan is never rewritten: a newer or
  corrected curriculum is imported as a new plan, and your history moves to it with `nexo degree use`.
- `Progress.json` — your own data: which plan you follow, what you planned, every course attempt, final exam and
  equivalence (failed ones too), conditions met and subjects taken outside the plan. Nothing in it is ever deleted:
  corrections keep the previous values and mistakes are voided with a reason.
- `Roadmap.md` — a summary Nexo regenerates after each change. If you edit it by hand, Nexo stops updating it.
- `Sources/` — put the official plan documents here so the plan can always be checked against them.

Ask your agent ("import my degree plan", "I passed the Calculus I final with a 7", "what can I enroll in next
semester?") or open the interactive graph with `nexo degree open`. Back up this folder with the rest of your vault.
"""


def init(vault=None, folder=None, yes=False):
    """Create the degree folder and record it as `degree` in the vault configuration."""
    root = resolve_vault(vault)
    with vault_lock(root):
        recover_unfinished(root)
        config = validate_vault(root)["config"]
        current = config.get("degree")
        if folder is not None:
            folder = safe_relative(str(folder).strip().strip("/")).as_posix()
        if current and folder and folder != current:
            raise ConflictError("The degree roadmap is already set up in {}; move it by hand and edit `degree` in "
                                ".nexo/config.toml.".format(current))
        chosen = folder or current or (None if is_custom(config) else DEFAULT_FOLDER)
        if chosen is None:
            raise ValidationError("This vault keeps its own layout: choose a folder with --folder.")
        new_config = dict(config, degree=chosen)
        from .config import validate_vault_config
        validate_vault_config(new_config)
        target = checked_target(root, chosen)
        if target.exists() and not target.is_dir():
            raise ValidationError("Not a folder: {}".format(chosen))
        changes, expected, kept = {}, {}, []
        wanted = {README: README_TEXT.encode("utf-8"), PROGRESS: dump_json(empty_progress()),
                  PLANS + "/.keep": b"", "Sources/.keep": b""}
        for name, data in wanted.items():
            relative = "{}/{}".format(chosen, name)
            if name.endswith("/.keep"):
                folder_rel = relative.rsplit("/", 1)[0]
                if checked_target(root, folder_rel).is_dir():
                    kept.append(folder_rel)
                    continue
            elif checked_target(root, relative).exists():
                kept.append(relative)
                continue
            changes[relative] = data
            expected[relative] = {"exists": False, "sha256": None, "mode": None}
        if current != chosen:
            changes[CONFIG_PATH] = config_bytes(new_config, version=config["product_version"])
            expected[CONFIG_PATH] = file_state(root, CONFIG_PATH)
        result = {"ok": True, "vault": str(root), "folder": chosen, "create": sorted(p for p in changes if p != CONFIG_PATH),
                  "keep": kept, "config": CONFIG_PATH in changes, "applied": False, "transaction": None}
        if not changes:
            result["status"] = "already_set_up"
            return result
        if not yes:
            result["status"] = "planned"
            result["next"] = "Review this plan with the user, then run the same command with --yes."
            return result
        result["transaction"] = apply_transaction(root, changes, "degree", validator=lambda: validate_vault(root),
                                                  expected=expected)
        result["applied"], result["status"] = True, "set_up"
    return result


def check_file(path):
    """Validate a draft plan file (read-only): errors, warnings, open review items and a summary."""
    plan, errors, warnings = normalize_plan(read_plan_file(path))
    return _check_result(plan, errors, warnings)


def _check_result(plan, errors, warnings):
    result = {"ok": not errors, "errors": errors, "warnings": warnings}
    if plan and plan.get("subjects") is not None and plan.get("id"):
        result["plan"] = plan_summary(plan)
        result["review"] = plan["review"]
        names = {s["id"]: s["name"] for s in plan["subjects"]}
        result["subjects"] = [{"id": s["id"], "name": s["name"], "year": s["year"], "term": s["term"],
                               "credits": s["credits"], "kind": s["kind"], "promotion": s["promotion"],
                               "final_exam": s["final_exam"],
                               "enroll": describe_requirement(s["requires"]["enroll"], names),
                               "final": describe_requirement(s["requires"]["final"], names)} for s in plan["subjects"]]
    return result


def convert(path, output, meta):
    """Turn a CSV/TSV table into a draft plan JSON file (created exclusively) and validate it."""
    source = Path(path).expanduser()
    data = source.read_bytes()
    if len(data) > MAX_FILE_BYTES:
        raise ValidationError("File too large: {}".format(source))
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationError("{} is not UTF-8; export the table as UTF-8 CSV.".format(source)) from exc
    raw = plan_from_table(text, {k: v for k, v in meta.items() if v is not None})
    plan, errors, warnings = normalize_plan(raw)
    result = _check_result(plan, errors, warnings + [r["text"] for r in raw.get("review", [])])
    target = Path(output).expanduser()
    try:
        with target.open("xb") as stream:
            stream.write(dump_json(raw))
    except FileExistsError:
        raise ConflictError("{} already exists; choose another --output.".format(target)) from None
    result.update(output=str(target), next="Review the draft (add sources, review notes, any/credits rules), then "
                                           "`nexo degree import {}`.".format(target))
    return result


def canonical_plan(plan):
    keep = dict(plan)
    for subject in keep["subjects"]:
        for key in ("code", "source", "notes"):
            if not subject.get(key):
                subject.pop(key, None)
    return keep


def import_plan(path, vault=None, yes=False, replace=False, today=None):
    """Store a reviewed draft as Plans/<id>.json (status draft). Confirmed plans are never replaced."""
    raw = read_plan_file(path)
    plan, errors, warnings = normalize_plan(raw)
    result = _check_result(plan, errors, warnings)
    result.update(applied=False, vault=None)
    if errors:
        result["status"] = "invalid"
        result["next"] = "Fix the errors in the draft and check it again with `nexo degree check`."
        return result
    ws = Workspace(vault)
    result["vault"] = str(ws.root)
    relative = ws.rel(PLANS, plan["id"] + ".json")
    with vault_lock(ws.root):
        recover_unfinished(ws.root)
        state = ws.state(relative)
        if state["exists"]:
            current, _, _, _ = ws.plan(plan["id"])
            if current and current["status"] == "confirmed":
                raise ConflictError("Plan {} is confirmed and never rewritten. Import the corrected or newer curriculum "
                                    "with a new id (for example {}-r2) and \"supersedes\": \"{}\", then move to it with "
                                    "`nexo degree use`.".format(plan["id"], plan["id"], plan["id"]))
            if not replace:
                raise ConflictError("A draft {} already exists; add --replace to replace it with this one.".format(plan["id"]))
        plan["status"] = "draft"
        plan["confirmed"] = None
        plan["imported"] = (today or date.today()).isoformat()
        result["path"] = relative
        result["replaces"] = state["exists"]
        if not yes:
            result["status"] = "planned"
            result["next"] = ("Show the user the subjects by year, every requirement and every review item; correct the "
                              "draft with them, then run the same command with --yes. Confirm it afterwards with "
                              "`nexo degree confirm {}`.".format(plan["id"]))
            return result
        result["transaction"] = apply_transaction(ws.root, {relative: dump_json(canonical_plan(plan), MAX_FILE_BYTES)}, "degree",
                                                  validator=lambda: validate_vault(ws.root), expected={relative: state})
        result["applied"], result["status"] = True, "imported"
    return result


def write_progress(ws, progress, progress_state, extra_changes=None, extra_expected=None):
    """Write Progress.json and the generated Roadmap.md in one transaction; returns (transaction, report note)."""
    changes = {ws.rel(PROGRESS): dump_json(progress, MAX_FILE_BYTES)}
    expected = {ws.rel(PROGRESS): progress_state}
    report_note = None
    plan_id = progress.get("active_plan")
    if plan_id:
        plan, errors, _, _ = ws.plan(plan_id)
        if not errors:
            report_rel = ws.rel(REPORT)
            report_state = ws.state(report_rel)
            if report_state["exists"] and not note_untouched(checked_target(ws.root, report_rel), _REPORT_HEAD):
                report_note = "{} was edited by hand, so Nexo left it alone; delete or rename it to get the summary back".format(report_rel)
            else:
                changes[report_rel] = render_report(plan, progress, evaluate(plan, progress)).encode("utf-8")
                expected[report_rel] = report_state
    changes.update(extra_changes or {})
    expected.update(extra_expected or {})
    try:
        before, _ = read_json(checked_target(ws.root, ws.rel(PROGRESS)), ws.rel(PROGRESS), MAX_FILE_BYTES)
    except ValidationError:
        before = {}
    txn = apply_transaction(ws.root, changes, "degree", validator=lambda: validate_vault(ws.root), expected=expected,
                            summary=summary_of(differences(before, progress)), derived=(ws.rel(REPORT),))
    return txn, report_note


# What Nexo writes above the marker of Roadmap.md.
_REPORT_HEAD = r"---\ntype: degree-roadmap\nplan: [^\n]*\n---\n"


def confirm(plan_id, vault=None, yes=False, activate=None, today=None):
    """Mark a reviewed draft as the confirmed official plan; it becomes the active plan when none is active."""
    ws = Workspace(vault)
    with vault_lock(ws.root):
        recover_unfinished(ws.root)
        plan, errors, warnings, _ = ws.plan(plan_id)
        progress, progress_data = ws.progress()
        progress_state = read_state(ws, progress_data)
        result = _check_result(plan, errors, warnings)
        result.update(applied=False, vault=str(ws.root))
        if errors:
            result["status"] = "invalid"
            return result
        if plan["status"] == "confirmed":
            result["status"] = "already_confirmed"
            return result
        current = progress["active_plan"]
        if activate is None:
            activate = current is None
        if activate and current and current != plan_id:
            raise ValidationError("Plan {} is active; move your history to {} with `nexo degree use {}` after "
                                  "confirming it.".format(current, plan_id, plan_id))
        result["activate"] = bool(activate)
        open_items = [r for r in plan["review"] if r["kind"] in ("ambiguity", "missing")]
        result["open_review"] = open_items
        if not yes:
            result["status"] = "planned"
            result["next"] = ("Confirm with the user that subjects, years and requirements match the official source"
                              "{}; then run the same command with --yes.".format(
                                  " and that they accept the open review items" if open_items else ""))
            return result
        plan["status"] = "confirmed"
        plan["confirmed"] = (today or date.today()).isoformat()
        plan_rel = ws.rel(PLANS, plan_id + ".json")
        extra = {plan_rel: dump_json(canonical_plan(plan), MAX_FILE_BYTES)}
        extra_expected = {plan_rel: ws.state(plan_rel)}
        if activate:
            progress["active_plan"] = plan_id
            result["transaction"], result["report"] = write_progress(ws, progress, progress_state, extra, extra_expected)
        else:
            result["transaction"] = apply_transaction(ws.root, extra, "degree", validator=lambda: validate_vault(ws.root),
                                                      expected=extra_expected)
        result["applied"], result["status"] = True, "confirmed"
        result["plan"] = plan_summary(plan)
    return result


def migration_plan(old, new, progress, maps):
    """Map every subject of the old plan to the new one: explicit maps, then same id, then same name."""
    new_ids = {s["id"] for s in new["subjects"]}
    by_name = {}
    for subject in new["subjects"]:
        by_name.setdefault(fold(subject["name"]), []).append(subject["id"])
    mapping, how = {}, {}
    for subject in old["subjects"]:
        sid = subject["id"]
        if sid in maps:
            target = maps[sid]
            if target is not None and target not in new_ids:
                raise ValidationError("--map {}={}: {} is not a subject of {}".format(sid, target, target, new["id"]))
            mapping[sid], how[sid] = target, "given"
        elif sid in new_ids:
            mapping[sid], how[sid] = sid, "same id"
        elif len(by_name.get(fold(subject["name"]), [])) == 1:
            mapping[sid], how[sid] = by_name[fold(subject["name"])][0], "same name"
        else:
            mapping[sid], how[sid] = None, "no equivalent"
    unknown = sorted(set(maps) - {s["id"] for s in old["subjects"]})
    if unknown:
        raise ValidationError("--map names subjects that are not in {}: {}".format(old["id"], ", ".join(unknown)))
    with_history = {resolve_subject(progress, e, old["id"], i) for i, e in enumerate(progress["events"])
                    if not e.get("void")}
    rows = [{"from": sid, "to": mapping[sid], "how": how[sid], "history": sid in with_history} for sid in mapping]
    targets = {}
    for sid, target in mapping.items():
        if target:
            targets.setdefault(target, []).append(sid)
    merged = {t: s for t, s in targets.items() if len(s) > 1}
    return mapping, rows, merged


def _merge_warnings(old, progress, merged):
    """A subject that joins several old ones counts as passed with any of them: the user must confirm that it does."""
    passed, out = Evaluation(old, progress).passed, []
    for target, sources in sorted(merged.items()):
        done = [sid for sid in sources if sid in passed]
        if done and len(done) < len(sources):
            out.append("{} joins {}, and only {} is passed: with this mapping {} counts as passed. If the institution asks for all of "
                       "them, map the passed ones to nothing (--map {}=)".format(
                           target, ", ".join(sources), ", ".join(done), target, done[0]))
    return out


def migrate(progress, old, new, maps, today=None, note=None):
    """Make new the active plan of progress (in memory), recording the migration from old; returns what to report."""
    mapping, rows, merged = migration_plan(old, new, progress, maps)
    result = {"mapping": rows, "merged": merged,
              "unmapped_with_history": [r["from"] for r in rows if r["to"] is None and r["history"]]}
    warnings = _merge_warnings(old, progress, merged)
    if warnings:
        result["merge_warnings"] = warnings
    planning, left = {}, {}
    for sid, entry in progress["subjects"].items():
        target = mapping.get(sid)
        if target is None or target in planning:
            left[sid] = entry          # no single equivalent: kept with the migration, not carried over
        else:
            planning[target] = entry
    progress["subjects"] = planning
    migration = {"from": old["id"], "to": new["id"], "date": (today or date.today()).isoformat(),
                 "map": mapping, "note": note or "", "events": len(progress["events"])}
    if left:
        migration["planning"] = left
        result["planning_left"] = sorted(left)
    progress["migrations"].append(migration)
    progress["active_plan"] = new["id"]
    return result


def use(plan_id, vault=None, maps=None, yes=False, note=None, today=None):
    """Make a confirmed plan the active one, mapping the history of the previous plan onto it (never rewriting it)."""
    ws = Workspace(vault)
    with vault_lock(ws.root):
        recover_unfinished(ws.root)
        new, errors, _, _ = ws.plan(plan_id)
        if errors:
            raise ValidationError("Plan {} has errors: {}".format(plan_id, "; ".join(errors[:5])))
        if new["status"] != "confirmed":
            raise ValidationError("Confirm plan {} first (`nexo degree confirm {}`).".format(plan_id, plan_id))
        progress, data = ws.progress()
        progress_state = read_state(ws, data)
        current = progress["active_plan"]
        result = {"ok": True, "vault": str(ws.root), "from": current, "to": plan_id, "applied": False}
        if current == plan_id:
            result["status"] = "already_active"
            return result
        if current is None:
            progress["active_plan"] = plan_id
            result["mapping"] = []
        else:
            old, old_errors, _, _ = ws.plan(current)
            if old_errors:
                raise ValidationError("The active plan {} has errors; fix it before migrating.".format(current))
            result.update(migrate(progress, old, new, maps or {}, today, note))
        if not yes:
            result["status"] = "planned"
            result["next"] = ("Review the mapping with the user (correct it with --map OLD=NEW or OLD= for no "
                              "equivalent; when one old subject covers several new ones, map it to one and record the "
                              "others as an equivalence); history is never rewritten. Then run the same command with --yes.")
            return result
        result["transaction"], result["report"] = write_progress(ws, progress, progress_state)
        result["applied"], result["status"] = True, "active"
    return result


def read_state(ws, data):
    """The transaction state of Progress.json, checked to be the bytes that were just read."""
    state = ws.state(ws.rel(PROGRESS))
    if state["sha256"] != (hashlib.sha256(data).hexdigest() if data is not None else None):
        raise ConflictError("Your academic data changed while it was being read; try again.")
    return state


def _load_active(ws):
    progress, data = ws.progress()
    if not progress["active_plan"]:
        raise ValidationError("No active plan yet: import a plan, review it with the user and confirm it "
                              "(`nexo degree import`, `nexo degree confirm`).")
    plan, errors, warnings, _ = ws.plan(progress["active_plan"])
    if errors:
        raise ValidationError("The active plan {} has errors: {}".format(progress["active_plan"], "; ".join(errors[:5])))
    return plan, progress, data


def status(vault=None, draft=False, term=None):
    """Everything about the degree (read-only): plans, the active plan, every subject's status and availability.

    draft adds the plan the editor works on (see editable_draft) with its issues and a preview of the status the
    history would have under it. term adds what can be enrolled in that term of the year.
    """
    ws = Workspace(vault, required=False)
    result = {"ok": True, "vault": str(ws.root), "folder": ws.folder, "set_up": ws.folder is not None}
    if ws.folder is None:
        result["next"] = "Set it up with `nexo degree init` (preview), then --yes."
        return result
    plans = []
    for pid in ws.plan_ids():
        plan, errors, warnings, _ = ws.plan(pid)
        entry = plan_summary(plan) if plan and plan.get("id") else {"id": pid}
        entry["errors"] = errors
        plans.append(entry)
    result["plans"] = plans
    progress, data = ws.progress()
    result["active_plan"] = progress["active_plan"]
    result["revision"] = revision(data)
    if draft:
        result["draft"] = draft_preview(ws, progress)
    if not progress["active_plan"]:
        drafts = [entry["id"] for entry in plans if entry.get("status") == "draft"]
        result["next"] = ("Review the draft with the user, then confirm it: `nexo degree confirm {}`.".format(drafts[0]) if drafts
                          else "Import the official plan (`nexo degree import <draft.json>`), review it, then confirm it.")
        return result
    plan, errors, warnings, _ = ws.plan(progress["active_plan"])
    if errors:
        result.update(ok=False, errors=errors)
        return result
    result["plan"] = plan
    result["progress"] = progress
    result.update(evaluate(plan, progress))
    if term is not None:
        begins = {s["id"] for s in plan["subjects"] if starts_in(s, term)}
        result["term"] = term
        result["summary"]["enroll_open"] = [sid for sid in result["summary"]["enroll_open"] if sid in begins]
    return result


def show(subject_id, vault=None):
    ws = Workspace(vault)
    plan, progress, data = _load_active(ws)
    evaluation = evaluate(plan, progress)
    if subject_id not in evaluation["subjects"]:
        extra = next((o for o in evaluation["outside"] if o["subject"] == subject_id), None)
        if extra:
            return {"ok": True, "outside": extra}
        raise ValidationError("{} is not a subject of plan {}.".format(subject_id, plan["id"]))
    subject = next(s for s in plan["subjects"] if s["id"] == subject_id)
    names = {s["id"]: s["name"] for s in plan["subjects"]}
    item = evaluation["subjects"][subject_id]
    history = [e for i, e in enumerate(progress["events"]) if resolve_subject(progress, e, plan["id"], i) == subject_id]
    return {"ok": True, "subject": subject, "status": item, "history": history,
            "requirements": {"enroll": describe_requirement(subject["requires"]["enroll"], names),
                             "final": describe_requirement(subject["requires"]["final"], names)},
            "missing": {"enroll": describe_missing(item["enroll"]["missing"], plan),
                        "final": describe_missing(item["final"]["missing"], plan)}}


def _next_event_id(progress):
    numbers = [int(m.group(1)) for e in progress["events"] for m in [re.match(r"^e(\d+)$", e["id"])] if m]
    return "e{:04d}".format(max(numbers, default=0) + 1)


CHANGE_ACTIONS = ("record", "amend", "void", "schedule", "condition", "extra")


def _check_change_op(op):
    if not isinstance(op, dict) or op.get("action") not in CHANGE_ACTIONS:
        raise ValidationError("Unknown change; actions: {}.".format(", ".join(CHANGE_ACTIONS)))
    for key in ("subject", "event", "reason", "exception", "condition", "planning", "period", "id"):
        if op.get(key) is not None and type(op[key]) is not str:
            raise ValidationError("{} must be text.".format(key))


def _open_event(progress, op):
    """The event to amend or void, and the reason the user gave."""
    target = next((e for e in progress["events"] if e["id"] == op.get("event")), None)
    if target is None:
        raise ValidationError("No event {} in the history.".format(op.get("event")))
    reason = (op.get("reason") or "").strip()
    if not reason or "\n" in reason:
        raise ValidationError("Say why in one line (--reason); it is kept with the record.")
    if target.get("void"):
        raise ValidationError("Event {} is already voided.".format(target["id"]))
    return target, reason


def _record_event(plan, progress, op, today, result):
    exception = (op.get("exception") or "").strip()
    event = {"id": _next_event_id(progress), "subject": op.get("subject"), "plan": plan["id"],
             "kind": op.get("kind"), "outcome": op.get("outcome"), "grade": op.get("grade"),
             "period": op.get("period"), "date": op.get("date"), "free": op.get("free", False),
             "source": op.get("source"), "note": op.get("note"), "exception": exception}
    problems = []
    event = clean_event(event, problems)
    event["recorded"] = today
    event["revisions"] = []
    if problems:
        raise ValidationError("; ".join(problems))
    known = [s["id"] for s in plan["subjects"]] + [e["id"] for e in progress["extra"]]
    if event["subject"] not in known:
        close = next((sid for sid in known if sid.casefold() == str(event["subject"]).casefold()), None)
        if close:
            raise ValidationError("{} is not a subject of plan {}; did you mean {}?".format(event["subject"], plan["id"], close))
        raise ValidationError("{} is not a subject of plan {}; add it with `nexo degree extra` if it is "
                              "outside the plan.".format(event["subject"], plan["id"]))
    errors, warnings = check_event(plan, progress, event)
    progress["events"].append(event)
    result["event"] = event
    return errors, warnings, exception


def _void_event(plan, progress, op, today, result):
    target, reason = _open_event(progress, op)
    target["void"] = {"reason": reason, "date": today}
    result["event"] = target
    return [], [], ""


def _amend_event(plan, progress, op, today, result):
    target, reason = _open_event(progress, op)
    exception = (op.get("exception") or "").strip()
    changed = {}
    updated = dict(target)
    for key in EDITABLE:
        if key in op and op[key] is not None:
            changed[key] = target.get(key)
            updated[key] = op[key] if not (key in ("grade", "date", "period") and op[key] == "") else None
    if not changed:
        raise ValidationError("Nothing to amend: give a new outcome, grade, period, date, free, source or note.")
    problems = []
    clean = clean_event(dict(updated, exception=exception or target.get("exception")), problems)
    if problems:
        raise ValidationError("; ".join(problems))
    changed = {k: v for k, v in changed.items() if clean.get(k) != v}
    if not changed:
        raise ValidationError("Nothing changes: the event already has those values.")
    if clean["exception"] != (target.get("exception") or ""):
        changed["exception"] = target.get("exception") or ""
    exception = clean["exception"]      # an exception already on the record still covers it
    errors, warnings = check_event(plan, progress, clean, ignore=target["id"])
    if "outcome" in changed:
        position = progress["events"].index(target)
        later = [e["id"] for i, e in enumerate(progress["events"]) if i > position and not e.get("void")
                 and resolve_subject(progress, e, plan["id"], i)
                 == resolve_subject(progress, target, plan["id"], position)]
        if later:
            warnings.append("events recorded after this one for the same subject ({}) may no longer "
                            "hold; review them".format(", ".join(later)))
    for key in ("recorded", "revisions", "void"):
        if key in target:
            clean[key] = target[key]
    clean["revisions"] = list(target.get("revisions") or []) + [
        {"date": today, "reason": reason, "previous": changed}]
    progress["events"][progress["events"].index(target)] = clean
    result["event"] = clean
    return errors, warnings, exception


def _schedule_subject(plan, progress, op, today, result):
    warnings = []
    sid = op.get("subject")
    item = Evaluation(plan, progress)
    if sid not in item.by_id:
        raise ValidationError("{} is not a subject of plan {}.".format(sid, plan["id"]))
    planning = op.get("planning")
    if planning not in PLANNING + (None,):
        raise ValidationError("planning is planned, deferred or none.")
    if planning and item.info[sid]["passed"]:
        raise ValidationError("{} is already passed; there is nothing to plan.".format(sid))
    entry = dict(progress["subjects"].get(sid, {}))
    for key, value in (("planning", planning), ("period", op.get("period"))):
        if value:
            entry[key] = value
        elif key in op or key == "planning":
            entry.pop(key, None)
    if "note" in op:
        if op["note"]:
            entry["note"] = op["note"]
        else:
            entry.pop("note", None)
    problems = []
    clean_text(entry.get("period"), "period", problems, limit=40)
    clean_text(entry.get("note"), "note", problems, limit=4000, multiline=True)
    if problems:
        raise ValidationError("; ".join(problems))
    if entry:
        progress["subjects"][sid] = entry
    else:
        progress["subjects"].pop(sid, None)
    status_now = item.subject(sid)
    if planning == "planned" and not status_now["enroll"]["ok"]:
        warnings.append("{} is still locked: {}".format(sid, describe_missing(status_now["enroll"]["missing"], plan)))
    result["subject"] = sid
    result["planning"] = progress["subjects"].get(sid, {})
    return [], warnings, ""


def _set_condition(plan, progress, op, today, result):
    cid = op.get("condition")
    if cid not in {c["id"] for c in plan["conditions"]}:
        raise ValidationError("{} is not a condition of plan {}.".format(cid, plan["id"]))
    if type(op.get("met")) is not bool:
        raise ValidationError("Say whether the condition is met (true or false).")
    problems = []
    entry = {"met": op["met"], "date": clean_date(op.get("date"), "date", problems),
             "note": clean_text(op.get("note"), "note", problems, limit=2000) or ""}
    if problems:
        raise ValidationError("; ".join(problems))
    progress["conditions"][cid] = entry
    result["condition"] = dict(entry, id=cid)
    return [], [], ""


def _add_extra(plan, progress, op, today, result):
    eid = op.get("id")
    if type(eid) is not str or not ID.match(eid):
        raise ValidationError("An extra subject needs an id (letters, digits, '.', '_', '-').")
    if eid in {s["id"] for s in plan["subjects"]} or eid in {e["id"] for e in progress["extra"]}:
        raise ValidationError("{} already exists.".format(eid))
    problems = []
    entry = {"id": eid, "name": clean_text(op.get("name"), "name", problems, required=True, limit=200),
             "credits": clean_number(op.get("credits"), "credits", problems), "counts": bool(op.get("counts")),
             "institution": clean_text(op.get("institution"), "institution", problems, limit=200) or "",
             "note": clean_text(op.get("note"), "note", problems, limit=2000, multiline=True) or ""}
    if problems:
        raise ValidationError("; ".join(problems))
    progress["extra"].append(entry)
    result["extra"] = entry
    return [], [], ""


_CHANGES = {"record": _record_event, "amend": _amend_event, "void": _void_event, "schedule": _schedule_subject,
            "condition": _set_condition, "extra": _add_extra}


def _apply_change(plan, progress, op, today, result):
    """Apply one change to progress in memory; fills result and returns (errors, warnings, exception)."""
    return _CHANGES[op["action"]](plan, progress, op, today, result)


def effects(plan, before, after, limit=30):
    """What a change means for the degree, in lines: the subjects whose state it changes and the warnings it adds or ends."""
    old, new = evaluate(plan, before), evaluate(plan, after)
    names = {s["id"]: s["name"] for s in plan["subjects"]}
    lines = ["{} {}: {} → {}".format(sid, names.get(sid, ""), old["subjects"][sid]["state"], item["state"])
             for sid, item in new["subjects"].items() if item["state"] != old["subjects"][sid]["state"]]
    lines += ["no longer a warning: " + w for w in old["warnings"] if w not in new["warnings"]]
    lines += ["new warning: " + w for w in new["warnings"] if w not in old["warnings"]]
    return lines[:limit] + (["… and {} more".format(len(lines) - limit)] if len(lines) > limit else [])


def render_change(result):
    """One change as text: what it records, what it means and what happened."""
    what = result.get("event") or result.get("planning") or result.get("condition") or result.get("extra") or {}
    lines = ["{}: {}".format(result["action"], ", ".join("{} {}".format(k, v) for k, v in what.items() if v not in (None, "", [], {})))]
    lines += ["  error: {}".format(e) for e in result["errors"]] + ["  warning: {}".format(w) for w in result["warnings"]]
    lines += ["  " + line for line in result.get("effects", ())]
    lines.append({"applied": "Recorded.", "planned": "Preview: nothing written (add --yes to record it).",
                  "refused": "Nothing was written. " + result.get("next", "")}[result["status"]])
    return "\n".join(lines + ([result["report"]] if result.get("report") else []))


def change(op, vault=None, yes=False, expected=None, today=None):
    """Apply one change to the student's data. Without yes, only validates and previews.

    op is a dict with "action":
      record     subject, kind (course|final|equivalence), outcome, grade, period, date, free, source, note, exception
      amend      event, reason, and any of outcome, grade, period, date, free, source, note; exception
      void       event, reason
      schedule   subject, planning (planned|deferred|null), period, note
      condition  condition, met (bool), date, note
      extra      id, name, credits, counts, institution, note
    expected, when given, is the revision the caller last read; a different one means someone else changed the data.
    """
    _check_change_op(op)
    ws = Workspace(vault)
    today = (today or date.today()).isoformat()
    with vault_lock(ws.root):
        recover_unfinished(ws.root)
        plan, progress, data = _load_active(ws)
        before = json.loads(dump_json(progress))
        progress_state = read_state(ws, data)
        if expected is not None and expected != revision(data):
            raise ConflictError("Your academic data changed since it was read (another window, the agent or an editor); "
                                "reload and try again.")
        result = {"ok": True, "action": op["action"], "applied": False, "vault": str(ws.root)}
        errors, warnings, exception = _apply_change(plan, progress, op, today, result)
        result["errors"], result["warnings"] = errors, warnings
        if errors and not exception:
            result.update(ok=False, status="refused",
                          next="These look like mistakes. If this really happened (an academic exception, an "
                               "equivalence, an old record), repeat with an exception that explains it.")
            return result
        if errors:
            result["exception"] = exception
        try:
            normalize_progress(json.loads(dump_json(progress)))
        except ValidationError as exc:
            raise ValidationError("The change would leave Progress.json invalid: {}".format(exc)) from exc
        result["effects"] = effects(plan, before, progress)
        if not yes:
            result["status"] = "planned"
            return result
        result["transaction"], result["report"] = write_progress(ws, progress, progress_state)
        result["applied"], result["status"] = True, "applied"
        result["revision"] = revision(dump_json(progress))
    return result


MAX_BATCH = 500


def change_batch(ops, vault=None, yes=False, expected=None, today=None):
    """Apply many changes at once (an academic transcript, a term's results), in order, all or nothing.

    ops is a list of the changes `change` takes. Each one is checked against the history as it stands after the
    previous ones, so a transcript can be loaded oldest first exactly as it happened. Without yes, only previews:
    every change with its errors and warnings. Nothing is written if any change is invalid, or has errors without
    an exception that explains it; otherwise everything is written in one transaction.
    """
    if not isinstance(ops, list) or not ops:
        raise ValidationError("Give a non-empty JSON list of changes.")
    if len(ops) > MAX_BATCH:
        raise ValidationError("At most {} changes at once; split the list.".format(MAX_BATCH))
    ws = Workspace(vault)
    today = (today or date.today()).isoformat()
    with vault_lock(ws.root):
        recover_unfinished(ws.root)
        plan, progress, data = _load_active(ws)
        before = json.loads(dump_json(progress))
        progress_state = read_state(ws, data)
        if expected is not None and expected != revision(data):
            raise ConflictError("Your academic data changed since it was read (another window, the agent or an editor); "
                                "reload and try again.")
        items, blocked = [], 0
        for index, op in enumerate(ops):
            item = {"index": index, "action": op.get("action") if isinstance(op, dict) else None}
            try:
                _check_change_op(op)
                errors, warnings, exception = _apply_change(plan, progress, op, today, item)
            except ValidationError as exc:
                item.update(ok=False, errors=[str(exc)], warnings=[])
                blocked += 1
            else:
                item.update(ok=not errors or bool(exception), errors=errors, warnings=warnings)
                if errors and exception:
                    item["exception"] = exception
                blocked += 0 if item["ok"] else 1
            item.pop("applied", None)
            item.pop("vault", None)
            items.append(item)
        result = {"ok": not blocked, "action": "batch", "applied": False, "vault": str(ws.root), "changes": items,
                  "count": len(items), "refused": blocked,
                  "warnings": ["change {}: {}".format(i["index"] + 1, w) for i in items for w in i["warnings"]],
                  "errors": ["change {}: {}".format(i["index"] + 1, e) for i in items if not i["ok"] for e in i["errors"]]}
        if blocked:
            result.update(status="refused",
                          next="Nothing was written. Fix the changes with errors, or add an exception to those that "
                               "really happened that way, and run the whole list again.")
            return result
        try:
            normalize_progress(json.loads(dump_json(progress)))
        except ValidationError as exc:
            raise ValidationError("The changes would leave Progress.json invalid: {}".format(exc)) from exc
        result["effects"] = effects(plan, before, progress)
        if not yes:
            result["status"] = "planned"
            return result
        result["transaction"], result["report"] = write_progress(ws, progress, progress_state)
        result["applied"], result["status"] = True, "applied"
        result["revision"] = revision(dump_json(progress))
    return result


def render_batch(result):
    """A batch result as text: one line per change, its problems under it, and what happened."""
    lines = []
    for item in result["changes"]:
        op = item.get("event") or {}
        what = " ".join(str(v) for v in (op.get("subject") or item.get("subject"), op.get("kind"), op.get("outcome"),
                                         op.get("grade"), op.get("date")) if v not in (None, ""))
        lines.append("{} {:>3}. {} {}".format("ok" if item["ok"] else "!!", item["index"] + 1, item["action"] or "?", what).rstrip())
        lines += ["        error: {}".format(e) for e in item["errors"]]
        lines += ["        warning: {}".format(w) for w in item["warnings"]]
    if result.get("effects"):
        lines += ["", "What it means:"] + ["  " + line for line in result["effects"]]
    status = {"applied": "Recorded {} changes.", "planned": "Preview of {} changes; nothing written (add --yes to record them).",
              "refused": "Nothing was written: {} change(s) have errors."}[result["status"]]
    lines += ["", status.format(result["refused"] if result["status"] == "refused" else result["count"])]
    if result.get("report"):
        lines.append(result["report"])
    return "\n".join(lines)


def editable_draft(ws, progress):
    """The draft the editor works on: the newest one revising the active plan or, with no active plan, the newest
    draft. None when there is none (the editor then offers to create or revise one)."""
    active, found = progress["active_plan"], []
    for pid in ws.plan_ids():
        plan, errors, _, _ = ws.plan(pid)
        if not plan or plan.get("status") != "draft" or plan.get("id") != pid:
            continue
        if (active and plan.get("supersedes") == active) or not active:
            found.append((plan.get("imported") or "", natural_key(pid), pid))
    return max(found)[2] if found else None


def _projected(ws, progress, draft):
    """A copy of progress as it would be after applying draft (history moved to it the way `use` would)."""
    projected = json.loads(dump_json(progress))
    active = projected["active_plan"]
    if active and active != draft["id"]:
        old, errors, _, _ = ws.plan(active)
        if not errors:
            migrate(projected, old, draft, {})
            return projected
    projected["active_plan"] = draft["id"]
    return projected


def draft_preview(ws, progress):
    pid = editable_draft(ws, progress)
    if pid is None:
        return None
    plan, errors, warnings, data = ws.plan(pid)
    out = {"id": pid, "plan": plan, "issues": errors, "warnings": warnings, "revision": revision(data)}
    structural = normalize_plan(json.loads(data), structure_only=True)[1]
    out["editable"] = not structural
    if not structural and plan["subjects"]:
        out.update(evaluate(plan, _projected(ws, progress, plan)))
        out["warnings"] = warnings + out.pop("warnings")
    return out


# ---------------------------------------------------------------- report

_STATE_LABEL = {"passed": "passed", "course-approved": "course approved, final pending", "in-progress": "in progress",
                "failed": "failed, to retake", "available": "available", "locked": "locked"}


def _cell(text):
    return str(text if text is not None else "").replace("|", "\\|").replace("\n", " ")


def render_report(plan, progress, evaluation):
    s = evaluation["summary"]
    lines = ["# Degree roadmap", "",
             "**{}** — {}{}".format(_cell(plan["degree"]), _cell(plan["institution"]) or "institution not recorded",
                                    ", plan {}".format(_cell(plan["version"])) if plan["version"] else ""), "",
             "- Mandatory subjects passed: {} of {}".format(s["mandatory_passed"], s["mandatory"]),
             "- {}: {:g} of {:g}".format(plan["credit_unit"].capitalize(), s["credits"], s["credits_total"])
             if s["credits_total"] else "- Credits: not in the plan",
             "- Available to enroll: {}".format(", ".join(s["enroll_open"]) or "none"),
             "- Final exams available: {}".format(", ".join(s["final_open"]) or "none"),
             "- In progress: {}".format(", ".join(s["in_progress"]) or "none"), ""]
    for group in s["groups"]:
        lines.insert(-1, "- {}: {} passed{}".format(group["name"], group["passed"], " (requirement met)" if group["ok"] else ""))
    for condition in s["conditions"]:
        lines.insert(-1, "- Condition — {}: {}".format(condition["text"], "met" if condition["met"] else "pending"))
    if evaluation["warnings"]:
        lines += ["> [!warning] To check"] + ["> - {}".format(_cell(w)) for w in evaluation["warnings"]] + [""]
    by_year = {}
    for subject in plan["subjects"]:
        by_year.setdefault(year_key(subject["year"]), []).append(subject)
    for key in sorted(by_year, key=year_order):
        lines += ["## {}".format(year_label(by_year[key][0]["year"])), "",
                  "| Subject | Status | Grade | Enroll | Final | Plan |", "|---|---|---|---|---|---|"]
        for subject in by_year[key]:
            item = evaluation["subjects"][subject["id"]]
            enroll = "—" if item["academic"]["course_approved"] or item["state"] == "in-progress" else (
                "open" if item["enroll"]["ok"] else "locked")
            final = "—" if not item["final"]["needed"] else ("open" if item["final"]["ok"] else "locked")
            plan_cell = "{}{}".format(item["planning"] or "", " " + item["period"] if item["period"] else "")
            lines.append("| {} {} | {} | {} | {} | {} | {} |".format(
                _cell(subject["id"]), _cell(subject["name"]), _STATE_LABEL[item["state"]],
                _cell(item["academic"]["grade"]), enroll, final, _cell(plan_cell.strip())))
        lines.append("")
    lines += ["## History", ""]
    names = {s["id"]: s["name"] for s in plan["subjects"]}
    names.update({e["id"]: e["name"] for e in progress["extra"]})
    events = sorted(progress["events"], key=lambda e: (event_order(e), e["id"]))
    if not events:
        lines.append("No records yet.")
    for event in events:
        parts = [event.get("date") or event.get("period") or "undated", _cell(event["subject"]),
                 _cell(names.get(event["subject"], "")), event["kind"], event["outcome"]]
        if event.get("grade") is not None:
            parts.append("grade {}".format(event["grade"]))
        if event.get("free"):
            parts.append("free exam")
        if event.get("plan") and event["plan"] != plan["id"]:
            parts.append("plan {}".format(event["plan"]))
        text = " · ".join(str(p) for p in parts if p != "")
        if event.get("void"):
            text = "~~{}~~ (voided: {})".format(text, _cell(event["void"]["reason"]))
        if event.get("exception"):
            text += " — exception: {}".format(_cell(event["exception"]))
        lines.append("- `{}` {}".format(event["id"], text))
    lines.append("")
    return generated_note("\n".join(lines), "---\ntype: degree-roadmap\nplan: {}\n---\n".format(plan["id"]))


def render_status(result):
    """Plain-text status for people at a terminal; agents read --json."""
    if not result.get("set_up"):
        return "Degree roadmap: not set up. Run `nexo degree init` to preview it."
    lines = ["Degree folder: {}".format(result["folder"])]
    for plan in result.get("plans", []):
        lines.append("  plan {} ({}){}{}".format(plan["id"], plan.get("status", "?"),
                                                 " — active" if plan["id"] == result.get("active_plan") else "",
                                                 " — {} error(s)".format(len(plan["errors"])) if plan.get("errors") else ""))
    if "summary" not in result:
        if result.get("next"):
            lines.append(result["next"])
        return "\n".join(lines + ["; ".join(result.get("errors", []))]).strip()
    s, plan = result["summary"], result["plan"]
    lines += ["", " — ".join(filter(None, (plan["degree"], plan["institution"]))),
              "Mandatory subjects passed: {} of {}".format(s["mandatory_passed"], s["mandatory"])]
    if s["credits_total"]:
        lines.append("{}: {:g} of {:g}".format(plan["credit_unit"].capitalize(), s["credits"], s["credits_total"]))
    names = {x["id"]: x["name"] for x in plan["subjects"]}
    when = {x["id"]: " ({})".format(term_label(x["term"])) if x["term"] else "" for x in plan["subjects"]}
    chosen = result.get("term")
    enroll = ("Can enroll in term {}".format(chosen) if chosen else "Can enroll", s["enroll_open"])
    for label, ids in (("In progress", s["in_progress"]), enroll, ("Can take the final", s["final_open"])):
        lines.append("{}: {}".format(label, ", ".join("{} {}{}".format(i, names[i], when[i] if label == "Can enroll" else "")
                                                      for i in ids) or "none"))
    average = s["average"]
    if average["graded"]:
        lines.append("Average: {:g} over {} graded subjects ({:g} counting failed finals)".format(
            average["passed"], average["graded"], average["with_failed_finals"]))
    for warning in result["warnings"]:
        lines.append("! " + warning)
    if plan["rules"]:
        lines.append("Rules of the plan that Nexo does not check:")
        lines += ["  - " + (rule["text"] if len(rule["text"]) <= 200 else rule["text"][:197] + "...").replace("\n", " ")
                  for rule in plan["rules"][:6]]
    return "\n".join(lines)
