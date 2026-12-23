# Troubleshooting and FAQ

Start with the exit code. Every command uses the same ones:

| Code | Meaning | First thing to do |
|---|---|---|
| 0 | Success | — |
| 1 | The command ran and found problems (audit errors, privacy findings, scope violations, update conflicts, unsupported runtime) | Read the findings in the output |
| 2 | Invalid arguments or input, or a path that is not what the command needs | Read the message; check paths and configuration |
| 3 | Conflict: Nexo refused to overwrite something, or another Nexo process holds the lock | Nothing was changed; see below |
| 4 | An interrupted transaction needs attention | See [Recovery stopped](#recovery-stopped-exit-code-4) |

With `--json`, errors are also a JSON object: `{"error": "…", "exit_code": 2, "ok": false}`.

## Installation

These cover the most common issues reported by `./install.sh` (`.\install.cmd` on Windows; see the [installation standard](install/standard.md) and [Upgrade and recovery](install/upgrade-and-recovery.md)):

### Python 3.11+ not found

`install.sh` searches `PATH`, `/opt/homebrew/bin`, and `/usr/local/bin` for Python 3.11 or newer; `install.cmd` searches the Windows Python launcher (`py`) and `PATH`. The installer never installs Python itself. Install Python using the command printed by the installer (for example `brew install python@3.13` on macOS, your distribution's package manager on Linux, or `winget install Python.Python.3.13` / <https://www.python.org/downloads/windows/> on Windows), then rerun `./install.sh` (`.\install.cmd` on Windows).

### Launcher (`nexo`) not on `PATH`

Stage 3 writes the launcher to `~/.local/bin/nexo` (`$NEXO_BIN_DIR/nexo`, or `%USERPROFILE%\.local\bin\nexo.exe` on Windows), and the installer never edits your shell startup files or Windows `PATH` itself. On macOS/Linux, add the directory to your `PATH` (for example `export PATH="$HOME/.local/bin:$PATH"` in `~/.zshrc` or `~/.bashrc`) and reload your shell. On Windows, run the exact PowerShell command printed by the report to add `%USERPROFILE%\.local\bin` to your user `PATH`, then open a new terminal and reopen your agent and Obsidian. Verify with `nexo --version`.

### Existing launcher not managed by Nexo

If `~/.local/bin/nexo` (`%USERPROFILE%\.local\bin\nexo.exe` on Windows) already exists without the installer's managed marker, stage 3 refuses to overwrite it and reports a `manual` action. Inspect the existing file; if you no longer need it, remove or rename it, or set `NEXO_BIN_DIR` to another directory on `PATH`, then rerun the installer.

### Folder refused (`--adopt` required, or disallowed path)

Stage 4 refuses any non-empty directory that does not contain `.nexo/config.toml` unless you explicitly pass `--adopt` (see [Existing vault](install/existing-vault.md)). Certain paths are **always** refused: a regular file, `/`, your home directory itself, a symlinked vault root, and any path inside the Nexo checkout. On Windows, vaults must also be on a local NTFS or ReFS disk (folders synced by OneDrive work; FAT32/exFAT drives, network shares, and cloud drives mounted as a FAT32 drive letter such as Google Drive are not supported). Choose a different path or confirm adoption with `--adopt`.

### Obsidian is running (plugins or snippet not enabled)

A running Obsidian keeps `community-plugins.json` and `appearance.json` in memory and overwrites them on disk, so the installer copies the plugins and `nexo.css` without editing those JSON files and reports enabling them as a `manual` action. Either enable **Nexo Navigator**, **Nexo City** (*Settings › Community plugins*), and **nexo** (*Settings › Appearance › CSS snippets*) inside Obsidian, or quit Obsidian and rerun `./install.sh` (`.\install.cmd` on Windows).

### City check skipped (no `jsc` or `node`)

Stage 8 runs `city/tools/preview.py` using macOS JavaScriptCore (`/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc`) or `node`. On Linux and Windows without Node.js (`node`), stage 8 ends as `skipped`. This is not an error: Nexo City still runs normally inside Obsidian's desktop runtime.

### City check failed

Stage 8 reported an error from `city/tools/preview.py`. Run it directly to inspect the details:

```sh
python3 city/tools/preview.py ~/Documents/Nexo
```

```powershell
# Windows (PowerShell)
py city\tools\preview.py "$HOME\Documents\Nexo"
```

If you configured a custom profile in `<vault>/.obsidian/plugins/nexo-city/data.json`, verify that it is valid JSON matching the keys in [Customizing the city](city.md#customizing-the-city).

### Windows: WSL vs native Windows

WSL counts as Linux. If Obsidian runs in Windows, install Nexo natively in Windows with `.\install.cmd` rather than inside WSL (see [Platforms](platforms.md)).

### `pip` / `setuptools` download needs network

Nexo itself makes no network calls at runtime, but stage 3 runs `pip install` on the local checkout inside `$NEXO_HOME/venv`, which may need network access the first time to fetch build backend tooling (`setuptools`). Connect to the network and rerun `./install.sh` (`.\install.cmd` on Windows), or pass `--no-cli` during offline development/testing to run directly from `src/`.

## Common problems

### `command not found: nexo` (or `'nexo' is not recognized`)

The installer places the launcher in `~/.local/bin/nexo` (`%USERPROFILE%\.local\bin\nexo.exe` on Windows). Add that directory to your `PATH` (see [Fresh install](install/fresh-install.md#3-read-the-report)), then open a new terminal (and reopen your agent and Obsidian on Windows). If you installed manually into a project virtual environment instead, activate it (`. .venv/bin/activate` on macOS/Linux, `.venv\Scripts\Activate.ps1` in PowerShell, `.venv\Scripts\activate.bat` in CMD).

### Windows: a file is open in another program

Windows refuses to replace a file that another program holds open. Nexo retries for a few seconds, then stops and rolls back. Close the program holding the file (such as Obsidian or an editor) and repeat the command. If the rollback itself was blocked by an open file, close the program and run `nexo vault recover <vault>`.

### Windows: paths longer than 260 characters

Above 260 characters, Windows needs "Enable Win32 long paths" enabled in the system configuration. `nexo doctor` reports `long_paths`. Keeping your vault in a short path avoids this limit.

### Windows PowerShell 5.1 rejects inline JSON arguments

Windows PowerShell 5.1 drops double quotes inside command arguments, so inline JSON such as `nexo calendar change '{...}'` fails there. Write the changes as a JSON list in a file and run `nexo calendar batch FILE`, `nexo degree batch FILE`, or `nexo work batch FILE` instead (files saved by PowerShell as UTF-16 or with a BOM are accepted). PowerShell 7.3+ and Git Bash take the inline form.

### `Destination is not empty; refusing to adopt or overwrite existing files.`

`nexo init` only creates vaults in new or empty directories. For a folder that already has notes, use `nexo vault adopt` instead.

### `Not an initialized Nexo directory: …` or `Path does not exist: .nexo/config.toml`

The path is not a Nexo vault. Check the path, or run `nexo init` (empty folder) or `nexo vault adopt` (existing notes).

### `` `nexo vault note` needs the standard Nexo layout; this vault uses layout = "custom". ``

Adopted vaults keep their own folders, so the template commands `note` and `index` do not apply. Write notes in Obsidian, or add a command for your layout as an [extension](guides/extensions.md).

### `Another Nexo process holds the lock for …; retry later.`

Another Nexo command is writing to the vault. Nexo waits up to 10 seconds before giving up. Run the command again when the other one has finished. The lock is released automatically if a process dies; never delete `.nexo/lock` while a Nexo command is running.

### `File changed after planning; refusing to write: …`

Another program (Obsidian, a sync client, an editor) changed a file while Nexo was planning or applying an update. Nothing was overwritten. Run the command again.

### `Target already exists: …`

`vault note`, `project decision` and `project wrapup` never overwrite. Choose another title, or edit the existing file.

### `nexo project docs check` reports a file that is fine

Nothing declares that it is public. Add its path, or its folder, to `[docs] public` in `.nexo-project.toml`. For a name such as `roadmap.md` a folder is not enough: name the file ([why](project-documentation.md#who-a-document-is-for)).

### `nexo privacy scan` reports `private_document`

A Markdown file with `audience: private`, the mark of the notes of a private notebook, is among what Git would publish. Take it back to the vault. If it was written for the public, remove that property.

### `Reference notes require --source for traceability.`

Add `--source "https://…"` or a citation.

### An update ends with exit code 1

There are conflicts. For each `<file>.nexo-new`, merge what you want into your file, then run `nexo vault resolve <vault> <file>` (or `--take-upstream`). See [Managed updates](how-to/updates.md).

### `Vault was created by Nexo X; this is Y. Downgrades are not supported.`

The vault was updated by a newer Nexo. Install that version (or newer) again.

### `Only a finished change that was not undone already can be rolled back` / `File changed after the transaction; refusing rollback: …`

Rollback works while the files of the change are as Nexo left them. `nexo vault rollback <vault>` lists what can be undone: undo the newest change of a file first. The list names the files that changed since. If you edited them, restore from Git or a backup instead. Notes that Nexo writes for you to read (`Agenda.md`, the degree roadmap, a project's overview) do not count: if you edited one, it stays as you left it and the change is undone.

### `Transaction … is no longer revertible: its before-images were pruned`

Nexo keeps the copies of the 10 newest updates and of the 10 newest changes of other kinds. Use Git or a backup.

### Recovery stopped (exit code 4)

Nexo found an interrupted transaction it could not undo without risking someone else's data:

- *"A concurrent replacement was preserved"*: another program (or you) changed a file Nexo had just written. The version from before the interrupted change is back in place, and the message names the file with the other version. Copy what you need from it, then run `nexo vault recover <vault> --accept-conflicts`: it closes the interrupted change and deletes nothing.

- *"Recovery stopped for preserved journals"* or *"… before-image for …"*: the record or a copy of an interrupted change is damaged, so Nexo cannot tell what to put back and changes nothing. The copies of the files from before the change are in `.nexo/transactions/<id>/backup/`; compare them with the ones in the vault, or with your own backup, and keep the right version of each. Then move that `<id>` folder out of the vault (do not delete it until you are sure) and Nexo works again.

Run `nexo vault audit` afterwards.

### `nexo run`: `No user configuration at …`

Create `$HOME/.config/nexo/config.toml` (`%USERPROFILE%\.config\nexo\config.toml` on Windows) with `vault = "/path/to/vault"` (on Windows in single quotes, which keep the backslashes: `vault = 'D:\Notes\Nexo'`), or point `NEXO_CONFIG` at a file. See [Configuration](reference/configuration.md#user-configuration).

### `nexo run`: `The configured vault declares no extension in .nexo/config.toml.`

Add `extension = "path/to/file.py"` to the vault's `.nexo/config.toml` (the vault must be adopted, `layout = "custom"`), or adopt it with `--extension`.

### `Not inside a Git working tree: …`

Project commands need a Git checkout. Run them inside one or pass `--path`.

### `Existing skill differs; refusing to overwrite: …`

`nexo agent install` found a skill file that you or an older Nexo changed. Compare it with the packaged version, remove or rename your copy if you want the new one, and run the command again.

### `internal error (…); please report it`

A defect in Nexo. Nothing is half written: changes to the vault are transactions. Run the same command with `NEXO_DEBUG=1` in front (`$env:NEXO_DEBUG = "1"; nexo ...` in PowerShell) to see the trace, remove private text from it, and open an issue.

### The privacy scan reports a false positive

Findings name a rule, not the matched text. Check the file; if the content is safe (for example a documented example token), rephrase it. To mark paths that must never be published, list them in a deny-list file and pass `--denylist`.

## FAQ

**Does Nexo send my notes anywhere?**
No. Nexo makes no network calls and calls no AI service. Agents you run yourself may, depending on the agent.

**Do I need an AI agent to use Nexo?**
No. Every command is deterministic and works on its own. Agent support is a set of plain-text instructions plus `--json` output.

**Do I need Obsidian?**
No. A vault is a folder of Markdown files. Obsidian is the recommended editor because the template uses its wiki links.

**Can I rename or move the template folders?**
Yes, they are yours. Nexo will report moved product files as deleted and will not recreate them. If you want a completely different structure, adopt the vault instead (`layout = "custom"`).

**Can I edit `AGENTS.md` or `Home.md`?**
Yes. Edits to product files are kept; future template changes arrive as `.nexo-new` copies. In `AGENTS.md`, write below the managed block and updates will merge cleanly.

**Can I use several vaults?**
Yes, every vault command takes a path. Only `nexo run` is tied to one vault: the one in your user configuration (use `NEXO_CONFIG` to switch).

**Does Nexo search my notes?**
No. Use Obsidian, `grep`/`rg`, or an extension command.

**Does Nexo back up my vault?**
No. It protects against interrupted writes and lets you undo its latest changes. See [Backup and recovery](guides/backup-and-recovery.md).

**Is the 3D city part of Nexo?**
Yes. [Nexo City](city.md) (`nexo-city`) is an optional package: its files come with the vault template, and the installer turns it on only if you choose it (`--packages city`). It is desktop only and read-only.

**The plugins or snippet do not appear in Obsidian.**
Obsidian starts new vaults in restricted mode: open *Settings › Community plugins*, turn restricted mode off (or choose *Trust author and enable plugins* when asked), and check that **Nexo Navigator** is enabled (and **Nexo City**, if you chose it). Check *Settings › Appearance › CSS snippets* for **nexo**. If they are missing, run `./install.sh --vault <path>` (`.\install.cmd --vault <path>` on Windows; add `--adopt` for an existing non-Nexo vault) or `nexo obsidian install <vault>` and reload Obsidian.

**The installer says Obsidian is running and did not enable the plugins.**
A running Obsidian keeps `community-plugins.json` and `appearance.json` in memory and rewrites them on disk, so the installer leaves them untouched and lists enabling as a manual action. Either enable what the message names in Obsidian's settings (the **nexo** snippet is under *Appearance*), or quit Obsidian and rerun the installer.

**A plugin looks wrong after an update, or I want the previous version back.**
Reload Obsidian first (Command palette › *Reload app without saving*). To go back, run `./install.sh --vault <path> --restore` (`.\install.cmd --vault <path> --restore` on Windows): it puts back the plugin folders saved before the last change, after backing up the current ones. `--list-backups` shows what is available. See [Upgrade and recovery](install/upgrade-and-recovery.md).

**The installer asks for `--vault` or refuses without a terminal.**
When run interactively without `--vault`, the installer asks for a path. With `--yes` or without a terminal (scripts, AI agents, CI), `--vault <path>` is required so the installer never guesses which vault you mean.

**`nexo obsidian install` says the vault uses the standard layout.**
In a vault created by `nexo init` the plugin is a managed template file: `nexo vault update` installs and updates it. The message appears when a plugin file there was edited or removed from `community-plugins.json`; resolve it like any update conflict ([Managed updates](how-to/updates.md)).

**Does `nexo project` change my repository?**
Only when you ask it to: it creates a profile (`init`), a public decision record (`decision --public`) or agent instructions, and `docs migrate --remove` deletes the files you name after copying them to your vault. It never writes locks or journals into a repository, and the repository works without Nexo.
