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

## Common problems

### `command not found: nexo`

The launcher is inside the virtual environment you installed into. Activate it (`. .venv/bin/activate`) or link `.venv/bin/nexo` into a directory on your `PATH`; see [Installation](installation.md#use-nexo-outside-the-virtual-environment).

### `Nexo requires a POSIX platform (Linux or macOS).`

Windows is not supported. Use Linux or macOS.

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

### `Reference notes require --source for traceability.`

Add `--source "https://…"` or a citation.

### An update ends with exit code 1

There are conflicts. For each `<file>.nexo-new`, merge what you want into your file, then run `nexo vault resolve <vault> <file>` (or `--take-upstream`). See [Managed updates](how-to/updates.md).

### `Vault was created by Nexo X; this is Y. Downgrades are not supported.`

The vault was updated by a newer Nexo. Install that version (or newer) again.

### `Only a committed update can be rolled back.` / `File changed after the transaction; refusing rollback: …`

Rollback works only for `update` and `resolve` transactions whose files are unchanged. Roll back the newest transaction first. If you edited the files since, restore from Git or a backup instead.

### `Transaction … is no longer revertible: its before-images were pruned`

Only the 10 most recent updates can be rolled back. Use Git or a backup.

### Recovery stopped (exit code 4)

Nexo found an interrupted transaction it could not undo without risking someone else's data:

- *"A concurrent replacement was preserved"*: another program replaced a file Nexo had just written. Your previous version is back in place; the other program's version is in `.nexo/transactions/<id>/restore/<slot>/displaced`. Copy what you need, then delete `.nexo/transactions/<id>/`.
- *"Prepared transaction requires manual inspection"*: Nexo stopped after recording a transaction and before touching any vault file. Delete `.nexo/transactions/<id>/`.

Run `nexo vault audit` afterwards.

### `nexo run`: `No user configuration at …`

Create `$HOME/.config/nexo/config.toml` with `vault = "/path/to/vault"`, or point `NEXO_CONFIG` at a file. See [Configuration](reference/configuration.md#user-configuration).

### `nexo run`: `The configured vault declares no extension in .nexo/config.toml.`

Add `extension = "path/to/file.py"` to the vault's `.nexo/config.toml` (the vault must be adopted, `layout = "custom"`), or adopt it with `--extension`.

### `Not inside a Git working tree: …`

Project commands need a Git checkout. Run them inside one or pass `--path`.

### `Existing skill differs; refusing to overwrite: …`

`nexo agent install` found a skill file that you or an older Nexo changed. Compare it with the packaged version, remove or rename your copy if you want the new one, and run the command again.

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
No. It protects against interrupted writes and lets you undo updates. See [Backup and recovery](guides/backup-and-recovery.md).

**Is the 3D city part of Nexo?**
No. [Nexo City](city.md) is a separate, unpublished Obsidian plugin. The [navigator plugin](obsidian.md) is part of Nexo.

**The navigator does not appear in Obsidian.**
Obsidian starts vaults in restricted mode: open *Settings › Community plugins*, turn restricted mode off (or choose *Trust author and enable plugins* when asked) and check that *Nexo Navigator* is enabled. If it is not listed, install it with `./install.sh` from a clone (or `nexo obsidian install <vault>` in an adopted vault) and reload Obsidian. If you closed the navigator's tab, run the command *Nexo Navigator: Open the navigator*.

**`./install.sh` says Obsidian is running and did not enable the plugin.**
A running Obsidian keeps the list of enabled plugins in memory and writes it back, so the installer does not edit it then. The files are installed: enable *Nexo Navigator* in *Settings › Community plugins*, or quit Obsidian and run `./install.sh` again.

**The navigator looks wrong after an update, or I want the previous version back.**
Reload Obsidian first (Command palette › *Reload app without saving*). To go back, run `./install.sh --restore`: it puts back the plugin folder saved before the last change, after saving the current one. `./install.sh --list-backups` shows what is available. See [Update, back up, uninstall](obsidian.md#update-back-up-uninstall).

**`./install.sh` cannot find my vault, or finds several.**
It reads the list of vaults Obsidian has opened on this computer. Open the vault once in Obsidian, or pass it explicitly: `./install.sh --vault /path/to/vault`. When it runs without a terminal (a script, CI), add `--yes` to accept the only vault it found.

**`nexo obsidian install` says the vault uses the standard layout.**
In a vault created by `nexo init` the plugin is a managed template file: `nexo vault update` installs and updates it. The message appears when a plugin file there was edited or removed from `community-plugins.json`; resolve it like any update conflict ([Managed updates](how-to/updates.md)).

**Does `nexo project` change my repository?**
Only when you ask it to create a file: a profile (`init`), a decision record, or agent instructions. It never writes locks or journals into a repository, and the repository works without Nexo.
