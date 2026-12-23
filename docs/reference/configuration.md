# Configuration reference

Nexo reads four kinds of TOML file. All are validated strictly; an invalid file makes the command exit with code 2 and a message naming the problem.

| File | Location | Written by | Read by |
|---|---|---|---|
| [Vault configuration](#vault-configuration) | `<vault>/.nexo/config.toml` | `nexo init`, `nexo vault adopt`, updates | every vault command |
| [User configuration](#user-configuration) | see lookup order below | `./install.sh` (`.\install.cmd` on Windows) or you | `nexo run`, and as the default `--vault` of `nexo packages`, `nexo discover`, `nexo degree`, `nexo calendar`, `nexo work` and `nexo project` |
| [Project profile](#project-profile) | `<checkout>/.nexo-project.toml` | `nexo project init` | project commands |
| Orchestration policy | `~/.config/nexo/orchestration.toml` and `<checkout>/.nexo/orchestration.toml` | `nexo orchestrate set` or you | `nexo orchestrate`, `nexo discover plan`; see [AI orchestration](../orchestration.md) |

Environment variables (on Windows, `~` is `%USERPROFILE%` / `$HOME` in PowerShell, not `AppData`, so Microsoft Store Python does not redirect writes to a private copy):

| Variable | Used by | Effect |
|---|---|---|
| `NEXO_CONFIG`, `XDG_CONFIG_HOME`, `HOME` | CLI, installer | Where the user configuration lives (lookup order below). |
| `NEXO_ORCHESTRATION_CONFIG` | CLI | Path of the global orchestration file. |
| `NEXO_HOME` | CLI, installer | Where Nexo keeps its managed CLI, installed skills and package state (default `~/.local/share/nexo`). |
| `NEXO_DATA_DIR` | CLI | Replaces the packaged data folder (catalog, skills, template); for development and tests. |
| `CODEX_HOME` | CLI | Codex's home, for linking skills (default `~/.codex`). |
| `ORCA_CLI_COMMAND` | CLI | The Orca executable that `nexo orchestrate runtimes --probe` asks. |
| `NEXO_BIN_DIR`, `NEXO_BACKUP_DIR`, `NEXO_OBSIDIAN_CONFIG`, `NEXO_OBSIDIAN_RUNNING` | installer | Launcher folder, backup folder, Obsidian's own configuration, and a test override for "Obsidian is running"; see the [installation standard](../install/standard.md). |

## Vault configuration

`.nexo/config.toml` identifies a directory as a Nexo vault.

```toml
schema_version = 1
product_version = "X.Y.Z"         # written by Nexo
layout = "custom"                 # optional; "standard" when absent
extension = "tools/nexo_ext.py"   # optional; only with layout = "custom"
discovery = "60-Discovery"        # optional; written by `nexo discover init`
degree = "25-Courses/Degree"              # optional; written by `nexo degree init`
calendar = "25-Courses/Calendar"          # optional; written by `nexo calendar init`
work = "20-Projects/Workspace"            # optional; written by `nexo work init`
```

| Key | Type | Required | Meaning |
|---|---|---|---|
| `schema_version` | integer | yes | Format of Nexo's state. Must be `1` in this release; `nexo vault migrate` moves it forward. |
| `product_version` | string | yes | Nexo version whose template the vault was last synchronized with. Must equal `product_version` in `manifest.json`. Updates change it; downgrades are refused. |
| `layout` | `"standard"` or `"custom"` | no | `standard`: the packaged template (default). `custom`: an adopted vault that keeps its own structure. |
| `extension` | string | no | Vault-relative path to a `.py` file that `nexo run` may load. Requires `layout = "custom"`. Absolute paths, `..`, and symlinks are rejected. |
| `discovery` | string | no | Vault-relative folder of the [discovery inbox](../discovery.md), set by `nexo discover init`. Absolute paths, `..` and hidden folders are rejected. Updates keep it. |
| `degree` | string | no | Vault-relative folder of the [degree roadmap](../degree.md), set by `nexo degree init`. Same rules as `discovery`. |
| `calendar` | string | no | Vault-relative folder of the [study calendar](../calendar.md), set by `nexo calendar init`. Same rules as `discovery`. |
| `work` | string | no | Vault-relative folder of the [project workspace](../work.md), set by `nexo work init`. Same rules as `discovery`. |

Do not edit `manifest.json` or `.nexo/base/` by hand: they record which files Nexo owns and the version it installed.

### Other files in `.nexo/`

| Path | Commit it? | Content |
|---|---|---|
| `config.toml` | yes | the configuration above |
| `manifest.json` | yes | owned files, their ownership (`managed`, `mixed`, `generated`) and base hashes |
| `base/` | yes | the template version of each owned file, used for three-way updates |
| `lock` | no | the vault lock file |
| `transactions/` | no | journals, before-images and staged files of recent transactions |

## User configuration

Optional. It names the **one** vault whose extension `nexo run` may execute, and holds machine-specific settings for that extension. Other commands read only its `vault`, as the default when `--vault` is omitted (`nexo packages`, `nexo discover`, `nexo calendar`, `nexo degree`, `nexo work`, and the `nexo project` commands that use the notebook).

Lookup order (the first that is set wins; the file must exist):

1. `$NEXO_CONFIG`
2. `$XDG_CONFIG_HOME/nexo/config.toml`
3. `$HOME/.config/nexo/config.toml` (`%USERPROFILE%\.config\nexo\config.toml` on Windows)

```toml
vault = "/data/Notes"          # absolute, or starting with ~

[extension]                   # optional; passed to the extension as context.settings
projects = "/data/code"
backup_dir = "/backups/notes"
```

| Key | Type | Required | Meaning |
|---|---|---|---|
| `vault` | string | yes | Path of the trusted vault. `~` is expanded. It must be an existing directory, not a symlink, and a valid Nexo vault. |
| `[extension]` | table | no | Any keys and values; Nexo passes them through unchanged. |

Other top-level keys are ignored. Errors and their messages:

| Situation | Message (exit code 2) |
|---|---|
| no file at the resolved path | `No user configuration at <path>; create it with vault = "/path/to/vault".` |
| `vault` missing or empty | `User configuration <path> must set vault to a path.` |
| `extension` is not a table | `User configuration [extension] must be a table.` |
| the vault path is not a directory | `Configured vault must be an existing directory, not a symlink: <path>` |
| the vault declares no extension | `The configured vault declares no extension in .nexo/config.toml.` |
| the extension has no `main` | `Vault extension must define main(context, argv).` |

## Project profile

Optional. `.nexo-project.toml` gives a repository a display name for context packs and checks. Without it, project commands use the directory name.

```toml
schema_version = 1
name = "demo"

[docs]                                    # optional
public = ["docs/", "docs/roadmap.md"]
```

| Key | Type | Required | Meaning |
|---|---|---|---|
| `schema_version` | integer | yes | Must be `1`. |
| `name` | string | yes | Non-empty, single line, at most 200 characters. |
| `docs.public` | list of strings | no | Markdown files written for the public, with the path rules of [task contracts](cli.md#contract-format): `docs/` is the folder and all it contains. `nexo project docs check` reports the rest. A file or folder with a name such as `roadmap` or `ideas` needs a rule that names it ([why](../project-documentation.md#who-a-document-is-for)). |

A linked worktree without its own profile uses the one in the main checkout. The file must be a regular file, not a symlink. Commit it with the project.

## Task contracts

Contracts are JSON files you create with `nexo project contract` and then edit. Their format and path rules are in the [CLI reference](cli.md#contract-format).

## Limits

| Limit | Value |
|---|---|
| Vault lock wait | 10 seconds, then exit code 3 |
| Context pack | 32 KiB per included file |
| Front matter read for indexes | first 16 KiB of each note |
| Note file name (slug) | 100 characters |
| Template ZIP extraction | 2000 files, 20 MiB uncompressed |
| Privacy scan | files up to 10 MiB; archives up to 5000 members and 50 MiB, nested two levels |
| Rollback history | the 10 newest updates and resolutions, and the 10 newest changes of the other kinds together |
