# Architecture

Nexo is a Python package (`src/nexo/`) with no runtime dependencies. The vault template and the agent skills are package data. The CLI never calls a network service or an AI provider.

<p align="center">
  <img src="assets/diagrams/ecosystem.png" alt="Diagram: you, agents and automation call the nexo CLI, which manages vaults, reads Git projects and runs an optional vault extension; Obsidian and the city plugin read the same files." width="100%">
</p>

Nexo touches these kinds of location:

- **This repository**: code, template, skills, tests, and documentation. It never contains user data.
- **Vaults**: directories created by `nexo init`, extracted from the template ZIP, or adopted with `nexo vault adopt`. Notes belong to the user; Nexo keeps its state in `.nexo/`.
- **User configuration** (optional): `$HOME/.config/nexo/config.toml` names the one vault whose extension `nexo run` may execute, plus machine-specific settings for it.
- **Projects**: Git repositories. Nexo reads their Git state and, on request, creates new files (a profile, a decision record, agent skills). It never writes locks or journals into them, and they work without Nexo.
- **Obsidian plugins**: the vault template ships [Nexo Navigator](obsidian.md) (`.obsidian/plugins/nexo-navigator/`, built from `obsidian-plugin/`) and [Nexo City](city.md) (`.obsidian/plugins/nexo-city/`, built from `city/`), plus the `nexo.css` snippet. The CLI never runs them; Obsidian does.
- **Installer**: `./install.sh`, or `install.cmd` on Windows (both run `scripts/install.py`), implements the [installation standard](install/standard.md): CLI in `$NEXO_HOME/venv`, vault creation, upgrade or adoption through the CLI, plugins and snippet, City check, user configuration, validation and a report.
- **Local pages** (optional): `nexo degree open`, `nexo calendar open` and `nexo work open` serve the [degree graph](degree.md), the [study calendar](calendar.md) and the [project workspace](work.md) on `127.0.0.1` while they run; Nexo Navigator shows the same pages in Obsidian tabs and answers them with `nexo degree api`, `nexo calendar api` and `nexo work api`. They change the vault only through the `degree`, `academic_calendar` and `work` modules.

## Modules

<p align="center">
  <img src="assets/diagrams/modules.png" alt="Diagram: cli.py dispatches to the vault, updates, projects, agents, privacy and extensions modules, which share the transaction, manifest, config and paths foundation." width="100%">
</p>

