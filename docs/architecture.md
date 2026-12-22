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
- **Installer**: `./install.sh` (`scripts/install.py`) implements the [installation standard](install/standard.md): CLI in `$NEXO_HOME/venv`, vault creation, upgrade or adoption through the CLI, plugins and snippet, City check, user configuration, validation and a report.
- **Local pages** (optional): `nexo degree open`, `nexo calendar open` and `nexo work open` serve the [degree graph](degree.md), the [study calendar](calendar.md) and the [project workspace](work.md) on `127.0.0.1` while they run; Nexo Navigator shows the same pages in Obsidian tabs and answers them with `nexo degree api`, `nexo calendar api` and `nexo work api`. They read and write the vault only through the `degree`, `academic_calendar` and `work` modules.

## Modules

<p align="center">
  <img src="assets/diagrams/modules.png" alt="Diagram: cli.py dispatches to the vault, updates, projects, agents, privacy and extensions modules, which share the transaction, manifest, config and paths foundation." width="100%">
</p>

| Module | Responsibility |
|---|---|
| `cli.py` | Argument parsing, output, exit codes |
| `errors.py` | Error classes and their exit codes |
| `paths.py` | Relative-path validation and symlink-free containment |
| `config.py` | TOML loading and schema validation |
| `extensions.py` | User configuration and the trusted vault extension runner (`nexo run`) |
| `transaction.py` | Vault lock, journaled transactions, recovery, rollback, exclusive file creation |
| `manifest.py` | Manifest format and hashing |
| `vault.py` | Template loading, initialization, validation |
| `notes.py`, `indexes.py`, `context.py`, `audit.py` | Notes, generated indexes, context packs, audit |
| `updates.py`, `migrations.py` | Template updates, conflict resolution, state migrations |
| `projects.py`, `contracts.py` | Git discovery, project profiles, task contracts, scope checks |
| `persistence.py`, `agents.py` | Wrap-ups, decision records, agent instructions |
| `packages.py` | Package catalog, dependency resolution, skill installation and agent links (`nexo packages`) |
| `discovery.py` | Discovery inbox parsing, link normalization, research records and their states, research plans (`nexo discover`) |
| `degree.py`, `degree_app.py` | Degree plans, requirement validation and reachability, academic history and computed status, plan migrations (`nexo degree`); the degree graph's API (`nexo degree open`, `api`) |
| `scheduler.py`, `academic_calendar.py`, `calendar_app.py` | The deterministic study scheduler (pure); calendar inputs, plan versions, study log, validation and views (`nexo calendar`); the calendar page's API (`nexo calendar open`, `api`) |
| `kickoff.py`, `lanes.py` | Pure: the kickoff checklist and requirement coverage; how open tasks split into branches and agents |
| `workflows.py`, `work.py`, `prompts.py`, `work_app.py` | Workflow templates, roles and the run state machine (pure); projects, tasks, specifications, evidence, sessions and runs (`nexo work`); grounded prompt composition, redaction and freshness; the workspace page's API (`nexo work open`, `api`) |
| `localapp.py` | The loopback HTTP server and the Obsidian-host interface shared by the degree graph, the study calendar and the project workspace |
| `orchestration.py` | Orchestration profiles, worker configuration, runtime capabilities, routing decisions (`nexo orchestrate`) |
| `privacy.py`, `archives.py` | Privacy scanner, template ZIP |
| `obsidian.py` | Installs the template's Obsidian plugins and CSS snippet into adopted vaults (`nexo obsidian install`) |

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

## Obsidian plugin

