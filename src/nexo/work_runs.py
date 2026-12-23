"""Changes to documents, evidence, prompts, sessions and workflow runs."""

import hashlib
import json
from pathlib import Path

from . import prompts
from . import workflows as wf
from .errors import ValidationError
from .work_library import all_roles, resolve_template
from .work_model import (
    ARTIFACT_KINDS, ARTIFACT_STATES, ARTIFACT_TRANSITIONS, ASSIGNMENT_STATES, Check, EVIDENCE_STATUSES, MAX_BODY,
    RUNTIMES, SESSION_KINDS, actor, by_ident, current, find_item, next_id, require_user)
from .work_plan import AGREE, kickoff_state

ARTIFACT_FIELDS = ("kind", "title", "body", "status", "links", "tags", "private", "meta", "run", "task", "source")


def _artifact_add(ctx, op):
    check = Check()
    check.unknown(op, ARTIFACT_FIELDS, "artifact.add")
    kind = check.choice(op.get("kind"), "kind", tuple(ARTIFACT_KINDS))
    if op.get("kind") is None:
        check.fail("kind", "is required: one of " + ", ".join(ARTIFACT_KINDS))
    title = check.text(op.get("title"), "title", required=True, limit=200)
    body = check.text(op.get("body"), "body", limit=MAX_BODY, multiline=True) or ""
    links = sorted(set(check.texts(op.get("links"), "links", 50, 40)))
    tags = check.texts(op.get("tags"), "tags", 20, 40)
    private = check.flag(op.get("private"), "private")
    meta = op.get("meta") or {}
    if not isinstance(meta, dict) or len(json.dumps(meta)) > 4000:
        check.fail("meta", "must be a small object (likelihood, impact, mitigation, owner...)")
    check.done()
    family = ARTIFACT_KINDS[kind][0]
    status = op.get("status") or ("approved" if family == "knowledge" else "draft")
    if status not in ("draft", "proposed", "approved"):
        raise ValidationError("A new artifact starts as draft, proposed or approved.")
    if status == "approved" and family in ("spec", "decision"):
        require_user(op, "approve a {}".format(kind))
    for link in links:
        find_item(ctx.data["artifacts"], link, "artifact")
    aid = next_id(ctx.data, ARTIFACT_KINDS[kind][1])
    art = {"id": aid, "kind": kind, "title": title, "body": body, "status": status, "version": 1, "links": links,
           "tags": tags, "private": private, "meta": meta, "created": ctx.now, "updated": ctx.now, "revisions": [],
           "by": actor(op)}
    for key in ("run", "task", "source"):
        if op.get(key):
            art[key] = str(op[key])[:40]
    if art.get("run"):
        find_item(ctx.runs["runs"], art["run"], "run")
    if art.get("task"):
        find_item(ctx.data["tasks"], art["task"], "task")
    ctx.data["artifacts"].append(art)
    ctx.result.setdefault("created", []).append(aid)
    ctx.log(actor(op), "artifact.add", aid, "{} {}".format(kind, title))


