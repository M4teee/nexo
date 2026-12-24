"""Noninteractive command line for agents and humans.

Exit codes: 0 success; 1 a check completed and found problems; 2 invalid
input or state; 3 conflict (Nexo refused to overwrite, or the lock is held);
4 recovery is required or failed.
"""

import json
import os
import shutil
import subprocess
import sys
import traceback
import warnings
from pathlib import Path

from . import __version__
from .cli_parsers import CHECK_FAILED, Parser, USAGE_ERROR, build_parser, emit
from .errors import NexoError, ValidationError
from .osfiles import WINDOWS, prepare_output


# Windows PowerShell 5.1 drops the double quotes inside an argument.
_LOST_QUOTES = ". If this is PowerShell, write the change in a file, as a JSON list, and use `batch FILE`" if WINDOWS else ""
_ESCAPE_QUOTES = ". If this is Windows PowerShell, write each inner double quote as \\\"" if WINDOWS else ""


class _Report(str):
    """Plain-text output that still carries the command's ok flag, so the exit code matches --json."""

    def __new__(cls, text, ok):
        report = super().__new__(cls, text)
        report.ok = ok
        return report


def _with_skill_note(result, package):
    """A folder without its package works, but the user's agent does not know how to use it: say so."""
    from .packages import load_state
    try:
        installed = package in load_state()["packages"]
    except ValidationError:
        return result
    if not installed:
        result["note"] = ("Your agent does not have the skill for this yet: `nexo packages add {}` previews it, --yes "
                          "installs it.".format(package))
    return result


