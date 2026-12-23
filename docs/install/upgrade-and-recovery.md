# Upgrade and recovery

Every stage of `./install.sh` (`.\install.cmd` on Windows) is idempotent: it checks what is already in place and applies only what changed. Upgrading, resuming after a failure, and rolling back all follow [the installation standard](standard.md).

In practice you ask your agent to update or repair Nexo; it reruns the installer, explains any failure and uses only the recovery paths below.

## Upgrading Nexo

Quit Obsidian first if you want plugin and snippet changes enabled automatically, then pull the repository and rerun the installer:

```sh
cd /path/to/nexo
git pull
./install.sh --vault ~/Documents/Nexo
```

```powershell
# Windows (PowerShell)
cd path\to\nexo
git pull
.\install.cmd --vault "$HOME\Documents\Nexo"
```

What happens on a rerun:

- **CLI:** reinstalled in `$NEXO_HOME/venv` when the checkout version differs from the installed `nexo --version`, or when the checkout's package sources changed at the same version (a SHA-256 kept in `$NEXO_HOME/cli-source.sha256`); pass `--reinstall` to force it.
- **Standard vault:** validated and updated with `nexo vault update --apply` (pass `--no-update` to plan without applying). Edits you made to managed files are preserved as `.nexo-new` conflicts rather than overwritten.
- **Adopted vault:** plugins and `nexo.css` are updated via `nexo obsidian install` after backing up the previous copies outside the vault. Your notes, folders, and plugin `data.json` files are preserved.
- **User configuration:** an existing `~/.config/nexo/config.toml` (`%USERPROFILE%\.config\nexo\config.toml` on Windows) is never rewritten.

After upgrading plugins while Obsidian is running (or after reopening), reload Obsidian (*Command palette › Reload app without saving*) so it loads the new plugin code.

## Partial failure and resuming

If any stage fails or is interrupted (Ctrl-C, missing prerequisite, Obsidian lock, network hiccup during `pip`):

1. Read the report printed at the end (also saved to `~/.local/share/nexo/last-install-report.json`, alongside stage state in `~/.local/share/nexo/install-state.json`; on Windows `~` is `%USERPROFILE%`).
2. Fix the reported cause.
3. Run the **exact same installer command** (`./install.sh` or `.\install.cmd`) again.

Stages that already succeeded verify their state and pass; the installer picks up where the previous run stopped.

## Vault transaction recovery (`nexo vault recover`)

Every command that writes to the vault (`init`, `update`, `degree`, `calendar`, `work`, `discover`, `obsidian install`…) does it as a locked, journaled transaction. If a command crashed or was killed mid-write:

```sh
nexo vault recover ~/Documents/Nexo
```

- Ordinary interrupted transactions roll back automatically to their pre-transaction state.
- On Windows, if another program holds a file open, Nexo retries for a few seconds, then stops and rolls back; close the program and repeat. If the rollback itself was blocked by an open file, close the program and run `nexo vault recover`.
- If `recover` stops with exit code 4 (for example, another program modified a file Nexo had just written), it preserves both copies and prints the exact path inside `.nexo/transactions/<id>/`. Inspect it, copy what you need, run `nexo vault recover ~/Documents/Nexo --accept-conflicts`, and then `nexo vault audit ~/Documents/Nexo`.

See [Troubleshooting: Recovery stopped](../troubleshooting.md#recovery-stopped-exit-code-4).

## Rolling back a template update (`nexo vault rollback`)

Nexo keeps the previous files of the ten newest updates and resolutions. To undo an unwanted update (without an id, the command lists what can be undone):

```sh
nexo vault rollback ~/Documents/Nexo <transaction-id>
```

Rollback refuses to overwrite files you edited after the transaction, and expects newest transactions to be rolled back first. See [Managed updates](../how-to/updates.md).

## Plugin backups, restore, and uninstall

Before replacing or removing plugins, `community-plugins.json`, or `appearance.json`, `./install.sh` (`.\install.cmd` on Windows) copies the previous state to a backup directory outside the vault (`~/Library/Application Support/Nexo/obsidian-plugin-backups/` on macOS; `$XDG_DATA_HOME/nexo/obsidian-plugin-backups/` on Linux; `%USERPROFILE%\.local\share\nexo\obsidian-plugin-backups\` on Windows). On Windows, pass the same `--list-backups`, `--restore`, and `--uninstall` options to `.\install.cmd`.

```sh
# List available backups for a vault (newest first, with timestamp, reason, and version)
./install.sh --vault ~/Documents/Nexo --list-backups

# Restore the latest backup (the current files are backed up first)
./install.sh --vault ~/Documents/Nexo --restore

# Restore a specific backup by name
./install.sh --vault ~/Documents/Nexo --restore <backup-name>

# Uninstall Nexo's plugins and snippet from a vault (quit Obsidian first)
./install.sh --vault ~/Documents/Nexo --uninstall
```

Reload Obsidian after restoring. `--uninstall` backs up the plugin folders first, removes them, and takes them out of `community-plugins.json` and `appearance.json` (when Obsidian is closed). It never touches your notes or other plugins.

## Uninstall everything

Quit Obsidian, and run this from the clone. It removes the plugins, the skills, the command, its state and its configuration; your vault stays as it is:

```sh
NEXO_HOME="${NEXO_HOME:-$HOME/.local/share/nexo}"
./install.sh --vault ~/Documents/Nexo --uninstall            # plugins and snippet; repeat for each vault
nexo orchestrate enable --disable --yes                      # the block in your agents' instructions, if you enabled it
find ~/.claude/skills "${CODEX_HOME:-$HOME/.codex}/skills" -type l -lname "$NEXO_HOME/skills/*" -exec rm {} +
rm -rf "$NEXO_HOME"                                          # on Linux, this includes the plugin backups
rm -f "${NEXO_BIN_DIR:-$HOME/.local/bin}/nexo"
rm -rf "${XDG_CONFIG_HOME:-$HOME/.config}/nexo"              # which vault you use, and your orchestration profile
```

On Windows (PowerShell), quit Obsidian first and run from the clone:

```powershell
.\install.cmd --vault "$HOME\Documents\Nexo" --uninstall
nexo orchestrate enable --disable --yes
Remove-Item -Recurse -Force "$HOME\.local\share\nexo\venv"
Remove-Item -Force "$HOME\.local\bin\nexo.exe"
```

To uninstall only the CLI on Windows, deleting `%USERPROFILE%\.local\share\nexo\venv` and `%USERPROFILE%\.local\bin\nexo.exe` is enough. To remove everything, also remove Nexo's skill junctions under `~/.claude/skills` and `~/.codex/skills`, `%USERPROFILE%\.local\share\nexo`, and `%USERPROFILE%\.config\nexo`.

A vault is a plain folder of Markdown and JSON files and needs nothing from Nexo to be read. Delete `<vault>/.nexo/` if you do not plan to manage it with Nexo again: it holds the state and the last undo copies, not your notes.