def _artifact_update(ctx, op):
    check = Check()
    check.unknown(op, ("id", "title", "body", "links", "tags", "private", "meta", "run", "task", "note"),
                  "artifact.update")
    art = find_item(ctx.data["artifacts"], op.get("id"), "artifact")
    if art["status"] == "superseded":
        raise ValidationError("Artifact {} is superseded; change its successor {}.".format(
            art["id"], art.get("superseded_by")))
    new = {}
    if "title" in op:
        new["title"] = check.text(op.get("title"), "title", required=True, limit=200)
    if "body" in op:
        new["body"] = check.text(op.get("body"), "body", limit=MAX_BODY, multiline=True) or ""
    if "links" in op:
        new["links"] = sorted(set(check.texts(op.get("links"), "links", 50, 40)))
    if "tags" in op:
        new["tags"] = check.texts(op.get("tags"), "tags", 20, 40)
    if "private" in op:
        new["private"] = check.flag(op.get("private"), "private")
    if "meta" in op:
        if not isinstance(op["meta"], dict):
            check.fail("meta", "must be an object")
        new["meta"] = op["meta"]
    note = check.text(op.get("note"), "note", limit=600)
    check.done()
    for link in new.get("links", []):
        find_item(ctx.data["artifacts"], link, "artifact")
        if link == art["id"]:
            raise ValidationError("An artifact cannot link to itself.")
    if op.get("run"):
        find_item(ctx.runs["runs"], op["run"], "run")
    if op.get("task"):
        find_item(ctx.data["tasks"], op["task"], "task")
    for key in ("run", "task"):
        if key in op:
            art[key] = op[key] or None
    content_changed = any(new.get(k, art[k]) != art[k] for k in ("title", "body"))
    if content_changed:
        art["revisions"].append({"version": art["version"], "title": art["title"], "body": art["body"],
                                 "status": art["status"], "at": art["updated"], "note": note})
        art["version"] += 1
        family = ARTIFACT_KINDS[art["kind"]][0]
        if art["status"] == "approved" and family in ("spec", "decision"):
            art["status"] = "proposed"
            affected = [t["id"] for t in ctx.data["tasks"] if art["id"] in (t.get("requirements") or [])]
            ctx.warn("{} changed after approval: it is proposed again (version {}) and needs the user's approval. "
                     "Tasks that reference it: {}.".format(art["id"], art["version"], ", ".join(affected) or "none"))
            done = [t for t in affected if by_ident(ctx.data["tasks"])[t]["status"] == "done"]
            if done:
                ctx.warn("Done tasks {} were verified against the previous version.".format(", ".join(done)))
    art.update(new, updated=ctx.now)
    ctx.log(actor(op), "artifact.update", art["id"], "version {}".format(art["version"]) if content_changed
            else "metadata")


def _artifact_status(ctx, op):
    check = Check()
    check.unknown(op, ("id", "to", "reason", "superseded_by"), "artifact.status")
    art = find_item(ctx.data["artifacts"], op.get("id"), "artifact")
    to = check.choice(op.get("to"), "to", ARTIFACT_STATES)
    reason = check.text(op.get("reason"), "reason", limit=600)
    check.done()
    if to not in ARTIFACT_TRANSITIONS[art["status"]]:
        raise ValidationError("Artifact {} cannot go from {} to {}.".format(art["id"], art["status"], to))
    family = ARTIFACT_KINDS[art["kind"]][0]
    if to in ("approved", "rejected") and family in ("spec", "decision"):
        require_user(op, "approve or reject a {}".format(art["kind"]))
    if to == "superseded":
        successor = find_item(ctx.data["artifacts"], op.get("superseded_by"), "artifact")
        if successor["id"] == art["id"]:
            raise ValidationError("An artifact cannot supersede itself.")
        art["superseded_by"] = successor["id"]
    art["status"] = to
    art["updated"] = ctx.now
    art.setdefault("status_history", []).append({"at": ctx.now, "to": to, "by": actor(op), "reason": reason})
    ctx.log(actor(op), "artifact.status", art["id"], "-> {}".format(to) + (": " + reason if reason else ""))


EVIDENCE_FIELDS = ("kind", "name", "status", "summary", "tasks", "artifacts", "run", "stage", "command", "exit_code")


