<p align="center">
  <img src="docs/assets/banner/nexo-banner.png" alt="Nexo: a local-first CLI for Obsidian vaults and Git projects shared with AI agents" width="100%">
</p>

<p align="center">
  <b>0.1.0 alpha</b> · MIT · Python 3.11+ · macOS and Linux · no runtime dependencies · no network calls
</p>

<p align="center">
  <a href="docs/install/fresh-install.md">Install</a> ·
  <a href="docs/getting-started.md">Getting started</a> ·
  <a href="docs/city.md">Nexo City</a> ·
  <a href="docs/obsidian.md">Navigator</a> ·
  <a href="docs/features.md">Features</a> ·
  <a href="docs/reference/cli.md">CLI reference</a> ·
  <a href="docs/README.md">All documentation</a>
</p>

---

**Nexo** is a command-line tool and an Obsidian vault template for people who keep notes and code with the help of AI agents. It gives your vault and your repositories a small set of deterministic, scriptable operations, so that you, your scripts, and any agent work on the same files under the same rules.

**You talk to your AI agent; the agent runs Nexo.** Every operation is a `nexo` command with JSON output, a preview before it writes, and clear errors, so an agent (Claude Code, Codex, Gemini, OpenCode, Cursor…) can install, configure and use Nexo for you and ask before changing anything. You can run the commands yourself too, but letting an agent drive them is the more comfortable way.

- **A vault that stays yours.** `nexo init` creates a plain Markdown vault; `nexo vault adopt` manages one you already have without moving a file. Template updates never overwrite your edits: they leave a `.nexo-new` copy beside the file and let you decide.
- **Safe writes.** Every multi-file change runs as a locked, journaled transaction that rolls back after a crash, a Ctrl-C, or a concurrent edit.
- **Bounded agent work.** A task contract fixes the base commit and the paths a worker may touch; `nexo project scope` checks the result before you merge.
- **Portable agent instructions.** `AGENTS.md` and four project skills (contracts, reviews, wrap-ups, orchestration) that any agent can read, from any provider, plus vault skills grouped in optional packages.
- **A discovery inbox.** Paste links and ideas without sorting them; your agent researches each one, tries to refute it, and recommends; you decide.
- **A degree roadmap.** Your official degree plan as an interactive graph by year, in Obsidian (*Nexo: Degree plan*) or your browser, that you can also build and edit yourself, every course, final and failed attempt kept, what you can enroll in or take a final for, and your own study plan.
- **A study calendar that plans for you.** Classes, exams and deadlines in one calendar, and study sessions planned around them by a deterministic scheduler; tell your agent what you studied or missed and the plan adapts, keeping its history (*Nexo: Study calendar* in Obsidian, or your browser).
- **A project workspace for AI-assisted work.** Discuss an idea with your agent, turn it into requirements and tasks, get a grounded implementation prompt that names its own gaps, run it through a workflow with gates and approvals, and see what is verified by tests Nexo ran versus what was only claimed (*Nexo: Projects* in Obsidian, or your browser).
- **Orchestration you do not have to manage.** Your main agent decides on its own when delegating to cheaper or specialized workers pays off, under the profile you chose.
- **A focused navigator and 3D city in Obsidian.** The vault template ships **Nexo Navigator** (sidebar focus mode), **Nexo City** (a read-only 3D city generated from your vault), and the **Nexo CSS snippet**, all installed together by `./install.sh`.

## Philosophy

- **Files are the source of truth.** Notes are Markdown; Nexo's own state is in a visible `.nexo/` folder. There is no database and no service.
- **Deterministic tools, driven by agents.** Every command works without an AI agent, prints JSON with `--json`, and has stable exit codes, so an agent can run it on your behalf and you can still run it by hand.
- **Never destroy user data.** Nexo owns only the files it installed and refuses to overwrite anything else.
- **Small core, personal extensions.** Workflows that only make sense for one vault (backups, imports, schedulers) live in an optional extension inside that vault, not in the package.

## How it works

<p align="center">
  <img src="docs/assets/diagrams/ecosystem.png" alt="Diagram: you, AI agents and automation call the nexo CLI, which manages an Obsidian vault through transactions, reads Git projects, and runs an optional vault extension. Obsidian, with the Nexo Navigator plugin from the template, reads the same files; Nexo City is a separate companion." width="100%">
