"""Project workspace (`nexo work`): projects, tasks, milestones, specifications, prompts, workflow runs and evidence.

The records are in ``work_model``, the changes in ``work_ops`` and the read-only answers in ``work_views``; this module
writes: it applies changes and captures evidence. Everything is plain JSON in the user's vault: portable, backed up with
it, readable without Nexo. Every write takes the vault lock and is one journaled transaction whose expected states are
the files as read; a batch of changes is all or nothing. Nothing here calls a model or the network. Agents reach this
data only through validated changes (``change``), always previewed before ``--yes``.
"""

import contextlib
import hashlib
import json
import os
import re
import shlex
import signal
import subprocess
import time
from pathlib import Path

from . import lanes as lanes_
from . import notebook
from . import prompts
from . import records
from . import workflows as wf
from .config import is_custom
from .errors import ConflictError, ValidationError
from .extensions import resolve_vault
from .paths import checked_target, safe_relative
from .privacy import TERMINAL_CODES, redact_command
from .projects import code_state
from .records import dump_json, note_untouched
from .transaction import apply_transaction, file_state, recover_unfinished, vault_lock
from .vault import CONFIG_PATH, config_bytes, validate_vault
from .work_library import all_roles
from .work_model import (
    ACTIVITY, DEFAULT_FOLDER, LIBRARY, MAX_BATCH, MAX_FILE_BYTES, PROJECT, README, README_TEXT, RUNS, Workspace,
    empty_library, find_item, integrity, now_text)
from .work_ops import ACTIONS, Ctx, HANDLERS, LIBRARY_ACTIONS, REFERENCES
from .work_plan import AGREE
from .work_runs import evidence_add
from .work_views import lane_layout, render_overview

OVERVIEW = "Project.md"


def init(vault=None, folder=None, yes=False):
    """Create the work folder and record it as `work` in the vault configuration."""
    root = resolve_vault(vault)
    with vault_lock(root):
        recover_unfinished(root)
        config = validate_vault(root)["config"]
        current = config.get("work")
        if folder is not None:
            folder = safe_relative(str(folder).strip().strip("/")).as_posix()
        if current and folder and folder != current:
            raise ConflictError("The project workspace is already set up in {}; move it by hand and edit `work` in "
                                ".nexo/config.toml.".format(current))
        chosen = folder or current or (None if is_custom(config) else DEFAULT_FOLDER)
        if chosen is None:
            raise ValidationError("This vault keeps its own layout: choose a folder with --folder.")
        new_config = dict(config, work=chosen)
        from .config import validate_vault_config
        validate_vault_config(new_config)
        target = checked_target(root, chosen)
        if target.exists() and not target.is_dir():
            raise ValidationError("Not a folder: {}".format(chosen))
        changes, expected, kept = {}, {}, []
        for name, data in ((README, README_TEXT.encode("utf-8")), (LIBRARY, dump_json(empty_library()))):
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
        result["transaction"] = apply_transaction(root, changes, "work", validator=lambda: validate_vault(root),
                                                  expected=expected)
        result["applied"], result["status"] = True, "set_up"
    return result


# ---------------------------------------------------------------- writes

def _differences(ws):
    """What a change does to the project, in lines. The activity log is left out: it repeats them."""
    lines = []
    for name in (PROJECT, RUNS, LIBRARY):
        raw = ws.raw.get(name)
        if ws.data.get(name) is not None and (name == LIBRARY or ws.project_id):
            lines += records.differences(json.loads(raw) if raw else {}, ws.data[name])
    return lines


def _write(ws, operation="work", notes=None):
    """Write what changed in the project's files, with the new ``notes`` ({path: bytes}) of its notebook."""
    changes = dict(notes or {})
    expected = notebook.expected_new(changes)
    names = [LIBRARY] + ([PROJECT, RUNS, ACTIVITY] if ws.project_id else [])
    for name in names:
        payload = dump_json(ws.data[name], MAX_FILE_BYTES)
        if payload != ws.raw.get(name):
            changes[ws.rel(name)] = payload
            expected[ws.rel(name)] = ws.states[name]
    note = None
    if ws.project_id and changes:
        rel = ws.rel(OVERVIEW)
        state = file_state(ws.root, rel)
        if state["exists"] and not note_untouched(checked_target(ws.root, rel)):
            note = "{} was edited by hand, so Nexo left it alone; delete or rename it to get the overview back".format(rel)
        else:
            changes[rel] = render_overview(ws.project, ws.runs).encode("utf-8")
            expected[rel] = state
    if not changes:
        return None, note
    txn = apply_transaction(ws.root, changes, operation, validator=lambda: validate_vault(ws.root), expected=expected,
                            summary=records.summary_of(_differences(ws)), derived=(ws.rel(OVERVIEW),))
    return txn, note


