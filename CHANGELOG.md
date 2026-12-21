# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/).

## Unreleased

### Added

- **Load your transcript:** students already partway through a degree give their agent their academic transcript (the PDF from their university's system) and it fills the whole history at once: the `nexo-degree` skill maps every line to the plan, previews it with the user and records it with the new `nexo degree batch` (a JSON list of changes, each checked against the ones before it, written all or nothing in one transaction). The setup flow and the graph's empty state offer it.
- **Every subject at once:** the plan editor's *Every subject* (and the `every` operation of `nexo degree edit`) sets whether every subject can be promoted, has a final or can be taken free in one change.
- **Degree plan in Obsidian:** *Nexo: Degree plan* (command palette or ribbon) opens the degree graph in an Obsidian tab, with the same views, recording and plan editor as `nexo degree open`, following Obsidian's language and theme. Nexo Navigator hosts the page and answers it through the new `nexo degree api` (one JSON request on stdin); it reloads when an agent changes the degree folder. *Settings › Nexo Navigator › Nexo command* sets where `nexo` is when it is not in `~/.local/bin` or the `PATH`.
- **Entry courses:** subjects of official year `0` (entry or admission courses) are valid and shown first in the graph, the list, the progress card and `Roadmap.md`; subjects without an official year stay last.
- **Degree roadmap (package `degree`):** import the official degree plan (from a PDF, a web page, a CSV/TSV table with `nexo degree convert`, an existing plan or by hand), validate it (`nexo degree check`: unknown references, prerequisite cycles at the right level, subjects no trajectory can reach, review items for missing, assumed or ambiguous information), review it with the agent, and confirm it; confirmed plans are immutable and curriculum changes are new versions the history moves to with `nexo degree use` and a subject mapping, never rewriting it. Separate enrollment and final-exam requirements (subjects at course or passed level, `all`/`any`, credits, counts, whole years, conditions); per-subject promotion, final exam and free exam flags with unknown as a value. Academic history as events (course attempts, finals, equivalencies) with grades, dates or periods, failures kept, corrections and voids with reasons, and explicit exceptions for legitimate inconsistencies; status, enrollment and final availability, what remains and what each subject unlocks are computed from it. Personal planning by period with conflict detection, plan conditions, subjects outside the plan. Everything lives in the vault's degree folder (`25-Courses/Degree/` by default; `degree` key in the vault configuration), writes are journaled transactions, and `Roadmap.md` is a generated summary left alone once edited. `nexo degree open` serves the interactive degree graph — year columns, prerequisite chains, filters, search, list, roadmap and history views, recording by double-click — as a local web app on `127.0.0.1` with Nexo's visual identity, independent of Obsidian and Nexo City. The graph also edits the plan without a terminal: create one from nothing, add, change and delete subjects, drag between subjects to connect requirements, then apply; edits go to a draft revision that is confirmed and made active with the history moved to it (`nexo degree edit` for agents). The `nexo-degree` skill carries the import and review workflow; `nexo-course`, `nexo-setup` and the setup protocol offer it during academic setup; the installer creates the folder (`--degree-folder` on adopted vaults).

- **Installer reinstalls changed code at the same version:** stage 3 records a SHA-256 of the package sources and reinstalls the CLI when the checkout changed, even if `nexo --version` did not; a launcher that is a symbolic link to the managed CLI is accepted.
- **Installer sets up the discovery inbox:** selecting the `discovery` package also creates the inbox (`60-Discovery/` on standard vaults; `--discovery-folder` chooses it on adopted vaults, which otherwise get a manual step). Reruns keep it.
- **`nexo orchestrate enable`:** agents loaded the `nexo-orchestrate` skill only when they chose to, and their runtimes default to not starting workers, so large tasks could run entirely on the expensive primary. `enable` adds a short standing instruction (a block marked `nexo:begin/end orchestration`) to each agent's always-loaded instruction file (`~/.claude/CLAUDE.md`, Codex `AGENTS.md`, `~/.gemini/GEMINI.md`) or a project's `AGENTS.md`, telling the primary to route every non-trivial task and delegate when `route` says so. Preview without `--yes`; `--disable` removes it; everything outside the block is kept, and symbolic links are followed.
- **Orca workers nested under their chat:** a new `orca_worktree` setting (`child` by default, or `shared`) decides where Orca workers run. With `child`, `nexo orchestrate route` returns `--worktree new-child` for every Orca worker in a Git project, so each worker gets its own child worktree and Orca shows it as a tree under the coordinating chat; the `nexo-orchestrate` skill now tells the agent to pass `route`'s `--worktree` unchanged instead of Orca's default `current`. Change it with `nexo orchestrate set --orca-worktree child|shared`.
- **`nexo orchestrate set --primary MODEL --primary-family FAMILY`:** records the orchestrating model and its family without touching other lines.
- **Orchestration decided by the primary model:** the `nexo-orchestrate` skill and the project `AGENTS.md` now tell the primary to apply the policy on its own initiative for any non-trivial task, instead of waiting for the user to ask.
- **Discovery inbox and research pipeline (package `discovery`):** paste links and ideas into `Inbox.md` of a discovery folder (`60-Discovery/` on standard vaults, chosen with `--folder` on adopted ones) without sorting them; later your agent researches them with the `nexo-discover` skill: verifies claims against primary sources, compares alternatives and existing coverage, writes the strongest case against adoption, and records a recommendation and confidence in one research record per candidate. You accept, reject or defer; every status change keeps its reason in the record's history, rejected leads are not researched again without new evidence, and acceptance never installs anything. `nexo discover init|add|status|lookup|record|mark|plan` parse the inbox (dates, titles, notes, ideas, invalid links), detect duplicates across link variants, enforce the state transitions and route research subtasks through the orchestration profile; they never fetch URLs or run anything. Optional proactive discovery is controlled from `Settings.md`. The vault configuration gains an optional `discovery` key.

- **AI orchestration (package `orchestration`):** the user's chosen model stays the orchestrator and final verifier while bounded tasks go to configured workers. Profiles Economy, Balanced, Quality First and custom ones are policies (delegation threshold, worker tiers, parallelism, verification per risk, independent review, failure and fallback rules), never model assignments. `nexo orchestrate profiles|show|runtimes|route|set` reads and writes a global (`~/.config/nexo/orchestration.toml`) and a per-project (`.nexo/orchestration.toml`) policy, detects what Orca and Claude Code can automate, and `route` returns the decision (primary, delegate or ask), the worker and the Orca `worker-start` arguments without launching anything. The `nexo-orchestrate` skill carries the methodology, a worker brief template and runtime guides; `nexo agent install` now copies a skill's reference files too.
- **Packages and conversational setup:** a package catalog (`src/nexo/data/catalog.toml`: core, knowledge management, discovery, academic, development, AI orchestration, Obsidian, City) with automatic dependency resolution, `nexo packages catalog|status|plan|add|remove|apply|verify`, and agent skills installed in `$NEXO_HOME/skills` and linked for Claude Code and Codex without replacing the user's own skills. Agents agree on the configuration with the user through the [conversational setup protocol](docs/install/protocol.md); the `nexo-setup` skill carries it for later changes.
- **City Courses island:** `25-Courses/<Course>/` folders are drawn as a focus island with one campus tower per course.
- **`nexo obsidian install --plugins IDS --no-snippet`:** install only selected plugins into an adopted vault.
- **Canonical installation standard and installer:** [`docs/install/standard.md`](docs/install/standard.md) defines the 12-stage idempotent installation workflow (`./install.sh`) covering the CLI, vault creation/adoption/upgrade, Obsidian plugins, CSS snippet, City verification, user configuration, and recovery (`--check`, `--adopt`, `--no-update`, `--no-enable`, `--no-cli`, `--reinstall`, `--open`, `--yes`, `--json`, `--catalog`, `--status`, `--packages`, `--remove`, `--agents`, `--discovery-folder`, `--degree-folder`, `--config-dir`, `--restore`, `--list-backups`, `--uninstall`, `--dev`).
- **Agent installation entry points:** [`AGENTS.md`](AGENTS.md) drives any coding agent through the standard installer, with [`CLAUDE.md`](CLAUDE.md) (`@AGENTS.md`) and [`GEMINI.md`](GEMINI.md) pointers.
- **Nexo City included (`nexo-city`):** the 3D city Obsidian plugin is now shipped in the vault template with sources in `city/`, a generic default vault profile (`city/src/perfil.js`), JSON profile customization in plugin settings, bilingual English/Spanish UI (`city/src/i18n.js`), read-only snapshot/preview/demo tools (`city/tools/`), standalone browser preview (`city/index.html`), and standard-library bundler (`scripts/build_city_plugin.py`).
- **Nexo CSS snippet (`nexo.css`):** restrained light and dark Obsidian theme snippet enabled in the vault template (`appearance.json`), plus a static visual check page (`obsidian-plugin/tests/snippet.html`).
- **`nexo vault validate`:** read-only validation of a vault's Nexo state, used by the installer.
- **Nexo Navigator** links to the city with `obsidian://nexo-city`.
- **`nexo obsidian install`:** installs all bundled plugins (`nexo-navigator` and `nexo-city`) and the `nexo.css` snippet into adopted vaults in one journaled transaction.

### Fixed

- `nexo orchestrate set` no longer writes a broken `orchestration.toml` when an existing `profile` or `primary` line uses single quotes or indentation: every edit is checked before it is written, and the file is left untouched. Control characters in `--primary` are refused.
- `nexo discover init` works on a vault whose template update is still pending (it kept the vault's version instead of stamping the CLI's, which failed validation).
- `nexo discover record` and `mark` read the vault under its lock, after finishing an interrupted transaction, like the other writing commands; `mark` also refuses a record whose recommendation or confidence was edited meanwhile.
- `nexo discover add` writes ideas that read back exactly as captured (a second capture is recognized), and refuses an empty idea or one whose text or note holds a link.
- `nexo discover status` exits 1 on problems with or without `--json`; a link with credentials is hidden even when another link on the line is also invalid; `backup_www.example` no longer reads as a link; quoted list items in `Settings.md` keep their commas.
- The installer's `--check` plans the discovery inbox exactly as the run does (an existing setup is shown, an unusable `--discovery-folder` fails the stage instead of becoming a manual step), and its source digest covers the template's `.obsidian/` files, so a same-version change to a plugin or the snippet reinstalls the CLI.

### Documentation

- The documentation now leads with what to ask your AI agent; commands are presented as what the agent runs, and remain fully documented for running them yourself. Corrected stale facts (four project skills, Nexo City shipped in the template, file counts, transactional commands, rollback limits, environment variables, optional plugin components).
- Added installation guides (`docs/install/fresh-install.md`, `docs/install/existing-vault.md`, `docs/install/upgrade-and-recovery.md`, `docs/install/agents.md`), `docs/development.md`, and `docs/platforms.md`.
- Rewrote `docs/city.md` for the public, customizable Nexo City plugin with a new synthetic demo vault lead render (`docs/assets/city/city-demo-vault.jpg`), and updated `README.md`, `CONTRIBUTING.md`, `docs/README.md`, `docs/installation.md`, `docs/obsidian.md`, and `docs/troubleshooting.md`.

### Changed

- **Degree graph rebuilt from Nexo City's parts:** the same rail, floating top bar, segmented status filter, square zoom column, cards with registration corners and contextual panel as the city. The legend is gone: a subject's status colour is shown only on the subject itself.
- **Promotion when the plan says nothing:** recording a subject as promoted no longer asks for confirmation when the plan does not say whether it can be promoted; it is refused only when the plan says it cannot.


- **Every Nexo command in Obsidian starts with "Nexo:"** and names what it opens or does: *Nexo: Navigator*, *Nexo: Degree plan*, *Nexo: City*, *Nexo: Refresh the city from the vault*… (they used to read *Nexo Navigator: Open the navigator*, *Nexo City: Open the city*). Command ids and hotkeys are unchanged.
- `./install.sh` is now the full installer (it used to install only the navigator plugin); the plugin-only maintenance options (`--restore`, `--list-backups`, `--uninstall`) cover both plugins and the snippet.

## 0.1.0 - unreleased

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
- Nexo Navigator, a first-party Obsidian plugin shipped in the vault template, drawn with the components of the Nexo City interface (top bar with `VAULT · FOCUS` tabs, focus card with registration corners and a status chip, white and outlined action buttons, numbered section labels, status line). Its persistent focus mode limits the tree to one folder, follows renames and moves, and switches between recent focuses in one click. The layout adapts to the sidebar width with container queries, in light and dark mode. It opens as the visible tab of the left sidebar at startup (a setting), and an optional setting restyles Obsidian's own file explorer. It never writes notes.
- `nexo obsidian install` adds the plugin to an adopted vault, keeping the other enabled plugins.
- `./install.sh` builds the plugin from a clone and installs it into any Obsidian vault: it finds the vault in Obsidian's list, backs up a previous installation outside the vault, enables the plugin only while Obsidian is closed, verifies the files, and offers `--restore`, `--list-backups` and `--uninstall`. Python 3.8+ only, no Node.js. `./install.sh --dev` sets up a development environment. (Superseded before release by the full 12-stage installer described under Unreleased, which needs Python 3.11+.)
- `scripts/build_obsidian_plugin.py --zip` writes a reproducible ZIP for manual installation.

### Documentation

- New README with banner, feature overview, diagrams and screenshots of the Nexo City companion plugin.
- New guides: installation, a tested getting-started tutorial, features with status labels, configuration reference, extensions, AI agents, backup and recovery, troubleshooting and FAQ, roadmap, and Nexo City.
- CLI reference with exact synopses and real output examples; architecture document with diagrams.
- New Obsidian guide for Nexo Navigator, with screenshots, installation, updates, backups and compatibility.
- Brand assets (mark, logos, banner, social preview) and reproducible diagram sources in `docs/assets/`. Screenshots are captured from a synthetic demo vault.
- `scripts/absolute_readme_links.py` builds a PyPI description with absolute image links.