| Module | Responsibility |
|---|---|
| `cli_parsers.py`, `cli.py` | The commands and their options, one function per command group; a table from command to handler, output, exit codes (`NEXO_DEBUG=1` prints the trace of an internal error) |
| `errors.py` | Error classes and their exit codes |
| `paths.py` | Relative-path validation and symlink-free containment |
| `config.py`, `records.py` | TOML loading and schema validation; reading and writing the JSON files of the feature folders, cycle detection, generated notes with a hash marker |
| `extensions.py` | User configuration, the vault a command acts on, and the trusted vault extension runner (`nexo run`) |
| `demo.py` | The invented student's vault of `nexo demo`, with dates relative to today |
| `osfiles.py` | What each system does differently: locks, moves, links, permissions, output, and folders that cannot be swapped during a recovery |
| `transaction.py` | Vault lock, journaled transactions, recovery, rollback, exclusive file creation |
| `manifest.py` | Manifest format and hashing |
| `vault.py` | Template loading, initialization, validation |
| `notes.py`, `indexes.py`, `context.py`, `audit.py` | Notes, generated indexes, context packs, audit |
| `updates.py`, `migrations.py` | Template updates, conflict resolution, state migrations |
| `projects.py`, `checkouts.py`, `contracts.py` | Git discovery and project profiles; what changed in a checkout and its submodules, compared from a Git folder made by Nexo; task contracts and scope checks |
| `notebook.py`, `project_docs.py` | The private notebook of a project: its notes, where it is, what is missing in it; the audience of the documents of a repository, the check, and the move of private ones to the notebook |
| `persistence.py`, `agents.py` | Wrap-ups, decision records, agent instructions |
| `packages.py` | Package catalog, dependency resolution, skill installation and agent links (`nexo packages`) |
| `discovery.py` | Discovery inbox parsing, link normalization, research records and their states, research plans (`nexo discover`) |
| `degree_plan.py`, `degree_record.py` | Pure: the format of an official plan, its requirements, references and reachability; the student's record, the status of every subject and the rules to record an event |
| `degree.py`, `degree_editor.py`, `degree_app.py` | The degree folder: import, confirmation, plan migrations and changes (`nexo degree`); the plan editor; the degree graph's API (`nexo degree open`, `api`) |
| `study_time.py`, `study_load.py`, `timetable.py`, `scheduler.py`, `ics.py` | Pure: the time a student has; the work left and its deadlines; the rules for placing one session; the phases that make a plan; the iCalendar text |
| `calendar_model.py`, `calendar_ops.py`, `calendar_views.py`, `academic_calendar.py`, `calendar_app.py` | The study calendar in layers: the format of its files, every change applied in memory, the read-only answers, the writes (`nexo calendar`), and the page's API |
| `kickoff.py`, `lanes.py` | Pure: the kickoff checklist and requirement coverage; how open tasks split into branches and agents |
| `workflows.py`, `prompts.py` | Workflow templates, roles and the run state machine (pure); grounded prompt composition, redaction and freshness |
| `work_model.py`, `work_library.py`, `work_plan.py`, `work_runs.py`, `work_ops.py`, `work_views.py`, `work.py`, `work_app.py` | The project workspace in layers: its records; templates and roles; changes to the project, tasks and milestones; changes to documents, evidence, prompts, sessions and runs; the table of all changes; the read-only answers; the writes and captured evidence (`nexo work`); the page's API |
| `localapp.py` | The loopback HTTP server and the Obsidian-host interface shared by the degree graph, the study calendar and the project workspace |
| `orchestration.py` | Orchestration profiles, worker configuration, runtime capabilities, routing decisions (`nexo orchestrate`) |
| `privacy.py`, `archives.py` | Privacy scanner, template ZIP |
| `obsidian.py` | Installs the template's Obsidian plugins and CSS snippet into adopted vaults (`nexo obsidian install`) |

The modules marked pure import nothing that reads files or runs commands, and imports at the top of the modules form no cycle; `tests/test_code_health.py` checks both. Rules live in the pure modules, so that they can be tested one by one; the module that writes the vault is always the last layer.

## Vault ownership

`.nexo/manifest.json` lists only the files Nexo installed, each with an ownership:

- `managed`: replaced by updates as long as the user has not edited it;
- `mixed`: only the block between `<!-- nexo:begin managed -->` and `<!-- nexo:end managed -->` belongs to Nexo (`AGENTS.md`);
- `generated`: rebuilt by Nexo (`00-System/Indexes/*.md`).

Everything else belongs to the user. `.nexo/base/<path>` keeps the template version each managed file was last synchronized with. An update compares the current file, the base, and the new template to decide whether to replace the file, merge its managed block, or leave the new version beside it as `<name>.nexo-new`. Deleted template files stay deleted.

<p align="center">
  <img src="assets/diagrams/update.png" alt="Diagram: an update compares your file, its base and the new template, and plans replace, merge, regenerate, add, keep deleted, release or conflict entries; conflicts become .nexo-new files that you resolve or roll back." width="100%">
</p>

`validate_vault` checks only Nexo's state: config, manifest, base hashes, and that the managed files that exist are regular files inside the vault.

## Layouts and extensions

A vault's `.nexo/config.toml` has `layout = "standard"` (the default, the packaged template) or `layout = "custom"` (an adopted vault that keeps its own structure). Custom vaults have an empty manifest: Nexo owns no file in them, so `update` never adds template files, `note` and `index` refuse to run, and `audit` checks only Nexo state, transactions, and conflicts. `config_bytes` keeps the layout keys when an update rewrites the config.

