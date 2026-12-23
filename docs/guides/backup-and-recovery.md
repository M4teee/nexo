# Backup and recovery

Nexo protects a vault against **interrupted writes** and lets you **undo updates**. It does not copy your vault anywhere: protection against disk failure, theft or accidental deletion is your backup tool's job. This guide covers both sides and shows how to connect them.

<p align="center">
  <img src="../assets/diagrams/protection.png" alt="Diagram: four layers of protection. Transactions and rollback are built into Nexo; version control and off-machine backups are provided by the user." width="100%">
</p>

## What Nexo does on its own

### Transactions

Every command that changes several vault files (`init`, `adopt`, `index`, `update`, `resolve`, `migrate`, `rollback`, `obsidian install`, `discover init`, `discover add`, `discover mark`, and every `degree`, `calendar` and `work` change) runs as a transaction: it takes the vault lock, saves before-images, journals its plan, applies it, validates the result and only then marks it committed. If anything fails, including Ctrl-C, the change is rolled back immediately. After a crash, the next Nexo command rolls it back. To do only that:

```console
$ nexo vault recover Notes
{
  "recovered": []
}
```

Recovery never overwrites a file another program changed in the meantime. On Windows, if another program holds a file open, Nexo retries for a few seconds and then stops and rolls back; close the program and repeat (or run `nexo vault recover` if the rollback itself was blocked). When it cannot prove a file is its own, it stops with exit code 4 and explains what to do; see [Managed updates](../how-to/updates.md) for the two messages you may see.

### Rollback

A finished change can be undone while none of its files changed since. `nexo vault rollback Notes` lists the changes, and with an id it undoes one:

```console
$ nexo vault rollback Notes a7c3224ce8aa44fb95e24cb106957875
{
  "rollback_transaction": "b33d9cde63a5412f8ccf7fc8657eefcd",
  "status": "reverted",
  "transaction": "a7c3224ce8aa44fb95e24cb106957875"
}
```

- Undo the newest transaction first: if a later resolution touched the same file, rolling back the update exits with 3 (*"File changed after the transaction; refusing rollback"*).
- Nexo keeps the data for the 10 newest updates and resolutions, and for the 10 newest changes of the other kinds together.
- It covers `update`, `resolve`, `index`, `discover`, `degree`, `calendar` and `work` changes; `init`, `adopt`, `migrate` and `obsidian install` are refused (exit code 3).
- Undoing removes the change as if it had not happened. To correct a wrong academic or study record and keep the previous values, use `nexo degree amend` or `void`, or the calendar's `amend` or `void`.

The transaction id is printed by the command that created it. Journals live in `.nexo/transactions/<id>/journal.json`.

## What you should add

### Version control

A Git repository in the vault gives you the history of every note and a simple way to undo mistakes. Ignore Nexo's runtime state:

```gitignore
.nexo/lock
.nexo/transactions/
```

Commit `.nexo/config.toml`, `.nexo/manifest.json` and `.nexo/base/`. A private remote doubles as an off-machine copy, but remember that a remote is a publication: never push a private vault to a public repository.

### Off-machine backups

Use a backup tool you trust: Time Machine, restic, Borg, a synced encrypted drive. Back up the whole vault folder, including `.nexo/` (you may exclude `.nexo/lock` and `.nexo/transactions/`). Test a restore from time to time.

## Example: a backup command as an extension

If you want `nexo run snapshot` to be the single, documented way to back up the vault, for you and for agents, write it as an [extension](extensions.md). This example uses only the standard library and was tested on an adopted vault; replace the body with a call to your own backup tool if you prefer.

```python
# tools/nexo_ext.py, inside an adopted vault
"""Vault extension with a snapshot command."""
import argparse
import datetime
import tarfile
from pathlib import Path

SKIP = {(".nexo", "lock"), (".nexo", "transactions")}


def snapshot(context, args):
    target = Path(context.settings["backup_dir"]).expanduser()
    target.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%dT%H%M%S")
    archive = target / "vault-{}.tar.gz".format(stamp)

    def keep(info):
        parts = Path(info.name).parts[1:3]
        return None if tuple(parts) in SKIP else info

    with tarfile.open(archive, "x:gz") as tar:
        tar.add(context.vault, arcname=context.vault.name, filter=keep)
    print(archive)
    return 0


def main(context, argv):
    parser = argparse.ArgumentParser(prog="nexo run")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("snapshot", help="write a compressed snapshot of the vault to backup_dir")
    args = parser.parse_args(argv)
    return snapshot(context, args)
```

The destination is machine-specific, so it goes in the user configuration, not in the vault:

```toml
# $HOME/.config/nexo/config.toml
vault = "/data/Notes"

[extension]
backup_dir = "/backups/notes"
```

```console
$ nexo run snapshot
/backups/notes/vault-20261217T183345.tar.gz
```

The archive uses exclusive creation (`x:gz`), so an existing snapshot is never overwritten. Keep the destination on another disk or sync it off the machine.

## Restore

1. Close Obsidian.
2. Restore the vault folder from your backup into a **new** location, for example `tar xzf vault-20261217T183345.tar.gz -C /restore`.
3. Check it:

   ```console
   $ nexo vault audit /restore/Notes --json
   {"findings": [], "ok": true}
   ```

4. Compare it with the current vault (`diff -r`, `git diff`, or `Compare-Object` in PowerShell), then replace the damaged vault or copy back only the notes you need.
5. If you restored to a new path and use an extension, update `vault` in your user configuration.

## Moving to another machine

Copy or clone the vault, install Nexo, recreate the user configuration (with that machine's `[extension]` values), and run `nexo vault audit`. Nexo stores no state outside the vault and that one configuration file.
