<p align="center">
  <img src="docs/assets/banner/nexo-banner.png" alt="Nexo: a local-first CLI for Obsidian vaults and Git projects shared with AI agents" width="100%">
</p>

<p align="center">
  <b>0.1.0 alpha</b> · MIT · Python 3.11+ · macOS and Linux · no runtime dependencies · no network calls
</p>

<p align="center">
  <a href="docs/getting-started.md">Getting started</a> ·
  <a href="docs/installation.md">Install</a> ·
  <a href="docs/features.md">Features</a> ·
  <a href="docs/reference/cli.md">CLI reference</a> ·
  <a href="docs/architecture.md">Architecture</a> ·
  <a href="docs/README.md">All documentation</a>
</p>

---

**Nexo** is a command-line tool and an Obsidian vault template for people who keep notes and code with the help of AI agents. It gives your vault and your repositories a small set of deterministic, scriptable operations, so that you, your scripts, and any agent work on the same files under the same rules.

- **A vault that stays yours.** `nexo init` creates a plain Markdown vault; `nexo vault adopt` manages one you already have without moving a file. Template updates never overwrite your edits: they leave a `.nexo-new` copy beside the file and let you decide.
- **Safe writes.** Every multi-file change runs as a locked, journaled transaction that rolls back after a crash, a Ctrl-C, or a concurrent edit.
- **Bounded agent work.** A task contract fixes the base commit and the paths a worker may touch; `nexo project scope` checks the result before you merge.
- **Portable agent instructions.** `AGENTS.md` and three skills (contracts, reviews, wrap-ups) that any agent can read, from any provider.
- **A focused navigator in Obsidian.** Nexo Navigator, an Obsidian plugin built from Nexo City's interface components, narrows the sidebar to one folder, such as a course or a project, and switches between recent focuses in one click. It installs into any vault with `./install.sh`.

## Philosophy

- **Files are the source of truth.** Notes are Markdown; Nexo's own state is in a visible `.nexo/` folder. There is no database and no service.
- **Deterministic tools, optional agents.** Every command works without an AI agent, prints JSON with `--json`, and has stable exit codes. Agents call the same commands you do.
- **Never destroy user data.** Nexo owns only the files it installed and refuses to overwrite anything else.
- **Small core, personal extensions.** Workflows that only make sense for one vault (backups, imports, schedulers) live in an optional extension inside that vault, not in the package.

## How it works

<p align="center">
  <img src="docs/assets/diagrams/ecosystem.png" alt="Diagram: you, AI agents and automation call the nexo CLI, which manages an Obsidian vault through transactions, reads Git projects, and runs an optional vault extension. Obsidian, with the Nexo Navigator plugin from the template, reads the same files; Nexo City is a separate companion." width="100%">
</p>

The repository contains the `nexo` CLI and the Nexo Navigator Obsidian plugin that its vault template ships. The CLI works on three kinds of location: vaults (Obsidian folders with a `.nexo/` state directory), Git projects (which never need Nexo to work), and an optional user configuration that names the one vault whose extension `nexo run` may execute. Obsidian and the companion city plugin are separate programs that read the same Markdown files.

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
| Agent skills | `nexo-task-contract`, `nexo-review`, `nexo-wrapup`, plus a project `AGENTS.md` | Available |
| Privacy scan | Heuristic scan for credentials, personal paths and sensitive files, including inside archives | Available (heuristic) |
| Obsidian navigator | Sidebar plugin with focus mode, shipped in the template; `obsidian install` for adopted vaults | Available (desktop) |
| Vault extension | `nexo run` calls your own Python commands, trusted only for the vault in your configuration | Optional |
| Search, backups, scheduling | Not in the core; can be written as extension commands | Not included |
| Nexo City | 3D view of a vault inside Obsidian | Separate companion, unpublished |

Details and examples: [Features](docs/features.md).

## Nexo Navigator

<p align="center">
  <img src="docs/assets/navigator/navigator-dark.png" alt="Nexo Navigator in Obsidian's sidebar: on the left the whole vault with numbered section labels and the active note marked by registration corners; on the right a focus on one course, with the focus card, its Change and Up buttons, and the quick switch between recent focuses" width="70%">
</p>

A vault navigator for Obsidian's left sidebar, drawn with the components of the Nexo City interface: the top bar with `VAULT · FOCUS` tabs, a focus card with registration corners and a status chip, white and outlined action buttons, numbered section labels. Its **focus mode** narrows the tree to one folder (right-click a folder, *Focus in Nexo*), shows where you are, follows the folder if you rename or move it, switches between recent focuses in one click, and gives the whole vault back with the `VAULT` tab. It adapts to any sidebar width, in light and dark mode, and never writes your notes.

Install it into any Obsidian vault from a clone of this repository (macOS or Linux; Python 3.8+, no Node.js):

```sh
git clone https://github.com/M4teee/nexo.git && cd nexo
./install.sh
```

The installer finds your vault, backs up any previous version outside it, verifies the files and tells you what to do next. Vaults created by `nexo init` already include the plugin. Windows, manual installation from the ZIP, updates and uninstalling: [Obsidian plugin](docs/obsidian.md).