<p align="center">
  <img src="assets/diagrams/extension.png" alt="Diagram: nexo run reads the user configuration, opens the named vault, checks the declared extension path, and calls main(context, argv); each failed check exits with code 2." width="100%">
</p>

A custom vault may declare `extension`, a vault-relative `.py` file. `nexo run` imports it with `importlib` and calls `main(context, argv)` with the vault path and the `[extension]` settings from the user configuration. Loading an extension executes code, so the trust rule is fixed: Nexo loads only the extension of the vault named in the user's configuration file, and only from a regular, symlink-free path inside that vault. A vault found on disk, cloned, or passed on the command line is never executed. `nexo run` holds no vault lock; an extension that writes several files must provide its own safety. This keeps personal and platform-specific workflows (backups, schedulers, document tools) out of the public package while the vault stays the single source of data.

## Feature folders

Discovery, the degree, the study calendar and projects are optional packages built the same way. Each has CLI modules, a skill, and a folder of plain files in the vault; the last three also have a page. They share these rules:

- **Location.** `init` writes the folder into `.nexo/config.toml` (`FOLDER_KEYS` in `config.py`) and creates the missing files in one transaction. Standard vaults have a default folder; adopted vaults choose one.
- **Ownership.** The files are the user's: they are not in the manifest, updates never touch them, and removing the package keeps them. The Markdown summaries that Nexo generates carry a hash, so a copy edited by hand is left alone.
- **Changes.** The CLI, the agent and the page send the same validated changes to the same function. It takes the vault lock, recovers an interrupted transaction, reads the files, checks the revision the caller had seen, applies the change in memory, validates the whole result and writes it in one transaction. A batch is all or nothing. Without `--yes` nothing is written.
- **History.** What happened is corrected or voided with a reason, never deleted.
- **Independence.** Each one works without the others. The calendar reads the degree and the projects only to suggest what it does not know yet.

### Discovery

The [inbox](discovery.md) is free text that the user writes, so its parser never fails on content: it takes links and list items and reports the lines it cannot use. Each candidate is a note whose state lives in its properties; research never rewrites the inbox. `plan` only selects candidates and asks `orchestration.route` who should do each part. The module imports no network or process code: fetching and judging are the agent's work.

### Degree

- **Two data sets.** `Plans/<id>.json` is the official curriculum, one file per version, never rewritten once confirmed. `Progress.json` is the student's: the active plan, what they intend to take, and the list of what happened. A new curriculum can therefore replace the old one without touching the history: `use` records a map between subjects, and events keep their original plan.
- **Status is computed.** `Evaluation` derives the state of each subject from all its events, in any order, and lists what is missing. What a student can take, what they have passed and what they plan are three separate answers.
- **Requirements** are trees (approved course or passed subject, all, any, credits, counts, whole years, conditions). Validation finds the subjects that no path can reach, and names a cycle when there is one.
- **The editor** changes drafts only. Applying one confirms it and migrates the history in the same transaction.

### Study calendar

