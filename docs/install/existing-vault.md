# Existing vault

Use this guide when you already have an Obsidian vault (not created by Nexo) or when you want to upgrade an existing Nexo standard vault. The authoritative rules live in [the installation standard](standard.md).

The comfortable way is to tell your agent where your vault is and ask it to adopt it; it asks for your explicit approval before adopting anything. The commands below are what it runs.

## Adopting a non-Nexo Obsidian vault

By default, `./install.sh` refuses any non-empty directory that does not contain `.nexo/config.toml`. Adoption requires your explicit approval via `--adopt`.

1. **Close Obsidian** so the installer can safely register the plugins and CSS snippet.
2. **Inspect the plan first** (writes nothing):

   ```sh
   ./install.sh --check --vault ~/Documents/MyVault --adopt
   ```

3. **Run the adoption:**

   ```sh
   ./install.sh --vault ~/Documents/MyVault --adopt
   ```

### What is written — and what is never touched

| Written | Never touched |
|---|---|
| `<vault>/.nexo/` (`config.toml` with `layout = "custom"`, empty manifest, transaction metadata) | Every existing note, folder, and attachment |
| `<vault>/.obsidian/plugins/nexo-navigator/` | Other Obsidian plugins and their `data.json` |
| `<vault>/.obsidian/plugins/nexo-city/` | Existing Obsidian themes and other CSS snippets |
| `<vault>/.obsidian/snippets/nexo.css` | Plugin settings (`data.json`) of Nexo Navigator / Nexo City on subsequent runs |
| Entries for `nexo-navigator`, `nexo-city`, and `nexo` in `community-plugins.json` and `appearance.json` **only while Obsidian is closed** | An existing `~/.config/nexo/config.toml` (never overwritten; if it names another vault, the report notes it) |
| `~/.config/nexo/config.toml` (only if it does not already exist) | Template folders (`00-System/`, `10-Inbox/`, etc.) — adopted vaults keep their own layout |

If Obsidian is running during adoption, the installer still copies both plugins and the snippet, skips editing `community-plugins.json` and `appearance.json`, and lists enabling them as manual actions in the report.

Because an adopted vault uses `layout = "custom"`, Nexo owns no note files in it: `nexo vault note` and `nexo vault index` do not apply, while `nexo vault validate`, `nexo vault audit`, `nexo obsidian install`, Nexo Navigator, and Nexo City all work on your existing folders. See [Existing vaults](../how-to/existing-vaults.md) for custom-layout details.

### Backups before any `.obsidian` change

Before modifying an existing plugin folder, `community-plugins.json`, or `appearance.json`, the installer copies the previous files to a timestamped backup directory outside the vault:

- **macOS:** `~/Library/Application Support/Nexo/obsidian-plugin-backups/`
- **Linux:** `$XDG_DATA_HOME/nexo/obsidian-plugin-backups/` (default `~/.local/share/nexo/obsidian-plugin-backups/`)

Backups never sit inside your vault, so they do not enter your sync or Git history.

### How to undo an adoption

- **Restore previous plugin files:** `./install.sh --vault ~/Documents/MyVault --restore` (see `--list-backups` to pick a specific backup).
- **Remove Nexo's Obsidian plugins and snippet:** quit Obsidian and run `./install.sh --vault ~/Documents/MyVault --uninstall`.
- **Stop managing the vault with Nexo:** delete `<vault>/.nexo/`. Your notes and folders remain plain Markdown.

## Upgrading an existing Nexo standard vault

For a vault created with `nexo init` (`.nexo/config.toml` with `layout = "standard"`), pull the repository and rerun the installer:

```sh
git pull
./install.sh --vault ~/Documents/Nexo
```

In stage 4, the installer runs `nexo vault validate` followed by `nexo vault update --apply` (which also updates the bundled Navigator plugin, City plugin, and `nexo.css` snippet). Pass `--no-update` if you only want to see the update plan without applying template changes yet.

### Handling `.nexo-new` conflicts

Nexo tracks every file it installed in `.nexo/manifest.json` and compares your copy against the base template and the new template:

- **Unedited managed files** are updated in place.
- **`AGENTS.md`** merges only the block between `<!-- nexo:begin managed -->` and `<!-- nexo:end managed -->`, preserving your own sections outside it.
- **Managed files you edited** are never overwritten. Nexo writes the new template version next to your file as `<name>.nexo-new` and lists it as a manual action in the report.

To resolve each conflict:

1. Compare `<file>` with `<file>.nexo-new` and merge any changes you want to keep into `<file>`.
2. Tell Nexo the conflict is resolved (this removes the `.nexo-new` copy and records the new base):

   ```sh
   nexo vault resolve ~/Documents/Nexo <relative-path>
   ```

   Or pass `--take-upstream` to replace your copy with `<file>.nexo-new`.

Do not simply delete `.nexo-new` files without running `nexo vault resolve`, or Nexo's manifest will stay out of sync. For rolling back an update or handling edge cases, see [Managed updates](../how-to/updates.md) and [Upgrade and recovery](upgrade-and-recovery.md).
