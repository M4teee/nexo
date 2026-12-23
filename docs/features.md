# Features

Every feature below is implemented in Nexo 0.2.0 and covered by the test suite unless its status says otherwise. The commands column names what runs underneath: usually your AI agent runs them for you when you ask in plain language (see [AI agents](guides/agents.md)), and you can also run them yourself.

| Status | Meaning |
|---|---|
| **Available** | Implemented, tested, and documented. |
| **Optional** | Implemented; you opt in by configuring it. |
| **Limited** | Implemented with known, documented limits. |
| **Not included** | Deliberately outside the core; see the [roadmap](roadmap.md). |

## Vaults

| Feature | Status | Commands |
|---|---|---|
| Clean vault template with numbered folders, `Home.md`, `AGENTS.md` and a note template | Available | `nexo init` |
| Reproducible template ZIP, validated on extraction | Available | `nexo template archive`, `nexo template extract` |
| Adopting an existing vault without moving any file | Available | `nexo vault adopt` |
| Notes with front matter for inbox, knowledge and references (references require a source) | Available, standard vaults | `nexo vault note` |
| Generated Knowledge and References indexes | Available, standard vaults | `nexo vault index` |
| Read-only audit of Nexo state, folders, indexes and conflicts | Available | `nexo vault audit`, `nexo doctor --vault` |
| Bounded context pack for agents | Available | `nexo vault context` |

## Obsidian

| Feature | Status | Commands |
|---|---|---|
| Vault of an invented student (degree, history and a semester in progress) to try the pages | Available | `nexo demo FOLDER` |
| Nexo Navigator plugin in the template, enabled on first open: a sidebar navigator built from Nexo City's interface components, in light and dark mode, adapting to any sidebar width | Available (desktop) | `nexo init` |
| Focus mode: the navigator shows only one folder; focus card with path and depth, one-click switch between recent focuses, follows renames and moves, recovers when a missing folder returns | Available (desktop) | in Obsidian; [guide](obsidian.md) |
| Optional CSS restyle of Obsidian's file explorer | Available, on by default | plugin setting |
| Nexo City: a read-only 3D city generated from the vault, bilingual, customizable with a JSON profile | Available (desktop, WebGL); optional, off in vaults made by the installer | package `city`; [guide](city.md) |
| Nexo CSS snippet (`nexo.css`), enabled in the template | Available | `nexo init` |
| Installing or updating both plugins and the snippet in an adopted vault | Available | `nexo obsidian install [--plugins IDS] [--no-snippet] [--no-enable]` |
| Full installation from a clone (CLI, vault, packages, plugins, snippet), with backups, restore and uninstall | Available (macOS; Linux installed for real in CI, not on a desktop with Obsidian; Windows not supported) | `./install.sh` ([standard](install/standard.md)) |
| ZIP of the navigator plugin for manual installation | Available | `scripts/build_obsidian_plugin.py --zip` |

### Ownership

Nexo owns only the files it installed, each with an ownership kind recorded in `.nexo/manifest.json`:

- **managed**: replaced by updates unless you edited it;
- **mixed**: only the block between `<!-- nexo:begin managed -->` and `<!-- nexo:end managed -->` is Nexo's (`AGENTS.md`);
- **generated**: rebuilt by Nexo (the indexes).

Everything else is yours. Adopted vaults own nothing: their manifest is empty.

## Safe changes

<p align="center">
  <img src="assets/diagrams/update.png" alt="Diagram: an update compares your file, the base version and the new template, plans actions such as replace, merge, regenerate, add, keep deleted, release or conflict, writes conflicts as .nexo-new files, and lets you resolve or roll back." width="100%">
</p>

| Feature | Status | Commands |
|---|---|---|
| Three-way template updates that never overwrite edits | Available | `nexo vault update [--apply]` |
| Conflicts written beside your file as `<name>.nexo-new` | Available | `nexo vault resolve [--take-upstream]` |
| Undo of updates and of changes to the calendar, degree, projects, discovery and indexes | Available (10 newest updates, 10 newest changes of other kinds) | `nexo vault rollback` |
| Locked, journaled transactions with before-images | Available | all multi-file vault writes |
| Automatic rollback of interrupted transactions | Available | every mutating command; `nexo vault recover` |
| Forward-only migrations of Nexo's state format | Available (schema 1 is current; older pre-release state is upgraded) | `nexo vault migrate [--apply]` |

## Projects and agents

