# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/).

## 0.1.0 - unreleased

First public version.

### Added

- `nexo init` creates a clean Obsidian vault from the packaged template; the template is also distributed as a reproducible ZIP.
- Vault commands: `audit`, `note`, `index`, `context`, `update`, `resolve`, `rollback`, `migrate`, and `recover`.
- Managed updates that preserve local edits, write conflicts as `.nexo-new` files, and can be rolled back.
- Transactional vault writes: exclusive lock with timeout, durable journal, before-images, staging, validation, and automatic recovery after interruption.
- Project commands: profiles, context packs, Git-worktree-aware checks, task contracts with scope checking, decision records, and vault wrap-ups.
- Provider-independent agent skills for task contracts, review, and wrap-ups (`nexo agent install`).
- `nexo privacy scan` for credentials, sensitive files, and personal paths, including inside archives.
- `nexo doctor` and JSON output with stable exit codes for every command.