</p>

The repository contains the `nexo` CLI, the vault template, two Obsidian plugins (**Nexo Navigator** and **Nexo City**), the **Nexo CSS snippet**, and the canonical installer (`./install.sh`). The CLI works on three kinds of location: vaults (Obsidian folders with a `.nexo/` state directory), Git projects (which never need Nexo to work), and an optional user configuration that names the one vault whose extension `nexo run` may execute. Obsidian reads the same Markdown files.

## Features

| Area | What you get | Status |
|---|---|---|
| Vault template | Clean folder structure, `AGENTS.md`, `Home.md`, note templates; also a reproducible ZIP | Available |
| Notes and indexes | `vault note` with traceable references, generated Knowledge and References indexes | Available |
| Managed updates | Three-way plan, `.nexo-new` conflicts, `resolve`, `rollback` | Available |
| Transactions | Lock, journal, before-images, automatic recovery | Available |
| Existing vaults | `vault adopt` keeps your layout; Nexo adds only `.nexo/` | Available |
| Agent context | Bounded Markdown context packs for a vault or a project | Available |
| Task contracts | Base commit, path rules, scope checks across commits, index, working tree, Git config and hooks | Available |
| Agent skills | `nexo-task-contract`, `nexo-review`, `nexo-wrapup`, `nexo-orchestrate`, plus a project `AGENTS.md` | Available |
| Packages | Optional groups of skills and components (knowledge, discovery, academic, degree, calendar, development, work, orchestration, Obsidian, City) that your agent adds or removes for you (`nexo packages`) | Available |
| AI orchestration | Profiles (Economy, Balanced, Quality First) and workers; the primary agent decides when to delegate (`nexo orchestrate`, package `orchestration`) | Optional |
| Discovery inbox | Paste links and ideas without sorting; your agent later researches, challenges and recommends each one; you decide (`nexo discover`, package `discovery`) | Optional |
| Degree roadmap | Your official degree plan as an interactive graph, your full academic history and your own study plan (`nexo degree`, package `degree`) | Optional |
| Study calendar | Classes, exams, deadlines and study sessions in one calendar; deterministic planning, adaptive replanning, study log and plan history (`nexo calendar`, package `calendar`) | Optional |
| Project workspace | Projects, tasks, specifications, decisions, a Prompt Studio, AI workflows with gates and approvals, and captured evidence (`nexo work`, package `work`) | Optional |
| Privacy scan | Heuristic scan for credentials, personal paths and sensitive files, including inside archives | Available (heuristic) |
| Obsidian navigator | Sidebar plugin with focus mode, shipped in the template; installed by `./install.sh` (and `nexo obsidian install` for adopted vaults) | Available (desktop) |
| Nexo City | Interactive 3D city generated from your vault, bilingual EN/ES, customizable via JSON profile, read-only | Available (desktop) |
| Nexo CSS snippet | Restrained dark/light Obsidian theme snippet (`nexo.css`) enabled in the template | Available |
| Vault extension | `nexo run` calls your own Python commands, trusted only for the vault in your configuration | Optional |
| Search, backups, scheduling | Not in the core; can be written as extension commands | Not included |

Details and examples: [Features](docs/features.md).

## Nexo Navigator

<p align="center">
  <img src="docs/assets/navigator/navigator-dark.png" alt="Nexo Navigator in Obsidian's sidebar: on the left the whole vault with numbered section labels and the active note marked by registration corners; on the right a focus on one course, with the focus card, its Change and Up buttons, and the quick switch between recent focuses" width="70%">
</p>

A vault navigator for Obsidian's left sidebar, drawn with the components of the Nexo City interface: the top bar with `VAULT · FOCUS` tabs, a focus card with registration corners and a status chip, white and outlined action buttons, numbered section labels. It also opens your degree plan in an Obsidian tab (*Nexo: Degree plan*). Its **focus mode** narrows the tree to one folder (right-click a folder, *Focus in Nexo*), shows where you are, follows the folder if you rename or move it, switches between recent focuses in one click, and gives the whole vault back with the `VAULT` tab. It adapts to any sidebar width, in light and dark mode, and never writes your notes. Every Nexo command in the palette starts with *Nexo:*.

