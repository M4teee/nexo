# Nexo documentation

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/nexo-logo-dark.png">
    <img src="assets/brand/nexo-logo-light.png" alt="Nexo" width="280">
  </picture>
</p>

Nexo is meant to be used through your AI agent: you say what you want, and the agent runs the `nexo` commands and the installer for you, showing changes before it makes them. Every command is documented here as well, for when you prefer to run it yourself.

## Start here

| Document | For |
|---|---|
| [Installing with an AI agent](install/agents.md) | The recommended path: let your agent install and configure Nexo for you |
| [Conversational setup protocol](install/protocol.md) | How the agent agrees on packages and settings with you before changing anything |
| [Installation](installation.md) | Quick install overview and links to every install path |
| [Installation standard](install/standard.md) | Canonical specification: stages, flags, components, safety, completion criteria |
| [Packages](packages.md) | Package catalog, starter selection, optional tools and prerequisites |
| [Skills](skills.md) | Catalog of all Nexo skills, how skills are installed, contributing a skill |
| [Fresh install](install/fresh-install.md) | Step-by-step setup on macOS or Linux and first look in Obsidian |
| [Existing vault](install/existing-vault.md) | Adopting an existing Obsidian vault (`--adopt`) or upgrading a standard vault |
| [Upgrade and recovery](install/upgrade-and-recovery.md) | Rerunning `./install.sh`, resuming, `recover`, `rollback`, backups, uninstall |
| [Getting started](getting-started.md) | A tested, step-by-step tutorial from vault creation to recovery |
| [Features](features.md) | Everything Nexo does, with its status |

## Obsidian & guides

| Document | For |
|---|---|
| [Obsidian plugin: Nexo Navigator](obsidian.md) | Sidebar navigator, focus mode, settings, installation, compatibility |
| [Nexo City](city.md) | 3D city plugin shipped in the vault template: mapping, customization, preview, privacy |
| [Existing vaults](how-to/existing-vaults.md) | Working with custom-layout adopted vaults |
| [Managed updates](how-to/updates.md) | Updating a vault, resolving `.nexo-new` conflicts, rolling back, recovery messages |
| [Projects and task contracts](how-to/projects.md) | Profiles, contracts, and scope checks for parallel work |
| [AI agents](guides/agents.md) | Instructions, skills, context packs, the contract-review-wrap-up workflow |
| [AI orchestration](orchestration.md) | Primary-model orchestration, profiles (Economy, Balanced, Quality First), workers, runtimes, Orca integration |
| [Discovery and research](discovery.md) | Discovery inbox, research records, recommendations and decisions, proactive discovery |
| [Project workspace](work.md) | Projects, tasks and plans, specifications and decisions, the Prompt Studio, AI workflows with gates and approvals, evidence, the workspace page |
| [Study calendar](calendar.md) | Academic calendar, automatic study plan, recording sessions, adaptive revisions and history, the calendar page |
| [Degree roadmap](degree.md) | Degree plan import and review, academic history, prerequisites, personal roadmap, curriculum versions, the degree graph |
| [Extensions](guides/extensions.md) | Writing personal commands for `nexo run`, with a working example |
| [Backup and recovery](guides/backup-and-recovery.md) | What Nexo protects, what you should add, restoring |

## Reference

| Document | For |
|---|---|
| [CLI reference](reference/cli.md) | Every command, option, output, and exit code |
| [Configuration](reference/configuration.md) | Vault, user, and project configuration files; limits |
| [Architecture](architecture.md) | Modules, ownership, transactions, extensions, scope checks |
| [Platforms and limitations](platforms.md) | Supported operating systems, Obsidian desktop vs mobile, agent compatibility |
| [Security](../SECURITY.md) | Threat model and the privacy scanner |

## Project

| Document | For |
|---|---|
| [Troubleshooting and FAQ](troubleshooting.md) | Installer issues, error messages, and common questions |
| [Development and testing](development.md) | `./install.sh --dev`, Python & JS test suites, plugin builds, demo vault, CI |
| [Roadmap and status](roadmap.md) | What is done, what is next, what stays out |
| [Contributing](../CONTRIBUTING.md) | Contribution guidelines, checks, releases, documentation assets |
| [Changelog](../CHANGELOG.md) | Changes by version |
| [Documentation assets](assets/README.md) | How the banner, diagrams, and screenshots are produced |
