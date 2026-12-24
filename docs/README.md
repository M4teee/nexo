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
| [Getting started](getting-started.md) | Half an hour: an invented semester that reacts to a missed evening, then your own degree |
| [Installation](installation.md) | Install Nexo with your agent or by yourself, for a new or an existing vault |
| [Features](features.md) | Everything Nexo does, with its status |

## Your degree and your study

| Document | For |
|---|---|
| [Degree roadmap](degree.md) | Import and review the plan, load your transcript, prerequisites, finals, your own path, the degree graph |
| [Study calendar](calendar.md) | Classes and exams, the study plan, recording sessions, revisions, export to your phone |
| [Project workspace](work.md) | Course assignments and other projects: requirements, tasks grouped in deliveries, prompts, workflows, evidence |
| [Public and private documents](project-documentation.md) | What goes in a project's repository and what in your private notebook, and how to separate them |
| [Skills](skills.md) | What you can ask your agent for: notes from lectures, study sessions, research, and the rest |
| [Discovery and research](discovery.md) | Links and tools to evaluate later, with recommendations and decisions |

## Obsidian and the vault

| Document | For |
|---|---|
| [Nexo Navigator](obsidian.md) | The sidebar, focus mode, settings, compatibility |
| [Nexo City](city.md) | The vault as a 3D city: mapping, customization, privacy |
| [Vault and agent tasks, step by step](guides/vault-tutorial.md) | The structure of the vault, updates, a task contract, an extension, a recovery drill |
| [Existing vaults](how-to/existing-vaults.md) | Vaults with their own layout |
| [Managed updates](how-to/updates.md) | Updating a vault, resolving `.nexo-new` conflicts, rolling back, recovery messages |
| [Backup and recovery](guides/backup-and-recovery.md) | What Nexo protects, what you should add, restoring |

## Working with coding agents

| Document | For |
|---|---|
| [AI agents](guides/agents.md) | Instructions, skills, context packs, what a scope check catches |
| [Projects and task contracts](how-to/projects.md) | Profiles, contracts and scope checks for parallel work |
| [AI orchestration](orchestration.md) | When to delegate to cheaper models, and how their work is checked |
| [Extensions](guides/extensions.md) | Your own commands for `nexo run`, with a working example |

## Installation in detail

| Document | For |
|---|---|
| [With an AI agent](install/agents.md) · [setup protocol](install/protocol.md) | The recommended path, and how the agent agrees on each choice with you |
| [New vault](install/fresh-install.md) · [existing vault](install/existing-vault.md) | Each path, step by step |
| [Upgrade, undo and uninstall](install/upgrade-and-recovery.md) | Rerunning the installer, backups, recovery |
| [Packages](packages.md) | What each package adds, and its optional tools |
| [Installation standard](install/standard.md) | The specification: stages, options, safety, completion criteria |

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
| [Development and testing](development.md) | `./install.sh --dev` (`.\install.cmd --dev` on Windows), Python & JS test suites, plugin builds, demo vault, CI |
| [Roadmap and status](roadmap.md) | What is done, what is next, what stays out |
| [Contributing](../CONTRIBUTING.md) | Contribution guidelines, checks, releases, documentation assets |
| [Changelog](../CHANGELOG.md) | Changes by version |
| [Documentation assets](assets/README.md) | How the banner, diagrams, and screenshots are produced |
