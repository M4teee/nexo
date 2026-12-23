"""Noninteractive command line for agents and humans.

Exit codes: 0 success; 1 a check completed and found problems; 2 invalid
input or state; 3 conflict (Nexo refused to overwrite, or the lock is held);
4 recovery is required or failed.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import traceback
import warnings
from pathlib import Path

from . import __version__
from .errors import NexoError, ValidationError

CHECK_FAILED = 1
USAGE_ERROR = 2


class _Parser(argparse.ArgumentParser):
    json_requested = False

    def error(self, message):
        if _Parser.json_requested:
            _emit({"ok": False, "error": "{}: {}".format(self.prog, message), "exit_code": USAGE_ERROR}, True)
            raise SystemExit(USAGE_ERROR)
        super().error(message)


def _json_flag(parser):
    parser.add_argument("--json", action="store_true", help="emit one JSON object on stdout")


def _path_flag(parser):
    parser.add_argument("--path", type=Path, default=Path("."), help="project checkout (default: current directory)")


def _start_parser(commands):
    init = commands.add_parser("init", help="initialize a clean vault in a new or empty directory")
    init.add_argument("path", type=Path)
    _json_flag(init)

    demo = commands.add_parser("demo", help="create an invented student's vault to try Nexo on: degree plan, history and study calendar")
    demo.add_argument("path", type=Path, metavar="FOLDER", help="a new or empty folder")
    _json_flag(demo)


def _vault_parser(commands):
    vault = commands.add_parser("vault", help="work with an initialized vault")
    vault_commands = vault.add_subparsers(dest="vault_command", required=True, metavar="ACTION")
    for name, help_text in (
        ("audit", "report vault consistency problems (read-only)"),
        ("validate", "validate Nexo vault state (read-only)"),
        ("index", "rebuild the Knowledge and References indexes"),
        ("context", "print a bounded Markdown context pack"),
        ("recover", "roll back an interrupted Nexo operation"),
    ):
        sub = vault_commands.add_parser(name, help=help_text)
        sub.add_argument("path", type=Path, nargs="?", help="vault (default: the one in your user configuration)")
        if name == "recover":
            sub.add_argument("--accept-conflicts", action="store_true",
                             help="close a recovery that stopped at another program's file, once you have seen the version it set aside")
        _json_flag(sub)
    adopt = vault_commands.add_parser("adopt", help="manage an existing vault with its own layout (writes only .nexo/)")
    adopt.add_argument("path", type=Path)
    adopt.add_argument("--extension", help="vault-relative .py file that `nexo run` loads")
    _json_flag(adopt)
    note = vault_commands.add_parser("note", help="create an inbox, knowledge, or reference note")
    note.add_argument("path", type=Path)
    note.add_argument("kind", choices=("inbox", "knowledge", "reference"))
    note.add_argument("title")
    note.add_argument("--body", default="")
    note.add_argument("--source", help="source URL or citation (required for reference notes)")
    _json_flag(note)
    update = vault_commands.add_parser("update", help="plan a product update; --apply applies it")
    update.add_argument("path", type=Path)
    update.add_argument("--apply", action="store_true", help="apply the planned update transactionally")
    _json_flag(update)
    resolve = vault_commands.add_parser("resolve", help="mark an update conflict as resolved")
    resolve.add_argument("path", type=Path)
    resolve.add_argument("file", help="vault-relative path of the conflicted file")
    resolve.add_argument("--take-upstream", action="store_true", help="replace the local file with the product version")
    _json_flag(resolve)
    migrate = vault_commands.add_parser("migrate", help="plan a state schema migration; --apply applies it")
    migrate.add_argument("path", type=Path)
    migrate.add_argument("--apply", action="store_true")
    _json_flag(migrate)
    rollback = vault_commands.add_parser("rollback", help="undo a change (degree, calendar, projects, discovery, index, update) whose files are unchanged since")
    rollback.add_argument("path", type=Path)
    rollback.add_argument("transaction_id", nargs="?", help="the `transaction` of the change; without it, lists what can be undone")
    _json_flag(rollback)


def _project_parser(commands):
    project = commands.add_parser("project", help="work with an independent Git project")
    project_commands = project.add_subparsers(dest="project_command", required=True, metavar="ACTION")
    pinit = project_commands.add_parser("init", help="create .nexo-project.toml in the checkout")
    pinit.add_argument("--name", required=True)
    pcheck = project_commands.add_parser("check", help="validate the profile and report Git state")
    pcontext = project_commands.add_parser("context", help="print a bounded project context pack")
    pcontext.add_argument("--base", help="also summarize changes since this revision")
    contract = project_commands.add_parser("contract", help="create a task contract for the current HEAD")
    contract.add_argument("--output", required=True, type=Path, help="new contract file; keep it outside worker checkouts")
    contract.add_argument("--objective", required=True)
    scope = project_commands.add_parser("scope", help="check changes against a task contract")
    scope.add_argument("contract", type=Path)
    review = project_commands.add_parser("review-context", help="emit contract, scope result, and context for a reviewer")
    review.add_argument("contract", type=Path)
    decision = project_commands.add_parser("decision", help="add docs/decisions/<date>-<title>.md")
    decision.add_argument("--title", required=True)
    decision.add_argument("--context", required=True)
    decision.add_argument("--decision", required=True)
    for sub in (pinit, pcheck, pcontext, contract, scope, review, decision):
        _path_flag(sub)
        _json_flag(sub)
    wrap = project_commands.add_parser("wrapup", help="record a task wrap-up note in a vault")
    wrap.add_argument("vault", type=Path)
    wrap.add_argument("--task", required=True)
    wrap.add_argument("--objective", required=True)
    for option in ("completed", "tests", "results", "decisions", "open-issues", "risks", "lessons", "integration-updates"):
        wrap.add_argument("--" + option, action="append", required=True, metavar="TEXT", help="repeatable")
    wrap.add_argument("--files", action="append", default=[], metavar="PATH", help="repeatable")
    wrap.add_argument("--next-action", required=True)
    _json_flag(wrap)


def _agent_parser(commands):
    agent = commands.add_parser("agent", help="install portable agent instructions and skills")
    agent_commands = agent.add_subparsers(dest="agent_command", required=True, metavar="ACTION")
    install = agent_commands.add_parser("install", help="add AGENTS.md (if absent) and .nexo/skills/ to a directory")
    install.add_argument("target", type=Path)
    _json_flag(install)


def _obsidian_parser(commands):
    obsidian = commands.add_parser("obsidian", help="install Nexo's Obsidian plugins and CSS snippet")
    obsidian_commands = obsidian.add_subparsers(dest="obsidian_command", required=True, metavar="ACTION")
    oinstall = obsidian_commands.add_parser(
        "install",
        help="copy Nexo's Obsidian plugins and CSS snippet into an adopted vault and enable them",
    )
    oinstall.add_argument("path", type=Path)
    oinstall.add_argument(
        "--no-enable",
        dest="enable",
        action="store_false",
        help="do not modify .obsidian/community-plugins.json or .obsidian/appearance.json",
    )
    oinstall.add_argument("--plugins", metavar="IDS", help="comma-separated plugin ids to install (default: all)")
    oinstall.add_argument("--no-snippet", dest="snippet", action="store_false", help="do not install the CSS snippet")
    _json_flag(oinstall)


def _packages_parser(commands):
    packages = commands.add_parser("packages", help="list, add, remove and verify Nexo packages and agent skills")
    package_commands = packages.add_subparsers(dest="packages_command", required=True, metavar="ACTION")
    pcat = package_commands.add_parser("catalog", aliases=["list"], help="show the package catalog and the detected agents")
    pstatus = package_commands.add_parser("status", help="show installed packages, skills and their links")
    pverify = package_commands.add_parser("verify", help="check installed skills and agent links")
    pplan = package_commands.add_parser("plan", help="show what adding or removing packages would do (writes nothing)")
    papply = package_commands.add_parser("apply", help="add and remove packages, and repair or update installed ones")
    papply.add_argument(
        "--no-obsidian",
        dest="obsidian",
        action="store_false",
        help="skip copying Obsidian plugins into adopted vaults (handled by installer stage 6)",
    )
    padd = package_commands.add_parser("add", help="install packages (with their dependencies)")
    padd.add_argument("ids", help="comma-separated package ids, or `recommended`")
    premove = package_commands.add_parser("remove", help="remove optional packages")
    premove.add_argument("ids", help="comma-separated package ids")
    for sub in (pplan, papply):
        sub.add_argument("--add", default="", metavar="IDS", help="comma-separated package ids, or `recommended`")
        sub.add_argument("--remove", default="", metavar="IDS", help="comma-separated package ids")
    for sub in (pplan, papply, padd, premove):
        sub.add_argument("--agents", metavar="IDS", help="agents that get skill links (default: every detected one)")
    for sub in (papply, padd, premove):
        sub.add_argument("--yes", action="store_true", help="make the change; without it, only show the plan")
    for sub in (pcat, pstatus, pverify, pplan, papply, padd, premove):
        sub.add_argument("--vault", type=Path, help="vault for Obsidian components (default: the configured vault)")
        _json_flag(sub)


def _orchestrate_parser(commands):
    orch = commands.add_parser("orchestrate", help="orchestration profiles, workers, runtimes and routing decisions")
    orch_commands = orch.add_subparsers(dest="orchestrate_command", required=True, metavar="ACTION")
    oprofiles = orch_commands.add_parser("profiles", help="list the profiles and which one is active")
    oshow = orch_commands.add_parser("show", help="show the effective policy, its workers and source files")
    oruntimes = orch_commands.add_parser("runtimes", help="report what each execution runtime can do here")
    oroute = orch_commands.add_parser("route", help="decide who should do a task under the policy (launches nothing)")
    oroute.add_argument("category", help="task category: explore, docs, implement, test, fix, review, security, ...")
    oroute.add_argument("--risk", default="medium", choices=("low", "medium", "high"))
    oroute.add_argument("--size", default="medium", choices=("trivial", "small", "medium", "large"))
    oset = orch_commands.add_parser("set", help="choose a profile or add a worker (global, or --project)")
    oset.add_argument("--profile", help="profile id to make active")
    oset.add_argument("--add-worker", metavar="NAME", help="append a [workers.NAME] table")
    oset.add_argument("--primary", metavar="MODEL", help="record the primary (orchestrating) model; informational")
    oset.add_argument("--primary-family", metavar="FAMILY", help="the primary model's family, e.g. anthropic; lets "
                                                                 "reviews prefer workers of another family")
    oset.add_argument("--orca-worktree", choices=("child", "shared"),
                      help="Orca workers: child worktree for every worker (shown nested in Orca) or shared for read-only ones")
    oset.add_argument("--runtime", choices=("orca", "claude-code", "manual"))
    oset.add_argument("--agent", help="runtime agent id (Orca: from `orca agent installed`)")
    oset.add_argument("--model", help="model id (Orca: from `orca agent models`); omit for the agent's default")
    oset.add_argument("--effort", help="reasoning effort (requires --model)")
    oset.add_argument("--tier", choices=("free", "low", "standard", "strong"))
    oset.add_argument("--categories", metavar="IDS", help="comma-separated categories this worker may take")
    oset.add_argument("--family", help="model family, e.g. the provider, for cross-family reviews")
    oset.add_argument("--yes", action="store_true", help="write the change (preview it without --yes first)")
    oenable = orch_commands.add_parser("enable", help="add the standing orchestration instruction to agent instruction files")
    oenable.add_argument("--agents", metavar="IDS", help="claude, codex, gemini (default: every agent folder found)")
    oenable.add_argument("--project", type=Path, help="write the project's AGENTS.md instead of the agents' global files")
    oenable.add_argument("--disable", action="store_true", help="remove the block instead")
    oenable.add_argument("--yes", action="store_true", help="write the change (preview it without --yes first)")
    _json_flag(oenable)
    for sub in (oprofiles, oshow, oroute):
        sub.add_argument("--project", type=Path, help="project checkout whose .nexo/orchestration.toml applies")
    oset.add_argument("--project", type=Path, help="write the project's .nexo/orchestration.toml instead of the global file")
    for sub in (oruntimes, oroute):
        sub.add_argument("--probe", action="store_true", help="ask Orca (read-only) for its agents and models")
    oruntimes.add_argument("--project", type=Path, help="project whose workers' agents are probed")
    for sub in (oprofiles, oshow, oruntimes, oroute, oset):
        _json_flag(sub)


def _discover_parser(commands):
    disc = commands.add_parser("discover", help="discovery inbox: capture leads, track research records and decisions")
    disc_commands = disc.add_subparsers(dest="discover_command", required=True, metavar="ACTION")
    dinit = disc_commands.add_parser("init", help="create the discovery folder (inbox, settings, records); --yes writes")
    dinit.add_argument("--folder", help="vault-relative folder (default on standard vaults: 60-Discovery)")
    dinit.add_argument("--yes", action="store_true", help="write the change (preview it without --yes first)")
    dadd = disc_commands.add_parser("add", help="append a link or an idea to the discovery inbox")
    dadd.add_argument("text", help="a link (https://...) or an idea")
    dadd.add_argument("--title", help="optional short title")
    dadd.add_argument("--note", help="optional one-line personal note")
    dstatus = disc_commands.add_parser("status", help="inbox entries, records, states, duplicates and settings (read-only)")
    dstatus.add_argument("--state", help="only entries and records in this state (pending, researching, evaluated, ...)")
    dlookup = disc_commands.add_parser("lookup", help="is this link or idea already captured or researched? (read-only)")
    dlookup.add_argument("text")
    drecord = disc_commands.add_parser("record", help="create the research record for an inbox entry, link or idea")
    drecord.add_argument("target", help="inbox entry id, link or idea")
    drecord.add_argument("--title")
    drecord.add_argument("--resource", help="repository, article, documentation, video, post, paper, tool, service, "
                                            "api, model, skill, plugin, integration, idea, other")
    drecord.add_argument("--origin", choices=("inbox", "agent", "conversation"), help="where the candidate came from")
    dmark = disc_commands.add_parser("mark", help="change a record's status and record why in its history")
    dmark.add_argument("target", help="record id, path or link")
    dmark.add_argument("state", help="researching, evaluated, accepted, rejected, deferred or implemented")
    dmark.add_argument("--reason", required=True, help="what was found, decided or changed (one line)")
    dmark.add_argument("--recommendation", help="with evaluated: adopt, adopt-subset, build-native, use-externally, "
                                                "already-covered, better-alternative, not-worth-it, unsafe, "
                                                "insufficient-evidence, revisit-later")
    dmark.add_argument("--confidence", choices=("low", "medium", "high"))
    dplan = disc_commands.add_parser("plan", help="candidates to research now and who does each subtask (read-only)")
    dplan.add_argument("--project", type=Path, help="project whose .nexo/orchestration.toml applies")
    for sub in (dinit, dadd, dstatus, dlookup, drecord, dmark, dplan):
        sub.add_argument("--vault", type=Path, help="vault (default: the one in your user configuration)")
        _json_flag(sub)


def _degree_parser(commands):
    deg = commands.add_parser("degree", help="degree plan, personal roadmap, academic history and the degree graph")
    deg_commands = deg.add_subparsers(dest="degree_command", required=True, metavar="ACTION")
    ginit = deg_commands.add_parser("init", help="create the degree folder (plans, progress); --yes writes")
    ginit.add_argument("--folder", help="vault-relative folder (default on standard vaults: 25-Courses/Degree)")
    gcheck = deg_commands.add_parser("check", help="validate a draft plan file: errors, cycles, warnings, review (read-only)")
    gcheck.add_argument("file", type=Path)
    gconvert = deg_commands.add_parser("convert", help="turn a CSV/TSV table of subjects into a draft plan JSON file")
    gconvert.add_argument("table", type=Path, help="header row with id and name, and optionally code, year, term, "
                          "credits, hours, kind, group, promotion, final_exam, free_exam, enroll_course, enroll_passed, "
                          "final_course, final_passed (prerequisites: subject ids) and notes")
    gconvert.add_argument("--output", type=Path, required=True, help="new JSON file (never overwritten)")
    gconvert.add_argument("--id", required=True, help="plan id, e.g. example-engineering-2023")
    gconvert.add_argument("--degree", required=True)
    gconvert.add_argument("--institution")
    gconvert.add_argument("--version", dest="plan_version", help="curriculum version or plan year")
    gconvert.add_argument("--duration", type=int, help="official duration in years")
    gimport = deg_commands.add_parser("import", help="store a reviewed draft plan in the vault (as a draft)")
    gimport.add_argument("file", type=Path)
    gimport.add_argument("--replace", action="store_true", help="replace an existing draft with the same id")
    gconfirm = deg_commands.add_parser("confirm", help="confirm a reviewed draft as an official plan (immutable afterwards)")
    gconfirm.add_argument("plan")
    gconfirm.add_argument("--activate", action="store_true", help="make it the active plan (default when none is active)")
    guse = deg_commands.add_parser("use", help="follow another confirmed plan, mapping your history onto it")
    guse.add_argument("plan")
    guse.add_argument("--map", action="append", default=[], metavar="OLD=NEW",
                      help="subject equivalence between plans; OLD= means no equivalent (repeatable)")
    guse.add_argument("--note", help="why the plan changed (one line)")
    gstatus = deg_commands.add_parser("status", help="plans, progress, every subject's status and availability (read-only)")
    gstatus.add_argument("--term", type=int, choices=range(1, 7), metavar="N", help="list only what can be enrolled in that term of the year")
    gshow = deg_commands.add_parser("show", help="one subject: requirements, status, what it unlocks, history (read-only)")
    gshow.add_argument("subject")
    grecord = deg_commands.add_parser("record", help="record a course attempt, a final exam or an equivalence")
    grecord.add_argument("subject")
    grecord.add_argument("kind", choices=("course", "final", "equivalence"))
    grecord.add_argument("outcome", help="course: in-progress, passed, promoted, failed, withdrawn, expired (the "
                                         "approval was lost); final: passed, "
                                         "failed, absent; equivalence: passed, course")
    gamend = deg_commands.add_parser("amend", help="correct a recorded event (previous values are kept)")
    gamend.add_argument("event")
    gamend.add_argument("--outcome")
    gvoid = deg_commands.add_parser("void", help="void a recorded event that was a mistake (it stays in the file)")
    gvoid.add_argument("event")
    for sub in (gamend, gvoid):
        sub.add_argument("--reason", required=True, help="why (one line, kept with the record)")
    for sub in (grecord, gamend):
        sub.add_argument("--grade", help="grade as given by the institution (number or short text)")
        sub.add_argument("--period", help="academic period, e.g. 2026-1")
        sub.add_argument("--date", help="YYYY-MM-DD")
        sub.add_argument("--source", help="equivalence: where it was taken or recognized")
        sub.add_argument("--note")
        sub.add_argument("--exception", help="record anyway, explaining the academic exception")
    grecord.add_argument("--free", action="store_true", help="final taken as a free exam (without the course)")
    gamend.add_argument("--free", choices=("yes", "no"), help="change whether the final was a free exam")
    gschedule = deg_commands.add_parser("schedule", help="plan, defer or unplan a subject in your personal roadmap")
    gschedule.add_argument("subject")
    gschedule.add_argument("planning", choices=("planned", "deferred", "none"))
    gschedule.add_argument("--period", help="personal period, e.g. 2027-1 (empty to clear)")
    gschedule.add_argument("--note")
    gcondition = deg_commands.add_parser("condition", help="mark a plan condition (language test, internship...) as met or not")
    gcondition.add_argument("condition")
    gcondition.add_argument("met", choices=("met", "unmet"))
    gcondition.add_argument("--date")
    gcondition.add_argument("--note")
    gextra = deg_commands.add_parser("extra", help="add a subject outside the plan (another degree, exchange, extra course)")
    gextra.add_argument("id")
    gextra.add_argument("--name", required=True)
    gextra.add_argument("--credits", type=float)
    gextra.add_argument("--counts", action="store_true", help="its credits count toward the degree")
    gextra.add_argument("--institution")
    gextra.add_argument("--note")
    gedit = deg_commands.add_parser("edit", help="change a draft plan (the graph's editor): create, revise, subjects, "
                                    "requirements, apply")
    gedit.add_argument("op", help="the change as JSON, for example '{\"action\": \"revise\"}'; an unknown action lists the valid ones")
    gedit.add_argument("--expected", help="the draft's revision as last read; refuses if it changed")
    gbatch = deg_commands.add_parser("batch", help="record many changes at once, all or nothing (a transcript, a "
                                     "term's results): a JSON list of changes from a file or - for stdin")
    gbatch.add_argument("file", help="JSON file with a list of changes, or - to read it from stdin")
    gbatch.add_argument("--expected", help="the history's revision as last read; refuses if it changed")
    gapi = deg_commands.add_parser("api", help="answer one request of the degree graph as JSON, read from stdin "
                                   "(the Obsidian plugin's interface)")
    gopen = deg_commands.add_parser("open", help="open the interactive degree graph (local web app; Ctrl-C stops it)")
    gopen.add_argument("--port", type=int, default=0, help="local port (default: any free port)")
    gopen.add_argument("--no-browser", action="store_true", help="print the address instead of opening a browser")
    for sub in (ginit, gimport, gconfirm, guse, grecord, gamend, gvoid, gschedule, gcondition, gextra, gedit, gbatch):
        sub.add_argument("--yes", action="store_true", help="write the change (preview it without --yes first)")
    for sub in (ginit, gimport, gconfirm, guse, gstatus, gshow, grecord, gamend, gvoid, gschedule, gcondition, gextra, gedit,
                gopen, gapi, gbatch):
        sub.add_argument("--vault", type=Path, help="vault (default: the one in your user configuration)")
    for sub in (ginit, gcheck, gconvert, gimport, gconfirm, guse, gstatus, gshow, grecord, gamend, gvoid, gschedule,
                gcondition, gextra, gedit, gopen, gapi, gbatch):
        _json_flag(sub)


def _calendar_parser(commands):
    cal = commands.add_parser("calendar", help="academic calendar and adaptive study plan (classes, exams, sessions)")
    cal_commands = cal.add_subparsers(dest="calendar_command", required=True, metavar="ACTION")
    cinit = cal_commands.add_parser("init", help="create the calendar folder; --yes writes")
    cinit.add_argument("--folder", help="vault-relative folder (default on standard vaults: 25-Courses/Calendar)")
    cstatus = cal_commands.add_parser("status", help="subjects, upcoming exams, today, plan version, what needs attention (read-only)")
    cagenda = cal_commands.add_parser("agenda", help="classes, exams, deadlines and study sessions between dates (read-only)")
    cagenda.add_argument("--from", dest="first", help="first day, YYYY-MM-DD (default today)")
    cagenda.add_argument("--to", dest="last", help="last day, YYYY-MM-DD")
    cagenda.add_argument("--days", type=int, help="number of days when --to is not given (default 7)")
    cagenda.add_argument("--subject", action="append", default=[], help="only this subject id (repeatable)")
    cagenda.add_argument("--type", action="append", default=[], dest="types",
                         help="classes, exams, finals, deadlines, study, theory, practice, reviews, events (repeatable)")
    cagenda.add_argument("--status", action="append", default=[], dest="statuses",
                         help="completed, pending, missed, partial, rescheduled (repeatable)")
    cagenda.add_argument("--search", help="text in titles, subjects or units")
    cagenda.add_argument("--auto-only", action="store_true", help="only subjects in automatic planning")
    cagenda.add_argument("--version", type=int, dest="plan_version", help="show plan version N as it was planned")
    cexport = cal_commands.add_parser("export", help="the calendar as an .ics file, to import in a phone (does not change the vault)")
    cexport.add_argument("--output", type=Path, help="file to write; replaces an earlier export (default: print it)")
    cexport.add_argument("--from", dest="first", help="first day, YYYY-MM-DD (default today)")
    cexport.add_argument("--to", dest="last", help="last day, YYYY-MM-DD")
    cexport.add_argument("--days", type=int, help="number of days when --to is not given (default 60)")
    cchange = cal_commands.add_parser("change", help="one change as JSON: subject, item, class, exam, event, availability, "
                                      "exception, settings, remove, archive, log, study, amend, void, move, lock, unlock, add")
    cchange.add_argument("op", help="the change, for example '{\"action\": \"exam\", \"id\": ...}' (see docs/calendar.md)")
    cchange.add_argument("--expected", help="the calendar's revision as last read; refuses if it changed")
    cbatch = cal_commands.add_parser("batch", help="many changes at once, all or nothing (a syllabus, a term's classes "
                                     "and exams): a JSON list from a file or - for stdin")
    cbatch.add_argument("file", help="JSON file with a list of changes, or - to read it from stdin")
    cbatch.add_argument("--expected", help="the calendar's revision as last read; refuses if it changed")
    cplan = cal_commands.add_parser("plan", help="generate the study plan (preview); --yes accepts it as a new version")
    cplan.add_argument("--from", dest="first", help="first day to plan, YYYY-MM-DD (default today)")
    cplan.add_argument("--full", action="store_true", help="re-place every pending session (default: keep valid ones)")
    cplan.add_argument("--reason", help="why this revision (one line, kept with the version)")
    cplan.add_argument("--allow-conflicts", action="store_true",
                       help="accept a plan where required work does not fit (the conflicts are kept with it)")
    cplan.add_argument("--expected", help="the calendar's revision as last read; refuses if it changed")
    clog = cal_commands.add_parser("log", help="record what happened to a session")
    clog.add_argument("session")
    clog.add_argument("status", choices=("completed", "partial", "missed", "cancelled", "deferred", "in-progress"))
    clog.add_argument("--minutes", type=int, help="actual minutes studied")
    clog.add_argument("--remaining", type=int, help="minutes of this content still left, in your estimate")
    clog.add_argument("--done", action="store_true", help="the whole content item is finished")
    clog.add_argument("--understanding", type=int, choices=range(1, 6), metavar="1-5")
    clog.add_argument("--difficulty", type=int, choices=range(1, 6), metavar="1-5")
    clog.add_argument("--until", help="deferred: not before this date")
    clog.add_argument("--date", help="when it happened (default: the session's date)")
    clog.add_argument("--note")
    cmove = cal_commands.add_parser("move", help="move a planned session to another day or time (it becomes locked)")
    cmove.add_argument("session")
    cmove.add_argument("--date", required=True)
    cmove.add_argument("--start", help="HH:MM (default: the first free time that day)")
    cmove.add_argument("--minutes", type=int)
    chistory = cal_commands.add_parser("history", help="plan versions: when, why and what changed (read-only)")
    cexplain = cal_commands.add_parser("explain", help="why a session is where it is (read-only)")
    cexplain.add_argument("session")
    csources = cal_commands.add_parser("sources", help="academic data already in the vault: degree subjects, course folders "
                                       "(read-only)")
    capi = cal_commands.add_parser("api", help="answer one request of the calendar page as JSON, read from stdin "
                                   "(the Obsidian plugin's interface)")
    copen = cal_commands.add_parser("open", help="open the calendar (local web app; Ctrl-C stops it)")
    copen.add_argument("--port", type=int, default=0, help="local port (default: any free port)")
    copen.add_argument("--no-browser", action="store_true", help="print the address instead of opening a browser")
    for sub in (cinit, cchange, cbatch, cplan, clog, cmove):
        sub.add_argument("--yes", action="store_true", help="write the change (preview it without --yes first)")
    for sub in (cinit, cstatus, cagenda, cexport, cchange, cbatch, cplan, clog, cmove, chistory, cexplain, csources, capi, copen):
        sub.add_argument("--vault", type=Path, help="vault (default: the one in your user configuration)")
        _json_flag(sub)


def _work_parser(commands):
    wk = commands.add_parser("work", help="project workspace: projects, tasks, specifications, prompts, workflows, evidence")
    wk_commands = wk.add_subparsers(dest="work_command", required=True, metavar="ACTION")
    winit = wk_commands.add_parser("init", help="create the project workspace folder; --yes writes")
    winit.add_argument("--folder", help="vault-relative folder (default on standard vaults: 20-Projects/Workspace)")
    wstatus = wk_commands.add_parser("status", help="projects with their stage, open tasks and active runs (read-only)")
    wshow = wk_commands.add_parser("show", help="one project: progress, milestones, blockers, approvals, runs (read-only)")
    wget = wk_commands.add_parser("get", help="one task, milestone, artifact, evidence, prompt, session or run (read-only)")
    wget.add_argument("id")
    wtasks = wk_commands.add_parser("tasks", help="filter, sort and group tasks (read-only)")
    wtasks.add_argument("--status", help="comma-separated states")
    wtasks.add_argument("--priority", help="comma-separated priorities")
    wtasks.add_argument("--role")
    wtasks.add_argument("--assignee")
    wtasks.add_argument("--milestone")
    wtasks.add_argument("--label")
    wtasks.add_argument("--verification", help="none, pending, passed, failed, waived")
    wtasks.add_argument("--run")
    wtasks.add_argument("--search")
    wtasks.add_argument("--due-before")
    wtasks.add_argument("--ready", action="store_true", help="only tasks that can start now")
    wtasks.add_argument("--archived", action="store_true", help="include archived tasks")
    wtasks.add_argument("--sort", default="priority", help="priority, due, updated, status, id, title")
    wtasks.add_argument("--group", help="status, priority, milestone, role, assignee, phase, verification, label")
    wtasks.add_argument("--limit", type=int)
    wboard = wk_commands.add_parser("board", help="tasks as Kanban columns (read-only)")
    wplan = wk_commands.add_parser("plan", help="ready and blocked tasks, parallel waves, critical path (read-only)")
    wplan.add_argument("--run")
    wkickoff = wk_commands.add_parser("kickoff", help="what must be settled with the user before work starts (read-only)")
    wcoverage = wk_commands.add_parser("coverage", help="each requirement, its tasks and how far they are (read-only)")
    wcoverage.add_argument("--milestone", help="only the requirements of this delivery")
    wlanes = wk_commands.add_parser("lanes", help="how the open work splits into branches and agents under the "
                                    "orchestration policy (read-only, starts nothing)")
    wlanes.add_argument("--run")
    wlanes.add_argument("--probe", action="store_true", help="confirm the workers' agents and models with Orca")
    wtrace = wk_commands.add_parser("trace", help="why a task exists and what verifies it (read-only)")
    wtrace.add_argument("id")
    wimpact = wk_commands.add_parser("impact", help="what a change to a task or artifact could affect (read-only)")
    wimpact.add_argument("id")
    wcontext = wk_commands.add_parser("context", help="the project's context pack for any agent (read-only)")
    wcontext.add_argument("--include-private", action="store_true")
    wactivity = wk_commands.add_parser("activity", help="history of changes, newest first (read-only)")
    wactivity.add_argument("--limit", type=int, default=50)
    wactivity.add_argument("--target")
    wchange = wk_commands.add_parser("change", help="one change as JSON (task.add, task.move, artifact.add, prompt.generate, "
                                     "run.start, run.complete...; see docs/work.md)")
    wchange.add_argument("op", help="the change, for example '{\"action\": \"task.add\", \"title\": ...}'")
    wbatch = wk_commands.add_parser("batch", help="many changes at once, all or nothing: a JSON list from a file or - for stdin")
    wbatch.add_argument("file")
    for sub in (wchange, wbatch):
        sub.add_argument("--expected", help="the project's revision as last read; refuses if it changed")
    wprompt = wk_commands.add_parser("prompt", help="a prompt version's text, a diff of two versions, or a freshness check")
    wprompt.add_argument("id")
    wprompt.add_argument("--version", type=int, dest="prompt_version")
    wprompt.add_argument("--diff", type=int, metavar="N", help="compare version N with --version (default: latest)")
    wprompt.add_argument("--check", action="store_true", help="is the prompt's context still current?")
    whandoff = wk_commands.add_parser("handoff", help="the text an implementation session receives (approved prompt + reporting)")
    whandoff.add_argument("session")
    wrepo = wk_commands.add_parser("inspect", help="what Nexo can tell about a checkout from Git and file names (read-only)")
    wrepo.add_argument("path", type=Path)
    wtemplates = wk_commands.add_parser("templates", help="workflow templates, or one with --show (read-only)")
    wtemplates.add_argument("--show", dest="template_id")
    wtemplates.add_argument("--version", type=int, dest="template_version")
    wtemplates.add_argument("--diff", dest="template_diff", help="compare with this template id")
    wroles = wk_commands.add_parser("roles", help="agent role profiles (read-only)")
    wrecommend = wk_commands.add_parser("recommend", help="which workflow template fits the work (read-only)")
    wrecommend.add_argument("--type", dest="project_type", default="software")
    wrecommend.add_argument("--size", default="medium", choices=("small", "medium", "large"))
    wrecommend.add_argument("--risk", default="medium", choices=("low", "medium", "high"))
    wrecommend.add_argument("--kind", help="a template id the work obviously is (bugfix, refactor...)")
    wrecommend.add_argument("--flag", action="append", default=[], dest="flags", help="security, ui... (repeatable)")
    wassign = wk_commands.add_parser("assign", help="route a stage's work under the orchestration policy and write the "
                                     "worker brief; --yes records the assignment (starts nothing)")
    wassign.add_argument("run")
    wassign.add_argument("--stage")
    wassign.add_argument("--task")
    wassign.add_argument("--lane", help="a lane of `nexo work lanes`: its tasks, role and brief in one assignment")
    wassign.add_argument("--role")
    wassign.add_argument("--probe", action="store_true", help="confirm the worker's agent and model with Orca")
    wevidence = wk_commands.add_parser("evidence", help="run a check in the repository and record the result")
    wev_commands = wevidence.add_subparsers(dest="evidence_command", required=True, metavar="KIND")
    werun = wev_commands.add_parser("run", help="run a command (no shell) and record its exit code: nexo work evidence "
                                    "run --project p --task T-1 --yes -- <command...>")
    werun.add_argument("--kind", default="test", help="test, build, lint, typecheck, security, performance, other")
    werun.add_argument("--name")
    werun.add_argument("--task", action="append", default=[], dest="tasks")
    werun.add_argument("--artifact", action="append", default=[], dest="artifacts")
    werun.add_argument("--run", dest="run_id")
    werun.add_argument("--stage")
    werun.add_argument("--cwd", help="repository-relative folder to run in")
    werun.add_argument("--timeout", type=int, default=900)
    werun.add_argument("argv", nargs=argparse.REMAINDER, metavar="-- COMMAND")
    wescope = wev_commands.add_parser("scope", help="run the task-contract scope check for a task and record it")
    wescope.add_argument("--task", required=True)
    wescope.add_argument("--contract", required=True, type=Path)
    wescope.add_argument("--path", type=Path, help="the worker's checkout (default: the project's repository)")
    wapi = wk_commands.add_parser("api", help="answer one request of the workspace page as JSON, read from stdin "
                                  "(the Obsidian plugin's interface)")
    wopen = wk_commands.add_parser("open", help="open the project workspace (local web app; Ctrl-C stops it)")
    wopen.add_argument("--port", type=int, default=0, help="local port (default: any free port)")
    wopen.add_argument("--no-browser", action="store_true", help="print the address instead of opening a browser")
    for sub in (wshow, wget, wtasks, wboard, wplan, wkickoff, wcoverage, wlanes, wtrace, wimpact, wcontext, wactivity, wchange, wbatch, wprompt,
                whandoff, wassign, werun, wescope):
        sub.add_argument("--project", help="project id (see `nexo work status`)")
    for sub in (winit, wchange, wbatch, wassign, werun, wescope):
        sub.add_argument("--yes", action="store_true", help="write the change (preview it without --yes first)")
    for sub in (winit, wstatus, wshow, wget, wtasks, wboard, wplan, wkickoff, wcoverage, wlanes, wtrace, wimpact, wcontext,
                wactivity, wchange, wbatch, wprompt, whandoff, wrepo, wtemplates, wroles, wrecommend, wassign, werun, wescope, wapi, wopen):
        sub.add_argument("--vault", type=Path, help="vault (default: the one in your user configuration)")
        _json_flag(sub)


def _other_parser(commands):
    run = commands.add_parser("run", help="run a command of the configured vault's extension")
    run.add_argument("arguments", nargs=argparse.REMAINDER, metavar="COMMAND [ARGS...]")

    doctor = commands.add_parser("doctor", help="report runtime support and optional vault health")
    doctor.add_argument("--vault", type=Path)
    _json_flag(doctor)

    privacy = commands.add_parser("privacy", help="scan files for secrets and personal data")
    privacy_commands = privacy.add_subparsers(dest="privacy_command", required=True, metavar="ACTION")
    scan = privacy_commands.add_parser("scan", help="scan a directory, file, or archive; values are never printed")
    scan.add_argument("path", type=Path)
    scan.add_argument("--denylist", type=Path, help="file listing relative paths that must not be published")
    _json_flag(scan)

    template = commands.add_parser("template", help="build or extract the standalone vault template")
    template_commands = template.add_subparsers(dest="template_command", required=True, metavar="ACTION")
    archive = template_commands.add_parser("archive", help="build the deterministic template ZIP")
    archive.add_argument("output", type=Path)
    archive.add_argument("--force", action="store_true", help="replace an existing archive")
    _json_flag(archive)
    extract = template_commands.add_parser("extract", help="extract a template ZIP into a new directory")
    extract.add_argument("archive", type=Path)
    extract.add_argument("destination", type=Path)
    _json_flag(extract)


def build_parser():
    parser = _Parser(prog="nexo", description="Deterministic tools for Obsidian vaults and Git projects.")
    parser.add_argument("--version", action="version", version="nexo {}".format(__version__))
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    for add in (_start_parser, _vault_parser, _project_parser, _agent_parser, _obsidian_parser, _packages_parser, _orchestrate_parser, _discover_parser, _degree_parser, _calendar_parser, _work_parser, _other_parser):
        add(commands)
    return parser


class _Report(str):
    """Plain-text output that still carries the command's ok flag, so the exit code matches --json."""

    def __new__(cls, text, ok):
        report = super().__new__(cls, text)
        report.ok = ok
        return report


