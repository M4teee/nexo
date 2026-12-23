# Nexo installation standard

This is the single source of truth for installing Nexo. Every installation method — a person at a terminal, or an AI coding agent following [`AGENTS.md`](../../AGENTS.md) — goes through the same executable workflow, `./install.sh` (`.\install.cmd` on Windows), and the same stages, outcomes and completion criteria described here. The guides ([fresh install](fresh-install.md), [existing vault](existing-vault.md), [upgrade and recovery](upgrade-and-recovery.md), [agents](agents.md)) only explain this standard for one situation; when they disagree with this file, this file wins.

The usual way to install is to ask an AI agent, which follows the [conversational setup protocol](protocol.md) and runs `./install.sh` for you after you approve its plan; the commands below are what it runs, and you can run them yourself too.

## Entry point

```sh
git clone https://github.com/M4teee/nexo.git
cd nexo
./install.sh --check --vault ~/Documents/Nexo      # plan only: detects, checks prerequisites, writes nothing
./install.sh --vault ~/Documents/Nexo               # install or upgrade everything; asks once; safe to rerun
```

```powershell
# Windows, in PowerShell (in CMD write %USERPROFILE% instead of $HOME)
git clone https://github.com/M4teee/nexo.git
cd nexo
.\install.cmd --check --vault "$HOME\Documents\Nexo"
.\install.cmd --vault "$HOME\Documents\Nexo"
```

`install.cmd` takes the same options and gives the same report; everywhere below, read it for `./install.sh` on Windows. It looks for Python with `py`, `python` and `python3`, never downloads one, and needs neither administrator rights nor a change of the execution policy. `install.sh` also works there in Git Bash.

`install.sh` is a POSIX bootstrap: it finds Python 3.11 or newer (on `PATH`, `/opt/homebrew/bin`, `/usr/local/bin`) and runs `scripts/install.py` with it. It needs nothing else to start. If Python is missing it stops and prints the command to install it for the current OS; it never installs Python itself.

| Option | Meaning |
|---|---|
| `--vault PATH` | the vault to create, upgrade or adopt (asked interactively when omitted; required with `--yes` or without a terminal) |
| `--check` | run stages 1–2 and print what every later stage would do; writes nothing |
| `--adopt` | explicit approval to manage an existing, non-Nexo folder as a vault (its notes are never modified) |
| `--no-update` | do not apply the template update to an existing Nexo vault (only plan it) |
| `--no-enable` | copy plugins and snippet but do not enable them in Obsidian's settings files |
| `--no-cli` | use this checkout's `src/` instead of installing the CLI (development and tests) |
| `--reinstall` | reinstall the CLI even when the installed version matches |
| `--open` | open the vault in Obsidian when the installation succeeds |
| `--yes`, `-y` | do not ask for confirmation. In a terminal the installer asks once before its first change; without one (an agent, a script) it changes nothing unless `--yes` says that the user approved the plan |
| `--json` | print one machine-readable report instead of the text report |
| `--catalog` | list the package catalog and detected agents; writes nothing |
| `--status` | show installed packages, skill integrity, agent links and verification problems; writes nothing |
| `--packages IDS` | comma-separated package ids to add, or `recommended` (defaults to `recommended` on first install, keeps installed set on rerun) |
| `--remove IDS` | comma-separated optional package ids to remove (never deletes vault files) |
| `--work-folder FOLDER` | vault-relative folder for the project workspace when the `work` package is selected (default `20-Projects/Workspace` on standard vaults; required on adopted vaults, otherwise a manual step) |
| `--calendar-folder FOLDER` | vault-relative folder for the study calendar when the `calendar` package is selected (default `25-Courses/Calendar` on standard vaults; required on adopted vaults, otherwise a manual step) |
| `--degree-folder FOLDER` | vault-relative folder for the degree roadmap when the `degree` package is selected (default `25-Courses/Degree` on standard vaults; required on adopted vaults, otherwise a manual step) |
| `--discovery-folder FOLDER` | vault-relative folder for the discovery inbox when the `discovery` package is selected (default `60-Discovery` on standard vaults; required on adopted vaults, otherwise a manual step) |
| `--agents IDS` | comma-separated agent ids that receive skill links (default: every detected verified agent) |
| `--config-dir DIR` | Obsidian configuration folder inside the vault (default `.obsidian`) |
| `--restore [NAME]`, `--list-backups`, `--uninstall` | plugin backups and removal (see [upgrade and recovery](upgrade-and-recovery.md)) |
| `--dev` | contributor environment: `.venv`, editable install, both plugin builds, tests and the privacy scan |

Environment overrides (used by the tests): `NEXO_HOME` (default `~/.local/share/nexo`), `NEXO_BIN_DIR` (default `~/.local/bin`), `CODEX_HOME`, `NEXO_CONFIG`, `XDG_CONFIG_HOME`, `NEXO_BACKUP_DIR`, `NEXO_OBSIDIAN_CONFIG`, `NEXO_OBSIDIAN_RUNNING` (`0`/`1`). On Windows `~` is `%USERPROFILE%`: the folders are the same as on the other systems.

