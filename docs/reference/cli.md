# CLI reference

All commands are noninteractive. Paths may be absolute or relative to the current directory. With `--json`, a command prints exactly one JSON object on stdout (errors included, with `ok: false`, `error`, and `exit_code`); without it, results are printed as indented JSON or Markdown and errors go to stderr.

| Exit code | Meaning |
|---|---|
| 0 | Success. |
| 1 | The command ran and found problems: audit errors, privacy findings, scope violations, unresolved update conflicts, or an unsupported runtime in `doctor`. |
| 2 | Invalid arguments, invalid input, a path that is not what the command needs, or an unexpected internal error (reported with `internal error` in the message). |
| 3 | Conflict: Nexo refused to overwrite something, or another Nexo process holds the vault lock (waits up to 10 s). |
| 4 | An interrupted transaction needs recovery, or recovery stopped to protect data. |

## Vault

| Command | Effect |
|---|---|
| `nexo init PATH` | Create a vault in a new or empty directory. Re-running on a vault validates it and changes nothing. Refuses a non-empty directory. |
| `nexo vault adopt PATH [--extension FILE]` | Manage an existing directory with its own layout: write `.nexo/config.toml` (`layout = "custom"`, optional vault-relative `extension`) and an empty manifest, nothing else. Re-running with the same options changes nothing; different options or a standard vault exit 3. |
| `nexo vault audit PATH` | Read-only report. Errors: broken Nexo state, unfinished transactions, missing required folders, symlinked notes. Warnings: edited or deleted product files, stale indexes, unresolved `.nexo-new` files. |
| `nexo vault note PATH KIND TITLE [--body TEXT] [--source TEXT]` | Create `10-Inbox/`, `30-Knowledge/`, or `40-References/<slug>.md` (`KIND` is `inbox`, `knowledge`, or `reference`). References require `--source`. Never overwrites. |
| `nexo vault index PATH` | Rebuild `00-System/Indexes/Knowledge.md` and `References.md` from notes in `30-Knowledge/` and `40-References/` (recursively; `README.md` and dot-files skipped). |
| `nexo vault context PATH` | Print a bounded Markdown context pack (vault `AGENTS.md`, `Home.md`, system README, indexes). |
| `nexo vault update PATH [--apply]` | Plan a product update; with `--apply`, run it as one transaction. Result lists `actions` (`add`, `replace`, `merge_managed_block`, `regenerate`, `keep_deleted`, `release`) and `conflicts` (each with a `.nexo-new` artifact). |
| `nexo vault resolve PATH FILE [--take-upstream]` | Mark a conflicted file as resolved, keeping the local file (default) or replacing it with the product version. Removes `FILE.nexo-new` only if it is unmodified. |
| `nexo vault rollback PATH TRANSACTION_ID` | Revert an `update` or `resolve` transaction if none of its files changed since. Only the 10 newest updates keep the data needed to revert them. |
| `nexo vault migrate PATH [--apply]` | Plan or apply a forward-only migration of Nexo's state schema. |
| `nexo vault recover PATH` | Roll back an interrupted transaction (also done automatically by every mutating command). See [Managed updates](../how-to/updates.md) when it exits with 4. |

Adopted (`layout = "custom"`) vaults skip the folder and index checks of `audit`; `note` and `index` exit 2 on them, and `update` only moves the recorded product version.

## Extension

| Command | Effect |
|---|---|
| `nexo run [COMMAND [ARGS...]]` | Load the `extension` declared by the vault named in the user configuration and call its `main(context, argv)` with the remaining arguments untouched, `--help` included. The extension owns its output and its exit code. Exit 2 if the configuration is missing or invalid, the vault declares no extension, or the extension is a symlink, outside the vault, or has no `main`. |

The user configuration is `$NEXO_CONFIG`, else `$XDG_CONFIG_HOME/nexo/config.toml`, else `$HOME/.config/nexo/config.toml`. It must set `vault`; its optional `[extension]` table is passed as `context.settings`. `context.vault` is the vault's absolute path. Bytecode is not written into the vault.

