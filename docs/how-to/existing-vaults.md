# Existing vaults

Use this when you already have an Obsidian vault and want Nexo to manage it without reshaping it.

## Adopt the vault

Put the vault under version control first (`git init`, commit), so every later change is reviewable. Then:

```sh
nexo vault adopt /data/Notes
nexo vault audit /data/Notes
```

`adopt` writes only `.nexo/config.toml` and `.nexo/manifest.json`. Add these lines to the vault's `.gitignore`, since they are local runtime state:

```gitignore
.nexo/lock
.nexo/transactions/
```

Commit `.nexo/config.toml` and `.nexo/manifest.json` with the vault.

## Add the Obsidian plugins

Adoption leaves `.obsidian/` alone. The simplest way is to ask your agent to add Nexo's Obsidian plugins to the vault. To do it yourself, close Obsidian and run:

```sh
nexo obsidian install /data/Notes
```

It copies [Nexo Navigator](../obsidian.md) and [Nexo City](../city.md) into `.obsidian/plugins/` and the `nexo.css` snippet into `.obsidian/snippets/`, and enables them in `community-plugins.json` and `appearance.json`, keeping your other plugins. Use `--no-enable` to copy them without enabling them, `--plugins` to choose plugins and `--no-snippet` to skip the snippet. Run the same command after upgrading Nexo to get newer versions. From a clone of the repository, `./install.sh --vault /data/Notes --adopt` (the first time) does the same with a backup of any previous version ([Obsidian plugin](../obsidian.md#install)).

## Add personal commands

Workflows that only make sense for your vault, such as a folder convention, a backup schedule, or an import script, go in an extension: a Python file inside the vault.

```python
# System/nexo/extension.py
import argparse

def main(context, argv):
    parser = argparse.ArgumentParser(prog="nexo run")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("hello")
    args = parser.parse_args(argv)
    if args.command == "hello":
        print("Vault:", context.vault, "settings:", context.settings)
    return 0
```

Declare it when adopting, or edit `.nexo/config.toml` later:

```sh
nexo vault adopt /data/Notes --extension System/nexo/extension.py
```

```toml
# .nexo/config.toml
schema_version = 1
product_version = "X.Y.Z"         # written by Nexo
layout = "custom"
extension = "System/nexo/extension.py"
```

Then name the vault in your user configuration, `$HOME/.config/nexo/config.toml`. Values that differ between machines belong in its `[extension]` table, not in the vault:

```toml
vault = "/data/Notes"   # absolute, or starting with ~

[extension]
projects = "/data/code"
```

```sh
nexo run hello
```

`nexo run` executes the extension only for the vault named there. Keep the extension's own tests next to it and run them with `python -m unittest discover -s System/nexo/tests`. The [extension guide](../guides/extensions.md) describes the full contract, the trust model and a tested example.

## What changes for an adopted vault

- `audit` checks Nexo state, unfinished transactions, and `.nexo-new` files, not the template folders or indexes.
- `note` and `index` refuse to run: their folders belong to the template.
- `update` never adds template files, the Obsidian plugin included; it only records the new product version.
- `context` includes `AGENTS.md` and `Home.md` when the vault has them.
