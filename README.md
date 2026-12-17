# Nexo

Nexo is a command-line tool and an Obsidian vault template for people who keep notes and code with the help of AI agents. It does three things:

- creates and maintains a plain Obsidian vault, and applies template updates without overwriting your edits;
- checks that the work done in a Git worktree stayed within a task contract (allowed paths, base commit) before you merge it;
- installs `AGENTS.md` instructions and skills for contracts, reviews, and wrap-ups that any agent can read.

Nexo runs locally, makes no network calls, and depends only on Python and Git. Every command works without an agent and can print JSON.

## Status

0.1.0, alpha. The CLI and the vault format may change before 1.0.

## Installation

Requirements: Python 3.11+, Git 2.31+ (for project commands), macOS or Linux.

Nexo is not on PyPI yet. Its distribution name is `nexo-kit`; the command and the Python package are both `nexo`. Install it from a clone:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
nexo --version
```

If you only want the vault template, build the ZIP from the clone without installing anything (Python 3.11+):

```sh
PYTHONPATH=src python -m nexo template archive nexo-vault-template.zip
```

Extract it and open the folder in Obsidian. The ZIP includes Nexo's state, so the vault can later be updated with the CLI. Once GitHub releases are published, each one will include this ZIP.

## Vault

```sh
nexo init Notes
nexo vault note Notes inbox "Call the dentist"
nexo vault note Notes knowledge "Spaced repetition" --body "Review at growing intervals."
nexo vault note Notes reference "Make It Stick" --source "https://example.org/book"
nexo vault index Notes      # rebuild the Knowledge and References indexes
nexo vault audit Notes
```

| Folder | Contents |
|---|---|
| `00-System/` | Conventions, templates, and generated indexes |
| `10-Inbox/` | Quick captures |
| `20-Projects/` | Notes about active work (repositories stay separate) |
| `30-Knowledge/` | Your own synthesized notes |
| `40-References/` | Notes on external sources, each with a `source` |
| `50-Resources/`, `90-Archive/` | Supporting and finished material |
| `.nexo/` | Nexo state: config, manifest, base versions, lock, transaction journals |

Your notes are yours to move, rename, or delete. Nexo only manages the template files it installed, and never replaces one you have edited.

To update a vault to the template of a newer Nexo:

```sh
nexo vault update Notes            # show the plan
nexo vault update Notes --apply
nexo vault resolve Notes Home.md   # after merging Home.md.nexo-new into Home.md
```

See [Managed updates](docs/how-to/updates.md).

### Existing vaults

A vault you already have keeps its own folders. `nexo vault adopt` only writes `.nexo/`:

```sh
nexo vault adopt /data/Notes --extension System/nexo/extension.py
nexo vault audit /data/Notes
```

An adopted vault (`layout = "custom"`) gets Nexo's state, lock, audit, context, and transactions, but not the template commands: `note` and `index` refuse it, and `update` never adds template files. Personal workflows go in an optional *extension*, a Python file inside the vault that defines `main(context, argv)`. Name the vault in `$HOME/.config/nexo/config.toml` (or `$XDG_CONFIG_HOME/nexo/config.toml`, or the file in `$NEXO_CONFIG`):

```toml
vault = "/data/Notes"   # absolute, or starting with ~

[extension]            # passed to the extension as context.settings
projects = "/data/code"
```

Then `nexo run COMMAND [ARGS...]` calls the extension with the arguments untouched. Nexo runs only the extension of the vault named in this file. See [Existing vaults](docs/how-to/existing-vaults.md).

## Projects

```sh
nexo project contract --path ../worktrees/parser --objective "Fix the parser" --output ../contracts/parser.json
# edit allowed_paths, e.g. ["src/parser/", "tests/test_parser.py"]
nexo project scope ../contracts/parser.json --path ../worktrees/parser
```

`scope` exits with 1 if anything changed since the base commit outside the contract: commits, staged or unstaged edits, untracked files, and changes to Git configuration or hooks. See [Projects and task contracts](docs/how-to/projects.md).

## Other commands

```sh
nexo agent install .           # AGENTS.md (if missing) and .nexo/skills/
nexo privacy scan .            # credentials, personal paths, sensitive files
nexo doctor --vault Notes
nexo template archive vault.zip
```

With `--json`, every command prints a single JSON object. Exit codes are 0 (success), 1 (a check found problems), 2 (invalid input), 3 (conflict or vault locked), and 4 (recovery needed). The [CLI reference](docs/reference/cli.md) lists every command and option.

The only user configuration is the optional file above; it is read only by `nexo run`.

## Limitations

- Windows is not supported. Crash recovery relies on POSIX file operations.
- The privacy scanner is heuristic; a clean result does not prove that nothing private is present.
- Keep regular backups: transactions protect against interrupted writes, not against disk failure.

## Tests

```sh
PYTHONPATH=src python -m unittest discover -s tests
```

The suite needs Git and uses only temporary, synthetic vaults and repositories. [CONTRIBUTING.md](CONTRIBUTING.md) covers the other checks.

## Documentation

- [CLI reference](docs/reference/cli.md)
- [Managed updates](docs/how-to/updates.md)
- [Existing vaults](docs/how-to/existing-vaults.md)
- [Projects and task contracts](docs/how-to/projects.md)
- [Architecture](docs/architecture.md)
- [Security](SECURITY.md)
- [Contributing](CONTRIBUTING.md)

## License

[MIT](LICENSE)