def _emit(result, as_json):
    if as_json:
        print(json.dumps(result, ensure_ascii=True, sort_keys=True))
    elif isinstance(result, str):
        print(result, end="" if result.endswith("\n") else "\n")
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))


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


def _doctor(vault):
    from .audit import audit_vault

    git_path = shutil.which("git")
    git_version = None
    if git_path:
        result = subprocess.run([git_path, "--version"], capture_output=True, text=True)
        git_version = result.stdout.strip() or None
    platform_supported = os.name == "posix" and os.open in os.supports_dir_fd and hasattr(os, "O_NOFOLLOW")
    result = {
        "nexo_version": __version__,
        "python": sys.version.split()[0],
        "python_supported": sys.version_info >= (3, 11),
        "platform": sys.platform,
        "platform_supported": platform_supported,
        "git": git_version,
        "network_required": False,
    }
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
        from .projects import initialize_project
        return initialize_project(start, args.name)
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
        from .persistence import record_decision
        return record_decision(start, args.title, args.context, args.decision)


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
            raise ValidationError("The change must be JSON: {}".format(exc)) from exc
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
        text = sys.stdin.read()
    else:
        path = Path(source).expanduser()
        if not path.is_file():
            raise ValidationError("No file {}.".format(path))
        text = path.read_text(encoding="utf-8")
    try:
        return json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise ValidationError("The changes must be a JSON list: {}".format(exc)) from exc


