# Change format (`nexo work change` / `batch`)

A change is a JSON object with `"action"`. `nexo work change '<json>' --project <id> --json` previews it; add `--yes` to write. `nexo work batch <file> --project <id>` applies a JSON list in order, all or nothing (`project.create` must come first when it is in the list, and then `--project` is not needed). `"by"` is `"agent"` by default; send `"user"` only for decisions the user made in the conversation. Ids are assigned by Nexo: tasks `T-n`, milestones `M-n`, requirements `REQ-n`, other specifications `SPEC-n`, decisions `ADR-n`, knowledge `K-n`, risks `RISK-n`, evidence `E-n`, prompts `P-n`, sessions `S-n`, runs `W-n`.

## Project

```json
{"action": "project.create", "id": "notes-api", "name": "Notes API", "type": "software", "stage": "requirements",
 "rigor": "standard", "repository": "<absolute path>", "objectives": ["..."], "stack": ["python"],
 "instructions": "Project rules for every prompt", "target": "2027-03-26"}
{"action": "project.update", "stage": "implementation", "approvals": ["push", "merge", "release", "deploy"]}
```

A repository folder that is not there, one that another project uses, or a target before the start gives a warning in the preview: show it to the user before `--yes`. `{"action": "project.delete", "by": "user"}`, alone, takes out a project created by mistake: only an empty one, with a notebook where nobody wrote. Archive any other (`"status": "archived"`). `nexo vault rollback` brings it back.

`project.create` also creates the project's private notebook beside the workspace; `"notebook": false` leaves it out, and a folder path puts it elsewhere.

Types: software, research, academic, infrastructure, automation, personal, other. Stages: idea, discovery, requirements, design, implementation, verification, delivery, maintenance, closed. A `personal` project starts with `light` rigor unless you say another. `status: "completed"` needs no open tasks and `"by": "user"`. Lowering `rigor` (here or in `run.start`), removing one of the `approvals` and changing `repository` once there is evidence are the user's decisions too: ask, then send `"by": "user"`. `course` (a vault folder) and `sources` (`[{"path", "role", "note"}]`, vault paths) join the project to a course; `worker_commits` says whether workers may commit in their own branch.

## Tasks

```json
{"action": "task.add", "title": "Implement GET /export", "description": "...", "priority": "high", "kind": "feature",
 "role": "developer", "milestone": "M-1", "depends_on": ["T-1"], "requirements": ["REQ-1"],
 "acceptance": ["Returns CSV with a header row"], "paths": ["src/notes/export.py"], "checks": ["test"],
 "estimate": 4, "due": "2027-02-05", "labels": ["api"]}
{"action": "task.update", "id": "T-2", "assignee": "sam"}
{"action": "task.move", "id": "T-2", "to": "in_progress"}
{"action": "task.move", "id": "T-2", "to": "blocked", "reason": "waiting for credentials"}
{"action": "task.criteria", "id": "T-2", "criterion": "c1", "met": true}
{"action": "task.comment", "id": "T-2", "text": "..."}
{"action": "task.waive", "id": "T-2", "reason": "...", "by": "user"}
{"action": "task.archive", "id": "T-9", "reason": "duplicate"}
```

Once a task has started, taking out one of its `checks` or a criterion that is not met needs `"by": "user"`: ask first, never loosen it to finish. A scope check alone never finishes a task.

States and moves: backlog → ready, in_progress, cancelled; ready → backlog, in_progress, blocked, cancelled; in_progress → ready, blocked, in_review, verification, cancelled; blocked → ready, in_progress, cancelled; in_review → in_progress, verification, done, cancelled; verification → in_progress, in_review, done, cancelled; done → in_progress (reason); cancelled → backlog (reason). `in_progress` needs every dependency done. `done` needs: criteria met (required unless rigor is light), verification passed or waived, subtasks closed. Priorities: urgent, high, medium, low, none.

Reopening a `done` task sets aside the evidence it had: only what is checked afterwards finishes it again. `"mistake": true` with `"by": "user"` keeps it, for a task that was finished by a slip.

## Milestones

```json
{"action": "milestone.add", "title": "Version 0.6.0", "tasks": ["T-4", "T-7"]}
{"action": "milestone.add", "title": "Export released", "target": "2027-02-12", "criteria": ["..."], "deliverables": ["..."]}
{"action": "milestone.update", "id": "M-1", "tasks": ["T-4", "T-7", "T-9"]}
{"action": "milestone.update", "id": "M-1", "criterion": "c1", "met": true}
{"action": "milestone.update", "id": "M-1", "deliverable": "d1", "done": true, "artifact": "K-3"}
{"action": "milestone.update", "id": "M-1", "close": true, "by": "user"}
{"action": "milestone.update", "id": "M-1", "target": "2027-02-19"}
{"action": "milestone.delete", "id": "M-1", "by": "user"}
```

