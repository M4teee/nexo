# Nexo

Nexo is a small command-line tool and a clean Obsidian vault template for keeping notes and Git projects in a state that both people and AI coding agents can work with safely.

- **Vault:** create a plugin-free Obsidian vault, capture notes, rebuild indexes, audit consistency, and apply product updates without ever overwriting your edits.
- **Projects:** give a task a structured contract (allowed paths, base commit, deliverables) and check that a worker's Git worktree stayed inside it before you merge.
- **Agents:** install portable `AGENTS.md` instructions and review, contract, and wrap-up skills that any agent can read.

Nexo is deterministic, makes no network calls, collects no telemetry, and has no runtime dependencies beyond Python and Git. Agents are optional: every operation is a plain CLI command with JSON output.

## Status

Version 0.1.0, alpha. The CLI and vault format may still change before 1.0. Supported on macOS and Linux; see [Limitations](#limitations).

## Requirements

- Python 3.11 or newer
- Git 2.31 or newer (for project commands)
- macOS or Linux

## Installation

Nexo is not yet published on a package index. Install it from a clone of this repository into a virtual environment:

```sh
python3 -m venv .venv          # use a Python 3.11+ interpreter
. .venv/bin/activate
python -m pip install .
nexo --version
```

To use only the vault template, download [`downloads/nexo-vault-template.zip`](downloads/nexo-vault-template.zip), extract it, and open the folder in Obsidian. Managed updates require the CLI.

## Quick start

```sh
nexo init Notes                                   # new vault in ./Notes
nexo vault note Notes inbox "Call the dentist"    # quick capture
nexo vault note Notes knowledge "Spaced repetition" --body "Review at growing intervals."
nexo vault note Notes reference "Make It Stick" --source "https://example.org/book"
nexo vault index Notes                            # rebuild Knowledge and References indexes
nexo vault audit Notes                            # consistency report
```

Open `Notes` as a vault in Obsidian. The layout is:

| Folder | Use |
|---|---|
| `10-Inbox/` | Fast capture; organize later. |
| `20-Projects/` | Notes about active work; the project repositories stay independent. |
| `30-Knowledge/` | Synthesized, reusable understanding. |
| `40-References/` | Records of external sources, with a required `source`. |
| `50-Resources/`, `90-Archive/` | Supporting material and finished work. |
| `00-System/` | Conventions, templates, and generated indexes. |
| `.nexo/` | Nexo state: config, manifest, base versions, lock, and transaction journals. |

Notes are yours: move, rename, or delete them freely. Nexo manages only the template files it installed, and never replaces one you edited.

## Usage

Every command accepts `--json` and prints exactly one JSON object. Exit codes: `0` success, `1` a check found problems, `2` invalid input or state, `3` conflict (Nexo refused to overwrite, or the vault is locked), `4` recovery required.

### Update a vault

```sh
nexo vault update Notes            # read-only plan
nexo vault update Notes --apply    # apply as one recoverable transaction
nexo vault resolve Notes Home.md   # after merging Home.md.nexo-new by hand
nexo vault rollback Notes <transaction-id>
```

Unchanged product files are replaced; locally edited ones are kept and the new version is written beside them as `<name>.nexo-new`. See [Managed updates](docs/how-to/updates.md).

### Check a task's scope in a Git project

```sh
nexo project init --name "My project"            # optional .nexo-project.toml
nexo project contract --objective "Fix the parser" --output ../contracts/parser.json
# edit allowed_paths, e.g. ["src/parser/", "tests/test_parser.py"]
nexo project scope ../contracts/parser.json --path ../worktrees/parser
nexo project review-context ../contracts/parser.json --path ../worktrees/parser --json
```

`scope` exits with `1` when any change since the base commit falls outside the contract, including committed, staged, untracked, and Git-configuration changes. See [Projects and task contracts](docs/how-to/projects.md).

### Other commands

```sh
nexo agent install .                 # AGENTS.md (if absent) and .nexo/skills/
nexo privacy scan .                  # secrets, personal paths, sensitive files
nexo doctor --vault Notes            # runtime and vault diagnostics
nexo template archive vault.zip      # reproducible template ZIP
```

The full list is in the [CLI reference](docs/reference/cli.md).

## Configuration

Nexo has no global configuration and reads no environment variables. Each vault stores its state in `.nexo/config.toml` and `.nexo/manifest.json`. A project may have a `.nexo-project.toml` with `schema_version = 1` and a `name`.

## Architecture

A standard-library Python package (`src/nexo/`) with the vault template and agent skills as package data. Multi-file vault changes run under an exclusive lock with a durable journal, before-images, staging, validation, and rollback. Project commands only read Git state and create new files; they never write Nexo state into your repositories. Details: [docs/architecture.md](docs/architecture.md).

## Testing

```sh
python -m unittest discover -s tests
```

Run it from the repository root with Nexo installed (`pip install -e .`), or prefix it with `PYTHONPATH=src`. The suite uses only temporary, synthetic vaults and repositories, and needs Git.

## Limitations

- Windows is not supported: crash recovery requires POSIX descriptor-relative file operations, and Nexo refuses to run its locking code without them.
- Verified locally on macOS with Python 3.13. The CI workflow covers Linux and macOS with Python 3.11–3.13.
- The privacy scanner is heuristic. A clean result does not prove the absence of private data.
- Study, backup, and scheduling modules are out of scope for 0.1.

## Security

See [SECURITY.md](SECURITY.md) for the threat model and how to report a vulnerability.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