## Projects

Project commands take `--path DIR` (default: the current directory) to select the checkout.

| Command | Effect |
|---|---|
| `nexo project init --name NAME` | Create `.nexo-project.toml` in the checkout. |
| `nexo project check` | Validate the profile and report `git status` of the active checkout. |
| `nexo project context [--base REV]` | Print the profile name (or the directory name without a profile), `AGENTS.md`, `README.md`, and, with `--base`, a diff summary since `REV`. |
| `nexo project contract --objective TEXT --output FILE` | Create a contract for the current `HEAD` with empty rules (nothing allowed). `FILE` must not exist and should be outside the checkout. |
| `nexo project scope CONTRACT` | Check the checkout against the contract. Exit code 1 when `violations` is not empty. |
| `nexo project review-context CONTRACT` | Contract, scope result, and context pack in one object for a reviewer. |
| `nexo project decision --title T --context C --decision D` | Create `docs/decisions/<date>-<slug>.md` in the checkout. |
| `nexo project wrapup VAULT --task T --objective O --next-action A --completed … --tests … --results … --decisions … --open-issues … --risks … --lessons … --integration-updates … [--files …]` | Write a wrap-up note to `90-Archive/Task Wrap-ups/` in a vault. List options are repeatable. |

### Contract format

```json
{
  "schema_version": 1,
  "objective": "Fix the parser",
  "base_revision": "<full commit id>",
  "allowed_paths": ["src/parser/", "tests/test_parser.py"],
  "forbidden_paths": ["src/parser/vendor/"],
  "shared_files": ["CHANGELOG.md"],
  "owned_shared_files": [],
  "deliverables": ["Parser handles empty input"],
  "verification": ["python -m unittest"],
  "completion_criteria": ["All tests pass"],
  "allowed_metadata": [],
  "check_ignored_paths": [],
  "allowed_git_metadata": [],
  "git_metadata_hashes": {"common_config": "…", "worktree_config": null, "info_exclude": "…", "hooks": "…"}
}
```

Path rules: `src` matches `src` and everything below it; `src/` matches only paths below `src`; `*` and `?` match within one path segment; `**` matches any number of segments; other characters, including `[`, are literal. Violation reasons: `outside_allowed_paths`, `forbidden_path`, `shared_file_without_exclusive_ownership`, `git_metadata_change_not_declared` (a `.gitignore`, `.gitattributes`, or `.gitmodules` not listed in `allowed_metadata`), `git_metadata_changed_from_contract` (Git config, `info/exclude`, or hooks; waived per key by `allowed_git_metadata`), `symlink_outside_repository` (in the working tree, the index, or `HEAD`), `git_object_replacement` (`refs/replace/` or `info/grafts` present), `embedded_repository`, `contract_inside_worktree`, `unsafe_path`. Edits hidden with `--skip-worktree` or `--assume-unchanged`, and `.gitignore` files that ignore themselves, are still reported. `schema_version` must be `1`.

## Other commands

| Command | Effect |
|---|---|
| `nexo agent install DIR` | Create `AGENTS.md` if absent and `.nexo/skills/{nexo-review,nexo-task-contract,nexo-wrapup}/SKILL.md`. Identical files are skipped; a differing skill aborts the install before anything is written. |
| `nexo doctor [--vault PATH]` | Python, platform, and Git support, plus an optional vault audit. |
| `nexo privacy scan PATH [--denylist FILE]` | Scan a directory, file, or archive. In a Git working tree, only files Git would publish are scanned. Findings name a path and a rule, never the matched value. `FILE` lists relative paths that must not be published, one per line. |
| `nexo template archive OUTPUT [--force]` | Write the reproducible template ZIP. |
| `nexo template extract ARCHIVE DESTINATION` | Extract a template ZIP into a new directory and verify it is a valid vault. |