The user calls them deliveries, and one may be only a name for some tasks ("Bug fixes", "Version 0.6.0"): the other fields are optional. `tasks` is the whole list: a task that you leave out goes out of the delivery, and one that was in another delivery moves. To add a single task, `task.update` with `milestone` is enough. `nexo work get "Version 0.6.0" --project <id> --json` gives a delivery with its tasks, by title or id. Deleting one leaves its tasks without a milestone; one that a run or a requirement uses cannot be deleted.

## Artifacts (specifications, decisions, knowledge, risks)

```json
{"action": "artifact.add", "kind": "requirement", "title": "Export notes as CSV", "body": "...", "links": ["SPEC-1"],
 "run": "W-1", "task": "T-2", "private": false}
{"action": "artifact.update", "id": "REQ-1", "body": "...", "note": "why"}
{"action": "artifact.status", "id": "REQ-1", "to": "approved", "by": "user"}
{"action": "artifact.status", "id": "ADR-1", "to": "superseded", "superseded_by": "ADR-2"}
```

Kinds — specification: brief, problem, vision, story, requirement, nfr, use-case, constraint, assumption, acceptance, architecture, api, data-model, security, threat-model, test-strategy, plan, dod; decision: decision; knowledge: overview, conventions, environment, current-state, limitation, open-question, tech-debt, integration, research, review, note, changelog; risk (with `meta`: likelihood, impact, mitigation). Specifications and decisions start as draft and are approved by the user; changing an approved one makes it `proposed` again with the old version kept. States: draft, proposed, approved, superseded, rejected.

## Evidence

Prefer `nexo work evidence run` (captured). A pass counts only when its command is one the user agreed for that kind (projects with `light` rigor accept any). Show the user the exact command first, then record it; the list replaces the previous one. A command that runs in a folder of the repository (`--cwd backend`) is agreed with its folder, `"cd backend && python -m pytest"`:

```json
{"action": "project.update", "check_commands": {"test": ["python -m unittest"]}, "by": "user"}
```

Manual and review results, or results Nexo cannot run, are recorded as:

```json
{"action": "evidence.add", "kind": "review", "status": "passed", "summary": "no blocking findings", "tasks": ["T-2"], "run": "W-1"}
{"action": "evidence.add", "kind": "manual", "status": "passed", "summary": "export opened in a spreadsheet", "tasks": ["T-2"], "by": "user"}
{"action": "evidence.add", "kind": "test", "status": "needs_infra", "summary": "needs the staging database", "tasks": ["T-2"]}
```

Kinds: test, build, lint, typecheck, scope, review, security, performance, manual, other. Statuses: passed, failed, skipped, not_applicable, needs_infra, not_run.

## Prompts and sessions

```json
{"action": "prompt.generate", "type": "feature", "task": "T-2", "intent": "...", "files": ["docs/api.md"], "max_chars": 48000}
{"action": "prompt.generate", "id": "P-1"}
{"action": "prompt.edit", "id": "P-1", "from": 2, "text": "...", "note": "added logging requirement"}
{"action": "prompt.approve", "id": "P-1", "version": 3, "by": "user"}
{"action": "prompt.supersede", "id": "P-1", "version": 1, "reason": "..."}
{"action": "session.start", "kind": "ideation", "title": "Export design"}
{"action": "session.start", "kind": "implementation", "prompt": "P-1", "runtime": "claude-code", "parent": "S-1"}
{"action": "session.report", "id": "S-2", "summary": "...", "implemented": [], "files": [], "decisions": [], "tests": [],
 "limitations": [], "blockers": [], "followups": [], "artifacts": [], "state": "reported"}
```

## Workflow runs and assignments

```json
{"action": "run.start", "template": "feature", "task": "T-2", "risk": "medium", "size": "medium", "rigor": "standard", "flags": ["ui"]}
{"action": "run.complete", "run": "W-1", "outputs": ["REQ-1"], "note": "..."}
{"action": "run.fail", "run": "W-1", "note": "2 tests fail"}
{"action": "run.approve", "run": "W-1", "by": "user"}
{"action": "run.rerun", "run": "W-1", "stage": "architecture", "note": "new constraint"}
{"action": "assignment", "run": "W-1", "id": "W-1-A1", "status": "reported", "report": {"files": [], "tests": []}}
```

`run.start` also takes `milestone` (the delivery whose requirements count) and, only from the user, `skip_kickoff` with a reason. Other run actions: run.reject, run.input (request input; `note`), run.resume, run.pause, run.cancel (`note`), run.retry, run.skip (optional stages, `note`). Assignment states: planned, started, reported, accepted (writing roles need a passed scope check for the task), rejected (`note`).

## Library

```json
{"action": "template.save", "definition": {"id": "team-feature", "base": "feature", "name": "...", "stage": [...]}}
{"action": "role.save", "definition": {"id": "arch-critic", "name": "Architecture critic", "category": "review",
 "writes": false, "responsibilities": ["..."], "forbidden": ["modify code"], "capability": "strong"}}
```

Get a definition to start from with `nexo work templates --show <id> --json`. Each save is a new version; runs keep the version they started with.