def _calendar(args):
    from . import academic_calendar as cal
    action = args.calendar_command
    if action == "init":
        return _with_skill_note(cal.init(args.vault, args.folder, args.yes), "calendar")
    if action == "status":
        result = cal.status(args.vault)
        return result if args.json else _Report(cal.render_status(result), result.get("ok", True))
    if action == "agenda":
        result = cal.agenda(args.vault, args.first, args.last, args.days, version=args.plan_version,
                            subjects=args.subject, types=args.types, statuses=args.statuses, search=args.search,
                            auto_only=args.auto_only)
        return result if args.json else _Report(cal.render_agenda(result), True)
    if action == "export":
        result = cal.export(args.vault, args.output, args.first, args.last, args.days)
        return result["ics"] if "ics" in result and not args.json else result
    if action == "change":
        try:
            op = json.loads(args.op)
        except ValueError as exc:
            raise ValidationError("The change must be JSON: {}".format(exc)) from exc
        return cal.change(op, args.vault, args.yes, args.expected)
    if action == "batch":
        return cal.change_batch(_json_list(args.file), args.vault, args.yes, args.expected)
    if action == "plan":
        result = cal.plan(args.vault, args.yes, args.first, args.full, args.reason, args.allow_conflicts, args.expected)
        return result if args.json else _Report(cal.render_plan(result), result.get("ok", True))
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
        return cal.history(args.vault)
    if action == "explain":
        return cal.explain(args.session, args.vault)
    if action == "sources":
        return cal.sources(args.vault)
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
            raise ValidationError("The change must be JSON: {}".format(exc)) from exc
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
        print("nexo: {}".format(exc), file=sys.stderr)
        return exc.exit_code


