# Upgrade and recovery

Every stage of `./install.sh` is idempotent: it checks what is already in place and applies only what changed. Upgrading, resuming after a failure, and rolling back all follow [the installation standard](standard.md).

## Upgrading Nexo

Quit Obsidian first if you want plugin and snippet changes enabled automatically, then pull the repository and rerun the installer:

```sh
cd /path/to/nexo
git pull
./install.sh --vault ~/Documents/Nexo
```

What happens on a rerun:

- **CLI:** upgraded in `$NEXO_HOME/venv` only when the checkout version differs from the installed `nexo --version` (pass `--reinstall` to force a reinstall at the same version).
- **Standard vault:** validated and updated with `nexo vault update --apply` (pass `--no-update` to plan without applying). Edits you made to managed files are preserved as `.nexo-new` conflicts rather than overwritten.
- **Adopted vault:** plugins and `nexo.css` are updated via `nexo obsidian install` after backing up the previous copies outside the vault. Your notes, folders, and plugin `data.json` files are preserved.
- **User configuration:** an existing `~/.config/nexo/config.toml` is never rewritten.

After upgrading plugins while Obsidian is running (or after reopening), reload Obsidian (*Command palette › Reload app without saving*) so it loads the new plugin code.

## Partial failure and resuming

If any stage fails or is interrupted (Ctrl-C, missing prerequisite, Obsidian lock, network hiccup during `pip`):

1. Read the report printed at the end (also saved to `~/.local/share/nexo/last-install-report.json`, alongside stage state in `~/.local/share/nexo/install-state.json`).
2. Fix the reported cause.
3. Run the **exact same `./install.sh` command** again.

Stages that already succeeded verify their state and pass; the installer picks up where the previous run stopped.

## Vault transaction recovery (`nexo vault recover`)

Multi-file vault operations (`init`, `index`, `update`, `resolve`, `migrate`, `rollback`, `obsidian install`) run as locked, journaled transactions. If a command crashed or was killed mid-write:

```sh
nexo vault recover ~/Documents/Nexo
```

- Ordinary interrupted transactions roll back automatically to their pre-transaction state.
- If `recover` stops with exit code 4 (for example, another program modified a file Nexo had just written), it preserves both copies and prints the exact path inside `.nexo/transactions/<id>/`. Inspect it, copy what you need, remove that transaction folder, and run `nexo vault audit ~/Documents/Nexo`.

See [Troubleshooting: Recovery stopped](../troubleshooting.md#recovery-stopped-exit-code-4).

## Rolling back a template update (`nexo vault rollback`)

Nexo retains before-images for the ten most recent committed `update` and `resolve` transactions. To undo an unwanted update:

```sh
nexo vault rollback ~/Documents/Nexo <transaction-id>
```

Rollback refuses to overwrite files you edited after the transaction, and expects newest transactions to be rolled back first. See [Managed updates](../how-to/updates.md).

## Plugin backups, restore, and uninstall

Before replacing or removing plugins, `community-plugins.json`, or `appearance.json`, `./install.sh` copies the previous state to a backup directory outside the vault (`~/Library/Application Support/Nexo/obsidian-plugin-backups/` on macOS; `$XDG_DATA_HOME/nexo/obsidian-plugin-backups/` on Linux).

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

## Removing the CLI

To remove the `nexo` CLI completely:

```sh
rm -rf "${NEXO_HOME:-$HOME/.local/share/nexo}/venv"
rm -f "${NEXO_BIN_DIR:-$HOME/.local/bin}/nexo"
```

Optionally remove the installer state and user configuration as well:

```sh
rm -f "${NEXO_HOME:-$HOME/.local/share/nexo}/install-state.json" \
      "${NEXO_HOME:-$HOME/.local/share/nexo}/last-install-report.json"
rm -f "${XDG_CONFIG_HOME:-$HOME/.config}/nexo/config.toml"
```

Removing the CLI does not touch any vault. Every vault remains a plain folder of Markdown files; delete `<vault>/.nexo/` if you no longer plan to manage it with Nexo.