The plugin source lives in `obsidian-plugin/` as ES modules: `focus.js` (pure logic: rows, focus state, renames, keyboard), `navigator.js` (the view and the focus picker), `main.js` (commands, events, settings), `pages.js` (the degree plan and study calendar tabs) and `i18n.js`. Commands of both Nexo plugins are renamed to *Nexo: …* after `addCommand` (the palette would otherwise show the plugin's name). `scripts/build_obsidian_plugin.py` bundles them into one CommonJS `main.js` with the standard library only, in a fixed order, and writes it with `styles.css` and `manifest.json` into `src/nexo/data/vault-template/.obsidian/plugins/nexo-navigator/`. The bundle is committed because the package has no build step; a test rebuilds it and fails if the committed copy differs, and another requires the plugin's version to equal Nexo's.

The template also contains `.obsidian/community-plugins.json` listing the plugin, so `nexo init` produces a vault where Obsidian offers to enable it. All four files are ordinary `managed` template files.

Adopted vaults own every file, so `nexo obsidian install` copies the plugin on request. It takes the vault lock, compares the three files with the packaged ones, adds the plugin id to `community-plugins.json` unless `--no-enable` is given (refusing a file that is not a JSON list of strings), and writes everything that differs in one journaled transaction whose expected states are the files as read. The manifest stays empty, the plugin's `data.json` is never touched, and a second run with nothing to change writes nothing. On a standard vault the command only confirms the template copy and defers any change to `nexo vault update`.

The plugin itself uses only Obsidian's public API and never writes notes. Obsidian's file explorer offers no public way to filter its tree and renders it virtually, so focus mode lives in the plugin's own view; the explorer only receives an optional CSS restyle based on public CSS variables. Focus and recent focuses are stored in the plugin's `data.json`; open folders in the view state that Obsidian keeps in `workspace.json`.

The view's styles take Nexo City's components and tokens (dark palette exact, light mode mirrored) and are scoped to the view, the focus picker and, when the restyle setting is on, the file-explorer leaf. Layout depends on the panel's width through CSS container queries (`container: nexo-nav / inline-size`), and indentation is capped in `cqi` units, so the sidebar can be resized freely. Obsidian's base `button` rule is neutralized with its own selector plus one class; that reset must not name `:hover`, or it would outrank the components on hover and strip their padding, so hover states only change colors and a square halo, never a button's box or its sharp corners (a layout test simulates hover on every button). The view scrolls only its tree, by setting `scrollTop`: `scrollIntoView()` and `focus()` would also scroll the overflow-hidden view itself. Vault events are registered once the layout is ready, and a pending debounced save is written on unload. The view keeps its open folders in `expanded`: a field named `open` would shadow `View.open()`, which Obsidian calls to run `onOpen()`, and the view would stay blank. *Open at startup* acts only while Obsidian starts (`layoutReady` is still false): when the plugin is enabled or reloaded in a running app, Obsidian has not re-attached the existing tab yet, and creating one would duplicate it. The test mocks open views through `open()` as Obsidian does.

The plugins reach a vault in three ways: the template carries them for standard vaults (`nexo init`, kept current by `nexo vault update`), `nexo obsidian install` copies them into adopted vaults inside a Nexo transaction, and `./install.sh` drives either path (see [Installer](#installer)). The installer reads the packaged plugin files from the template (it does not rebuild them), finds the vault in Obsidian's own vault list, backs up the previous plugin folders, `community-plugins.json` and `appearance.json` outside the vault (per-user data directory), edits those JSON files only when no Obsidian process is running (a running Obsidian rewrites them from memory), and verifies the result by SHA-256.

## Nexo City

The city is an Obsidian plugin whose engine is plain JavaScript ES modules in `city/src/`, independent of Obsidian and of three.js except for `render.js`:

| Module | Responsibility |
|---|---|
| `adaptador.js` | Snapshot of the vault → logical organization (islands, towers, resource groups, workshop, relations, skills) |
| `perfil.js` | Default representation profile and the merge of user overrides (`combinarPerfil`) |
| `modelo.js` | Node graph used by panels, highlighting and routes |
| `urbanismo.js`, `arquitectura.js`, `trafico.js` | Layout of islands, streets and lots; building shapes; vehicles |
| `ciudad.js` | The pipeline (`construir`) and the memory of places (renames, reconciliation) |
| `render.js`, `camara.js`, `interaccion.js`, `plantilla.js`, `i18n.js` | WebGL scene, camera, interface (English and Spanish) |
| `../plugin/main.js` | Obsidian entry: snapshot from the vault API, events, settings, commands |

The plugin builds a snapshot (`{ archivos: [{ ruta, tam, mtime, props, enlaces }] }`) from `app.vault.getFiles()` and `metadataCache` and never reads or writes the file system directly. Everything the city shows comes from the vault's structure and its resolved links; the profile only decides how each kind of folder is drawn. The default profile matches the standard template; any other top-level folder becomes an island by a generic rule (a focus island with one tower per subfolder when it has subfolders, a support island otherwise), and the workshop is the first existing folder among `00-System`, `99-System`, `System` and similar names. A user's overrides (JSON) live in the plugin's `data.json`, never in the engine or a note, so engine updates keep them. Layout decisions (island centers, tower angles, building lots) are stored in the same `data.json` as a memory of places, so adding notes or rebuilding after an update does not move what already exists; renames move their entries.

`scripts/build_city_plugin.py` bundles the modules and three.js (r160, MIT) into one CommonJS `main.js` with the standard library only, like the navigator's builder; the bundle is committed and a test fails when it is stale. `city/tools/preview.py` runs the same pipeline (everything but WebGL) on a read-only snapshot made by `city/tools/snapshot.py`, with JavaScriptCore's `jsc` or `node`; the installer and the tests use it. The plugin was a separate private prototype before 0.1.0; only the engine was brought in, with a new adapter and profile, and none of that prototype's data.

## Installer

`install.sh` only finds Python 3.11+ and runs `scripts/install.py`, which drives the stages of the [installation standard](install/standard.md). It changes vaults only through the `nexo` CLI (so every vault change is a journaled transaction), except for the plugin and snippet copies and the backups it takes of them before any change, which follow the backup rules described in [Obsidian plugin](#obsidian-plugin) above. Each stage checks the current state before acting, so a rerun after a failure resumes; the state and the last report are kept in `$NEXO_HOME`, outside the vault and the repository.

## Packages and agent skills

`src/nexo/data/catalog.toml` lists the packages users can choose (core, knowledge, discovery, academic, degree, calendar, development, work, orchestration, obsidian, city), their dependencies and their components; `src/nexo/packages.py` validates it, resolves dependencies, plans and applies changes, and is the only code that installs skills (`nexo packages`, which `./install.sh` calls). A skill is copied to `$NEXO_HOME/skills/<id>/`, recorded with the SHA-256 of each file in `$NEXO_HOME/packages.json`, and linked into the skills folder of each selected agent (`~/.claude/skills`, `$CODEX_HOME/skills`). Ownership decides every write: Nexo replaces or deletes only its own unmodified copies and its own links; a folder or link it did not create, a skill the user edited, and a skills folder that is itself a symbolic link are reported and left alone. A skill that is recorded in `packages.json` but no longer in the catalog (merged into another or dropped) is retired by the next `plan`/`apply` with the same rule: unmodified copies and their links are removed, edited ones are kept and reported. Obsidian components stay in the vault template (standard vaults) or are copied by `nexo obsidian install --plugins` (adopted vaults); removing them never deletes vault files. The conversation that chooses packages follows [the setup protocol](install/protocol.md); agents never install components themselves. Agents choose skills only by their descriptions, which they load in every session, so the descriptions are treated as an interface: `tests/test_skill_ecosystem.py` limits their total size and mutual similarity, requires every shipped skill to be in the catalog and in [the skills page](skills.md), and checks the links between them; `scripts/eval_skill_triggers.py` measures with a model whether example requests reach the right skill. What a skill needs only sometimes is in its `references/`; what must be exact (dates, extraction, scope) is in a program, not in the text.

## Orchestration

Multi-agent work has three layers, and Nexo owns only the first two:

1. **Methodology** — the `nexo-orchestrate` skill (package `orchestration`): the primary model decides whether delegating pays off, splits work, briefs workers with bounded contracts, and integrates and verifies the result itself.
2. **Policy** — `orchestration.py` with `data/orchestration.toml`: task categories, profiles (Economy, Balanced, Quality First, plus user-defined ones derived from them), verification levels and a static table of runtime capabilities. The user's global file (`~/.config/nexo/orchestration.toml`) and a project's `.nexo/orchestration.toml` (read from the active checkout, else the main one, so worktrees share it) add the active profile, profile overrides and the workers: name, runtime, agent, optional model and effort, cost tier, categories, model family. `route` is a pure function of that policy, a task category, its risk and size, and the detected runtimes: it answers `primary`, `delegate` (with the first usable worker by the profile's tier order, the automation kind and, for Orca, the `worker-start` arguments) or `ask`, plus the verification the result needs.
3. **Runtime** — what actually starts workers: Orca (`orca orchestration worker-start --worktree --agent --model`; `orca_worktree = "child"`, the default, puts every worker of a Git project in a child worktree, which Orca shows nested under the coordinator), an agent's own subagents (Claude Code), or the user by hand. Nexo never launches a model, never stores credentials and never calls a network service; `runtimes --probe` only runs Orca's read-only `agent installed` and `agent models`.

Skills load only when the model chooses them, so `enable` writes the standing instruction to use the method into the always-loaded instruction file of each agent (or a project's `AGENTS.md`) as a block between `<!-- nexo:begin orchestration -->` and `<!-- nexo:end orchestration -->`; like the vault's managed block, only that block is Nexo's, and the write is a re-read-checked atomic replace of the link's target.

Profiles are policies, not model assignments: no model name appears in the built-in data, the primary model is never changed, and no runtime reports token usage, so budgets are heuristics. Writing configuration follows the projects rule: a file is created exclusively, or only its `profile` line is replaced or one `[workers.*]` table appended, after a re-read check, so the user's comments and tables survive. Workers that write code reuse task contracts and scope checks (below).

## Discovery

The [discovery pipeline](discovery.md) is a CLI module (`discovery.py`), a skill (`nexo-discover`, package `discovery`) and plain Markdown in the vault; it adds no state store and no new runtime.

- **Location.** `nexo discover init` writes `discovery = "<folder>"` into `.nexo/config.toml` together with `Inbox.md`, `Settings.md` and `Records/README.md`, in one journaled transaction (missing files only). `config_bytes` keeps the key on updates. The files are not in the manifest: they belong to the user, so `nexo vault update` never touches them, and they work on standard and adopted vaults alike.
- **Inbox.** `parse_inbox` is a line parser that never raises on content: links (bare, `www.`, Markdown), ideas (list items without a link), date headings, indented continuations; prose, quotes, code fences, HTML comments and front matter are skipped. `check_url` accepts only public `http(s)` hosts without credentials; `url_key` is the comparison key for duplicates (host without `www.`/`m.`, no tracking parameters or fragment, sorted query, `youtu.be` and Git-host rules), while the original link is kept. `nexo discover add` appends under a date heading through a transaction whose expected state is the file as read, so a concurrent edit is never overwritten.
- **Records.** One note per candidate (`Records/<id>.md`, created exclusively), identified by `type: discovery-record`. State lives in the `status` property; `mark` enforces `TRANSITIONS`, rewrites only the property lines it owns and appends a `History` line, again through a transaction with an expected state. `pending` is derived from inbox entries without a record, so the inbox is never rewritten by research.
- **Research.** `plan` is read-only: it selects candidates by settings and turns each into subtasks with an orchestration category, risk and size, then calls `orchestration.route` for each. Fetching, judging and writing record contents are the agent's work under the skill; the module imports no network or process code.

## Degree roadmap

The [degree roadmap](degree.md) is a CLI module (`degree.py`), a web page with two hosts (`degree_app.py` and `data/degree-app/`), a skill (`nexo-degree`, package `degree`) and plain files in the vault. It is built from City's components and tokens (rail, top bar, segmented control, zoom column, cards with registration corners, contextual panel), kept in the stylesheet every page shares (`data/page-base.css`) and its own; it shares no code with City.

- **Location.** `nexo degree init` writes `degree = "<folder>"` into `.nexo/config.toml` (default `25-Courses/Degree` on standard vaults; adopted vaults choose) with `README.md`, an empty `Progress.json`, `Plans/` and `Sources/`, in one transaction (missing files only). Like discovery, the files are the user's: not in the manifest, never touched by `vault update`, kept on package removal. `config_bytes` keeps the key (`FOLDER_KEYS` in `config.py`).
- **Two data sets.** `Plans/<id>.json` is the official curriculum, one file per version: imported as `draft`, replaceable while a draft, `confirmed` after the user's review and never rewritten afterwards. `Progress.json` is the student's: active plan, planning per subject, conditions, subjects outside the plan, migrations and an append-only list of events (course, final, equivalence). Events are amended with their previous values kept, or voided with a reason; none is deleted. JSON keeps both readable and writable with the standard library on both sides; `Roadmap.md` is a generated Markdown summary with a hash marker so a hand-edited copy is left alone.
- **One engine.** `normalize_plan` validates requirement trees (subject at `course` or `passed` level, `all`, `any`, credits, counts, whole years, conditions), references and reachability: a monotone fixpoint over "course approved" and "passed" decides which subjects any trajectory can reach, and an iterative search on the two-level dependency graph names the cycle when there is one, so cross-level dependencies are not reported as cycles. `Evaluation` derives each subject's status from all its events (order-independent: any pass is a pass, failures stay counted), checks requirements against the history and lists what is missing; availability is computed separately from status and from planning. `check_event` returns errors (inconsistencies that need an explicit exception) and warnings. The CLI, the agent and the web app all call `status` and `change`; the page holds no academic rules.
- **Versions.** `use` maps the old plan's subjects to the new one (explicit, same id, same name), records the map in `migrations` with the number of events that existed, moves planning (planning without a single equivalent stays in the migration record) and changes the active plan; events keep their original plan and subject and are resolved through the migrations made after they were recorded.
- **Editor.** The graph edits plans only as drafts (`edit_plan`): `revise` copies the active plan to `<id>-rN` with `supersedes`, subject and requirement changes are validated field by field (`normalize_plan(..., structure_only=True)`) and written to that draft under the draft's revision, and `apply` confirms it and runs the same migration as `use` in one transaction. A confirmed plan is still never rewritten; `status` previews the history under the draft (`draft_preview`).
- **Writes.** Every change takes the vault lock, checks an optional client revision (a hash of `Progress.json`) and writes `Progress.json` and `Roadmap.md` in one journaled transaction with the files as read as expected states. `Progress.json` that does not validate is never rewritten.
- **Batches.** `change_batch` applies a list of changes in memory with the same function as `change` (`_apply_change`), each against the history left by the previous ones, and writes once: nothing if any change is invalid or has errors without an exception. It is how a transcript is loaded.
- **Local app.** A `ThreadingHTTPServer` on `127.0.0.1` serves three static files and three JSON endpoints (`/api/state`, `/api/change`, `/api/plan`). API requests need a random token passed to the page in the URL fragment, a loopback `Host` (against DNS rebinding), no foreign `Origin`, JSON bodies up to 256 KiB; responses carry a strict Content Security Policy (no inline styles or scripts, no external resources). The server runs only while `nexo degree open` runs.
- **Obsidian host.** Nexo Navigator's *Nexo: Degree plan* tab (`obsidian-plugin/src/degree.js`) needs no server: it asks `nexo degree api --json` for the page (`/assets`: the HTML with its style inline, and the script), shows it in an `iframe` (`srcdoc`), sets `window.NEXO_HOST` (Obsidian's language and theme, an `api(path, body)` function) and injects the script. The page then calls the host instead of `fetch`; the host runs `nexo degree api` once per request, one at a time, with the request on stdin. `degree_app.dispatch` answers both hosts, so the endpoints, validation and transactions are the same. The page always comes from the installed CLI, so plugin and CLI cannot disagree on it; an older CLI without `api` shows an "update Nexo" message. Vault events in the degree folder (outside 1.5 s of the tab's own writes) reload the page's data.
- **Official years.** `year` is 1–15, `0` for entry or admission courses (sorted first), or `null` for subjects without an official year (sorted last); summaries key them `"0"`…`"15"` and `"none"`.

## Study calendar

The [study calendar](calendar.md) is a CLI module (`academic_calendar.py`), a pure scheduler (`scheduler.py`), a page with two hosts (`calendar_app.py` and `data/calendar-app/`), a skill (`nexo-calendar`, package `calendar`) and plain files in the vault. It depends on neither the degree roadmap nor Nexo City: `sources` imports `degree` lazily and only when the vault has one, and the degree roadmap does not know the calendar exists.

- **Location.** `nexo calendar init` writes `calendar = "<folder>"` into `.nexo/config.toml` (default `25-Courses/Calendar`; adopted vaults choose) with `README.md`, `Inputs.json`, `Plan.json` and `Log.json`, in one transaction (missing files only). Like the other feature folders, the files are the user's: not in the manifest, never touched by `vault update`, kept on package removal (`FOLDER_KEYS` in `config.py`).
- **Three data sets.** `Inputs.json` holds what plans are made from (subjects, content items, classes, exams, events, availability, exceptions, settings), validated as a whole on every change (`normalize_inputs`: fields, unique ids across collections, references, prerequisite cycles). `Plan.json` holds numbered versions; accepting a plan appends one, and earlier versions are never rewritten. Manual moves, locks and added sessions change the active version in place and append to its `edits` with the previous values. `Log.json` is append-only; amendments keep previous values and voids keep the record. Separating them lets the plan be regenerated from inputs and log at any time without touching history. `Agenda.md` is generated with the same hash marker as the degree roadmap's `Roadmap.md`.
- **Scheduler.** `scheduler.build` is a pure function of the inputs, the log, a start date and the active version: free time per day (availability or exception, minus classes with buffer, timed exams and blocking events, capped by the daily maximum), work per item (estimate scaled by difficulty and, for content not started, by the measured pace; minus credited minutes; never less than a minimum session), deadlines from due dates and covering exams, a daily budget from the tightest nested deadline window plus a buffer, subject selection by deficit against each subject's own required pace, an earliest-deadline rescue pass, and a conflict report with alternatives. Placement enforces breaks, the consecutive-study limit, preferred windows, one sitting per item and day, weekly and per-subject caps (waived when a deadline is at risk). It returns the sessions with the reasons for each and the per-item progress.
- **Revisions.** In repair mode the previous active version's future sessions are kept when still valid (item still needs the work, before its deadline and after its release, inside free time and the day's cap); kept sessions whose prerequisite (or, for reviews, whose item) now ends later are released and the plan is built again, a few rounds at most. Sessions placed again keep their ids and count their moves; missed work is tagged as a catch-up of the session it replaces. If a repair leaves more work unplaced than a full rebuild, the rebuild wins and says so. Locked, added and logged sessions are never moved; logged sessions stay in their version.
- **Views.** `entries` merges the fixed events of a date range with the sessions each version planned for the dates it was active (plus every logged session) and derives each session's status from the log (`overdue` for past unrecorded sessions, `rescheduled` for missed or unrecorded work that was planned again). Filters only select.
- **Writes.** Every change takes the vault lock, recovers interrupted transactions, loads the three files with their states, optionally checks a client revision (a hash over the three files), applies the change in memory, revalidates, and writes the files that changed plus `Agenda.md` in one journaled transaction. `change_batch` applies a list in order and writes nothing if any change fails. With `auto_replan`, a conflict-free revision is appended in the same transaction.
- **Pages.** `localapp.py` holds the loopback server (token in the URL fragment, Host and Origin checks, JSON bodies up to 256 KiB, strict Content Security Policy) and the Obsidian-host interface (`/assets` returns the page with its style inline and its version, `/version` only the version); `degree_app.py` and `calendar_app.py` only declare their page folder and dispatch. Every page's `app.css` is served after `data/page-base.css`, which holds the tokens and the shell taken from City (rail, top bar, tabs, segmented control, cards, contextual panel, dialogs); a page's own stylesheet only adds what is specific to it, so the pages cannot drift apart. Nexo Navigator's `PageView` (`obsidian-plugin/src/pages.js`) hosts any of the pages and runs `nexo <command> api` for a fixed list of commands. When the user comes back to a tab it compares versions (at most every 15 s) and loads the page again if Nexo was updated, unless something is being written in it.

## Project workspace

The [project workspace](work.md) is a pure workflow engine (`workflows.py`), a CLI module (`work.py`), a prompt composer (`prompts.py`), a page with two hosts (`work_app.py` and `data/work-app/`), a skill (`nexo-work`, package `work`) and plain JSON files in the vault. It depends on no other feature package; it calls `orchestration.route` for assignments and `project.check_scope` for scope evidence, both read-only.

- **Location.** `nexo work init` writes `work = "<folder>"` into `.nexo/config.toml` (default `20-Projects/Workspace`; adopted vaults choose) with `README.md` and `Library.json`. Each project is a subfolder with `Project.json` (project, tasks, milestones, artifacts, evidence, prompts, sessions), `Runs.json`, `Activity.json` and a generated `Project.md` (hash marker, left alone once edited). Same ownership rules as the other feature folders (`FOLDER_KEYS`).
- **Changes.** Every write is an action (`task.add`, `artifact.status`, `prompt.generate`, `run.complete`...) dispatched through `HANDLERS`: take the vault lock, recover, load the files with their states, check an optional client revision (a hash over the project's files), apply in memory, check the whole project (`integrity`: references, duplicate ids, dependency and parent cycles), append to the activity log and write the changed files in one journaled transaction. `change_batch` writes nothing if any change fails. Without `--yes` nothing is written.
- **Fixed state machines.** Task, artifact, prompt, session and assignment states are fixed tuples with explicit transitions; `done` needs checked criteria and passing verification. Configurable state machines were rejected: progress reports must mean the same thing in every project.
- **Runs.** `workflows.new_run` snapshots a template's stages (conditions resolved against the run's rigor, risk, size and flags); `workflows.transition` is a pure function from a run, an operation and the facts (`gate` inputs taken from the project) to a new run or an error. Failure loops only go backwards, are bounded per stage and capped at 60 attempts per run. Templates and roles are TOML data (`data/work/`), validated by `normalize_template` and `normalize_role`; user versions live in `Library.json`.
- **Kickoff.** `kickoff.checklist` is computed from the project's data on every read, never stored, so it cannot stay "ready" after an approval is withdrawn. Templates with `kickoff = true` refuse `run.start` until it is ready; only the user can skip it, with a reason. Templates for small work do not ask for it, so a fix needs no ceremony.
- **Course projects.** A project stores vault-relative paths to its course and sources, checked when they are written; it never stores or quotes their content. A new kind of project was rejected: a course project is any project with a `course`, plus the `coursework` template. The `coverage` stage field makes "every item of the assignment has a task" a gate.
- **Lanes.** `lanes.layout` groups open tasks by feature (root task), keeps with the lead what the routing policy does not delegate, joins features that wait for each other and orders the ones whose paths overlap. A lane per phase was rejected: it repeats the context in every agent. The layout is computed, not stored; only assignments are.
- **Prompts.** `prompts.Builder` composes sections only from recorded data, reports gaps and assumptions instead of filling them, fences repository text as data, redacts secrets (`secret_findings`), leaves private artifacts out and trims to a budget; the manifest records every source's version, which `stale_context` compares later.
- **Evidence.** `evidence_run` runs an argument vector with `subprocess` (no shell) inside the project's repository, with a timeout, keeps a redacted output tail and records `"source": "captured"`; only captured records satisfy automated evidence gates.
- **Delegation.** Roles map to orchestration categories; `assign` calls `orchestration.route` and writes the worker brief, recording the assignment only with `--yes`. Nothing is launched.
- **Page.** `work_app.py` declares the page folder and dispatches `/api/state`, `project`, `get`, `change`, `plan`, `lanes`, `trace`, `prompt`, `activity`, `templates` and `context` through `localapp.py`; changes are previewed and then applied with the revision that was shown. The views of a project are grouped in four tabs, with the parts of a tab in the segmented control below. The page defines no colours of its own: a state is a dot in one of the shared tones, and only what needs attention gets one.

## Transactions

<p align="center">
  <img src="assets/diagrams/transaction.png" alt="Diagram: a transaction locks, recovers, stages, journals, applies, validates and commits; any failure rolls back to the previous vault state." width="100%">
</p>

Every change to several vault files (`init`, `adopt`, `index`, `update`, `resolve`, `migrate`, `rollback`, `obsidian install`, `discover init`, `discover add`, `discover mark`, `degree init`, `degree import`, `degree confirm`, `degree use`, every `degree` change, `calendar init`, every `calendar` change, `work init` and every `work` change or recorded evidence) is a transaction:

1. Take the vault lock (`flock` on `.nexo/lock`, waiting at most 10 seconds). The OS releases it if the process dies.
2. Roll back any interrupted transaction.
3. Write before-images and staged outputs to `.nexo/transactions/<id>/`, fsync them, and write the journal in state `prepared`, then `applying`.
4. Check that each target still matches the plan and move the staged files into place, config and manifest last.
5. Validate the vault and mark the journal `committed`.

Any exception, including Ctrl-C, rolls the transaction back immediately. After a crash, the next Nexo command (or `nexo vault recover`) rolls it back. A crash between writing the journal and touching the first file leaves a `prepared` journal; recovery reports it rather than guess, and the [updates guide](how-to/updates.md) explains how to clear it.

Rollback never overwrites a file that another program changed in the meantime. Each Nexo output is moved into a private restore slot and the before-image is published with an exclusive hard link. A file the transaction had not written yet is left in place; a file it wrote that was then replaced is kept in the transaction directory and reported. Displaced files are never deleted, because another process might still hold them open. Updates and resolutions also record the state of every file before planning and refuse to write any file that changed since.

Recovery needs descriptor-relative operations, `O_NOFOLLOW`, atomic rename, and hard links. Where they are missing it stops instead of falling back to an unsafe replace. This is why Windows is not supported.

The ten most recent committed updates keep their before-images for `nexo vault rollback`; older finished journals are pruned. `prepared`, `applying`, unreadable, and unknown journals are never pruned.

New single files (notes, wrap-ups) are published with an exclusive hard link under the vault lock and need no journal.

## Projects and scope checks

<p align="center">
  <img src="assets/diagrams/contract.png" alt="Diagram: worktree, contract, work, scope check, review, then merge and record; scope violations go back to the worker." width="100%">
</p>

`discover_project` asks Git for the active checkout, its Git directory, and the common directory shared by all worktrees; a linked worktree is one whose Git directory differs from the common directory. The project profile is read from the active checkout, or from the main checkout if the active one has none.

A task contract records a full base commit id, path rules, and hashes of the local Git configuration, `info/exclude`, and hooks. `check_scope` collects changes from four sources (commits since the base, the index, the working tree, and untracked files), plus files hidden by index flags, ignored Git metadata files, and ignored files under forbidden paths. Symlinks are checked in the working tree, the index, and `HEAD`. Git runs with replace objects disabled, and revisions are resolved with `rev-parse --verify --end-of-options`, so user input is never read as an option. A contract stored inside the checkout it governs is itself a violation, because the worker could edit it.