## Components

| Component | Required | Installed by stage | Where |
|---|---|---|---|
| Python 3.11+ | yes | 2 (checked, never installed) | system |
| Nexo CLI (`nexo`) | yes | 3 | `$NEXO_HOME/venv`, launcher `$NEXO_BIN_DIR/nexo` (`nexo.exe` on Windows) |
| Vault: structure, `00-System` templates and indexes, `AGENTS.md`, `.nexo/` state | yes | 4–5 | the vault |
| Nexo Navigator plugin | recommended (package `obsidian`) | 6 | `<vault>/.obsidian/plugins/nexo-navigator/` |
| Nexo City plugin (the 3D city of the vault) | optional (package `city`); in standard vaults its files come with the template, turned off | 6, checked in 8 | `<vault>/.obsidian/plugins/nexo-city/` |
| Nexo CSS snippet (aesthetic) | recommended (package `obsidian`) | 7 | `<vault>/.obsidian/snippets/nexo.css` |
| User configuration | yes | 9 | `$XDG_CONFIG_HOME/nexo/config.toml` (default `~/.config/nexo/`) |
| Obsidian (the app) | recommended | 6 (detected; manual install) | system |
| Git | optional (project commands) | 2 (detected) | system |
| JavaScript runtime (`jsc` on macOS, or `node`) | optional (City check outside Obsidian) | 8 (detected) | system |
| Vault extension and scheduled automation | optional, personal | not installed | see [extensions](../guides/extensions.md) |

A required component that is missing or fails its check makes the installation **incomplete** (exit code 1), never "done".

## Stages

Every stage is idempotent: it inspects the current state first and only acts on the difference. A rerun after a failure or an interruption therefore resumes where the previous run stopped. Each stage ends as `ok`, `skipped` (not applicable), `manual` (needs a human action, listed in the report) or `failed`.