def _delete(ws, notes):
    """Delete an empty project with the notes of its notebook, in one transaction that can be undone."""
    names = [ws.rel(name) for name in (PROJECT, RUNS, ACTIVITY)]
    expected = dict(notes, **{ws.rel(name): ws.states[name] for name in (PROJECT, RUNS, ACTIVITY)})
    overview = ws.rel(OVERVIEW)
    if checked_target(ws.root, overview).exists() and note_untouched(checked_target(ws.root, overview)):
        names.append(overview)
        expected[overview] = file_state(ws.root, overview)
    paths = [*names, *notes]
    txn = apply_transaction(ws.root, dict.fromkeys(paths), "work", validator=lambda: validate_vault(ws.root), expected=expected,
                            summary="delete project " + ws.project_id)
    for folder in sorted({checked_target(ws.root, path).parent for path in paths}, key=lambda p: -len(p.parts)):
        with contextlib.suppress(OSError):
            folder.rmdir()  # only an empty one
    return txn


def write_notes(ws, changes, expected, summary):
    """Write notes of a notebook alone, in one transaction. The caller holds the lock."""
    return apply_transaction(ws.root, changes, "work", validator=lambda: validate_vault(ws.root), expected=expected, summary=summary)


def add_idea(project, idea, vault=None):
    """Write an idea in the project's notebook. It is not a task: nothing in the workspace changes."""
    ws = Workspace(vault)
    with vault_lock(ws.root):
        recover_unfinished(ws.root)
        ws.load(project)
        note, data, state = notebook.add_idea(ws, ws.project["project"], idea)
        transaction = write_notes(ws, {note: data}, {note: state}, "idea: " + " ".join(idea.split())[:100])
    return {"ok": True, "project": project, "path": note, "transaction": transaction}


def create_notebook(project, folder=None, vault=None, yes=False):
    """Create the notes that a project's notebook lacks, and record where it is. Notes that exist are never touched."""
    ws = Workspace(vault)
    with vault_lock(ws.root):
        recover_unfinished(ws.root)
        ws.load(project)
        plan = notebook.plan(ws, ws.project["project"], folder)
        result = {"ok": True, "vault": str(ws.root), "project": project, "applied": False, "transaction": None,
                  "notebook": {"folder": plan["folder"], "create": sorted(plan["changes"]), "keep": plan["keep"],
                               "moved_from": plan["moved_from"]}}
        relinked = ws.project["project"].get("notebook") != plan["folder"]
        if not plan["changes"] and not relinked:
            result["status"] = "already_set_up"
            return result
        if not yes:
            result.update(status="planned", next="Review this with the user, then repeat with --yes.")
            return result
        if relinked:
            now = now_text()
            ws.project["project"].update(notebook=plan["folder"], updated=now)
            Ctx(ws, now, {}).log("nexo", "notebook", project, "private notebook in " + plan["folder"])
        result["transaction"], result["overview"] = _write(ws, notes=plan["changes"])
        result.update(applied=True, status="applied")
    return result


def _written_revision(ws):
    digest = hashlib.sha256()
    for name in (PROJECT, RUNS, ACTIVITY, LIBRARY):
        payload = dump_json(ws.data[name]) if ws.data.get(name) is not None and (ws.project_id or name == LIBRARY) else b""
        digest.update(hashlib.sha256(payload).digest())
    return digest.hexdigest()[:16]


def change(op, project=None, vault=None, yes=False, expected=None, now=None):
    """One change (preview without yes). See ``ACTIONS`` and docs/work.md for the change format."""
    return change_batch([op], project, vault, yes, expected, now, single=True)