def evidence_add(ctx, op, captured=None):
    check = Check()
    check.unknown(op, EVIDENCE_FIELDS, "evidence.add")
    kind = check.choice(op.get("kind"), "kind", wf.EVIDENCE_KINDS)
    status = check.choice(op.get("status"), "status", EVIDENCE_STATUSES)
    name = check.text(op.get("name"), "name", limit=120) or kind
    summary = check.text(op.get("summary"), "summary", limit=4000, multiline=True)
    tasks = check.texts(op.get("tasks"), "tasks", 50, 40)
    artifacts = check.texts(op.get("artifacts"), "artifacts", 50, 40)
    if kind is None or status is None:
        check.fail("evidence", "kind and status are required")
    check.done()
    for t in tasks:
        find_item(ctx.data["tasks"], t, "task")
    for a in artifacts:
        find_item(ctx.data["artifacts"], a, "artifact")
    if op.get("run"):
        run = find_item(ctx.runs["runs"], op["run"], "run")
        if op.get("stage"):
            wf._stage(run, op["stage"])
    by = actor(op)
    if kind == "manual" and status == "passed" and by != "user":
        raise ValidationError("A manual check passes only when the user did it (\"by\": \"user\").")
    eid = next_id(ctx.data, "E")
    record = {"id": eid, "kind": kind, "name": name, "status": status, "summary": summary, "tasks": tasks,
              "artifacts": artifacts, "run": op.get("run"), "stage": op.get("stage"), "at": ctx.now, "by": by,
              "source": "reported"}
    if op.get("command"):
        record["command"] = str(op["command"])[:500]
    if captured:
        record.update(captured, source="captured", by="nexo")
        if status == "passed" and captured.get("changed_while_running"):
            ctx.warn("{} passed, but it verifies nothing: {} changed while it ran. Run it again without editing the project; if "
                     "the check itself writes a file, ignore that file in Git.".format(
                         eid, ", ".join(captured["changed_while_running"][:5])))
        elif status == "passed" and "code" not in captured and kind in wf.COMMAND_KINDS:
            ctx.warn("{} passed. The project is not in a Git repository, so Nexo cannot tell whether its files change after "
                     "this: run the check again after the last edit.".format(eid))
        if status == "passed" and captured.get("agreed") is False and not captured.get("changed_while_running"):
            ctx.warn("{} passed, but it verifies nothing yet: `{}` is not one of the project's agreed {} commands; "
                     "{}.".format(eid, record.get("command"), kind, AGREE))
    elif kind not in wf.JUDGEMENT_KINDS and status == "passed":
        ctx.warn("{} is a reported {} result: it is stored as a claim and does not verify anything until the "
                 "check is run through `nexo work evidence run`.".format(eid, kind))
    ctx.data["evidence"].append(record)
    ctx.result.setdefault("created", []).append(eid)
    ctx.log(record["by"], "evidence.add", eid, "{} {} {}{}".format(kind, name, status,
                                                                  " (captured)" if captured else ""))


# ---------------------------------------------------------------- prompts and sessions

def _prompt_generate(ctx, op):
    check = Check()
    check.unknown(op, ("id", "title", "type", "task", "run", "stage", "role", "include_repo", "files",
                       "include_private", "max_chars", "intent", "note"), "prompt.generate")
    ptype = check.choice(op.get("type"), "type", prompts.PROMPT_TYPES, None)
    title = check.text(op.get("title"), "title", limit=200)
    intent = check.text(op.get("intent"), "intent", limit=8000, multiline=True)
    files = check.texts(op.get("files"), "files", 12, 300)
    check.done()
    existing = find_item(ctx.data["prompts"], op["id"], "prompt") if op.get("id") else None
    task_id = op.get("task") or (existing or {}).get("task")
    run_id = op.get("run") or (existing or {}).get("run")
    ptype = ptype or (existing or {}).get("type")
    if ptype is None:
        raise ValidationError("Say which kind of prompt (\"type\"): " + ", ".join(prompts.PROMPT_TYPES))
    built = prompts.compose(ctx.data, ctx.runs, all_roles(ctx.library), ptype, task_id=task_id, run_id=run_id,
                            stage_id=op.get("stage"), role_id=op.get("role"), intent=intent,
                            include_repo=op.get("include_repo") is not False, files=files,
                            include_private=op.get("include_private") is True,
                            max_chars=op.get("max_chars") or prompts.DEFAULT_MAX_CHARS)
    if existing is None:
        pid = next_id(ctx.data, "P")
        existing = {"id": pid, "title": title or built["title"], "type": ptype, "task": task_id, "run": run_id,
                    "stage": op.get("stage"), "role": op.get("role"), "approved": None, "versions": [],
                    "created": ctx.now}
        ctx.data["prompts"].append(existing)
    elif title:
        existing["title"] = title
    version = _add_version(existing, built["text"], "generated", ctx, op, built)
    ctx.result.setdefault("created", []).append("{}@{}".format(existing["id"], version["n"]))
    ctx.result["prompt"] = {"id": existing["id"], "version": version["n"], "gaps": built["gaps"],
                            "assumptions": built["assumptions"], "warnings": built["warnings"],
                            "context": built["context"], "chars": len(built["text"])}
    ctx.log(actor(op), "prompt.generate", existing["id"], "version {} ({} chars, {} gaps)".format(
        version["n"], len(built["text"]), len(built["gaps"])))


