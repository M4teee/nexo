# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/).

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
- `./install.sh` builds the plugin from a clone and installs it into any Obsidian vault: it finds the vault in Obsidian's list, backs up a previous installation outside the vault, enables the plugin only while Obsidian is closed, verifies the files, and offers `--restore`, `--list-backups` and `--uninstall`. Python 3.8+ only, no Node.js. `./install.sh --dev` sets up a development environment.
- `scripts/build_obsidian_plugin.py --zip` writes a reproducible ZIP for manual installation.

### Documentation

- New README with banner, feature overview, diagrams and screenshots of the Nexo City companion plugin.
- New guides: installation, a tested getting-started tutorial, features with status labels, configuration reference, extensions, AI agents, backup and recovery, troubleshooting and FAQ, roadmap, and Nexo City.
- CLI reference with exact synopses and real output examples; architecture document with diagrams.
- New Obsidian guide for Nexo Navigator, with screenshots, installation, updates, backups and compatibility.
- Brand assets (mark, logos, banner, social preview) and reproducible diagram sources in `docs/assets/`. Screenshots are captured from a synthetic demo vault.
- `scripts/absolute_readme_links.py` builds a PyPI description with absolute image links.