def change_batch(ops, project=None, vault=None, yes=False, expected=None, now=None, single=False):
    """Many changes to one project (or the library), in order, all or nothing."""
    if not isinstance(ops, list) or not ops:
        raise ValidationError("Give a non-empty JSON list of changes.")
    if len(ops) > MAX_BATCH:
        raise ValidationError("At most {} changes at once; split the list.".format(MAX_BATCH))
    for op in ops:
        if not isinstance(op, dict) or op.get("action") not in HANDLERS:
            raise ValidationError("A change is a JSON object whose \"action\" is one of: " + ", ".join(ACTIONS))
    now = now or now_text()
    creating = ops[0]["action"] == "project.create"
    library_only = all(op["action"] in LIBRARY_ACTIONS for op in ops)
    if not creating and not library_only and project is None:
        raise ValidationError("Name the project (--project <id>); see `nexo work status`.")
    ws = Workspace(vault)
    with vault_lock(ws.root):
        recover_unfinished(ws.root)
        if creating:
            ws.load(None)
            project = None
        else:
            ws.load(project if not library_only or project else None)
        if expected is not None and expected != ws.revision():
            raise ConflictError("The project changed since it was read (another window, the agent or an editor); "
                                "reload and try again.")
        items, refused = [], 0
        ctx = Ctx(ws, now, {})
        for index, op in enumerate(ops):
            item = {"index": index, "action": op["action"]}
            ctx.result = item
            try:
                if index and op["action"] == "project.create":
                    raise ValidationError("project.create must be the first change of a batch.")
                if op["action"] == "project.delete" and len(ops) > 1:
                    raise ValidationError("project.delete goes alone.")
                if ctx.data is None and op["action"] not in LIBRARY_ACTIONS + ("project.create",):
                    raise ValidationError("Name the project (--project <id>).")
                records.check_references(op, REFERENCES)
                HANDLERS[op["action"]](ctx, op)
                item["ok"] = True
            except ValidationError as exc:
                item.update(ok=False, error=str(exc))
                refused += 1
                if index == 0 and op["action"] == "project.create":
                    items.append(item)
                    break
            items.append(item)
        if ctx.data is not None and not refused:
            problems = integrity(ctx.data, ctx.runs)
            if problems:
                items[-1].update(ok=False, error="the project would be inconsistent: " + "; ".join(problems[:6]))
                refused += 1
        result = {"vault": str(ws.root), "project": ws.project_id, "applied": False}
        if single:
            item = items[0]
            if not item["ok"]:
                raise ValidationError(item["error"])
            result.update({k: v for k, v in item.items() if k != "index"})
        else:
            result.update(ok=not refused, action="batch", changes=items, count=len(items), refused=refused,
                          errors=["change {}: {}".format(i["index"] + 1, i["error"]) for i in items if not i["ok"]],
                          warnings=["change {}: {}".format(i["index"] + 1, w) for i in items
                                    for w in i.get("warnings", [])])
            if refused:
                result.update(status="refused", next="Nothing was written. Fix the changes with errors and run the "
                                                     "whole list again.")
                return result
        if result.get("gate_unmet") or any(i.get("gate_unmet") for i in items):
            result["status"] = "gate_unmet"
            result["next"] = "The stage did not complete: see gate.missing. Nothing else in the change failed."
        result["difference"] = _differences(ws)
        if not yes:
            result.setdefault("status", "planned")
            result["next"] = result.get("next") or "Review this with the user, then repeat with --yes."
            return result
        if ctx.delete is not None:
            result.update(transaction=_delete(ws, ctx.delete), applied=True, status="applied")
            return result
        result["transaction"], result["overview"] = _write(ws, notes=ctx.notes and ctx.notes["changes"])
        result["applied"] = True
        result.setdefault("status", "applied")
        result["revision"] = _written_revision(ws)
    return result


# ---------------------------------------------------------------- evidence that Nexo captures

def _tail(text, limit=4000):
    # Redact first: a cut in the middle of a secret would leave a piece that no rule recognizes. Only the end is kept, so
    # only the end is searched, with room for a whole private key before it. That first cut can also split a secret, so
    # the search starts after the next space. Colours go first: their codes can hide one.
    text, room = TERMINAL_CODES.sub("", text), limit + 20000
    if len(text) > room:
        text = (re.split(r"\s", text[-room:], maxsplit=1) + [""])[1]
    return prompts.redact(text)[0][-limit:]


_PROGRAMS = (".com", ".exe", ".bat", ".cmd")  # what Windows can start without a shell, in its own order


