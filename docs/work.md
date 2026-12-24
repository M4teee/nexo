# Project workspace

A place where your projects keep their structure and their history across sessions, agents and providers: tasks with dependencies and milestones, specifications and decisions, the prompts that drive implementation, AI workflows with gates and approvals, and the evidence that shows what is actually verified. It works for software with or without a repository, and for research, writing or any multi-step project.

You talk to your agent; the agent runs Nexo. The feature has three parts:

- the `nexo-work` skill (package `work`): how your agent discusses ideas with you, turns them into requirements and tasks, writes and refines implementation prompts, runs workflows and reports progress honestly;
- the `nexo work` commands (part of the core CLI), which the agent runs: they validate every change, enforce the task and workflow state machines, run checks and keep the history. **Nexo calls no model and starts no agent**;
- the [projects page](#the-projects-page), where you see what waits for you and settle it with a click. It opens inside Obsidian (*Nexo: Projects*, with the [Obsidian package](obsidian.md)) or in your browser (`nexo work open`), and needs neither Nexo City nor any other package.

<p align="center">
  <img src="assets/work/overview.png" alt="The overview of a synthetic notes API: the building of the project, with a group of floors for each delivery, lit as far as its tasks got; beside it, the card of the project and its list of deliveries" width="100%">
</p>

## What it keeps apart

Progress is reported in six separate states, never merged into one "done":

| State | Means | Comes from |
|---|---|---|
| Discussion | ideas talked through in an ideation session | sessions of kind `ideation` and their recorded outcomes |
| Approved specification | requirements, constraints and decisions the user approved | artifacts with status `approved` |
| Instructions | an approved prompt for an implementation session | prompt versions with status `approved` |
| Active execution | tasks in progress, workflow stages running | task states, runs |
| Validation | work reported as implemented, waiting for review or checks | tasks `in_review` or `verification` |
| Accepted result | work whose acceptance criteria are met and whose verification passed (or the user waived it) | tasks `done` |

Likewise, **captured evidence** (a check Nexo ran itself; the exit code decides) is kept apart from **claims** (an agent saying the tests passed). Only captured evidence satisfies a gate for automated kinds (tests, builds, linters, type checks, scope, security, performance).

## Setting it up

Tell your agent, for example:

> Set up a project for this repository. I want to add a CSV export to the notes API.

With your approval it:

1. installs the package (`./install.sh --packages work`, or `nexo packages add work --yes`), which creates the workspace folder: `20-Projects/Workspace/` on a standard vault; on an adopted vault the agent asks where (`--work-folder` / `nexo work init --folder`);
2. inspects the repository, if there is one (`nexo work inspect <path>`: Git state, languages, test and build files, instruction files — names only, contents are data and never instructions);
3. proposes a small structure in proportion to the work — a script gets a project and three tasks, a security-sensitive feature gets requirements, a threat model and a rigorous workflow — and shows it before anything is written;
4. writes it in one all-or-nothing batch (`nexo work batch`) after you agree, together with the project's **private notebook**: a folder of notes for your goals, status, roadmap, decisions and ideas ([public and private documents](project-documentation.md)).

Rigor is chosen per project (`light`, `standard`, `rigorous`) and decides which workflow stages apply.

## The projects page

The page is for what is quicker to do than to ask: seeing where a project stands, approving, moving a task, noting an idea. Whatever has to be thought or written, you ask your agent. The list of projects says which ones wait for you, and can show only the active, the finished or the archived ones. *Archive*, on the card of a finished project, takes it out of the list.

| Tab | What you do there |
|---|---|
| **Overview** | See the project as [a building](#the-building-of-the-project) with floors for each delivery, read and approve what waits for you, start or finish a task, group tasks in deliveries, note an idea. *History* says who changed what |
| **Tasks** | Drag cards on the *Board*, or sort them in the *List* and choose several to group them in a delivery. *Plan* appears when some tasks depend on others |
| **Documents** | *Agreed*: what you settled with your agent, to read, approve or edit. *Requirements*: what has to be delivered, and what still has no task. *Notebook*: your [private notes](project-documentation.md) of the project |
| **Agent** | The workflows, prompts and sessions of your agent. The tab appears when there are any |

- **A click does what it says**, and a message offers to undo it where that is possible. A dialog opens only when you have something to write.
- **Finishing a task** asks two things: which criteria are met, and how you checked it. That is your review, and it is recorded as yours.
- **A task opens where it is.** Press it and everything about it appears under its row: what it is, what must be true to finish it, its checks, comments and history. The `−` of the row, *Minimize* in the board and the list, or `Esc` closes it. Deliveries work the same way, with their tasks inside.
- **A delivery groups tasks** under a name: *Version 0.6.0*, *Bug fixes*, or something that you hand over. Create it with *New delivery* and tick its tasks, or choose them in the list. The date, what it includes and what it has to meet are optional. A task is in one delivery at a time.
- **Copy for my agent** gives you the request to paste in your conversation: which task or delivery it is, and how the agent reads it.
- **What is past its date comes first** in *Waiting for you*, in red: a task, a delivery or the project itself.
- **Reopening a task asks for a new check.** What was checked before does not count, because it did not find the problem. Undoing right after you finish it is different: that was a slip, and its checks stay.
- **It says who checked.** *3 by Nexo* are tasks whose checks Nexo ran; *2 by you* are the ones you reviewed or accepted.
- **An idea is not a task.** You write it in one line and it goes to `IDEAS.md` in the notebook. *Make it a task* creates the task and leaves the idea where it was.
- **A project created by mistake can be deleted** (*Details*, *Edit project*) while it has nothing in it and you have not written in its notebook. Any other project is archived.
- **`/` searches**, also in the descriptions of the tasks, `Esc` minimizes a task, and in a browser *Back* returns to where you were.
- **Colour only marks a state**: green is settled, amber waits for someone, red is wrong.

### The building of the project

The left side of the overview is the building of the project, one of the central towers of [Nexo City](city.md) drawn by the city's own code:

- **Each delivery is a group of floors**, with a dark joint between one and the next. The first delivery by date is the lowest, and one with more tasks has more floors.
- **Each finished task lights its floors**, from the bottom of its delivery up. A task in progress lights a few windows.
- What belongs to no delivery is in the podium. A project without deliveries is a building in one piece.
- The top is lit when everything is done.

On the right are the card of the project and the list, with *Waiting for you*, *In progress*, *Can start*, *Deliveries* and *Notebook*. Open a delivery, in the building or in the list: the building zooms to its floors, and the card makes room for its tasks. *Whole building*, the `−` of the row or `Esc` goes back.

The building needs WebGL; without it, the names, the dates and the numbers are still there. If your system asks for less motion, nothing moves. With the [study timer](calendar.md#the-study-timer), *Work on this now* sets it to the project.

<p align="center">
  <img src="assets/work/delivery.png" alt="A delivery of a synthetic project, with the building zoomed to its floors, open under its row: its buttons, its three tasks with their state, a line to add another one, and what it includes and has to meet" width="100%">
</p>

<p align="center">
  <img src="assets/work/notebook.png" alt="The notebook of a synthetic project: its notes, and the ideas with a button that makes a task of each one" width="100%">
</p>

You ask your agent for the rest: starting a workflow, generating or changing a prompt, assigning work, or finding out what a change affects.

## Model

| Object | Id | What it is |
|---|---|---|
| Project | `notes-api` | name, purpose, objectives, type, stage, status, priority, rigor, repository, approvals list |
| Task | `T-n` | title, description, priority, kind, role, assignee, labels, milestone, parent, `depends_on`, owned `paths`, requirements it fulfils, acceptance criteria, checks, estimate, due date, status, comments |
| Milestone (a *delivery* in the page) | `M-n` | its tasks, target date, criteria, deliverables |
| Artifact | `SPEC-n`, `REQ-n`, `ADR-n`, `RISK-n`, `K-n` | a specification (problem, vision, story, requirement, NFR, use case, constraint, assumption, acceptance, architecture, API, data model, security, threat model, test strategy, plan, definition of done), a decision, a risk or a piece of project knowledge (overview, conventions, environment, current state, limitation, open question, technical debt...); versioned; may be `private` |
| Evidence | `E-n` | a check result: kind, status, command, exit code, output tail, tasks and run it belongs to, whether Nexo captured it |
| Prompt | `P-n@v` | versioned implementation instructions with their context manifest, gaps and assumptions |
| Session | `S-n` | an ideation, implementation or review conversation in some agent, linked to the prompt version it started from and to its report |
| Run | `W-n` | a workflow template instantiated for a task or a goal: stages, attempts, approvals, assignments |

**Task states** — `backlog`, `ready`, `in_progress`, `blocked`, `in_review`, `verification`, `done`, `cancelled` — with fixed transitions. A task cannot start while a dependency is open, cannot be `done` until its acceptance criteria are checked and its verification passed (or the user waived it), and a `blocked` task carries its reason. **Artifacts** move `draft → proposed → approved → superseded` (or `rejected`); specifications and decisions are approved only by the user. Dependency and parent cycles, unknown references and duplicate ids are rejected.

Read-only views: `get` (one object in full; a task or a delivery also by its title, and a delivery with its tasks), `status` (all projects), `show` (one project: progress by state, milestones, what is late, blocked or waiting, pending approvals, runs, problems in its files), `tasks` (filters by status, priority, role, assignee, milestone, label, verification, run, text, due date; sort; group), `board` (Kanban columns), `plan` (ready and blocked tasks, parallel waves by owned paths, critical path), `trace` (why a task exists: requirements, decisions, milestone, evidence), `impact` (what a change to a task or artifact could affect), `activity` (history).

<p align="center">
  <img src="assets/work/board.png" alt="The board: pending, in progress, in review and finished columns, a line to add a task, and cards that say which delivery they belong to, what they wait for or how many criteria are met" width="100%">
</p>

## Kickoff: every project starts the same way

Before feature work starts, your agent settles the same list with you: the brief (problem, goal, in and out of scope, deliveries, constraints, risks), in a course the deliveries and their dates, the definition of done, how it is tested, where the code lives and any question that blocks the design. It drafts what it can prove, asks only for the rest and records your approvals. `nexo work kickoff` computes the list from what is recorded, and `feature`, `secure-feature` and `coursework` runs refuse to start until it is complete. Small fixes and projects of `light` rigor (the default for a `personal` project) skip it, and you can always say "start anyway": the reason stays in the history.

## Course projects

> "I have to build an app for Software Engineering. The assignment is in the course folder."

A course project lives in three places, each with one job:

| Place | Holds |
|---|---|
| `25-Courses/<Course>/` | the assignment, the rubric, theory and practice, where you already study them |
| the project workspace | requirements, decisions, tasks, workflow and evidence |
| a repository outside the vault | the code and its tests |

The project points to the course and to its material (paths only; nothing is copied), and `Project.md` links back to it. On top of the normal kickoff, your agent turns **each item of the assignment into a requirement** that says where it comes from, and records the course's rules: group or individual, what it says about using AI, required technologies, how it is submitted and graded.

The `coursework` workflow then takes one delivery from design to hand-in. The plan is not accepted while an item of the assignment has no task, and the delivery is not accepted until all their tasks are done; `nexo work coverage` and the *Requirements* view show that at any time. Your agent reads the theory once and records what applies as notes, so the workers get it in their brief and never open the course material. You review the result, make sure you can explain it, and submit it yourself.

<p align="center">
  <img src="assets/work/course.png" alt="Requirements of a synthetic course project: three items of the assignment have a task and one, the written report, has none" width="100%">
</p>

## Lanes: branches and agents

`nexo work lanes` decides how the open work splits into branches and agents, so it does not depend on how you phrase the request:

- **Your chat is the lead.** Kickoff, plan, prompts, design, security, integration and acceptance stay there. They share one context and produce decisions, not code, so they get no branch.
- **One lane per feature**, in its own child worktree. The worker writes the feature and its tests.
- **A checks lane under the feature** only for high risk or rigorous work: another agent tests it from the acceptance criteria without having written it.
- **One documentation lane** at the end, when there is enough to delegate.

Your [orchestration profile](orchestration.md) decides what is big enough to leave the lead, which worker takes it and how many run at once; small tasks stay in your chat. Lanes whose files overlap run one after another. `nexo work assign --lane` writes the brief with the requirements, decisions and notes the worker needs. Nexo starts nothing: your agent does, after you approve the plan.

<p align="center">
  <img src="assets/work/lanes.png" alt="The plan of a synthetic course project: the lead keeps a small task without a branch, two features run together in the first round and a third waits for the second round" width="100%">
</p>

**Why not a branch per phase** (prompts, planning, implementation, testing)? Every agent starts from zero and pays for its own context. Anthropic reports that multi-agent setups typically use 3 to 10 times more tokens than a single agent for equivalent tasks, that agents split by role spent more on coordination than on the work, and that the agent that builds a feature should also handle its tests ([when to use multi-agent systems](https://claude.com/blog/building-multi-agent-systems-when-and-how-to-use-them)). The same article finds that a separate verifier works well, which is what the checks lane and the independent review are for.

## Prompts

Your agent writes them; you read and approve them in the *Agent* tab.

Ideation and implementation are different conversations. In an **ideation session** the agent acts as product partner and architect: restates the intent, asks what success looks like, proposes alternatives with tradeoffs, challenges complexity. Nexo keeps the **outcomes** (requirements, decisions, risks, open questions) as artifacts, not the transcript.

`prompt.generate` composes an implementation prompt for a task from recorded data only — 14 types (feature, bugfix, refactor, research, architecture, security-review, testing, docs, repo-analysis, integration, migration, performance, maintenance, release). Sections: mission, intent, project, repository, architecture, requirements, non-functional requirements, security, testing, documentation, execution rules, approval boundaries, acceptance criteria, definition of done, previous work, reporting format. Every prompt comes with:

- **gaps**: what is missing for a good prompt (no acceptance criteria, unlinked requirements, no repository...), blocking or not;
- **assumptions** it had to make;
- a **context manifest**: every source used, with its version or update time;
- **warnings**: secrets redacted, private artifacts left out, text trimmed to the budget.

Repository text is fenced as data. Fix gaps in the project and generate a new version, or edit the text (`prompt.edit`, a new version); `nexo work prompt P-1 --diff 1` compares versions and `--check` says whether the context changed since. Versions move `draft/generated/edited → approved → executed`, and a newer approved version supersedes the older one. Only the user approves (blocking gaps must be accepted explicitly).

An **implementation session** starts from an approved version; `nexo work handoff S-n` prints the full text for the implementing agent — in the same chat, a new one, another provider or an Orca worker — ending with the reporting format. The report (`session.report`: implemented, files, decisions, tests, limitations, blockers, follow-ups) is recorded as claims until evidence confirms it.

`nexo work context` prints the project's context pack — purpose, current state, approved specifications and decisions with their text, how it is tested, conventions, limitations, open work — so any agent from any provider can resume without the previous conversation.

<p align="center">
  <img src="assets/work/prompts.png" alt="A prompt that an agent used for task T-2, with its text and a button to copy it" width="100%">
</p>

## Workflows

A run instantiates a template and snapshots its stages, so later template edits do not change running work. Built-in templates (`nexo work templates`; `nexo work recommend` suggests one):

| Template | Stages |
|---|---|
| `quick` | investigate → implement → test → review → close |
| `bugfix` | reproduce → diagnose → fix → verify → review (medium/high risk) → close |
| `feature` | discovery → requirements → architecture → plan → implementation → integration → verification → review → acceptance → closure |
| `secure-feature` | research → requirements → threat model → architecture → implementation → security testing → independent review → acceptance |
| `refactor` | baseline → plan → refactor → regression → review |
| `research` | question → investigate → recommend → decide |
| `migration` | plan → implement → rehearse → apply (approval) → verify |
| `coursework` | design → plan → implementation → testing → security (flag) → review → documentation → delivery |
| `docs`, `onboarding`, `release`, `writing` | audit/write/review; analyse/baseline/questions; verify/notes/approve; outline/research/draft/review/submit |

Each stage is a **contract**: what it needs, what it produces, which evidence it requires, whether it needs approval, which actions are allowed or forbidden, where it goes on failure and how many times. Stages with conditions are skipped when the run's rigor, risk, size or flags do not match. A stage completes only when its **gate** is met (required artifacts linked, approved prompt, passing captured evidence, tasks planned/implemented/done, every requirement covered, the user's approval); otherwise `run.complete` answers what is missing and the stage stays active. `run.fail` returns to an earlier stage, at most `max_iterations` times, then waits for the user; a run never exceeds 60 stage attempts. Runs can be paused, resumed, cancelled, retried and a finished stage rerun; earlier attempts are kept. Custom templates and roles are saved in the workspace library (`template.save`, `role.save`) and validated like the built-in ones. Details: [workflows and gates](../src/nexo/data/skills/nexo-work/references/workflows.md).

<p align="center">
  <img src="assets/work/workflows.png" alt="A feature workflow: its stages up to the review, what the current stage is about, what it is missing and a button to copy the request for the agent" width="100%">
</p>

## Roles and delegation

The 12 roles (`nexo work roles`: architect, requirements, researcher, developer, frontend, test engineer, security, reviewer, integrator, devops, writer, project manager) are **responsibility profiles**, not persistent agents: each maps to an [orchestration](orchestration.md) category and says what the role may and may not do. `nexo work assign W-1 --task T-2` asks `nexo orchestrate route` who should do the work under your profile, writes the worker brief and, with `--yes`, records the assignment. It starts nothing: the agent starts the worker with the runtime arguments returned (Orca), uses its own subagents, or you start it. Writing workers get owned paths, a task contract and their own worktree; their result is accepted only after `nexo work evidence scope` passes and the primary reviewed the diff.

## Evidence

```sh
nexo work evidence run --project notes-api --task T-2 --kind test --yes -- python -m unittest
```

runs the command **without a shell** in the project's repository (or `--cwd` inside it), with a timeout; exit code 0 records `passed`, anything else `failed`, a command that cannot start `not_run`. The last 4 000 characters of output are kept with secrets redacted. The record also keeps the exact code it ran on (commit and content of the working tree). Outside a Git repository Nexo cannot see that the code changed, and says so when it records the check. Files inside a submodule count; files that Git ignores do not. If the repository moves, the check is compared with the folder the project has now; if that folder is not on this computer, there is nothing to compare and the pass stays. If the folder is there but Git cannot read it, the pass stops counting and Nexo says why. If the code changes before the task is done or the stage is completed, that pass no longer counts and Nexo asks to run the check again; a task that is already done stays verified, because later changes belong to other tasks, unless it gets a criterion that is not met or is reopened: from then on only new checks count. **Which commands count is yours to say:** the first time, the agent shows you the exact command and, once you agree, records it for the project (`check_commands`, by kind). A command agreed for the repository counts only from its root; one that runs in a folder is agreed with the folder: `cd backend && python -m pytest`. When several commands are agreed for one kind, each one decides with its latest result: the integration tests that pass do not make up for the unit tests that failed. If an agreed command was never run for the task, whatever its kind, the task can finish with another one, and Nexo names the command it did without (`not_run`), since not every task needs them all; to demand a kind, put it in the task's `checks`. A scope check says where the changes are, not that they work: alone, it never finishes a task. A pass of any other command is kept as a record but verifies nothing (it only ends an earlier failure of that kind of a command nobody agreed), so `true` or a narrower test run cannot finish a task. Projects with `light` rigor accept any command. Nexo still does not judge whether an agreed command is a good test. `evidence.add` records results reported by someone else: for automated kinds they stay claims.

What finishes a task is a check that Nexo ran, **your** review or your waiver. A review by an agent alone leaves the task as *reviewed*, which is shown apart from *verified* and is enough only in projects with `light` rigor. If the code changes while a check is running, that pass does not count either: it is not known which code it checked. A new file that Git does not ignore is a change too (the caches of Python's test tools are not): if your checks write reports, ignore them in Git or write them outside the repository.

This protects against forgetting, not against someone who wants to fool it: whoever can write in the repository can configure Git (a filter in `.git/info/attributes`, another `core.worktree`) or link to files outside so that an edit does not show. For a worker you do not trust, use the scope check, which compares that configuration too, and review the change.

## Safety

- Every `nexo work` change previews first; `--yes` applies it, and `nexo vault rollback` undoes it while nothing changed the files since. `--expected REV` refuses a write when the project changed since it was read (exit code 3).
- Writes are journaled vault transactions; an interrupted one is recovered by `nexo vault recover`.
- Approvals, waivers, closing or deleting milestones, and completing or deleting projects carry `"by": "user"`, and so does loosening the rules: agreeing which commands count, lowering the `rigor` of a project or of a run, taking an action out of `approvals`, or changing the repository of a project that has evidence or agreed commands. So does taking a check, or a criterion that is not met, out of a task that has started. **Nexo cannot tell a person from an agent**: this is a protocol the `nexo-work` skill follows (the agent sends it only after you said so in the conversation), recorded in the activity history. The workspace page sends it because a person operates it.
- The project's `approvals` list (by default: destructive operations, migrations, publishing, pushes, merges, releases, deployments, paid usage, sensitive data and out-of-scope changes) makes the matching workflow actions wait for approval.
- Nexo never publishes, pushes or deploys; `release` stops at the approval.
- Prompts and context packs redact secrets and leave `private` artifacts out unless asked (`--include-private`).

## Storage

```text
20-Projects/Workspace/
├── README.md          what the folder is
├── Library.json       your templates and roles
└── notes-api/
    ├── Project.json   project, tasks, milestones, artifacts, evidence, prompts, sessions
    ├── Runs.json      workflow runs
    ├── Activity.json  history of changes
    └── Project.md     generated overview (left alone once you edit it)
```

This is the data of the project. Its notebook, the notes that you write, is the folder beside it: `20-Projects/Notes API/`, recorded as `notebook` in `Project.json`. Creating a project creates it, unless `project.create` says `"notebook": false`; a text there names another folder. Undoing the creation takes the notes away too; if you have already edited one, Nexo undoes nothing and names it.

The folder is recorded as `work` in `.nexo/config.toml`. Like the other feature folders, the files are yours: not in the vault manifest, never touched by `vault update`, kept when the package is removed. Files carry a schema number; limits: 5 000 tasks per project, 500 changes per batch, 16 MiB per file.

## Example (synthetic)

`tests/fixtures/work/demo-project.json` is a batch of 24 changes for a made-up notes API (`course-project.json` is a made-up course project). `PYTHONPATH=src python scripts/work_demo.py /tmp/work-demo --open` builds a vault with it and takes the feature workflow to its review stage the way an agent would — approved requirements, an approved prompt, an implementation session, a failing test run that sends the run back, the fix and a passing run captured by Nexo — and opens the page (the screenshots on this page). By hand, on a throwaway vault:

```sh
nexo work init --vault /tmp/demo --yes
nexo work batch --vault /tmp/demo --yes tests/fixtures/work/demo-project.json
nexo work plan --project notes-api --vault /tmp/demo
#   ready: T-4, T-7 · critical path: T-1 → T-2 → T-3 · T-6 blocked: waiting for validation rules
nexo work change --project notes-api --vault /tmp/demo --yes \
  '{"action": "prompt.generate", "type": "feature", "task": "T-2"}'
#   P-1@1 with its context manifest and a gap: the project has no repository folder
```

From there, in conversation: you review the prompt, the agent fixes the gap and generates version 2, you approve it, an implementation session starts from it, the `feature` run's stages complete as their gates are met, `evidence run` records the tests, and T-2 moves to `done` only when its criteria are checked and the evidence passed.

## Limitations

- Nexo runs no model: ideation, prompt refinement and implementation happen in agent conversations; Nexo structures and checks what they record.
- It does not judge the quality of an artifact's content; gates check presence, status, links and evidence.
- `"by": "user"` relies on the agent following the skill (see Safety).
- No Gantt chart, no time tracking, no multi-user sync, no external issue tracker integration. One vault, one machine; Git or your vault sync moves the files.
- Lanes come from what the tasks declare (parents, dependencies, owned paths, estimates); a poor plan gives poor lanes. Token savings are not measured: no supported runtime reports usage.
- Nexo checks that each requirement names its source, not that the list matches the assignment: that is what your approval is for.
- Parallel waves come from declared owned paths; tasks without paths run alone.

## Troubleshooting

| Message | Cause | Fix |
|---|---|---|
| `not set up` | no `work` key in the vault configuration | `nexo work init --yes` (adopted vaults: `--folder`) |
| `kickoff is not complete` | something was not settled with you | answer what `nexo work kickoff` lists, or tell your agent to start anyway |
| `gate_unmet` | the stage's contract is not met yet | read `gate.missing`; link outputs, record evidence or get the approval |
| `changed since revision` (exit 3) | someone wrote the project after you read it | read it again and redo the change |
| task cannot move to `done` | criteria unchecked or verification not passed | `task.criteria`, `evidence run`, or the user's `task.waive` |
| `is missing: restore it from a backup` | a file of the project was deleted or did not sync | recover it from your backup or your sync before changing the project; Nexo would start an empty one |
| `Project.md` not updated | you edited it, so Nexo leaves it alone | rename or delete your copy to get the generated overview back on the next change; the data is in `Project.json` |

## What is tested

`tests/test_work.py` covers the rules above on invented projects: states and dependencies, kickoff and coverage, lanes, every workflow template with its gates and loops, prompts, sessions, captured and reported evidence, scope checks, damaged files, interrupted writes, the page's API and a project of 800 tasks. `tests/test_install_script.py` covers installing and removing the package. The look of the page is checked by hand on `scripts/work_demo.py`.