Installed together with the CLI, Nexo City, and `nexo.css` via `./install.sh --vault <path>` (add `--adopt` for an existing Obsidian vault). Manual ZIP installation, settings, updates, and backups: [Obsidian plugin](docs/obsidian.md).

## Nexo City

**Nexo City** (`nexo-city`) is included in Nexo and shipped in the vault template. It generates an interactive 3D city directly from your vault: each top-level folder becomes an island, each project/area/subfolder a tower, each note or file a building scaled by size, explicit links between islands become viaducts, and agent skills fly as vehicles. It is read-only, bilingual (English by default, Spanish when Obsidian is set to Spanish), and customizable via a JSON profile in plugin settings.

<p align="center">
  <img src="docs/assets/city/city-demo-vault.jpg" alt="Nexo City: 3D city generated from the synthetic medium demo vault" width="100%">
</p>

Additional captures from an earlier synthetic demo vault:

<table>
  <tr>
    <td width="50%"><img src="docs/assets/city/city-skyline.jpg" alt="Nexo City: skyline across several islands of an earlier demo vault"></td>
    <td width="50%"><img src="docs/assets/city/city-workshop.jpg" alt="Nexo City: the workshop island, representing the vault's system folder"></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/assets/city/city-map.jpg" alt="Nexo City: top view of islands connected by viaducts"></td>
    <td width="50%"><img src="docs/assets/city/city-interface.jpg" alt="Nexo City: the plugin interface inside an Obsidian tab"></td>
  </tr>
</table>

See [Nexo City](docs/city.md) for the vault-to-city mapping, JSON customization examples, CLI/browser previews, and limits.

## Degree roadmap

The optional `degree` package turns your university's official degree plan into an interactive graph by official year. Your agent imports the plan (PDF, web page, spreadsheet or by hand), reviews every subject and prerequisite with you, and can fill your history from your transcript; you record courses, promotions, finals and failed attempts, see what you can enroll in or take a final for, and plan your own path. The graph opens in Obsidian (*Nexo: Degree plan*) or in your browser, uses Nexo City's interface without depending on it, and edits the plan too.

<p align="center">
  <img src="docs/assets/degree/graph.png" alt="The degree graph: subjects in columns by official year, colored by status; Operating Systems is selected, with its prerequisite chain, what it unlocks and its detail panel" width="100%">
</p>

See [Degree roadmap](docs/degree.md) for setup, prerequisite rules, academic history and curriculum changes.

## Study calendar

The optional `calendar` package puts classes, exams, deadlines and study sessions in one calendar. Tell your agent your subjects, their content and when you can study; Nexo's deterministic scheduler spreads the work before each exam, and when you miss a session or finish early, the next revision repairs the plan and keeps its history.

<p align="center">
  <img src="docs/assets/calendar/week.png" alt="The study calendar's week view with the session panel open on a Calculus practical" width="100%">
</p>

See [Study calendar](docs/calendar.md) for setup, how plans are made and revised, and storage.

## Project workspace

The optional `work` package gives your projects a memory that outlives any chat. Talk an idea through with your agent; the outcomes become requirements and decisions you approve, then tasks with acceptance criteria. Your agent writes an implementation prompt grounded only in what is recorded, tells you what is missing, and starts implementation from the version you approved — in the same agent, another provider or a delegated worker. Workflows move through stages with gates, and a task is done only when checks Nexo ran itself passed, never because an agent said so.

Every project starts with the same short kickoff, and the plan says which branch and which agent does each part. **University projects** stay joined to their course: the assignment and theory remain in the course folder, the code in its own repository, and the plan is not accepted while an item of the assignment has no task.

<p align="center">
  <img src="docs/assets/work/workflows.png" alt="A feature workflow in the project workspace: stages from discovery to review, the current stage's contract and gate, and the run log with a failed test run that sent the work back to implementation" width="100%">
</p>

See [Project workspace](docs/work.md) for the model, the Prompt Studio, workflows, evidence and safety.