def _add_version(prompt, text, state, ctx, op, built=None, parent=None):
    n = len(prompt["versions"]) + 1
    version = {"n": n, "state": state, "text": text, "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
               "created": ctx.now, "by": actor(op), "note": op.get("note"), "parent": parent}
    if built:
        version.update(sections=built["sections"], context=built["context"], gaps=built["gaps"],
                       assumptions=built["assumptions"], warnings=built["warnings"])
    prompt["versions"].append(version)
    prompt["updated"] = ctx.now
    return version


def version_of(prompt, n):
    if n is None:
        return prompt["versions"][-1]
    for v in prompt["versions"]:
        if v["n"] == n:
            return v
    raise ValidationError("Prompt {} has no version {}.".format(prompt["id"], n))


def _prompt_edit(ctx, op):
    check = Check()
    check.unknown(op, ("id", "text", "from", "note", "title", "type", "task", "run"), "prompt.edit")
    text = check.text(op.get("text"), "text", required=True, limit=prompts.HARD_MAX_CHARS, multiline=True)
    title = check.text(op.get("title"), "title", limit=200)
    check.done()
    if op.get("task"):
        find_item(ctx.data["tasks"], op["task"], "task")
    if op.get("run"):
        find_item(ctx.runs["runs"], op["run"], "run")
    if op.get("id"):
        prompt = find_item(ctx.data["prompts"], op["id"], "prompt")
        base = version_of(prompt, op.get("from"))
        if text == base["text"]:
            raise ValidationError("The text is the same as version {}.".format(base["n"]))
        parent = base["n"]
    else:
        ptype = op.get("type") or "feature"
        if ptype not in prompts.PROMPT_TYPES:
            raise ValidationError("type must be one of: " + ", ".join(prompts.PROMPT_TYPES))
        prompt = {"id": next_id(ctx.data, "P"), "title": title or "Prompt", "type": ptype,
                  "task": op.get("task"), "run": op.get("run"), "approved": None, "versions": [], "created": ctx.now}
        ctx.data["prompts"].append(prompt)
        parent = None
    findings = prompts.secret_findings(text)
    if findings:
        raise ValidationError("The text looks like it contains a secret ({}); remove it.".format(", ".join(findings)))
    version = _add_version(prompt, text, "edited" if parent else "draft", ctx, op, parent=parent)
    if parent:
        base = version_of(prompt, parent)
        for key in ("context", "sections", "gaps", "assumptions"):
            if key in base:
                version[key] = base[key]
    ctx.result.setdefault("created", []).append("{}@{}".format(prompt["id"], version["n"]))
    ctx.log(actor(op), "prompt.edit", prompt["id"], "version {} from {}".format(version["n"], parent or "scratch"))