def _long_paths():
    """Whether Windows lets programs open paths of more than 260 characters."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\FileSystem") as key:
            return bool(winreg.QueryValueEx(key, "LongPathsEnabled")[0])
    except OSError:
        return False


def _doctor(vault):
    from .audit import audit_vault

    git_path = shutil.which("git")
    git_version = None
    if git_path:
        result = subprocess.run([git_path, "--version"], capture_output=True, encoding="utf-8", errors="replace")
        git_version = result.stdout.strip() or None
    platform_supported = WINDOWS or os.name == "posix" and os.open in os.supports_dir_fd and hasattr(os, "O_NOFOLLOW")
    result = {
        "nexo_version": __version__,
        "python": sys.version.split()[0],
        "python_supported": sys.version_info >= (3, 11),
        "platform": sys.platform,
        "platform_supported": platform_supported,
        "git": git_version,
        "network_required": False,
    }
    if WINDOWS:
        result["long_paths"] = _long_paths()
    ok = result["python_supported"] and platform_supported
    if vault is not None:
        result["vault"] = audit_vault(vault)
        ok = ok and result["vault"]["ok"]
    result["ok"] = ok
    return result


def _init_command(args):
    from .vault import initialize_vault
    return initialize_vault(args.path)


def _demo_command(args):
    from . import demo
    result = demo.build(args.path)
    return result if args.json else demo.render(result)


def _vault(args):
    action = args.vault_command
    if args.path is None:
        from .extensions import resolve_vault
        args.path = resolve_vault(None)
    if action == "audit":
        from .audit import audit_vault
        return audit_vault(args.path)
    if action == "validate":
        from .vault import validate_vault
        info = validate_vault(args.path)
        return {
            "ok": True,
            "path": str(Path(args.path).expanduser().absolute()),
            "layout": info["config"].get("layout", "standard"),
            "product_version": info["config"]["product_version"],
            "schema_version": info["config"]["schema_version"],
            "files": len(info["manifest"]["files"]),
        }
    if action == "index":
        from .indexes import rebuild_indexes
        return rebuild_indexes(args.path)
    if action == "context":
        from .context import vault_context
        text = vault_context(args.path)
        return {"context": text} if args.json else text
    if action == "recover":
        from .transaction import recover_unfinished, vault_lock
        with vault_lock(args.path):
            return {"recovered": recover_unfinished(args.path, args.accept_conflicts)}
    if action == "adopt":
        from .vault import adopt_vault
        return adopt_vault(args.path, args.extension)
    if action == "note":
        from .notes import create_note
        return create_note(args.path, args.kind, args.title, args.body, args.source)
    if action == "update":
        from .updates import apply_update
        return apply_update(args.path, dry_run=not args.apply)
    if action == "resolve":
        from .updates import resolve_conflict
        return resolve_conflict(args.path, args.file, take_upstream=args.take_upstream)
    if action == "migrate":
        from .migrations import migrate_vault
        return migrate_vault(args.path, apply=args.apply)
    if action == "rollback":
        from .updates import rollback_change
        result = rollback_change(args.path, args.transaction_id)
        if args.transaction_id or args.json:
            return result
        return "\n".join("{}  {}  {:<10} {}{}".format(
            c["id"], c["at"], c["operation"],
            c["summary"] or ", ".join(c["files"][:3]) + (" and {} more".format(len(c["files"]) - 3) if len(c["files"]) > 3 else ""),
            "" if c["can_undo"] else "  (changed since: {}; undo the newer change first)".format(", ".join(c["changed_since"][:3]))) for c in result["changes"]) or "Nothing to undo."


def _project(args):
    action = args.project_command
    if action == "wrapup":
        from .persistence import write_wrapup
        fields = {key: getattr(args, key) for key in ("task", "objective", "completed", "files", "tests", "results", "decisions", "open_issues", "risks", "lessons", "next_action", "integration_updates")}
        return write_wrapup(args.vault, fields)
    start = args.path
    if action == "init":
        return _project_init(args)
    if action == "docs":
        return _project_docs(args)
    if action == "check":
        from .projects import project_check
        return project_check(start)
    if action == "context":
        from .projects import project_context
        text = project_context(start, args.base, require_profile=False)
        return {"context": text} if args.json else text
    if action == "contract":
        from .contracts import write_contract_template
        return write_contract_template(start, args.output, args.objective)
    if action == "scope":
        from .contracts import check_scope
        return check_scope(start, args.contract)
    if action == "review-context":
        from .contracts import check_scope, load_contract, public_contract
        from .projects import project_context
        contract = load_contract(args.contract)
        scope_result = check_scope(start, contract)
        # The summary of changes is a comparison too: none until the configuration of Git is trusted again.
        context = project_context(start, None if "not_compared" in scope_result else contract["base_revision"], require_profile=False)
        return {"ok": scope_result["ok"], "scope": scope_result, "contract": public_contract(contract), "context": context}
    if action == "decision":
        if args.public:
            from .persistence import record_public_decision
            return record_public_decision(start, args.title, args.context, args.decision, args.alternatives, args.consequences)
        from .project_docs import record_private_decision
        return record_private_decision(start, args.title, args.context, args.decision, args.alternatives, args.consequences,
                                       args.project, args.vault)


def _project_init(args):
    """The profile in the repository and, if the user has a project workspace, the project with its private notebook."""
    from . import project_docs
    from .extensions import resolve_vault
    from .projects import initialize_project
    from .work_model import Workspace
    if not args.no_notebook and args.vault is not None:
        Workspace(args.vault)  # a vault named by hand has to work: fail before writing the profile
    result = initialize_project(args.path, args.name)
    if args.no_notebook:
        return result
    try:
        vault = resolve_vault(args.vault)
        done = project_docs.init(args.path, name=args.name, vault=vault, yes=True)
        result.update(project=done["project"], notebook=done.get("notebook"), transaction=done["transaction"])
        if done.get("warnings"):
            result["warnings"] = done["warnings"]
    except (NexoError, OSError) as exc:
        result.update(notebook=None, notebook_missing=_plain(exc), next="For the private notes of the project: `nexo work init` if "
                      "the vault has no project workspace, then `nexo project docs init`.")
    return result


def _project_docs(args):
    from . import project_docs
    action = args.docs_command
    if action == "check":
        result = project_docs.check(args.path, args.strict)
        return result if args.json else _Report(project_docs.render_check(result), result["ok"])
    if action == "status":
        result = project_docs.status(args.path, args.project, args.vault)
        return result if args.json else _Report(project_docs.render_status(result), True)
    if action == "init":
        return project_docs.init(args.path, args.project, args.name, args.folder, args.vault, args.yes)
    if args.files:
        return project_docs.migrate(args.files, args.path, args.project, args.vault, args.remove, args.yes)
    return project_docs.migration_plan(args.path)


def _agent_command(args):
    from .agents import install_agents
    return install_agents(args.target)


def _packages(args):
    from . import packages as pkgs
    action = args.packages_command
    if action in ("catalog", "list"):
        return pkgs.catalog_report()
    if action == "status":
        return pkgs.status(args.vault)
    if action == "verify":
        return pkgs.verify()
    add = args.ids if action == "add" else getattr(args, "add", "")
    remove = args.ids if action == "remove" else getattr(args, "remove", "")
    if action == "plan":
        return pkgs.plan(add, remove, args.agents, args.vault)
    if not args.yes:
        return dict(pkgs.plan(add, remove, args.agents, args.vault), ok=True, preview=True,
                    next="Nothing was changed. Show the user the plan, then run the same command with --yes.")
    apply_obsidian = getattr(args, "obsidian", True)
    return pkgs.apply(add, remove, args.agents, args.vault, apply_obsidian=apply_obsidian)


def _orchestrate(args):
    from . import orchestration as orch
    action = args.orchestrate_command
    if action == "profiles":
        return orch.profiles_report(args.project)
    if action == "show":
        return orch.show(args.project)
    if action == "runtimes":
        return orch.runtimes_report(args.project, args.probe)
    if action == "enable":
        return orch.enable(args.agents, args.project, args.disable, args.yes)
    if action == "route":
        return orch.route(args.category, args.risk, args.size, args.project, args.probe)
    settings = bool(args.primary or args.primary_family or args.orca_worktree)
    chosen = [bool(args.profile), bool(args.add_worker), settings]
    if sum(chosen) != 1:
        raise ValidationError("Give one of --profile, --add-worker, or --primary/--primary-family/--orca-worktree.")
    if settings:
        return orch.set_primary(args.primary, args.primary_family, args.project, args.yes, args.orca_worktree)
    if args.profile:
        return orch.set_profile(args.profile, args.project, args.yes)
    if not args.runtime or not args.tier:
        raise ValidationError("--add-worker needs --runtime and --tier.")
    return orch.add_worker(args.add_worker, args.runtime, args.tier, args.agent, args.model, args.effort,
                           args.categories, args.family, args.project, args.yes)


def _discover(args):
    from . import discovery
    action = args.discover_command
    if action == "init":
        return _with_skill_note(discovery.init(args.vault, args.folder, args.yes), "discovery")
    if action == "add":
        return discovery.add(args.text, args.title, args.note, args.vault)
    if action == "status":
        result = discovery.status(args.vault, args.state)
        return result if args.json else _Report(discovery.render_status(result), result.get("ok", True))
    if action == "lookup":
        return discovery.lookup(args.text, args.vault)
    if action == "record":
        return discovery.record(args.target, args.vault, args.title, args.resource, args.origin)
    if action == "mark":
        return discovery.mark(args.target, args.state, args.reason, args.vault, args.recommendation, args.confidence)
    return discovery.plan(args.vault, args.project)


def _obsidian_command(args):
    from .obsidian import install_plugin
    plugin_ids = [item.strip() for item in args.plugins.split(",") if item.strip()] if args.plugins else None
    return install_plugin(args.path, enable=args.enable, plugin_ids=plugin_ids, snippet=args.snippet)


def _doctor_command(args):
    return _doctor(args.vault)


def _privacy_command(args):
    from .privacy import scan_tree
    return scan_tree(args.path, args.denylist)


def _template_command(args):
    from .archives import build_template_archive, extract_template_archive
    if args.template_command == "archive":
        return build_template_archive(args.output, force=args.force)
    return extract_template_archive(args.archive, args.destination)


def _degree(args):
    from . import degree, degree_editor
    action = args.degree_command
    if action == "init":
        return _with_skill_note(degree.init(args.vault, args.folder, args.yes), "degree")
    if action == "check":
        return degree.check_file(args.file)
    if action == "convert":
        meta = {"id": args.id, "degree": args.degree, "institution": args.institution, "version": args.plan_version,
                "duration_years": args.duration}
        return degree.convert(args.table, args.output, meta)
    if action == "import":
        return degree.import_plan(args.file, args.vault, args.yes, args.replace)
    if action == "confirm":
        return degree.confirm(args.plan, args.vault, args.yes, True if args.activate else None)
    if action == "use":
        maps = {}
        for item in args.map:
            old, sep, new = item.partition("=")
            if not sep or not old.strip():
                raise ValidationError("--map takes OLD=NEW (or OLD= for no equivalent): {}".format(item))
            if old.strip() in maps:
                raise ValidationError("--map {0}=... is given twice: a subject maps to one. If {0} covers several subjects of the new "
                                      "plan, map it to one and record the others with `nexo degree record <subject> equivalence passed "
                                      "--source \"{0}\"`.".format(old.strip()))
            maps[old.strip()] = new.strip() or None
        return degree.use(args.plan, args.vault, maps, args.yes, args.note)
    if action == "status":
        result = degree.status(args.vault, term=args.term)
        return result if args.json else _Report(degree.render_status(result), result.get("ok", True))
    if action == "show":
        return degree.show(args.subject, args.vault)
    if action == "edit":
        try:
            edit = json.loads(args.op)
        except ValueError as exc:
            raise ValidationError("The change must be JSON: {}{}".format(exc, _ESCAPE_QUOTES)) from exc
        return degree_editor.edit_plan(edit, args.vault, args.yes, args.expected)
    if action == "batch":
        result = degree.change_batch(_json_list(args.file), args.vault, args.yes, args.expected)
        return result if args.json else _Report(degree.render_batch(result), result["ok"])
    if action == "api":
        from . import degree_app
        return degree_app.api(_read_request(degree_app.MAX_BODY), args.vault)
    if action == "open":
        from . import degree_app
        return degree_app.serve(args.vault, args.port, not args.no_browser, args.json)
    op = {"action": action}
    if action == "record":
        op.update(subject=args.subject, kind=args.kind, outcome=args.outcome, free=args.free)
    elif action in ("amend", "void"):
        op.update(event=args.event, reason=args.reason)
        if action == "amend":
            op["outcome"] = args.outcome
            if args.free is not None:
                op["free"] = args.free == "yes"
    elif action == "schedule":
        op.update(subject=args.subject, planning=None if args.planning == "none" else args.planning)
        if args.period is not None:
            op["period"] = args.period
        if args.note is not None:
            op["note"] = args.note
    elif action == "condition":
        op.update(condition=args.condition, met=args.met == "met", date=args.date, note=args.note)
    elif action == "extra":
        op.update(id=args.id, name=args.name, credits=args.credits, counts=args.counts, institution=args.institution,
                  note=args.note)
    if action in ("record", "amend"):
        for key in ("grade", "period", "date", "source", "note", "exception"):
            value = getattr(args, key)
            if value is not None:
                op[key] = value
    result = degree.change(op, args.vault, args.yes)
    return result if args.json else _Report(degree.render_change(result), result["ok"])


def _decoded(data):
    """The text of a file made by any editor or shell: PowerShell writes UTF-16 with ``>`` and a mark before its UTF-8."""
    try:
        return data.decode("utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationError("The file must be UTF-8 text: {}".format(exc)) from exc


def _read_request(max_body):
    data = sys.stdin.read(max_body + 1)
    if len(data) > max_body:
        raise ValidationError("The request is too large.")
    try:
        return json.loads(data or "null")
    except (ValueError, RecursionError) as exc:
        raise ValidationError("The request must be JSON: {}".format(exc)) from exc


def _json_list(source):
    if source == "-":
        text = sys.stdin.read().removeprefix("\ufeff")
    else:
        path = Path(source).expanduser()
        if not path.is_file():
            raise ValidationError("No file {}.".format(path))
        text = _decoded(path.read_bytes())
    try:
        return json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise ValidationError("The changes must be a JSON list: {}".format(exc)) from exc


def _calendar(args):
    from . import academic_calendar as cal
    from . import calendar_views, focus_time
    action = args.calendar_command
    if action == "init":
        return _with_skill_note(cal.init(args.vault, args.folder, args.yes), "calendar")
    if action == "status":
        result = calendar_views.status(args.vault)
        return result if args.json else _Report(calendar_views.render_status(result), result.get("ok", True))
    if action == "agenda":
        result = calendar_views.agenda(args.vault, args.first, args.last, args.days, version=args.plan_version,
                            subjects=args.subject, types=args.types, statuses=args.statuses, search=args.search,
                            auto_only=args.auto_only)
        return result if args.json else _Report(calendar_views.render_agenda(result), True)
    if action == "export":
        result = calendar_views.export(args.vault, args.output, args.first, args.last, args.days)
        return result["ics"] if "ics" in result and not args.json else result
    if action == "change":
        try:
            op = json.loads(args.op)
        except ValueError as exc:
            raise ValidationError("The change must be JSON: {}{}".format(exc, _LOST_QUOTES)) from exc
        return cal.change(op, args.vault, args.yes, args.expected)
    if action == "batch":
        return cal.change_batch(_json_list(args.file), args.vault, args.yes, args.expected)
    if action == "plan":
        result = cal.plan(args.vault, args.yes, args.first, args.full, args.reason, args.allow_conflicts, args.expected)
        return result if args.json else _Report(calendar_views.render_plan(result), result.get("ok", True))
    if action == "log":
        op = {"action": "log", "session": args.session, "status": args.status}
        for key in ("minutes", "remaining", "understanding", "difficulty", "until", "date", "note"):
            if getattr(args, key) is not None:
                op[key] = getattr(args, key)
        if args.done:
            op["item_done"] = True
        return cal.change(op, args.vault, args.yes)
    if action == "move":
        op = {"action": "move", "session": args.session, "date": args.date}
        if args.start:
            op["start"] = args.start
        if args.minutes:
            op["minutes"] = args.minutes
        return cal.change(op, args.vault, args.yes)
    if action == "history":
        return calendar_views.history(args.vault)
    if action == "explain":
        return calendar_views.explain(args.session, args.vault)
    if action == "focus":
        result = calendar_views.focus(args.vault, args.days)
        return result if args.json else _Report(focus_time.render(result), True)
    if action == "sources":
        return calendar_views.sources(args.vault)
    from . import calendar_app
    if action == "api":
        return calendar_app.api(_read_request(calendar_app.MAX_BODY), args.vault)
    return calendar_app.serve(args.vault, args.port, not args.no_browser, args.json)


def _need_project(args):
    if not args.project:
        raise ValidationError("Name the project with --project <id> (see `nexo work status`).")
    return args.project


def _work(args):
    from . import work, work_views
    action = args.work_command
    if action == "init":
        return _with_skill_note(work.init(args.vault, args.folder, args.yes), "work")
    if action == "status":
        result = work_views.status(args.vault)
        return result if args.json else _Report(work_views.render_status(result), result.get("ok", True))
    if action == "show":
        result = work_views.show(_need_project(args), args.vault)
        return result if args.json else _Report(work_views.render_show(result), True)
    if action == "get":
        return work_views.get(_need_project(args), args.id, args.vault)
    if action == "tasks":
        return work_views.tasks(_need_project(args), args.vault, status=args.status, priority=args.priority, role=args.role,
                          assignee=args.assignee, milestone=args.milestone, label=args.label,
                          verification_state=args.verification, run=args.run, search=args.search,
                          due_before=args.due_before, ready=args.ready, include_archived=args.archived, sort=args.sort,
                          group=args.group, limit=args.limit)
    if action == "board":
        return work_views.board(_need_project(args), args.vault)
    if action == "plan":
        return work_views.plan(_need_project(args), args.vault, args.run)
    if action == "kickoff":
        return work_views.kickoff(_need_project(args), args.vault)
    if action == "coverage":
        return work_views.coverage(_need_project(args), args.vault, args.milestone)
    if action == "lanes":
        return work_views.lanes(_need_project(args), args.vault, args.run, args.probe)
    if action == "trace":
        return work_views.trace(_need_project(args), args.id, args.vault)
    if action == "impact":
        return work_views.impact(_need_project(args), args.id, args.vault)
    if action == "context":
        result = work_views.context(_need_project(args), args.vault, args.include_private)
        return result if args.json else _Report(result["text"], True)
    if action == "activity":
        return work_views.activity(_need_project(args), args.vault, args.limit, args.target)
    if action == "change":
        try:
            op = json.loads(args.op)
        except ValueError as exc:
            raise ValidationError("The change must be JSON: {}{}".format(exc, _LOST_QUOTES)) from exc
        if isinstance(op, list):
            return work.change_batch(op, args.project, args.vault, args.yes, args.expected)
        return work.change(op, args.project, args.vault, args.yes, args.expected)
    if action == "batch":
        return work.change_batch(_json_list(args.file), args.project, args.vault, args.yes, args.expected)
    if action == "prompt":
        project = _need_project(args)
        if args.check:
            return work_views.prompt_check(project, args.id, args.prompt_version, args.vault)
        if args.diff is not None:
            return work_views.prompt_diff(project, args.id, args.diff, args.prompt_version, args.vault)
        result = work_views.prompt_text(project, args.id, args.prompt_version, args.vault)
        return result if args.json else _Report(result["text"], True)
    if action == "handoff":
        result = work_views.handoff(_need_project(args), args.session, args.vault)
        return result if args.json else _Report(result["text"], True)
    if action == "inspect":
        from .projects import inspect_repository
        return inspect_repository(args.path)
    if action == "templates":
        if args.template_id:
            return work_views.templates(args.vault, args.template_id, args.template_version, args.template_diff)
        return work_views.templates(args.vault)
    if action == "roles":
        return work_views.roles(args.vault)
    if action == "recommend":
        return work_views.recommend(args.vault, args.project_type, args.size, args.risk, args.kind, args.flags)
    if action == "assign":
        return work.assign(_need_project(args), args.run, args.stage, args.task, args.role, args.vault, args.yes,
                           args.probe, lane=args.lane)
    if action == "evidence":
        project = _need_project(args)
        if args.evidence_command == "scope":
            return work.evidence_scope(project, args.task, args.contract, args.path, args.vault, args.yes)
        argv = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
        return work.evidence_run(project, argv, args.kind, args.name, args.tasks, args.artifacts, args.run_id,
                                 args.stage, args.vault, args.yes, args.timeout, args.cwd)
    from . import work_app
    if action == "api":
        return work_app.api(_read_request(work_app.MAX_BODY), args.vault)
    return work_app.serve(args.vault, args.port, not args.no_browser, args.json)


_COMMANDS = {
    "init": _init_command,
    "demo": _demo_command,
    "vault": _vault,
    "project": _project,
    "agent": _agent_command,
    "packages": _packages,
    "orchestrate": _orchestrate,
    "discover": _discover,
    "degree": _degree,
    "calendar": _calendar,
    "work": _work,
    "obsidian": _obsidian_command,
    "doctor": _doctor_command,
    "privacy": _privacy_command,
    "template": _template_command,
}


def _run_extension(arguments):
    """Hand the arguments to the vault extension untouched; it owns its output."""
    from .extensions import run_extension

    try:
        return run_extension(arguments)
    except NexoError as exc:
        print("nexo: {}".format(_plain(exc)), file=sys.stderr)
        return exc.exit_code


def _show_warning(message, category, filename, lineno, file=None, line=None):
    print("nexo: warning: {}".format(_plain(message)), file=sys.stderr)


def _plain(message):
    """Without the prefix that long paths have inside Nexo on Windows (``osfiles.long_path``)."""
    text = str(message)
    for prefix, usual in (("\\\\?\\UNC\\", "\\\\"), ("\\\\?\\", "")) if WINDOWS else ():
        text = text.replace(prefix.replace("\\", "\\\\"), usual.replace("\\", "\\\\")).replace(prefix, usual)
    return text


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    prepare_output()
    if argv[:1] == ["run"]:  # everything after `run`, --help included, belongs to the extension
        return _run_extension(argv[1:])
    Parser.json_requested = "--json" in argv
    warnings.showwarning = _show_warning
    args = build_parser().parse_args(argv)
    as_json = getattr(args, "json", False)
    try:
        result = _COMMANDS[args.command](args)
    except NexoError as exc:
        error = {"ok": False, "error": _plain(exc), "exit_code": exc.exit_code}
        if as_json:
            emit(error, True)
        else:
            print("nexo: {}".format(_plain(exc)), file=sys.stderr)
        return exc.exit_code
    except OSError as exc:
        if as_json:
            emit({"ok": False, "error": _plain(exc), "exit_code": USAGE_ERROR}, True)
        else:
            print("nexo: {}".format(_plain(exc)), file=sys.stderr)
        return USAGE_ERROR
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # last resort: keep the one-JSON-object contract
        if os.environ.get("NEXO_DEBUG"):
            traceback.print_exc()
        message = "internal error ({}: {}); please report it, with the details that NEXO_DEBUG=1 shows".format(
            type(exc).__name__, exc)
        if as_json:
            emit({"ok": False, "error": message, "exit_code": USAGE_ERROR}, True)
        else:
            print("nexo: {}".format(message), file=sys.stderr)
        return USAGE_ERROR
    try:
        emit(result, as_json)
        sys.stdout.flush()
    except BrokenPipeError:  # `nexo ... | head`: the reader has what it wanted
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    if (isinstance(result, dict) and result.get("ok") is False) or getattr(result, "ok", True) is False:
        return CHECK_FAILED
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