def _windows_command(argv, cwd=None):
    """The command with the program it names: without a shell, Windows only finds ``.exe`` files, and tools such as npm are
    ``.cmd`` scripts. A bare name is looked for in PATH only: Windows, and ``shutil.which`` there, would first take a program
    of that name from the current folder. Scripts always run in cmd.exe, which would obey some characters of the arguments:
    they are refused. (Parentheses are usual in the path of a program, ``Program Files (x86)``, and harmless there.)"""
    names = [argv[0]] if argv[0].lower().endswith(_PROGRAMS) else [argv[0] + suffix for suffix in _PROGRAMS]
    folders = [cwd or os.curdir] if os.path.dirname(argv[0]) else [f.strip('"') for f in os.environ.get("PATH", "").split(os.pathsep)]
    places = (os.path.join(folder, name) for folder in folders if folder for name in names)
    program = next((os.path.abspath(place) for place in places if os.path.exists(place) and not os.path.isdir(place)), None)
    if program is None:
        raise FileNotFoundError("{} was not found".format(argv[0]))
    obeyed = '"%!&|<>^\r\n'
    if program.lower().endswith((".cmd", ".bat")) and (
            any(char in program for char in obeyed) or any(char in arg for arg in argv[1:] for char in obeyed + "()")):
        raise OSError("{} is a script of cmd.exe, which would interpret the special characters of the command; put the "
                      "command in a script of the project".format(program))
    return [program, *argv[1:]]


def _run_check(argv, timeout, **options):
    """subprocess.run in a process group of its own, so that a timeout also stops what the command started."""
    group = {"start_new_session": True} if os.name == "posix" else {}
    with subprocess.Popen(argv if group else _windows_command(argv, options.get("cwd")), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                          encoding="utf-8", errors="replace", **group, **options) as proc:
        try:
            out, _ = proc.communicate(timeout=timeout)
        except BaseException as exc:
            if group:
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.killpg(proc.pid, signal.SIGKILL)
            else:
                with contextlib.suppress(OSError, subprocess.SubprocessError):
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, timeout=30)
            proc.kill()
            if isinstance(exc, subprocess.TimeoutExpired):
                with contextlib.suppress(subprocess.TimeoutExpired):  # a process that left the group may hold the output
                    exc.output = proc.communicate(timeout=5)[0]
            raise
    return subprocess.CompletedProcess(argv, proc.returncode, out, "")


def evidence_run(project, argv, kind="test", name=None, tasks=(), artifacts=(), run=None, stage=None, vault=None,
                 yes=False, timeout=900, cwd=None, now=None, runner=None):
    """Run a check command in the project's repository and record its result as captured evidence.

    The command runs without a shell, in the repository (or a folder inside it), with a timeout; its exit code decides
    passed or failed. Preview without yes shows what would run."""
    if not argv or not all(isinstance(a, str) for a in argv):
        raise ValidationError("Give the command after `--`, for example: -- python -m unittest")
    if kind == "scope":
        raise ValidationError("A scope check is Nexo's own: record it with `nexo work evidence scope`.")
    if kind not in wf.COMMAND_KINDS:
        raise ValidationError("Captured evidence is for automated checks: " + ", ".join(wf.COMMAND_KINDS))
    ws = Workspace(vault).load(project)
    repo = ws.project["project"].get("repository")
    if not repo or not Path(repo).is_dir():
        raise ValidationError("Project {} has no repository folder on this machine; set it with project.update "
                              "(\"repository\").".format(project))
    for ident in tasks:
        find_item(ws.project["tasks"], ident, "task")
    for ident in artifacts:
        find_item(ws.project["artifacts"], ident, "artifact")
    if run:
        found = find_item(ws.runs["runs"], run, "run")
        if stage:
            wf._stage(found, stage)
    workdir = Path(repo)
    if cwd:
        workdir = (Path(repo) / cwd).resolve()
        if Path(repo).resolve() not in (workdir, *workdir.parents):
            raise ValidationError("--cwd must be inside the repository.")
    folder = os.path.relpath(workdir.resolve(), Path(repo).resolve())
    plan = {"ok": True, "project": project, "command": list(argv), "cwd": str(workdir), "kind": kind,
            "tasks": list(tasks), "run": run, "stage": stage, "timeout": timeout, "applied": False}
    # A light project takes any passing command; elsewhere it must be one that the user agreed for this project.
    # The folder is part of it: the same command finds fewer tests, or none, in another one.
    settings = ws.project["project"]
    check_command = shlex.join(argv) if folder == "." else "cd {} && {}".format(shlex.quote(folder), shlex.join(argv))
    agreed = (settings.get("rigor") == "light"
              or check_command in (settings.get("check_commands") or {}).get(kind, ()))
    plan["agreed"] = agreed
    if not yes:
        plan.update(status="planned", next="Show the user the command; with --yes Nexo runs it and records the result."
                    + ("" if agreed else " `{}` is not an agreed {} command of this project, so a pass would "
                       "verify nothing: {}.".format(check_command, kind, AGREE)))
        return plan
    before = _code(ws, repo, files=True).get("code", {}).get("files", {})
    started = time.monotonic()
    runner = runner or _run_check
    try:
        proc = runner(list(argv), cwd=str(workdir), timeout=timeout, env={**os.environ, "NEXO_EVIDENCE": "1"})
        code, out = proc.returncode, (proc.stdout or "") + (proc.stderr or "")
        status = "passed" if code == 0 else "failed"
    except subprocess.TimeoutExpired as exc:
        code, out, status = None, _text(exc.output)[-2000:] + "\n[timed out]", "failed"
    except OSError as exc:
        code, out, status = None, "could not start: {}".format(exc), "not_run"
    captured = {"exit_code": code, "duration": round(time.monotonic() - started, 2), "output_tail": _tail(out),
                "cwd": folder, "agreed": agreed}
    try:
        captured.update(_code(ws, repo, files=True))
    except ValidationError:
        captured["changed_while_running"] = [".git"]  # Git could read the project before the check and cannot now
    after = captured.get("code", {}).pop("files", {})
    # A file that appeared, changed or went away meanwhile was perhaps not checked: only the caches of the tools are its own.
    changed = sorted(name for name in before.keys() | after.keys() if after.get(name) != before.get(name) and not _TOOL_CACHE.search(name))
    if changed and "code" in captured:
        captured["changed_while_running"] = changed[:20]
    shown = redact_command(argv)
    command = prompts.redact(check_command if shown == list(argv) else shlex.join(shown))[0]
    op = {"action": "evidence.add", "kind": kind, "name": prompts.redact(name or " ".join(shown))[0][:120], "status": status,
          "tasks": list(tasks), "artifacts": list(artifacts), "run": run, "stage": stage,
          "command": command[:500], "by": "nexo"}
    op = {k: v for k, v in op.items() if v not in (None, [], ())}
    return _record_captured(op, captured, project, vault, now, plan)