| Feature | Status | Commands |
|---|---|---|
| Optional project profile and Git-worktree-aware discovery | Available | `nexo project init`, `nexo project check` |
| Project context pack, with a diff summary since a revision | Available | `nexo project context [--base REV]` |
| Task contracts with base commit, path rules, shared-file ownership | Available | `nexo project contract` |
| Scope checks across commits, index, working tree, untracked, hidden and ignored files, Git config and hooks | Available | `nexo project scope` |
| Review bundle for an independent reviewer | Available | `nexo project review-context` |
| Decision records in the project | Available | `nexo project decision` |
| Task wrap-ups stored in a vault | Available | `nexo project wrapup` |
| Portable `AGENTS.md` and skills (`nexo-task-contract`, `nexo-review`, `nexo-orchestrate`) | Available | `nexo agent install` |

See [AI agents](guides/agents.md).

## Packages and orchestration

| Feature | Status | Commands |
|---|---|---|
| Package catalog: optional groups of skills and components, with dependencies, integrity checks and agent links | Available | `nexo packages catalog`, `status`, `verify`, `plan`, `apply`, `add`, `remove` |
| Conversational setup: the agent asks what you need and runs the installer for you | Available (skill `nexo-setup`) | [protocol](install/protocol.md) |
| Orchestration profiles (Economy, Balanced, Quality First or custom) and workers on Orca, Claude Code or manual runtimes | Optional (package `orchestration`) | `nexo orchestrate profiles`, `show`, `set`, `runtimes` |
| Routing decisions: which worker should take a subtask; the primary agent decides on its own whether to delegate | Optional | `nexo orchestrate route`; skill `nexo-orchestrate` |

See [Packages](packages.md) and [Orchestration](orchestration.md).

## Project workspace

| Feature | Status | Command |
|---|---|---|
| Projects with or without a repository: tasks, dependencies, milestones, owned paths, acceptance criteria, fixed task state machine | Optional (package `work`) | `nexo work init`, `change`, `batch` |
| Standard kickoff: a computed checklist that feature work waits for | Available | `nexo work kickoff` |
| Course projects: linked to the course folder and its assignment, every item covered by a task before the plan is accepted | Available | `nexo work change` (`project.*`), `coverage`, template `coursework` |
| Work lanes: which branch and agent does each part, under the orchestration profile (starts nothing) | Available | `nexo work lanes`, `assign --lane` |
| Kanban board, filtered and grouped tables, plan with ready/blocked tasks, parallel waves and critical path | Available | `nexo work board`, `tasks`, `plan` |
| Specifications, decisions, risks and project knowledge with versions, approvals and traceability | Available | `nexo work change` (`artifact.*`), `trace`, `impact` |
| Prompt Studio: grounded prompts with gaps, assumptions, context manifest, redaction, versions, diffs and freshness checks | Available | `nexo work change` (`prompt.*`), `prompt` |
| Ideation and implementation sessions, handoff text and structured reports | Available | `nexo work change` (`session.*`), `handoff` |
| Workflow templates with stage contracts, gates, approvals, bounded loops, retry, rerun, pause, cancel; custom templates and roles | Available | `nexo work templates`, `recommend`, `change` (`run.*`) |
| Role-based delegation under the orchestration profile (routes and writes briefs; never launches) | Available | `nexo work assign` |
| Captured evidence (Nexo runs the check) kept apart from reported claims; scope checks | Available | `nexo work evidence run`, `scope` |
| Context pack for any agent or provider | Available | `nexo work context` |
| Workspace page in Obsidian or the browser | Available | *Nexo: Projects*; `nexo work open` |
| Gantt charts, time tracking, multi-user sync, issue-tracker integration | Not available | — |

See [Project workspace](work.md).

## Degree roadmap

| Feature | Status | Command |
|---|---|---|
| Degree folder with plans, progress and a generated summary | Available | `nexo degree init` |
| Plan validation: references, prerequisite cycles, unreachable subjects, review items; CSV/TSV conversion | Available | `nexo degree check`, `nexo degree convert` |
| Draft import, review, confirmation; confirmed plans immutable | Available | `nexo degree import`, `nexo degree confirm` |
| Academic history (course, final, equivalence; failures kept), corrections and voids with reasons, exceptions | Available | `nexo degree record`, `amend`, `void` |
| History loaded from the student's transcript, previewed and written all at once | Available (skill `nexo-degree`) | `nexo degree batch` |
| Status, enrollment and final availability, what remains, what unlocks | Available | `nexo degree status`, `nexo degree show` |
| Personal planning by period, conditions, subjects outside the plan | Available | `nexo degree schedule`, `condition`, `extra` |
| Curriculum version changes with subject mapping, history never rewritten | Available | `nexo degree use` |
| Interactive graph, list, roadmap and history; recording and planning from the graph | Available | In Obsidian: *Nexo: Degree plan* (package `obsidian`); in a browser: `nexo degree open` |
| Entry or admission courses (year 0) shown before year 1 | Available | plan format, editor |
| Plan editor in the graph: create a plan, add, change and delete subjects, drag to connect requirements, apply as a new plan revision | Available | the graph (Obsidian or browser), `nexo degree edit` |
| Plan extraction from PDFs and web pages and its review with the user | Available (skill `nexo-degree`, package `degree`); accuracy depends on the agent and the source | — |

