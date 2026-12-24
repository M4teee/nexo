# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/).

## 0.6.0 - 2026-12-24

A study timer that feeds the study plan, and one look for all of Nexo. [Study timer](docs/calendar.md#the-study-timer), [projects page](docs/work.md#the-projects-page)

### Added

- **Study timer** (*Nexo: Study timer*): a small card for Obsidian's right sidebar, with the pomodoros, breaks and sound you choose. Set it to a session of today, a subject or a project; the status bar shows it while it runs.
- **Pomodoros count in the study plan.** Those of a session record it, and the next revision spreads what is left over the days before each exam or due date.
- ***Time* in the study calendar**: today, the week against the plan, the last 28 days, and each subject with what it is behind and what is left.
- For agents: `nexo calendar focus`, the `pomodoro` change and the `pomodoro` settings.
- **One rail for all of Nexo**: Nexo City, the degree plan, the calendar, the projects and the timer are one click away from each other, in the same place and with the same icons.
- **Filter the list of projects**: all, active, finished or archived. A finished project is archived from its card.

### Changed

- **The overview of a project is its building**: a central tower of Nexo City with a group of floors for each delivery and a lit band for each finished task. Open a delivery and the building zooms to its floors, while the card of the project makes room for the tasks. The list of projects shows the same buildings.
- The overview opens on *Deliveries*; an amber dot says when something waits for you. One delivery is open at a time.
- **The rail does not move** when you go from one part of Nexo to another, whatever the width of the pane.
- The open tab of Obsidian has the outline of the active note in Nexo Navigator (snippet *nexo*).
- Finished projects are in the list again, instead of folded below it.

### Removed

- *Latest changes* in the overview: *History* has them all.

### Fixed

- The degree plan, the calendar and the projects had a margin around them in Obsidian, which Nexo City did not have.
- Going to a part of Nexo that was already open made its tab flash in yellow.
- In Nexo City, the screen on the main tower of each island was blank: it shows the name of the island.

## 0.5.1 - 2026-12-24

Tasks and deliveries open where they are, and several tasks can be grouped in one step. [Guide](docs/work.md#the-projects-page)

### Added

- **Group tasks in a delivery**: choose several in the list, or tick them in *New delivery*, and give them a name such as *Version 0.6.0* or *Bug fixes*. The date and the rest are optional.
- **Copy for my agent** on a task or a delivery: the request to paste in your conversation.
- For agents: a delivery takes its whole list of `tasks` in one change, `nexo work get` finds a task or a delivery by its title and shows a delivery with its tasks, and the context pack lists the deliveries and the pending tasks.

### Changed

- **A task opens under its own row**, with everything about it, and is minimized from there. The panel on the right is gone. Deliveries work the same way, with their tasks inside.
- A project without a course no longer needs a delivery before it starts.

## 0.5.0 - 2026-12-24

The projects page is now for what is quicker to do than to ask, and what it says can be trusted. [Guide](docs/work.md#the-projects-page)

### Added

- **The project's notebook in the page**: read its notes, note an idea in one line, turn an idea into a task, and open a note in Obsidian to edit it.
- **Approve from the overview.** What is written and waits for you can be read and approved there, also during the kickoff.
- **Deliveries with their tasks**: open one to see them, add one, edit it or delete it. Each task says which delivery it belongs to.
- **What is past its date** comes first and in red: tasks, deliveries and the project itself.
- **Undo** after moving or finishing a task, closing a delivery, approving a document or ticking a criterion.
- The list of projects says which ones wait for you, and folds the finished and archived ones.
- A project created by mistake can be deleted while it is empty (`project.delete`), and a delivery at any time (`milestone.delete`).
- A stage that cannot go on says what is missing in plain words, with the request for your agent ready to copy.
- New tasks in one line, search in the descriptions, and *Back* in a browser.

### Changed

- **Four tabs: Overview, Tasks, Documents and Agent.** *Agent* appears only if there are workflows, prompts or sessions; *Plan* and *Requirements*, only if there is something to show. One line says what each view is for.
- **Finishing a task is one step**: tick what is met and say how you checked it.
- **Reopening a task asks for a new check.** What was checked before no longer finishes it.
- A `personal` project starts with light rigor, without formal definitions.
- The context pack includes the text of what you approved, and how the project is tested.

### Fixed

- The page counted as checked by Nexo what you had checked yourself. Now it says how many each one did.
- A note counted as empty while it kept its filler line, even with your text in it.
- In Spanish, the errors, the warnings and the stages of the workflows were in English.
- A code folder that does not exist, one that another project uses, or a target before the start were accepted without a word. The page asks first.
- A project whose `Runs.json` or `Activity.json` was lost opened as if it had no workflows or history. It says which file is missing.
- With the keyboard, opening a task lost the place. A form opened right after another could be empty, also in the calendar.
- Errors of the disk and of a closed server say what to do.

### Removed

- From the page, not from Nexo: starting workflows and completing their stages, generating, editing and comparing prompts, starting sessions, assigning work, and what a change affects. Ask your agent for them.

## 0.4.0 - 2026-12-23

Each project now has two sets of documents, kept apart: the public ones in its repository, and yours in your vault.

### Added

- **A private notebook for each project**, in your vault: what it is, status, roadmap, architecture, decisions, research, ideas, risks, history and references, always with the same names. A new project gets it when it is created; for the others, `nexo project docs init`. Nexo never replaces a note, and finds the folder if you move it. [Guide](docs/project-documentation.md)
- **`nexo project docs check`** says who each Markdown file of a repository is for and what should not be published: a private note, a link to a vault, a file that nobody declared. It never reads the vault, so it can run in CI (`--strict`).
- **`nexo project docs migrate`** takes private documents from a repository to the notebook: an exact copy, and the original deleted only if you ask and Git has it.
- **`nexo-docs`**, a skill in the package `work`, so that your agent decides where something is written, or whether to write it.
- `[docs] public` in `.nexo-project.toml`: the documents written for the public.
- `nexo privacy scan` reports Markdown files marked `audience: private`.

### Changed

- **`nexo project decision` writes in the private notebook.** For the previous result, a file in `docs/decisions/` of the repository, add `--public`.
- `nexo project init` also registers the project in the workspace and creates its notebook, if your vault has a workspace. `--no-notebook` leaves the vault alone.
- Prompts, worker briefs and the skills that close, resume and investigate follow the same rule: plans, status and reports do not go to the repository.

### Fixed

- The guide for existing vaults has the folder of the backups on Windows, and the configuration reference says how many changes can be undone.

## 0.3.0 - 2026-12-23

Nexo runs on Windows. On macOS and Linux nothing changes in what it does or in your files.

### Added

- **Windows 11, experimental.** The command line, the vault with its undo and crash recovery, the installer (`install.cmd`, with the options of `install.sh`), the skills, both Obsidian plugins and the pages, without WSL or administrator rights. It is tested in CI and not yet on a computer with Obsidian: keep a backup, and see [what is tested and what is different](docs/platforms.md).
- A list of changes (`batch FILE`) can come from a file in UTF-16 or with a byte order mark, as PowerShell and some editors write it.

### Changed

- The locks, links and moves of files are in one module, `osfiles.py`, with the version of each system.
- The study calendar, its scheduler, the project workspace and the command line are split into smaller modules, with the same functions.
- The documentation says each thing in one place: [Architecture](docs/architecture.md), [Orchestration](docs/orchestration.md), [Nexo Navigator](docs/obsidian.md), [Discovery](docs/discovery.md) and [Features](docs/features.md) are shorter, and what they repeated is a link.

### Fixed

- A power cut while Nexo was checking the disk, before a change, no longer leaves an empty folder in `.nexo/transactions`.
- `nexo orchestrate enable` keeps the line ends of an instruction file that uses the ones of Windows.

## 0.2.0 - 2026-12-23

**Nexo is now for students**: 0.1.0 managed a vault and the work of coding agents; 0.2.0 adds the degree, the study calendar, course work and an installer, and lets you choose only the parts you need. Changes are listed against 0.1.0; *Fixed* also covers what only the development version had, for those who installed it from `main`.

### Added

**Your degree and your study**

- **Degree plan** (package `degree`). Import the official plan (PDF, web page, CSV or by hand), review it with your agent and confirm it; load your transcript in one go; see what you can take next, what each subject unlocks and your averages. Enrolment and final-exam requirements are separate, course approvals can expire, failures and corrections are kept, and a plan change is a new version that your history moves to. The graph opens in Obsidian (*Nexo: Degree plan*) or in the browser, and can create and edit a plan. [Guide](docs/degree.md)
- **Study calendar** (package `calendar`). Classes, exams, deadlines and availability in one place, and a scheduler that spreads the content of each subject over the time you have: daily and weekly limits, breaks, prerequisites, spaced reviews, exam preparation and a margin. You accept each plan before it applies; when you miss a session or an exam moves, it repairs the plan with few changes and explains them; what does not fit is reported, never dropped in silence. `nexo calendar export` writes an `.ics` file for the calendar of your phone. [Guide](docs/calendar.md)
- **Projects** (package `work`). Requirements, decisions, tasks and milestones for a course assignment or your own project, implementation prompts composed from what is recorded, workflows with approvals, and tasks that finish only with evidence: a check that Nexo ran on the code as it is now, or your own review. [Guide](docs/work.md)
- **Study skills.** `nexo-study` asks from memory first and keeps a bank of missed questions with spaced review; `nexo-process-class` turns slides, PDFs and lecture transcripts into notes checked page by page; `nexo-research` and `nexo-discover` study a source or judge a tool against primary sources.
- **`nexo demo FOLDER`** creates the vault of an invented student, to see the pages working before installing anything.

**Installation**

- **`./install.sh`** installs or upgrades everything in stages that can be repeated: CLI, vault (new or adopted), plugins, skills and configuration, with `--check` to see the plan first, backups and `--restore`. Your agent drives it with [AGENTS.md](AGENTS.md) and the [setup protocol](docs/install/protocol.md). It does not turn the vault's City on unless you choose it.
- **Packages** (`nexo packages`): choose `knowledge`, `academic`, `degree`, `calendar`, `work`, `discovery`, `development`, `orchestration`, `obsidian` or `city`. Skills are linked for Claude Code and Codex without replacing yours; removing a package keeps your data.

**Obsidian**

- **Nexo Navigator**, a sidebar that limits the file tree to the folder you are working on, and **Nexo City** (optional), the vault as a 3D city. Both are written for Nexo and work without a network. `nexo obsidian install` adds them, with the `nexo.css` snippet, to an adopted vault.

**For agents and developers**

- **AI orchestration** (package `orchestration`): a profile decides which tasks go to cheaper workers and how their results are checked. `nexo orchestrate route` answers; it never starts anything. `nexo orchestrate enable` adds the standing instruction to your agent.
- **Undo.** `nexo vault rollback PATH` lists the changes that can be undone, with what each one changed, and with an id undoes one: updates and resolutions as before, and now changes to the calendar, the degree, projects, the discovery inbox and the indexes.
- `nexo vault recover --accept-conflicts` closes an interrupted change after you copied what you needed from it, instead of asking you to delete its folder.
- `nexo vault validate`, and `NEXO_DEBUG=1` to print the trace of an internal error.

### Changed

- Updating a vault created with 0.1.0 adds the `.obsidian/` files of the template, with Nexo Navigator turned on and City turned off. If the vault already has a list of plugins or a theme of yours, updates never replace those files.
- **`nexo project scope` is stricter.** `src/*.py` no longer covers a folder with a matching name, and rules that forbid ignore letter case. When the Git configuration of the checkout changed since the contract, the check stops and says so instead of comparing files with settings it does not trust. New contracts also record `.git/info/attributes`.
- `nexo project context` quotes `AGENTS.md`, `README.md` and the list of changes as data and redacts what looks like a secret.
- `nexo-wrapup` is now part of `nexo-task-contract` (`nexo project wrapup` does not change). Updating removes the old skill unless you edited it.
- `nexo-review` compares what was agreed with what is there; for medium and high risk the reviewer does not receive the conversation.
- The [roadmap](docs/roadmap.md) states what stays compatible before 1.0 and what 1.0 requires.

### Security

- `nexo project scope` checks that the Git objects it compares are what their names say, so a forged folder no longer hides a change; it hashes every file that the repository's configuration includes, and a folder it cannot read is an error.
- `nexo vault context` redacts what looks like a credential, as `nexo project context` does.
- `nexo project scope` also refuses a checkout that was pointed to another repository or to the Git folder of another checkout, and a history cut short (`shallow`); it no longer believes the commit graph, a cache that can be forged to hide a commit. The report names the `commit` it checked: merge that one.
- `nexo project scope` now reports files that one commit changed and a later one restored, commits of another repository, links into `.git`, edits hidden with index flags or a forged index, files announced with `git add -N`, folders named like an allowed file, another letter case of a forbidden folder, and Git configuration or attributes that change what a comparison shows. [What it does not see](docs/guides/agents.md#what-scope-checks-catch)
- Reading a repository, also in a privacy scan, no longer runs the file-system monitor that its configuration may name.
- The privacy scan finds secrets in office documents, in files with a null byte and in the version that Git has staged, knows more token formats (Slack, Google, PyPI, Telegram and Azure among them), and hides a private key whole. A long line, such as a minified file, no longer takes minutes.

### Fixed

- **A long theory unit could close the calendar.** Its review was split in two with the same id, and no calendar command could read the accepted plan. A review is now one session, and Nexo reads back what it is about to write.
- **An interrupted installation can be repeated.** Stopped while it created its Python environment, `./install.sh` failed for ever with `No module named pip`; stopped while it created the vault, it took the half-made folder for notes of yours and asked for `--adopt`. Now it finishes both.
- `./install.sh` builds from a clean copy: files that a new version removed came back from the `build` folder of the previous one.
- **A target or a locked session no longer hides missing work.** A subject's `target` that could not be met left required work out of the plan; now the target gives way and the plan says so. A session locked after its exam or due date counted as work done in time; now it is reported and the work is planned before.
- **A failed test is no longer hidden by another command.** With several commands agreed for one kind of check, a pass of one covered the failure of another; now each one decides with its latest result, and a task that finishes without one of them says which. New and deleted files during a check count as changes too.
- **A session that took longer no longer closes content by itself.** A completed session credited the minutes it took, so slow study counted as more content learned; now it credits what was planned and the time only measures your pace. Reviews do not count as new content, and records count in the order of their dates.
- **Slow study no longer makes work disappear.** The first session of an item threw away its measured pace, and the plan shrank without a word; now content keeps the pace it was started with.
- "I finished the session but not the content" always leaves work to plan, and what is left of a review does not reopen the content.
- **Exam preparation is no longer left out while work without a deadline takes its days.**
- **The agent cannot loosen the rules of a project by itself**: lowering the rigor, taking out an approval or changing a repository that has evidence needs your word.
- **A repository could run a program when it was read.** One that declared itself a partial clone made Git fetch what it lacked with a command of its own choice, `nexo project scope` included. Git now fetches nothing for Nexo.
- `nexo project scope` looks inside submodules: hidden edits, hooks and ignore rules there passed unnoticed, and the rules of the contract apply to their files. A forged index can no longer hide a staged change in a folder. `git push -u` and a new worktree are no longer reported as a change of configuration.
- **A scope check alone no longer finishes a task**, nor can the agent take a check, or a criterion that is not met, out of a task that has started. Nexo also names the agreed commands of other kinds that were never run.
- `nexo project scope` no longer takes a link among Git's own files, or a submodule that reads its configuration from another folder, for an untouched repository: both could hide an edit and run a program. An update of a submodule within the allowed paths passes.
- **`nexo project scope` compares from a clean Git folder of its own**, without the hooks and filters of the repository, so a script that the worker edited no longer runs during the check. It also reports an index prepared to commit something else than its files, refuses a worktree without its `.git` (it checked the repository around it instead) and a damaged repository, a merge that is not finished, a forged commit graph and a bare repository in an allowed folder, and no longer hangs on a submodule with an empty `.git`. The guide now says what the check is not: [a wall against an attacker](docs/guides/agents.md#a-worker-you-do-not-trust), with the way to get one. A filter configured only in the repository, such as `nbstripout --install`, no longer applies: what it would clean counts as a change.
- **Correcting a session to missed plans its work again.** If it had been recorded as the last one of its content, that content stayed done. A corrected record of the past, and study outside the plan, now also suggest a revision.
- A failed check that nobody agreed no longer blocks a task for ever: a later pass of that kind ends it.
- **The preview you approve now shows every change.** It stopped at 40 lines and cut a new project in the middle, so exams, tasks and the commands agreed for a project could be missing from it. Only a long text is cut, and it says its length; commands and criteria are whole.
- **`nexo vault audit` and `nexo doctor --vault` open your calendar, projects and degree**: a damaged file is an error there, where they used to say that all was well. The error names the copy of the file from before its last change.
- A repair that leaves work of a subject against its `order` says it.
- A new vault without the `obsidian` package no longer turns on a plugin that you then had to turn off.
- No review is planned after the final that covers its content, and `status` keeps listing the sessions left open after a revision.
- The installer refuses a vault of a newer Nexo before it replaces the installed one, and its last lines say what stopped it.
- The records of changes already undone were removed although there was room to keep them.
- A course credited by equivalence counts as passed when the subject has no final. A final passed with less than another one was failed with gets a warning.
- The privacy scan finds passwords with Markdown marks (`**Password:** …`) passwords in tables, sentences (`la clave es …`) or with a description (`clave del campus: …`), text of two bytes per letter and more token formats, and no longer reports `YOUR_API_KEY_HERE`.
- `nexo calendar plan --from` a later day no longer plans the same work twice, and a session cannot be moved or added in the past, where its work disappeared from the plan.
- `nexo calendar status` lists the sessions without a record or left in progress, and a revision clears the reasons that suggested it.
- A locked session at the same time as another one does not count twice, and one after the last day of the plan counts for the limit of its week.
- A damaged backup stops a recovery before it moves the current file.
- **A passed check no longer comes back to life** when Git cannot read the project: the evidence expires and says why.
- Content past its due date is still planned for a later exam that covers it; study recorded on another day than planned counts on the day it happened.
- An edited `Agenda.md`, degree roadmap or project overview no longer stops a change from being undone.
- The degree plan counts credits from outside the plan and conditions when it checks what you planned, and an annual subject in progress is not finished for the second term of its year.
- The plan respects the hour something is due (`due_time`), keeps the nearer deadline of an optional item that other work waits for, and mentions what is left on the day of the last exam.
- `./install.sh --status` reports a configured vault that is not there. An installer command without `--vault` stops when the configured vault is not there, instead of acting on another one; `--restore` enables again what was enabled.
- A disk without hard links (exFAT, FAT32) is refused before the first change: undoing an interrupted one failed there.
- **An interrupted rollback can always be finished.** An interruption at certain points left a transaction that `nexo vault recover` refused; the error now also says where the original files are.
- **A crash just before a write no longer blocks the vault.** Every later command, `nexo vault recover` included, stopped until you deleted the journal by hand.
- Old transactions are not pruned while they hold a file that a rollback kept for you, and a backup that cannot be removed is a warning, not a failed command.
- Private copies left by a crash before a write began are removed by the next command.
- `nexo project contract` warns when the checkout has uncommitted files, which made the documented quick start fail its own scope check.
- Clearer messages for a folder that is not a vault and for mistyped commands; `nexo ... | head` no longer fails.

## 0.1.0 - 2026-12-17

First public version.

### Added

- `nexo init` creates an Obsidian vault from the packaged template; the template is also released as a reproducible ZIP.
- Vault commands: `audit`, `note`, `index`, `context`, `update`, `resolve`, `rollback`, `migrate`, and `recover`.
- Managed updates that preserve local edits, write conflicts as `.nexo-new` files, and can be rolled back.
- Transactional vault writes: exclusive lock with timeout, durable journal, before-images, staging, validation, and automatic recovery after interruption.
- Project commands: profiles, context packs, Git-worktree-aware checks, task contracts with scope checking, decision records, and vault wrap-ups.
- Provider-independent agent skills for task contracts, review, and wrap-ups (`nexo agent install`).
- `nexo privacy scan` for credentials, sensitive files, and personal paths, including inside archives.
- `nexo vault adopt` puts an existing vault with its own folder layout under Nexo management without touching its notes.
- `nexo run` executes commands of an optional vault extension, trusted only for the vault named in `$HOME/.config/nexo/config.toml`.
- `nexo doctor` and JSON output with stable exit codes for every command.

### Documentation

- New README with banner, feature overview, diagrams and screenshots of the Nexo City companion plugin.
- New guides: installation, a tested getting-started tutorial, features with status labels, configuration reference, extensions, AI agents, backup and recovery, troubleshooting and FAQ, roadmap, and Nexo City.
- CLI reference with exact synopses and real output examples; architecture document with diagrams.
- Brand assets (mark, logos, banner, social preview) and reproducible diagram sources in `docs/assets/`. Screenshots are captured from a synthetic demo vault.
- `scripts/absolute_readme_links.py` builds a PyPI description with absolute image links.