_TOOL_CACHE = re.compile(r"(?:^|/)(?:__pycache__|\.(?:pytest|mypy|ruff)_cache|\.coverage)(?:/|$)")


def _text(output):
    return output.decode("utf-8", "replace") if isinstance(output, bytes) else output or ""


def _code(ws, checkout, files=False):
    """The exact code a check ran on, or nothing outside Git. Nexo's own files do not count as code: a workspace kept
    inside the repository changes with every record."""
    own = [str(ws.root / ws.folder), str(ws.root / ".nexo")]
    state = code_state(checkout, own, files)
    return {"code": state} if state else {}


def _record_captured(op, captured, project, vault, now, plan):
    now = now or now_text()
    ws = Workspace(vault)
    with vault_lock(ws.root):
        recover_unfinished(ws.root)
        ws.load(project)
        result = {}
        ctx = Ctx(ws, now, result)
        evidence_add(ctx, op, captured)
        problems = integrity(ctx.data, ctx.runs)
        if problems:
            raise ValidationError("; ".join(problems))
        txn, note = _write(ws)
    record = ws.project["evidence"][-1]
    plan.update(status=record["status"], applied=True, transaction=txn, evidence=record, overview=note,
                ok=record["status"] == "passed")
    if ctx.result.get("warnings"):
        plan["warnings"] = ctx.result["warnings"]
    return plan


def evidence_scope(project, task_id, contract_path, checkout=None, vault=None, yes=False, now=None):
    """Run Nexo's task-contract scope check for a task's worker checkout and record the result as evidence."""
    from .contracts import check_scope, load_contract
    ws = Workspace(vault).load(project)
    find_item(ws.project["tasks"], task_id, "task")
    path = checkout or ws.project["project"].get("repository")
    if not path:
        raise ValidationError("Give the worker's checkout (--path) or set the project's repository.")
    plan = {"ok": True, "project": project, "task": task_id, "contract": str(contract_path), "checkout": str(path),
            "applied": False}
    if not yes:
        plan.update(status="planned", next="With --yes Nexo runs the scope check and records it for the task.")
        return plan
    report = check_scope(path, load_contract(contract_path))
    status = "passed" if report.get("ok") else "failed"
    summary = report.get("not_compared") or "{} changed path(s); violations: {}".format(
        len(report["changed_paths"]), len(report["violations"]))
    captured = {"exit_code": 0 if report.get("ok") else 1, "duration": 0,
                "output_tail": json.dumps(report.get("violations", [])[:40])[:4000], "cwd": "."}
    if "not_compared" not in report:  # otherwise Git would run what the check refused to trust
        captured.update(_code(ws, path))
    op = {"action": "evidence.add", "kind": "scope", "name": "scope check", "status": status, "tasks": [task_id],
          "summary": summary, "by": "nexo"}
    return _record_captured(op, captured, project, vault, now, plan)