def _prompt_approve(ctx, op):
    check = Check()
    check.unknown(op, ("id", "version", "accept_gaps", "note"), "prompt.approve")
    prompt = find_item(ctx.data["prompts"], op.get("id"), "prompt")
    check.done()
    require_user(op, "approve a prompt")
    version = version_of(prompt, op.get("version"))
    if version["state"] not in ("draft", "generated", "edited"):
        raise ValidationError("Version {} of {} is {}; only a draft, generated or edited version can be "
                              "approved.".format(version["n"], prompt["id"], version["state"]))
    blocking = [g for g in version.get("gaps") or [] if g.get("blocking")]
    if blocking and op.get("accept_gaps") is not True:
        raise ValidationError("Version {} has unresolved gaps: {}. Resolve them and generate a new version, or "
                              "approve with \"accept_gaps\": true if the user accepts them.".format(
                                  version["n"], "; ".join(g["text"] for g in blocking)))
    for v in prompt["versions"]:
        if v["state"] == "approved":
            v["state"] = "superseded"
            v["superseded_by"] = version["n"]
    version.update(state="approved", approved={"at": ctx.now, "by": "user", "note": op.get("note"),
                                               "accepted_gaps": bool(blocking)})
    prompt["approved"] = version["n"]
    ctx.log("user", "prompt.approve", prompt["id"], "version {}".format(version["n"]))


def _prompt_supersede(ctx, op):
    check = Check()
    check.unknown(op, ("id", "version", "reason"), "prompt.supersede")
    prompt = find_item(ctx.data["prompts"], op.get("id"), "prompt")
    reason = check.text(op.get("reason"), "reason", required=True, limit=600)
    check.done()
    version = version_of(prompt, op.get("version"))
    if version["state"] in ("executed", "superseded"):
        raise ValidationError("Version {} is already {}.".format(version["n"], version["state"]))
    version.update(state="superseded", superseded_reason=reason)
    if prompt["approved"] == version["n"]:
        prompt["approved"] = None
    ctx.log(actor(op), "prompt.supersede", prompt["id"], "version {}: {}".format(version["n"], reason))


SESSION_FIELDS = ("kind", "title", "prompt", "version", "task", "run", "stage", "runtime", "external", "parent", "summary")


def _session_start(ctx, op):
    check = Check()
    check.unknown(op, SESSION_FIELDS, "session.start")
    kind = check.choice(op.get("kind"), "kind", SESSION_KINDS, "ideation")
    runtime = check.choice(op.get("runtime"), "runtime", RUNTIMES, "manual")
    title = check.text(op.get("title"), "title", limit=200)
    external = check.text(op.get("external"), "external", limit=200)
    check.done()
    sess = {"id": next_id(ctx.data, "S"), "kind": kind, "title": title or kind.title() + " session",
            "runtime": runtime, "external": external, "state": "open", "started": ctx.now, "by": actor(op)}
    for key in ("task", "run", "stage", "parent"):
        if op.get(key):
            sess[key] = op[key]
    if sess.get("task"):
        find_item(ctx.data["tasks"], sess["task"], "task")
    if sess.get("run"):
        find_item(ctx.runs["runs"], sess["run"], "run")
    if sess.get("parent"):
        find_item(ctx.data["sessions"], sess["parent"], "session")
    if kind == "implementation":
        if not op.get("prompt"):
            raise ValidationError("An implementation session starts from an approved prompt (\"prompt\").")
        prompt = find_item(ctx.data["prompts"], op["prompt"], "prompt")
        n = op.get("version") or prompt["approved"]
        if n is None:
            raise ValidationError("Prompt {} has no approved version; the user approves one first.".format(prompt["id"]))
        version = version_of(prompt, n)
        if version["state"] not in ("approved", "executed"):
            raise ValidationError("Prompt {} version {} is {}, not approved.".format(prompt["id"], n, version["state"]))
        version["state"] = "executed"
        version.setdefault("sessions", []).append(sess["id"])
        sess.update(prompt=prompt["id"], version=n)
        sess.setdefault("task", prompt.get("task"))
        sess.setdefault("run", prompt.get("run"))
        if not sess.get("task"):
            sess.pop("task")
        if not sess.get("run"):
            sess.pop("run")
    elif op.get("prompt"):
        sess["prompt"] = find_item(ctx.data["prompts"], op["prompt"], "prompt")["id"]
    ctx.data["sessions"].append(sess)
    ctx.result.setdefault("created", []).append(sess["id"])
    ctx.result["session"] = sess["id"]
    ctx.log(actor(op), "session.start", sess["id"], "{} session ({})".format(kind, runtime))