## Install

The easiest way is to ask your AI agent. [`AGENTS.md`](AGENTS.md) (imported by [`CLAUDE.md`](CLAUDE.md) and linked from [`GEMINI.md`](GEMINI.md)) tells coding agents (Claude Code, Codex, Gemini, OpenCode, Cursor, …) how to install Nexo with the official installer. Give your agent this prompt, from any folder:

> Download Nexo from https://github.com/M4teee/nexo, read its AGENTS.md, and install and configure it completely on my machine, following the official installation standard.

The agent asks what you want to install and where your vault is, shows you the plan, asks for explicit approval before adopting an existing folder, and reports every manual step. See [Installing with an AI agent](docs/install/agents.md) and the [conversational setup protocol](docs/install/protocol.md).

### Install from the terminal

The agent runs the same canonical installer you can run yourself (Python 3.11+, macOS or Linux; see the [installation standard](docs/install/standard.md)):

```sh
git clone https://github.com/M4teee/nexo.git && cd nexo
./install.sh --check --vault ~/Documents/Nexo      # plan only; writes nothing
./install.sh --vault ~/Documents/Nexo              # install CLI, vault, plugins and CSS snippet
```

To adopt an existing Obsidian vault without touching its notes, add `--adopt`. Guides: [Fresh install](docs/install/fresh-install.md), [Existing vault](docs/install/existing-vault.md), [Upgrade and recovery](docs/install/upgrade-and-recovery.md), and [manual options](docs/installation.md).

## Quick start

Once Nexo is installed, ask your agent in plain language. For example:

| You say | The agent runs |
|---|---|
| "Add a note about spaced repetition to my vault" | `nexo vault note … knowledge "Spaced repetition"` and `nexo vault index` |
| "Check that my vault is healthy" | `nexo vault audit` |
| "Save this link for later: https://example.org/tool" | `nexo discover add` |
| "Research my discovery inbox" | the `nexo-discover` skill (`nexo discover plan`, `record`, `mark`) |
| "Import my degree plan", "fill my history from my transcript", "I passed the Calculus I final with a 7", "what can I enroll in?" | the `nexo-degree` skill (`nexo degree check`, `import`, `confirm`, `batch`, `record`, `status`, `open`) |
| "Plan my study for the Calculus final", "I missed yesterday's session", "I finished unit 3 in 50 minutes", "I'm free Saturday morning" | the `nexo-calendar` skill (`nexo calendar change`, `log`, `plan`) |
| "I have to build an app for this course, here is the assignment" | the `nexo-work` skill (`nexo work kickoff`, `coverage`, `lanes`) |
| "Set up a project for this repo", "let's discuss this feature first", "generate the implementation prompt", "is this verified?" | the `nexo-work` skill (`nexo work batch`, `change`, `plan`, `prompt`, `evidence run`) |
| "Set up this repository for agents" | `nexo agent install .` |
| "Fix the parser, but only touch `src/parser/`" | a task contract and `nexo project scope` before merging |
| "Install the academic package" / "use cheaper workers" | the `nexo-setup` skill (`./install.sh --packages …`, `nexo orchestrate set`) |

### Using the CLI directly

Everything above is also a command you can run yourself, although it is usually more comfortable to let an agent do it:

```sh
nexo init Notes                                            # a new vault; open the folder in Obsidian
nexo vault note Notes knowledge "Spaced repetition" --body "Review at growing intervals."
nexo vault note Notes reference "Make It Stick" --source "https://example.org/book"
nexo vault index Notes                                     # rebuild the generated indexes
nexo vault audit Notes                                     # {"findings": [], "ok": true}
nexo vault context Notes                                   # a context pack for an agent
nexo obsidian install MyVault                              # Navigator, City and nexo.css, for a vault you adopted
```

For a Git project:

```sh
nexo agent install .                                       # AGENTS.md (if missing) and .nexo/skills/
nexo project contract --objective "Fix the parser" --output ../contracts/parser.json
# edit allowed_paths in the contract, let the worker do the task, then:
nexo project scope ../contracts/parser.json                # exit code 1 on any violation
```

The [getting-started tutorial](docs/getting-started.md) walks through every step with real output.