def assign(project, run_id, stage=None, task_id=None, role_id=None, vault=None, yes=False, probe=False, now=None,
           route=None, lane=None):
    """Route a stage's work under the orchestration policy and write the worker brief; --yes records the assignment.

    Nexo launches nothing: the decision names who should do it and how the runtime starts it."""
    from . import orchestration, prompts
    ws = Workspace(vault).load(project)
    data = ws.project
    run = find_item(ws.runs["runs"], run_id, "run")
    stage_id = stage or (wf.current(run) or {}).get("id")
    if stage_id is None:
        raise ValidationError("Run {} has no current stage; name one with --stage.".format(run_id))
    stage_def = wf._stage_def(run, stage_id)
    chosen, others = None, []
    if lane:
        if task_id or role_id:
            raise ValidationError("A lane already names its tasks and its role; leave --task and --role out.")
        layout = lane_layout(ws, run, probe, route)
        chosen = lanes_.find(layout, lane)
        if chosen is None:
            raise ValidationError("Run {} has no lane {!r}; its lanes: {}.".format(
                run_id, lane, ", ".join(x["id"] for x in layout["lanes"]) or "none, the lead does the work"))
        task_id, role_id = chosen["tasks"][0], chosen["role"]
        others = [find_item(data["tasks"], t, "task") for t in chosen["tasks"][1:]]
    task = find_item(data["tasks"], task_id, "task") if task_id else None
    roles_ = all_roles(ws.library)
    rid = role_id or (task or {}).get("role") or stage_def["role"]
    if rid not in roles_:
        raise ValidationError("Unknown role {!r}.".format(rid))
    role = roles_[rid]
    risk, size = run["params"]["risk"], run["params"]["size"]
    if task and task.get("estimate") is not None:
        size = "small" if task["estimate"] <= 2 else ("medium" if task["estimate"] <= 8 else "large")
    repo = data["project"].get("repository")
    try:
        decision = chosen["decision"] if chosen else (route or orchestration.route)(
            role["category"], risk, size, start=repo if repo and Path(repo).is_dir() else None, probe=probe)
    except ValidationError as exc:
        decision = {"decision": "primary", "reason": "routing unavailable: {}".format(exc)}
    brief = prompts.worker_brief(data, run, stage_def, role, task, others, chosen)
    result = {"ok": True, "project": project, "run": run_id, "stage": stage_id, "role": rid, "task": task_id,
              "decision": {k: decision.get(k) for k in ("decision", "reason", "worker", "automation", "runtime_args",
                                                         "verification", "notes", "profile")},
              "brief": brief, "applied": False,
              "honesty": "Nothing was started. `delegate` names the worker and the runtime arguments; the agent starts "
                         "it (Orca: `orca orchestration worker-start ... --spec-file <brief>`), then records progress "
                         "with the assignment change."}
    if chosen:
        result["lane"] = chosen
    if role["writes"] and task and not task.get("paths"):
        result.setdefault("warnings", []).append("Task {} declares no owned paths; give it paths before a writing "
                                                 "worker starts, and create a task contract.".format(task["id"]))
    if not yes:
        result["status"] = "planned"
        return result
    worker = (decision.get("worker") or {}).get("name") if isinstance(decision.get("worker"), dict) else None
    op = {"action": "assignment", "run": run_id, "stage": stage_id, "task": task_id, "role": rid,
          "decision": result["decision"], "brief": brief, "worker": worker or decision.get("decision"),
          "runtime": decision.get("automation"), "lane": chosen["id"] if chosen else None,
          "tasks": chosen["tasks"] if chosen else None}
    applied = change({k: v for k, v in op.items() if v is not None}, project, vault, True, None, now)
    result.update(applied=True, status="recorded", assignment=applied.get("created", [None])[0],
                  transaction=applied.get("transaction"))
    return result