1. **Detect.** OS (`darwin`, `linux`, `win32`), architecture, Python. Any other system stops here (see [platforms](#platforms)).
2. **Prerequisites.** Python ≥ 3.11 (required); Git, Obsidian and a JavaScript runtime (optional; their absence is reported).
3. **CLI.** Create or reuse the virtual environment in `$NEXO_HOME/venv` (one left half made by an interruption is created again) and `pip install` a clean copy of this checkout into it (pip may download `setuptools`, the only network access). Skipped when the installed `nexo --version` matches and the checkout's package sources are the ones installed (a SHA-256 recorded in `$NEXO_HOME/cli-source.sha256`), so an update that keeps the version still reinstalls. Write the launcher `$NEXO_BIN_DIR/nexo`, marked as managed by the installer; a symbolic link to `$NEXO_HOME/venv/bin/nexo` is accepted as it is, and any other existing launcher is never overwritten (`manual`). On Windows the launcher is a copy of the program that `pip` made in the environment, recognised by the SHA-256 kept in `$NEXO_HOME/launcher.sha256`. If the bin directory is not on `PATH`, the report says which line to add to the shell profile (on Windows, which PowerShell command to run); the installer never edits shell files or `PATH`.
4. **Vault.**
   - path missing or empty, or a creation that was interrupted → `nexo init` creates a standard vault;
   - path with `.nexo/config.toml` → existing Nexo vault: `nexo vault validate`, then `nexo vault update --apply` (files the user edited are never overwritten: the new version is left beside them as `<name>.nexo-new`, a conflict listed as a manual action);
   - any other non-empty folder → refused unless `--adopt` is given; with it, `nexo vault adopt` writes only `.nexo/`;
   - refused always: a file, `/` or the root of a drive, the home directory itself, a vault root that is a symbolic link or a junction, a path inside the Nexo checkout.
5. **Templates, instructions and skills.** Standard vaults verify their template files (`00-System/`, `AGENTS.md`, `Home.md`) against the manifest; adopted vaults keep their own structure. For both layouts, this stage also plans (`--check`) or applies (`nexo packages apply`) the selected packages: copies skills into `$NEXO_HOME/skills/` and links them (symbolic links; on Windows, directory junctions) into each selected agent's skills folder without overwriting user skills or modified files (conflicts are kept and reported), and removes skills that an earlier version installed and Nexo no longer ships, unless the user edited them. When the `discovery` package is selected it then runs `nexo discover init` (default `60-Discovery/` on standard vaults, `--discovery-folder` on adopted ones; an adopted vault without one keeps its existing setup or gets a manual step). `--check` plans the same thing, and an unusable `--discovery-folder` (outside the vault, or a second inbox) fails the stage. Existing inbox files are never changed. The `degree` package works the same way with `nexo degree init` (`25-Courses/Degree/`, `--degree-folder`); existing plans and academic records are never changed, on reinstall, upgrade or removal. The `calendar` package works the same way with `nexo calendar init` (`25-Courses/Calendar/`, `--calendar-folder`); the calendar's inputs, plan versions and study log are never changed by the installer. The `work` package works the same way with `nexo work init` (`20-Projects/Workspace/`, `--work-folder`); existing projects, runs and their history are never changed by the installer.
6. **Obsidian integration.** Skipped when the `obsidian` package is not selected. Detects the app (missing → manual action, download from <https://obsidian.md>; never downloaded by the installer). Plugins: standard vaults carry them in the template (verified byte for byte; deselected plugins get a manual disable step instead of deleting files); adopted vaults get only the selected plugins through `nexo obsidian install`. Plugins are listed in `community-plugins.json` only while Obsidian is closed, because a running Obsidian rewrites that file; otherwise enabling them is a manual action. When this run replaced the files of a plugin (stage 4 or 6) while Obsidian is open, the report asks for a reload (*Reload app without saving*), because Obsidian keeps running the code it loaded; new features such as the study calendar tab appear only after it.
7. **Aesthetic.** Skipped when the `obsidian` package is not selected. The `nexo.css` snippet is installed and listed in `appearance.json` (`enabledCssSnippets`), under the same rule as plugins. Themes are never changed.
8. **City.** Skipped when the `city` (or `obsidian`) package is not selected. `city/tools/preview.py` takes a read-only snapshot of the vault and runs the real City engine on it, reporting islands and buildings. Without a JavaScript runtime the check is `skipped`: the city is still generated inside Obsidian.
9. **Configuration.** Create the user configuration with `vault = "<path>"` if it does not exist. An existing file is never rewritten; if it names another vault, the report says so.
10. **Validation.** `nexo --version`, `nexo doctor`, `nexo vault validate`, `nexo vault audit`, `nexo packages verify`, and (when `obsidian` is selected) plugin and snippet hashes against the package and enable state. A calendar, project or degree file that cannot be read is a manual action, not a failed installation.
11. **State.** `$NEXO_HOME/install-state.json` (stages, versions, vault, `source`, `packages`), `$NEXO_HOME/packages.json` and `$NEXO_HOME/last-install-report.json`. They live outside the vault and the repository.
12. **Report.** What was installed, what was configured, every manual action, and how to undo.

## Data safety rules

- Notes, attachments and every file Nexo did not install are never modified, renamed or deleted. City discovery and rendering are read-only.
- Nothing in an existing vault is overwritten without a decision: Nexo-managed files follow the three-way update (conflicts become `.nexo-new`), adoption needs `--adopt`.
- Before changing a plugin folder, `community-plugins.json` or `appearance.json`, the installer copies them to a backup folder outside the vault (`~/Library/Application Support/Nexo/obsidian-plugin-backups/` on macOS, `$XDG_DATA_HOME/nexo/obsidian-plugin-backups/`, by default in `~/.local/share`, on Linux and Windows). Vault changes made through `nexo` are journaled transactions that roll back on failure.
- Other Obsidian plugins, their `data.json`, themes and settings are never touched. The City and Navigator keep their own settings in their `data.json`, which updates preserve.
- No code is downloaded and run except `pip` installing this checkout. Vault extensions are never executed by the installer.
- Logs and reports stay on the machine; nothing is uploaded.

## Completion criteria

An installation is complete when the report shows no `failed` stage and:

1. `nexo --version` matches the checkout and `nexo doctor` is `ok`;
2. `nexo vault validate <vault>` succeeds;
3. when the `obsidian` package is selected: the selected plugins and the snippet are present with the packaged bytes;
4. when the `obsidian` package is selected: they are enabled, or their enabling is listed as a manual action;
5. when the `city` package is selected: the City check is `ok` or `skipped` for lack of a JavaScript runtime.

Manual actions do not make an installation incomplete, but they must be reported to the user word for word.

## Recovery

| Situation | Action |
|---|---|
| Any failure or interruption | fix the cause shown in the report, run the same command again |
| `Recovery stopped` / lock held | `nexo vault recover <vault>`, then rerun |
| Unwanted template update or other change | `nexo vault rollback <vault>` (lists), then with the transaction |
| Plugin update broke something | `./install.sh --vault <vault> --restore` |
| Remove the plugins | `./install.sh --vault <vault> --uninstall` |
| Remove the CLI | delete `$NEXO_HOME/venv` and the launcher; the vault keeps working as plain Markdown |

Details: [upgrade and recovery](upgrade-and-recovery.md), [troubleshooting](../troubleshooting.md).

## Platforms

| Platform | Status |
|---|---|
| macOS (Apple silicon and Intel) | supported, tested |
| Linux | supported by design (same POSIX code paths, CI runs the test suite on Ubuntu); the full installer has not been run on a physical Linux desktop with Obsidian |
| Windows 11 | experimental: CI runs the test suite and a real installation on it; the checks by hand with Obsidian are pending ([platforms](../platforms.md)) |