## Architecture

<p align="center">
  <img src="docs/assets/diagrams/transaction.png" alt="Diagram: a vault transaction takes the lock, recovers interrupted work, stages before-images, journals, applies, validates and commits; any failure rolls back to the previous state." width="100%">
</p>

Nexo is a single Python package with no runtime dependencies. The CLI dispatches to small modules for vaults, updates, projects, agents, packages, orchestration, discovery, the degree roadmap, the study calendar, the project workspace, the Obsidian plugins, privacy and extensions, all built on one transaction layer and on strict path validation. [Architecture](docs/architecture.md) explains ownership, transactions, recovery and scope checks.

## Documentation

| Start here | Reference | Guides |
|---|---|---|
| [Installation](docs/installation.md) | [Installation standard](docs/install/standard.md) | [Fresh install](docs/install/fresh-install.md) |
| [Getting started](docs/getting-started.md) | [Packages](docs/packages.md) · [Skills](docs/skills.md) | [Existing vault](docs/install/existing-vault.md) |
| [Features](docs/features.md) | [CLI reference](docs/reference/cli.md) | [Upgrade and recovery](docs/install/upgrade-and-recovery.md) |
| [Obsidian plugin](docs/obsidian.md) | [Configuration](docs/reference/configuration.md) | [Install with an AI agent](docs/install/agents.md) |
| [Nexo City](docs/city.md) | [Architecture](docs/architecture.md) | [Managed updates](docs/how-to/updates.md) |
| [Troubleshooting and FAQ](docs/troubleshooting.md) | [Platforms](docs/platforms.md) · [Development](docs/development.md) | [Projects and task contracts](docs/how-to/projects.md) |
| [Roadmap](docs/roadmap.md) | [Security](SECURITY.md) | [AI agents](docs/guides/agents.md) |
| [Changelog](CHANGELOG.md) | [Contributing](CONTRIBUTING.md) | [Extensions](docs/guides/extensions.md) · [Backups](docs/guides/backup-and-recovery.md) |
| [Setup protocol](docs/install/protocol.md) | [Orchestration](docs/orchestration.md) | [Discovery inbox](docs/discovery.md) · [Degree roadmap](docs/degree.md) · [Study calendar](docs/calendar.md) · [Project workspace](docs/work.md) · [Existing vaults](docs/how-to/existing-vaults.md) |

## Status

0.1.0, alpha. The CLI and the vault format may change before 1.0. The package has not been published to PyPI and no GitHub release exists yet; see the [roadmap](docs/roadmap.md).

## Limitations

- **Windows is not supported:** crash recovery relies on POSIX file operations; `./install.sh` stops at stage 1. Linux is supported by design and tested in CI, but the full installer has not been run on a physical Linux desktop with Obsidian ([Platforms](docs/platforms.md)).
- **Desktop Obsidian only for plugins:** both Nexo Navigator and Nexo City are desktop only (`isDesktopOnly: true`); Nexo City also requires WebGL. Navigator's automated tests run against a simulated Obsidian API, not inside a live Obsidian app.
- **AI agents:** individual coding agents were not all tested end-to-end; compatibility comes from the deterministic `./install.sh` workflow.
- **Privacy scanner:** heuristic only; a clean result does not prove nothing private is present.
- **Backups and scope:** transactions protect against interrupted writes, not disk failure ([Backup and recovery](docs/guides/backup-and-recovery.md)); search, scheduling, and backups belong in an optional extension; adopted vaults (`layout = "custom"`) do not use `note` or `index`.

## Tests

```sh
PYTHONPATH=src python -m unittest discover -s tests
PYTHONPATH=src python -m nexo privacy scan .
```

The suite needs Git and uses only temporary, synthetic vaults and repositories. It also runs the Obsidian plugin's logic tests with JavaScriptCore (built into macOS) or Node.js when either is available. `./install.sh --dev` sets up a development environment and runs everything; [CONTRIBUTING.md](CONTRIBUTING.md) covers the browser tests and the other checks.

## License

[MIT](LICENSE). The documentation fonts used to render the images (Inter Tight, IBM Plex Mono) are under the SIL Open Font License and are not distributed here.