## Nexo City

The city is a **separate, optional Obsidian plugin**, not part of this package. It renders a vault as a 3D city: each top-level folder is an island, each note a building, and links between notes become viaducts and arcs. The images below are real captures of the plugin running in Obsidian on a demo vault filled with synthetic notes.

<table>
  <tr>
    <td width="50%"><img src="docs/assets/city/city-skyline.jpg" alt="Nexo City: skyline across several islands of the demo vault"></td>
    <td width="50%"><img src="docs/assets/city/city-workshop.jpg" alt="Nexo City: the workshop island, which represents the vault's own tooling"></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/assets/city/city-map.jpg" alt="Nexo City: top view of all islands connected by viaducts"></td>
    <td width="50%"><img src="docs/assets/city/city-knowledge.jpg" alt="Nexo City: the knowledge island and its index tower"></td>
  </tr>
</table>

<p align="center">
  <img src="docs/assets/city/city-interface.jpg" alt="Nexo City: the plugin interface inside Obsidian, with island labels, map controls and status bar" width="100%">
</p>

The plugin reads the vault and never writes notes. It was built for one specific vault layout and is not published. See [Nexo City](docs/city.md) for what it shows, its status, and how these images were captured.

## Install

Nexo is not on PyPI yet. Install it from a clone (distribution `nexo-kit`, command `nexo`):

```sh
git clone https://github.com/M4teee/nexo.git && cd nexo
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
nexo --version        # nexo 0.1.0
nexo doctor
```

Requirements: Python 3.11+, Git 2.31+ for project commands, macOS or Linux. Other options, including a vault-only ZIP that needs no installation, are in [Installation](docs/installation.md).

## Quick start

```sh
nexo init Notes                                            # a new vault; open the folder in Obsidian
nexo vault note Notes knowledge "Spaced repetition" --body "Review at growing intervals."
nexo vault note Notes reference "Make It Stick" --source "https://example.org/book"
nexo vault index Notes                                     # rebuild the generated indexes
nexo vault audit Notes                                     # {"findings": [], "ok": true}
nexo vault context Notes                                   # a context pack for an agent
nexo obsidian install MyVault                              # the navigator plugin, for a vault you adopted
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

Nexo is a single Python package with no runtime dependencies. The CLI dispatches to small modules for vaults, updates, projects, agents and the Obsidian plugin, privacy and extensions, all built on one transaction layer and on strict path validation. [Architecture](docs/architecture.md) explains ownership, transactions, recovery and scope checks.

## Documentation

| Start here | Reference | Guides |
|---|---|---|
| [Installation](docs/installation.md) | [CLI reference](docs/reference/cli.md) | [Existing vaults](docs/how-to/existing-vaults.md) |
| [Getting started](docs/getting-started.md) | [Configuration](docs/reference/configuration.md) | [Extensions](docs/guides/extensions.md) |
| [Features](docs/features.md) | [Architecture](docs/architecture.md) | [AI agents](docs/guides/agents.md) |
| [Troubleshooting and FAQ](docs/troubleshooting.md) | [Security](SECURITY.md) | [Projects and task contracts](docs/how-to/projects.md) |
| [Roadmap](docs/roadmap.md) | [Changelog](CHANGELOG.md) | [Managed updates](docs/how-to/updates.md) |
| [Obsidian plugin](docs/obsidian.md) | [Contributing](CONTRIBUTING.md) | [Backup and recovery](docs/guides/backup-and-recovery.md) |
| [Nexo City](docs/city.md) | | |

## Status

0.1.0, alpha. The CLI and the vault format may change before 1.0. The package has not been published to PyPI and no GitHub release exists yet; see the [roadmap](docs/roadmap.md).

## Limitations

- Windows is not supported: crash recovery relies on POSIX file operations.
- The privacy scanner is heuristic; a clean result does not prove that nothing private is present.
- Transactions protect against interrupted writes, not against disk failure. Keep your own backups ([Backup and recovery](docs/guides/backup-and-recovery.md)).
- Nexo has no search, scheduler, or backup command of its own; these belong in an optional extension.
- Adopted vaults keep their own layout, so the template commands `note` and `index` do not apply to them.
- The Obsidian plugin is desktop only, and its focus mode applies to its own navigator, not to Obsidian's file explorer (which has no public filtering API). Its automated tests run against a simulated Obsidian API in a browser engine, not inside Obsidian.

## Tests

```sh
PYTHONPATH=src python -m unittest discover -s tests
PYTHONPATH=src python -m nexo privacy scan .
```

The suite needs Git and uses only temporary, synthetic vaults and repositories. It also runs the Obsidian plugin's logic tests with JavaScriptCore (built into macOS) or Node.js when either is available. `./install.sh --dev` sets up a development environment and runs everything; [CONTRIBUTING.md](CONTRIBUTING.md) covers the browser tests and the other checks.

## License

[MIT](LICENSE). The documentation fonts used to render the images (Inter Tight, IBM Plex Mono) are under the SIL Open Font License and are not distributed here.