See [Degree roadmap](degree.md).

## Study calendar

| Feature | Status | Command |
|---|---|---|
| Calendar folder with inputs, plan versions, study log and a generated agenda | Available | `nexo calendar init` |
| Subjects in or out of automatic planning; content items (theory, practice, assignments, projects, readings, exercises, custom) with estimates, due dates, prerequisites | Available | `nexo calendar change`, `batch` |
| Weekly classes with cancellations, exams and finals with coverage, deadlines, personal events and milestones | Available | `nexo calendar change` |
| Weekly availability, exceptions, daily and per-subject limits, session lengths, breaks, consecutive-study limit | Available | `nexo calendar change` (`availability`, `exception`, `settings`) |
| Deterministic study plan: pace-based distribution before deadlines, priorities, theory/practice balance, reviews, exam preparation, buffer | Available | `nexo calendar plan` |
| Overload detection with missing minutes and alternatives; explicit acceptance of conflicts | Available | `nexo calendar plan` |
| Session log (completed, partial, missed, cancelled, deferred), amendments and voids; measured-pace estimates | Available | `nexo calendar log`, `change` (`amend`, `void`) |
| Adaptive revisions keeping valid sessions, locked and moved sessions, plan versions never rewritten | Available | `nexo calendar plan`, `move`, `history` |
| Explanation of each session | Available | `nexo calendar explain` |
| Month, week and agenda views, filters, session panel, drag and drop, plan preview, version history | Available | In Obsidian: *Nexo: Study calendar* (package `obsidian`); in a browser: `nexo calendar open` |
| Subjects from the degree roadmap and course folders as starting points | Available | `nexo calendar sources` |
| Topic extraction from syllabi and workload estimates | Available (skill `nexo-calendar`); accuracy depends on the agent and the document | — |
| Copy for the phone or another calendar (iCalendar file) | Available | `nexo calendar export` |
| Live sync with other calendars | Not available | — |

See [Study calendar](calendar.md).

## Discovery and research

| Feature | Status | Commands |
|---|---|---|
| Discovery inbox: paste links and ideas without sorting; append-only capture with dates and duplicate detection | Available | `nexo discover init`, `nexo discover add` |
| Inbox parsing, invalid-link reports, research records with states and history | Available | `nexo discover status`, `record`, `mark`, `lookup` |
| Research plan routed through the orchestration profile | Available | `nexo discover plan` |
| Agent research, refutation, recommendations and proactive discovery | Available (skill `nexo-discover`, package `discovery`); quality depends on the agent and its web access | — |

See [Discovery](discovery.md).

## Privacy

| Feature | Status | Commands |
|---|---|---|
| Scan for private keys, common API tokens, credentials in URLs and assignments, sensitive files, `.env` files, personal absolute paths, symlinks and machine metadata | Limited: heuristic | `nexo privacy scan` |
| Scanning inside ZIP, wheel and tar archives, nested two levels | Limited: size caps | `nexo privacy scan` |
| Only files Git would publish when run inside a working tree | Available | `nexo privacy scan` |
| Project-specific deny list of paths | Available | `nexo privacy scan --denylist FILE` |

Findings name a path and a rule (for example `github_token`, `personal_absolute_path`, `local_denylist`), never the matched value. The scanner does not inspect Git history, and a clean result does not prove that nothing private remains.

## Extensions

| Feature | Status | Commands |
|---|---|---|
| Personal commands from a Python file inside an adopted vault | Optional | `nexo run COMMAND …` |
| Machine-specific settings passed to the extension | Optional | `[extension]` in the user configuration |

Trust is explicit: only the vault named in your configuration file can run code. See [Extensions](guides/extensions.md).

## Automation

| Feature | Status |
|---|---|
| `--json` on every command: exactly one JSON object on stdout, errors included (`ok: false`, `error`, `exit_code`) | Available |
| Stable exit codes: 0 success, 1 problems found, 2 invalid input, 3 conflict or lock held, 4 recovery needed | Available |
| No network access, no AI provider, no runtime dependency | Available |
| Runtime check | Available: `nexo doctor` |

## Outside the core

| Feature | Status | Where it can live |
|---|---|---|
| Full-text search | Not included | Obsidian search, `grep`/`rg`, or an extension command |
| Backups and restores | Not included | your backup tool, optionally wrapped in an extension ([guide](guides/backup-and-recovery.md)) |
| Scheduled tasks | Not included | your system scheduler calling `nexo` or `nexo run` |
| Filtering Obsidian's own file explorer | Not possible | Obsidian has no public API for it; focus mode works in the [navigator](obsidian.md) |
| Windows | Not supported | see [roadmap](roadmap.md) |