REPORT_FIELDS = ("implemented", "files", "decisions", "tests", "limitations", "blockers", "followups")


def _session_report(ctx, op):
    check = Check()
    check.unknown(op, ("id", "summary", "artifacts", "state", "note") + REPORT_FIELDS, "session.report")
    sess = find_item(ctx.data["sessions"], op.get("id"), "session")
    summary = check.text(op.get("summary"), "summary", limit=8000, multiline=True)
    report = {k: check.texts(op.get(k), k, 100, 600) for k in REPORT_FIELDS if k in op}
    state = check.choice(op.get("state"), "state", ("reported", "closed", "abandoned"), "reported")
    artifacts = check.texts(op.get("artifacts"), "artifacts", 50, 40)
    check.done()
    if sess["state"] in ("closed", "abandoned"):
        raise ValidationError("Session {} is {}.".format(sess["id"], sess["state"]))
    for a in artifacts:
        find_item(ctx.data["artifacts"], a, "artifact")
    if summary:
        sess["summary"] = summary
    if report:
        sess.setdefault("report", {}).update(report)
    if artifacts:
        sess["artifacts"] = sorted(set(sess.get("artifacts", [])) | set(artifacts))
    sess["state"] = state
    sess["updated"] = ctx.now
    if state in ("closed", "abandoned"):
        sess["ended"] = ctx.now
    if report.get("tests"):
        ctx.warn("Tests listed in a session report are claims; record real results with `nexo work evidence run`.")
    ctx.log(actor(op), "session.report", sess["id"], state + (": " + summary[:100] if summary else ""))


# ---------------------------------------------------------------- runs

def _facts(ctx):
    return {"artifacts": ctx.data["artifacts"], "evidence": current(ctx.data)["evidence"], "tasks": ctx.data["tasks"],
            "prompts": [{"id": p["id"], "run": p.get("run"), "approved": p.get("approved")} for p in ctx.data["prompts"]]}


