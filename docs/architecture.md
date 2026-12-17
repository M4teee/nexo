# Architecture

Nexo is a deterministic CLI plus a vault template. It owns structure, safety checks, and context; agents, editors, and orchestration tools stay outside it. Nothing in the core depends on a specific AI provider, on Orca, or on network access.

## Boundaries

- **Product repository** (this one): code, vault template, agent skills, tests, and documentation. It never contains user data.
- **Vault:** a directory created by `nexo init` or extracted from the template ZIP. User notes live there; Nexo state lives in `.nexo/`.
- **Projects:** independent Git repositories. Nexo reads their Git state and may create new files on request (a profile, a decision note, installed skills), but never writes locks, journals, or other state into them, and they stay usable without Nexo.

## Modules (`src/nexo/`)

| Module | Responsibility |
|---|---|
| `cli.py` | Argument parsing, JSON/human output, exit codes. |
| `errors.py` | Error classes and their exit codes. |
| `paths.py` | Relative-path validation and symlink-free containment. |
| `config.py` | TOML loading and schema validation. |
| `transaction.py` | Vault lock, journaled multi-file transactions, recovery, rollback, exclusive file creation. |
| `manifest.py` | Manifest format and hashing. |
| `vault.py` | Packaged template, initialization, integrity validation. |
| `notes.py`, `indexes.py`, `context.py`, `audit.py` | Note capture, generated indexes, context packs, consistency report. |
| `updates.py`, `migrations.py` | Product updates, conflict resolution, state schema migrations. |
| `projects.py`, `contracts.py` | Git discovery, project profiles and context, task contracts, scope checks. |
| `persistence.py`, `agents.py` | Task wrap-ups, project decisions, installation of agent instructions. |
| `privacy.py`, `archives.py` | Privacy scanner, template ZIP build and extraction. |

Package data: `data/vault-template/` (the single source of the template, also used to build the ZIP), `data/agent-skills/`, and `data/project-AGENTS.md`.

## Vault ownership model

`.nexo/manifest.json` lists only product-owned paths:

- `managed`: replaced by updates while unmodified;
- `mixed`: only the block between `<!-- nexo:begin managed -->` and `<!-- nexo:end managed -->` is product-owned (`AGENTS.md`);
- `generated`: rebuilt by Nexo (`00-System/Indexes/*.md`).

Every other file belongs to the user. For each product-owned file, `.nexo/base/<path>` holds the product version it was last synchronized with; comparing the current file, the base, and the new template decides whether an update can replace, merge, or must leave a `.nexo-new` copy. Users may edit or delete product files; deletions are respected by later updates.

`validate_vault` checks Nexo's own state (config, manifest, base hashes, and that product paths present are regular files inside the vault). It does not require user notes or product files to exist.

## Transactions

Every multi-file vault change (`init`, `index`, `update`, `resolve`, `migrate`, `rollback`) runs as a transaction:

1. take the exclusive vault lock (`flock` on `.nexo/lock`, bounded wait, released by the OS if the process dies);
2. recover any interrupted transaction;
3. record before-images and staged outputs in `.nexo/transactions/<id>/`, fsync them, write the journal (`prepared`), then mark it `applying`;
4. verify each target still matches the plan and move staged files into place, config and manifest last;
5. validate the vault and mark the journal `committed`.

On an exception, including Ctrl-C, the transaction is rolled back immediately; after a crash, the next Nexo command (or `nexo vault recover`) rolls it back. A crash between recording a transaction and touching the first file leaves a `prepared` journal, which recovery reports instead of guessing; the [updates guide](how-to/updates.md) explains how to clear it. Rollback moves each output into a private restore slot and publishes the before-image with an exclusive hard link, so a file changed by another program in the meantime is never overwritten: a file the transaction had not written yet is left in place, and a file it had written but that was then replaced is kept in the transaction directory and reported. Multi-file plans (updates, resolutions) snapshot every file before planning and refuse to write any file that changed since. Displaced objects are kept rather than deleted, because another process could still write through an open descriptor. Recovery needs descriptor-relative operations, `O_NOFOLLOW`, atomic rename, and hard links on the vault's filesystem; when they are unavailable it stops instead of falling back to an unsafe replace.

The ten most recent committed updates keep their before-images for `nexo vault rollback`; older terminal journals are pruned. Prepared, applying, unreadable, and unknown journals are never pruned automatically.

Single new files (notes, wrap-ups) are created with an exclusive hard-link publish under the vault lock and need no journal.

## Projects and scope checks

`discover_project` asks Git for the active checkout, its Git directory, and the common directory shared by all worktrees. Linked worktrees (including those of bare repositories) are detected by comparing the Git directory with the common directory. The project profile is read from the active checkout, falling back to the main checkout so worktrees share it.

A task contract records a full base commit id, path rules, and hashes of local Git configuration, `info/exclude`, and hooks. `check_scope` unions four sources of change: commits since the base, the index, the working tree, and untracked files, plus ignored files under forbidden or explicitly checked paths. All revisions are resolved with `rev-parse --verify --end-of-options` before use, so user input is never parsed as a Git option. A contract stored inside the checked checkout is itself a violation.

## Distribution and quality gates

The template ZIP attached to releases is built from the packaged template with `nexo template archive` and is byte-for-byte reproducible. CI runs the test suite on Linux and macOS with Python 3.11–3.13, the privacy scan, and a wheel build and install. Design decisions are recorded in [decisiones.md](decisiones.md).