def _show_warning(message, category, filename, lineno, file=None, line=None):
    print("nexo: warning: {}".format(message), file=sys.stderr)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] == ["run"]:  # everything after `run`, --help included, belongs to the extension
        return _run_extension(argv[1:])
    _Parser.json_requested = "--json" in argv
    warnings.showwarning = _show_warning
    try:
        sys.stdout.reconfigure(errors="backslashreplace")
    except (AttributeError, ValueError):  # pragma: no cover - replaced streams
        pass
    args = build_parser().parse_args(argv)
    as_json = getattr(args, "json", False)
    try:
        result = _COMMANDS[args.command](args)
    except NexoError as exc:
        error = {"ok": False, "error": str(exc), "exit_code": exc.exit_code}
        if as_json:
            _emit(error, True)
        else:
            print("nexo: {}".format(exc), file=sys.stderr)
        return exc.exit_code
    except OSError as exc:
        if as_json:
            _emit({"ok": False, "error": str(exc), "exit_code": USAGE_ERROR}, True)
        else:
            print("nexo: {}".format(exc), file=sys.stderr)
        return USAGE_ERROR
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # last resort: keep the one-JSON-object contract
        if os.environ.get("NEXO_DEBUG"):
            traceback.print_exc()
        message = "internal error ({}: {}); please report it, with the details that NEXO_DEBUG=1 shows".format(
            type(exc).__name__, exc)
        if as_json:
            _emit({"ok": False, "error": message, "exit_code": USAGE_ERROR}, True)
        else:
            print("nexo: {}".format(message), file=sys.stderr)
        return USAGE_ERROR
    try:
        _emit(result, as_json)
        sys.stdout.flush()
    except BrokenPipeError:  # `nexo ... | head`: the reader has what it wanted
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    if (isinstance(result, dict) and result.get("ok") is False) or getattr(result, "ok", True) is False:
        return CHECK_FAILED
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