def _run_start(ctx, op):
    check = Check()
    check.unknown(op, ("template", "version", "task", "title", "rigor", "risk", "size", "flags", "milestone",
                       "skip_kickoff"), "run.start")
    usual = ctx.data["project"].get("rigor") or "standard"
    rigor = check.choice(op.get("rigor"), "rigor", wf.RIGOR, usual)
    if rigor in wf.RIGOR and wf.RIGOR.index(rigor) < wf.RIGOR.index(usual):
        require_user(op, "start a workflow with less rigor than its project ({})".format(usual))
    risk = check.choice(op.get("risk"), "risk", wf.RISK, "medium")
    size = check.choice(op.get("size"), "size", wf.SIZE, "medium")
    flags = check.texts(op.get("flags"), "flags", 10, 30)
    title = check.text(op.get("title"), "title", limit=200)
    skip = check.text(op.get("skip_kickoff"), "skip_kickoff", limit=600)
    check.done()
    template = resolve_template(ctx.library, op.get("template"), op.get("version"))
    if op.get("milestone"):
        find_item(ctx.data["milestones"], op["milestone"], "milestone")
    if template["kickoff"] and (rigor != "light" or ctx.data["project"].get("course")):
        state = kickoff_state(ctx.ws.root, ctx.data)
        if skip:
            require_user(op, "start without a complete kickoff")
            if not state["ready"]:
                ctx.warn("Started without a complete kickoff ({}): {}".format(", ".join(state["missing"]), skip))
        elif not state["ready"]:
            raise ValidationError("The project's kickoff is not complete, so {} cannot start: {}. See `nexo work "
                                  "kickoff --project {}`. Only the user can start anyway (\"skip_kickoff\": \"<reason>\", "
                                  "\"by\": \"user\").".format(template["id"], ", ".join(
                                      i["title"].lower() for i in state["items"] if i["state"] == "missing"),
                                      ctx.data["project"]["id"]))
    if op.get("task"):
        find_item(ctx.data["tasks"], op["task"], "task")
    rid = next_id(ctx.data, "W")
    profile = None
    repo = ctx.data["project"].get("repository")
    try:
        from . import orchestration
        profile = orchestration.effective(repo if repo and Path(repo).is_dir() else None)["profile"]
    except Exception:  # noqa: BLE001 - the profile is informational; a broken config must not block planning
        profile = None
    run = wf.new_run(rid, template, {"rigor": rigor, "risk": risk, "size": size, "flags": flags}, ctx.now,
                     task=op.get("task"), title=title, profile=profile, milestone=op.get("milestone"))
    if skip and template["kickoff"]:
        run["skip_kickoff"] = skip
    ctx.runs["runs"].append(run)
    if op.get("task"):
        task = find_item(ctx.data["tasks"], op["task"], "task")
        if not task.get("run"):
            task["run"] = rid
    ctx.result.setdefault("created", []).append(rid)
    ctx.result["run"] = wf.summary(run)
    skipped = [s["id"] for s in run["stages"] if s["state"] == "skipped"]
    if skipped:
        ctx.warn("Stages skipped for this run: {}.".format(", ".join(skipped)))
    ctx.log(actor(op), "run.start", rid, "{} v{} ({} risk, {}, {})".format(template["id"], template["version"], risk,
                                                                              size, rigor))


RUN_ACTIONS = {"run.complete": "complete", "run.fail": "fail", "run.approve": "approve", "run.reject": "reject",
               "run.input": "request_input", "run.resume": "resume", "run.pause": "pause", "run.cancel": "cancel",
               "run.retry": "retry", "run.rerun": "rerun", "run.skip": "skip"}


def _run_op(ctx, op):
    check = Check()
    check.unknown(op, ("run", "stage", "note", "outputs"), op["action"])
    note = check.text(op.get("note"), "note", limit=2000, multiline=True)
    outputs = check.texts(op.get("outputs"), "outputs", 50, 40)
    check.done()
    run = find_item(ctx.runs["runs"], op.get("run"), "run")
    for out in outputs:
        find_item(ctx.data["artifacts"], out, "artifact")
    approvals = ctx.data["project"].get("approvals", wf.DEFAULT_APPROVALS)
    result = wf.transition(run, RUN_ACTIONS[op["action"]], _facts(ctx), ctx.now, op.get("stage"), note, actor(op),
                           outputs, approvals)
    ctx.result.setdefault("runs", []).append(result)
    if result.get("status") == "gate_unmet":
        ctx.result["gate_unmet"] = True
    ctx.log(actor(op), op["action"], run["id"], "{} -> {}".format(result.get("passed") or op.get("stage") or "",
                                                                   result.get("status")))