- **Three data sets.** `Inputs.json` is what plans are made from, `Plan.json` holds the numbered versions and `Log.json` is what happened. Keeping them apart lets the plan be made again at any time without touching the history.
- **The scheduler is a pure function** of the inputs, the log, a start date and the active version. The docstring of `scheduler.py` describes the algorithm, and [the guide](calendar.md#how-the-plan-is-made) what the student sees. `timetable.py` keeps the limits (free time, breaks, caps, prerequisites), and `scheduler.py` runs one method per phase on top of it.
- **Repair changes little.** Sessions that are still valid stay, and `build` feeds its result back as the previous plan until it stops changing, so accepting a plan never suggests another by itself. If a repair leaves more work out than a new plan, the new plan wins and says so. Locked and recorded sessions never move.
- **What does not fit is reported**, with the missing minutes and the alternatives.
- **Pomodoros are their own list in `Log.json`** (`focus_time.py`), and a session has at most one record written by the timer, which grows with them. A record written by a person is never touched. The key of each pomodoro makes sending it twice harmless, so the timer can retry.
- `tests/test_semesters.py` lives whole terms of an untidy student and checks these promises on every plan.

### Projects

- **State machines are fixed.** Making them configurable was rejected: "done" has to mean the same in every project.
- **Runs.** `workflows.transition` is a pure function from a run, an operation and the facts of the project to a new run or an error. Failure loops go backwards only and are bounded.
- **Computed, not stored.** The kickoff checklist, the coverage of an assignment and the lanes are worked out from the records on every read, so none can stay "ready" after an approval is withdrawn. So is what is wrong in the files of a project (`problems`), so a lost file is not taken for an empty project.
- **Lanes** group open tasks by feature and join the features that wait for each other. One lane per phase was rejected, because it repeats the context in every agent.
- **Prompts** are composed only from what is recorded. Gaps are reported instead of filled, repository text is fenced as data, secrets are redacted, and the version of every source is kept to notice when a prompt is stale.
- **Evidence.** A check counts only if Nexo ran it, the user had agreed to that command before the run, and no file changed while it ran. It expires when the code changes, and when its task is reopened (`reopened_after` keeps the last evidence number of that moment). The worst result among the agreed commands decides, and a checkout that Git cannot read proves nothing. Loosening these rules needs the user's word (a protocol that the agent follows, not a lock: see [Security](../SECURITY.md#threat-model)).

## Pages

The degree graph, the calendar and the project page are static files without a build step. The engine speaks English, for agents; the project page keeps in `engine.js` what each message, gate and built-in stage means for a person in the language of the page, and a test makes sure none is left in English. `localapp.py` serves them to two hosts through the same `dispatch` function, so validation and writes do not depend on where the page is open:

- **Browser.** A loopback server that lives while `nexo ... open` runs: a random token in the URL fragment, Host and Origin checks, a size limit on requests and a strict Content Security Policy.
- **Obsidian.** Nexo Navigator asks the installed CLI for the page (`nexo ... api`) and shows it in a sandboxed `iframe`, which reaches neither Obsidian nor Node. Calls go through `postMessage`, and the plugin answers only its own frame and a fixed list of commands. The page always comes from the installed CLI, so the two cannot disagree; when Nexo is updated, the tab renews itself.

Every page loads `page-base.js` and `page-base.css` (language, storage, requests, colours, the shell and its rail) before its own files, so the pages cannot drift apart. No page holds academic rules or builds HTML from user data. The project page draws the building of each project with `towers.js`, which `scripts/build_city_plugin.py` builds from `city/src/tower.js` and the city's own `architecture.js` and `render.js`: it is a central tower of the city, cut in sections, and Nexo City does not have to be installed. In the overview the building is one element that outlives each refresh of the page, so the camera and the lights move from what they showed to what changed. The rail is styled twice, in `page-base.css` and in the city's stylesheet, because Nexo City works on its own; a test fails when the two differ.

The parts of Nexo that the rail offers are listed once, in `apps.js` of the plugin. It hands them to the pages, and Nexo City asks for them (`parts` and `openApp`). In a browser each page has its own server and token, so the rail shows only its tools.

## Obsidian plugin

The source is in `obsidian-plugin/`: `focus.js` (pure logic), `navigator.js` (the view), `pages.js` (the tabs of the three pages), `pomodoro.js` (the timer as pure logic) and `timer.js` (its card and its status bar), `apps.js` (the parts in the rail), `main.js` and `i18n.js`. `scripts/build_obsidian_plugin.py` bundles them with the standard library into the vault template. The bundle is committed because the package has no build step, and a test fails when it is stale.

- **Focus mode has its own view.** Obsidian offers no public way to filter its file explorer, and it draws only the rows on screen, so hiding rows would break with any version. The explorer only gets an optional restyle.
- **Only public API**, with two exceptions that degrade safely: detecting Nexo City (and being asked by it for the rail), and opening a file type that Obsidian does not support.
- **The timer keeps when a phase ends**, not a count, so sleep or a restart cannot make it wrong. What it could not record waits in `data.json`.
- **The plugin never writes notes.** The focus is kept in its `data.json`, and the open folders in the state of the view.
- **Layout follows the width of the panel**, with container queries, so it works in a sidebar of any size.

A plugin reaches a vault in one of two ways: in the template (standard vaults, kept current by `nexo vault update`), or copied by `nexo obsidian install` in one transaction (adopted vaults, where Nexo owns no file). The installer drives either. It backs up the previous files outside the vault and edits Obsidian's settings only while Obsidian is closed, because a running Obsidian rewrites them from memory.

## Nexo City

The city is an Obsidian plugin whose engine is plain JavaScript ES modules in `city/src/`, independent of Obsidian and of three.js except for `render.js`:

| Module | Responsibility |
|---|---|
| `adapter.js` | Snapshot of the vault → logical organization (islands, towers, resource groups, workshop, relations, skills) |
| `profile.js` | Default representation profile and the merge of user overrides (`mergeProfile`) |
| `model.js` | Node graph used by panels, highlighting and routes |
| `layout.js`, `architecture.js`, `traffic.js` | Layout of islands, streets and lots; building shapes; vehicles |
| `tower.js` | The building of a project, for the projects page: a central tower divided in sections |
| `city.js` | The pipeline (`buildCity`) and the memory of places (renames, reconciliation) |
| `render.js`, `camera.js`, `interaction.js`, `template.js`, `i18n.js` | WebGL scene, camera, interface (English and Spanish) |
| `../plugin/main.js` | Obsidian entry: snapshot from the vault API, events, settings, commands |

The plugin builds a snapshot (`{ archivos: [{ ruta, tam, mtime, props, enlaces }] }`) from `app.vault.getFiles()` and `metadataCache` and never reads or writes the file system directly. Everything the city shows comes from the vault's structure and its resolved links; the profile only decides how each kind of folder is drawn. The default profile matches the standard template; any other top-level folder becomes an island by a generic rule (a focus island with one tower per subfolder when it has subfolders, a support island otherwise), and the workshop is the first existing folder among `00-System`, `99-System`, `System` and similar names. A user's overrides (JSON) live in the plugin's `data.json`, never in the engine or a note, so engine updates keep them. Layout decisions (island centers, tower angles, building lots) are stored in the same `data.json` as a memory of places, so adding notes or rebuilding after an update does not move what already exists; renames move their entries.

`scripts/build_city_plugin.py` bundles the modules and three.js (r160, MIT) into one CommonJS `main.js` with the standard library only, like the navigator's builder; the bundle is committed and a test fails when it is stale. `city/tools/preview.py` runs the same pipeline (everything but WebGL) on a read-only snapshot made by `city/tools/snapshot.py`, with JavaScriptCore's `jsc` or `node`; the installer and the tests use it. The plugin was a separate private prototype before 0.1.0; only the engine was brought in, with a new adapter and profile, and none of that prototype's data.

## Installer and packages

`install.sh` (or `install.cmd`) finds Python 3.11+ and runs `scripts/install.py`, which implements the [installation standard](install/standard.md). It changes vaults through the `nexo` CLI, except for the plugin and snippet copies and their backups. Each stage checks the current state before acting, so running it again after a failure resumes. The last report is kept in `$NEXO_HOME`.

`data/catalog.toml` lists the packages, their dependencies and their components, and `packages.py` is the only code that installs skills. A skill is copied to `$NEXO_HOME/skills/`, recorded with the hash of each file and linked into the skills folder of each agent. Ownership decides every write: Nexo replaces or deletes only its own unmodified copies and its own links; anything else is reported and left alone.

Agents choose a skill by its description, which they load in every session, so the descriptions are treated as an interface: `tests/test_skill_ecosystem.py` limits their size and similarity, and `scripts/eval_skill_triggers.py` measures with a model whether requests reach the right skill. What a skill needs only sometimes is in its `references/`; what must be exact is in a program, not in the text.

## Orchestration

Delegating to other models has three layers, and Nexo owns the first two:

1. **Method**: the `nexo-orchestrate` skill. The primary model decides whether delegating pays off, writes bounded briefs, and integrates and verifies the result itself.
2. **Policy**: `orchestration.py` and `data/orchestration.toml`. `route` is a pure function of the profile, the configured workers, the detected runtimes, and the category, risk and size of a task. It answers `primary`, `delegate` or `ask`, and the verification the result needs.
3. **Runtime**: Orca, an agent's own subagents, or the user. Nexo never launches a model, stores no credentials and calls no service.

No model name appears in the built-in data, and no runtime reports token usage, so budgets are heuristics. Skills load only when the model chooses them; `enable` therefore writes a marked block into the instruction file that the agent always reads. Configuration files are edited line by line, after checking that they did not change, so the user's comments survive. [Guide](orchestration.md)

## Transactions

<p align="center">
  <img src="assets/diagrams/transaction.png" alt="Diagram: a transaction locks, recovers, stages, journals, applies, validates and commits; any failure rolls back to the previous vault state." width="100%">
</p>

Every command that changes several vault files runs as one transaction:

1. Take the vault lock (`flock` on `.nexo/lock`, waiting at most 10 seconds). The OS releases it if the process dies.
2. Roll back any interrupted transaction.
3. Write before-images and staged outputs to `.nexo/transactions/<id>/`, fsync them, and write the journal in state `prepared`, then `applying`. On macOS each journal write adds a barrier (`F_BARRIERFSYNC`), because `fsync` alone leaves data in the cache of the drive, which can lose it out of order in a power cut.
4. Check that each target still matches the plan and move the staged files into place, config and manifest last.
5. Validate the vault and mark the journal `committed`.

Any exception, including Ctrl-C, rolls the transaction back immediately. After a crash, the next Nexo command (or `nexo vault recover`) rolls it back. A crash before the first file is touched leaves a `prepared` journal: `applying` reaches the disk before any target changes, so recovery only closes it.

Rollback never overwrites a file that another program changed in the meantime. Each Nexo output is moved into a private restore slot and the before-image is published under its name only if nobody has taken it. A file the transaction had not written yet is left in place; a file it wrote that was then replaced is kept in the transaction directory and reported. Displaced files are never deleted, because another process might still hold them open. Updates and resolutions also record the state of every file before planning and refuse to write any file that changed since.

Recovery needs four guarantees. The transaction is the same on every system; `osfiles.py` gives each guarantee with what the system has:

| Guarantee | macOS and Linux | Windows |
|---|---|---|
| No folder of the path is swapped for a link meanwhile | descriptor-relative calls with `O_NOFOLLOW` | an open handle on every folder of the path, without sharing deletion, and links and junctions refused |
| A file gets its name only if nobody has it | hard link | rename, which fails there if the name exists |
| A file is recognised after it moves | device and inode | volume and file id |
| One command at a time, and the lock ends with its process | `flock` | `msvcrt.locking` |

Where one is missing Nexo stops instead of falling back to an unsafe replace. What depends on the disk is tried before each transaction (hard links; on Windows, that the file id survives a move), so a disk without it is refused before the first write. Hard links are not used on Windows because OneDrive, where many computers keep `Documents`, refuses them.

On Windows a file that another program has open cannot be moved: Nexo tries for about three seconds and then rolls back. If the rollback finds the same file in use, the journal stays and `nexo vault recover` finishes it later. The flush of folders is best effort there: the journal of NTFS keeps the order of the names, and some disks refuse the request.

`nexo vault rollback` undoes a committed change whose files are still as it left them (the notes that Nexo writes from the data, marked `derived` in the journal, are left alone if the user edited them), for the operations in `updates.UNDOABLE`; creating or adopting a vault, migrating its state and installing plugins are left out, because undoing them is not returning to a state Nexo can work with. The ten newest updates and resolutions keep their before-images, and so do the ten newest finished journals of the other operations; older ones are pruned. `prepared`, `applying`, unreadable, and unknown journals are never pruned.

New single files (notes, wrap-ups) are published in the same exclusive way under the vault lock and need no journal.

## Public and private documents

A project has two sets of [documents](project-documentation.md): the public ones in its repository and the private ones in its notebook, a folder of the vault.

- **The place decides.** What is in the vault is private, without marks to maintain. In a repository a file is public when its properties, the project's list or a well-known name say so; if nothing does, it is reported. A third class, for "internal" documents, was rejected: everything that is not public goes to the same place, so the class would change nothing.
- **The check never reads the vault.** It runs in CI and on other people's machines, where there is no vault, and what it prints there is public. So it can only judge what is in the repository. The notes of a notebook carry `audience: private` for this reason: a copy that ends in a repository gives itself away, to this check and to the privacy scanner.
- **Names raise a warning, never an error.** A name or a phrase is a clue. Only a declaration, or a link to a vault, is an error; a project that wants more uses `--strict`, as Nexo's own CI does.
- **One identity.** The notebook belongs to a project of the workspace, which knows its repository by the Git directory that all the worktrees share. `Project.json` records the folder, and the `project` property of the notebook's `README.md` finds it again anywhere in the vault if the user moves it.
- **Nexo writes a note once.** The notes are the user's from then on: they are not in the vault manifest, and only `nexo project decision` edits one, to add an entry. They are created in the transaction that creates the project.
- **The page reads the notebook and writes one thing in it.** It shows only the notes of the recorded folder, and *Note an idea* adds a line to the first section of `IDEAS.md` with the same journaled write as the rest, leaving the other lines as they were. Everything else is edited in Obsidian or by the agent.
- **Tasks are not in the notebook.** They have states and evidence in the workspace, and a second list would contradict it.
- **Migration copies first.** The copy is byte for byte and is read back; an original is deleted only if the last commit has the same content. Nexo does not rewrite Git history.

## Projects and scope checks

<p align="center">
  <img src="assets/diagrams/contract.png" alt="Diagram: worktree, contract, work, scope check, review, then merge and record; scope violations go back to the worker." width="100%">
</p>

`discover_project` asks Git for the active checkout, its Git directory, and the common directory shared by all worktrees; a linked worktree is one whose Git directory differs from the common directory. The project profile is read from the active checkout, or from the main checkout if the active one has none.

A task contract records a full base commit id, path rules, which repository it is, and hashes of the local Git configuration, `info/exclude`, `shallow`, and hooks. `check_scope` compares those hashes first and, if they differ, returns without running any comparison, because that configuration decides what Git shows and which programs it runs. Then it collects changes, from a temporary Git folder made for each checkout: its own configuration, no hooks or filters of the repository, and from the repository only the objects, a copy of the index, the ignore rules, the attributes and the settings that say how the disk stores a file. Obeying the repository and patching each setting that could lie was the first design; every review found one more. The boundary is stated as such: the check is for an agent that goes out of bounds, and against an attacker the documented answer is a clone through a real transport, where Git works out every hash again. The sources are four (commits since the base, the index, the working tree, and untracked files), plus edits that the index hides (it compares with an index built from scratch, so flags and forged timestamps do not matter), ignored Git metadata files, and ignored files under forbidden paths. Every step runs again inside each submodule, with its paths prefixed, over the commit checked out there and those that the repository records for it. The index is compared entry by entry, not with `git diff --cached`, which trusts the folder hashes that the index itself carries; those hashes are compared with the ones its entries make, because the next commit would record them. The objects that the comparison reads, and every commit before the base, are hashed again. A link among the hashed Git files counts as its target and content, never as a missing file. Symlinks are checked in the working tree, the index, and `HEAD`. Git runs with replace objects, the commit graph and every kind of fetch disabled (a partial clone names the program that fetches), and revisions are resolved with `rev-parse --verify --end-of-options`, so user input is never read as an option. A contract stored inside the checkout it governs is itself a violation, because the worker could edit it.