def _assignment(ctx, op):
    check = Check()
    check.unknown(op, ("run", "id", "stage", "task", "role", "status", "worker", "runtime", "decision", "brief",
                       "report", "note", "external", "lane", "tasks"), "assignment")
    run = find_item(ctx.runs["runs"], op.get("run"), "run")
    status = check.choice(op.get("status"), "status", ASSIGNMENT_STATES, "planned")
    note = check.text(op.get("note"), "note", limit=2000, multiline=True)
    check.done()
    by = actor(op)
    if op.get("id"):
        item = find_item(run["assignments"], op["id"], "assignment")
        order = ASSIGNMENT_STATES.index
        if item["status"] in ("accepted", "rejected"):
            raise ValidationError("Assignment {} is already {}.".format(item["id"], item["status"]))
        if status not in ("accepted", "rejected") and order(status) < order(item["status"]):
            raise ValidationError("Assignment {} is {}; it cannot go back to {}.".format(item["id"], item["status"],
                                                                                         status))
        if status == "accepted":
            _accept_guard(ctx, run, item)
        if status == "rejected" and not note:
            raise ValidationError("Say why the result is rejected (\"note\").")
        if op.get("report") is not None:
            if not isinstance(op["report"], dict):
                raise ValidationError("report must be an object (implemented, files, tests, limitations...).")
            check.unknown(op["report"], REPORT_FIELDS + ("summary",), "report")
            item["report"] = {k: check.texts(v, "report." + k, 100, 600) for k, v in op["report"].items()
                              if k in REPORT_FIELDS + ("summary",)}
            check.done()
        for key in ("worker", "runtime", "external"):
            if op.get(key):
                item[key] = str(op[key])[:120]
        item["status"] = status
        item.setdefault("history", []).append({"at": ctx.now, "to": status, "by": by, "note": note})
        ctx.log(by, "assignment", item["id"], "{} {}".format(run["id"], status))
        return
    stage = wf._stage_def(run, op.get("stage") or (wf.current(run) or {}).get("id"))
    task = find_item(ctx.data["tasks"], op["task"], "task") if op.get("task") else None
    role_id = op.get("role") or (task or {}).get("role") or stage["role"]
    role = all_roles(ctx.library).get(role_id)
    if role is None:
        raise ValidationError("Unknown role {!r}.".format(role_id))
    aid = "{}-A{}".format(run["id"], len(run["assignments"]) + 1)
    item = {"id": aid, "stage": stage["id"], "task": task["id"] if task else None, "role": role_id,
            "category": role["category"], "writes": role["writes"], "status": "planned", "created": ctx.now,
            "decision": op.get("decision") if isinstance(op.get("decision"), dict) else None,
            "worker": op.get("worker"), "runtime": op.get("runtime"), "brief": (op.get("brief") or "")[:MAX_BODY],
            "history": [{"at": ctx.now, "to": "planned", "by": by, "note": note}]}
    if op.get("lane"):
        item.update(lane=str(op["lane"])[:60], tasks=[find_item(ctx.data["tasks"], t, "task")["id"]
                                                      for t in op.get("tasks") or []])
    run["assignments"].append(item)
    ctx.result.setdefault("created", []).append(aid)
    ctx.log(by, "assignment", aid, "{} {} -> {}".format(stage["id"], role_id, item.get("worker") or "unassigned"))


def _accept_guard(ctx, run, item):
    """A worker's result is accepted on evidence: a writing worker needs a passed scope check for its task."""
    if not item.get("writes"):
        return
    if not item.get("task"):
        raise ValidationError("Assignment {} writes files but has no task; scope checks are recorded per "
                              "task.".format(item["id"]))
    evidence = current(ctx.data)["evidence"]
    verdicts = {t: wf.latest_verdict([e for e in evidence if t in (e.get("tasks") or [])], "scope")[0]
                for t in dict.fromkeys([item["task"]] + (item.get("tasks") or []))}
    late = [t for t, verdict in verdicts.items() if verdict == "failed" or (t == item["task"] and verdict != "passed")]
    if late:
        raise ValidationError("Assignment {} wrote files: record a passing scope check of its current changes for task "
                              "{} first (`nexo work evidence scope`).".format(item["id"], ", ".join(late)))


HANDLERS = {
    "artifact.add": _artifact_add, "artifact.update": _artifact_update, "artifact.status": _artifact_status,
    "evidence.add": evidence_add,
    "prompt.generate": _prompt_generate, "prompt.edit": _prompt_edit, "prompt.approve": _prompt_approve,
    "prompt.supersede": _prompt_supersede,
    "session.start": _session_start, "session.report": _session_report,
    "run.start": _run_start, "assignment": _assignment,
}
HANDLERS.update({name: _run_op for name in RUN_ACTIONS})
