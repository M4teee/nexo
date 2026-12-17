# Writing a vault extension

An extension adds your own commands to Nexo for **one** vault: a search command, an import script, a backup routine, a status report. It is a single Python file inside an adopted vault, called through `nexo run`. Nexo's core stays small and general; everything personal lives with the vault it serves.

<p align="center">
  <img src="../assets/diagrams/extension.png" alt="Diagram: nexo run reads the user configuration, finds the named vault, checks that its declared extension is a regular file inside the vault, and calls main(context, argv). Each failed check exits with code 2." width="100%">
</p>

## When to write one

| Write an extension when… | Use something else when… |
|---|---|
| the workflow depends on your folder layout or your machine | it would help every vault: propose it for the core |
| it wraps a tool you chose (a backup program, a PDF tool, a search index) | it is a one-off: run the tool directly |
| you want agents and scripts to call it with a stable name | |

## Requirements

- The vault is adopted (`layout = "custom"`). Standard vaults created with `nexo init` cannot declare an extension.
- The extension is a regular `.py` file inside the vault, given as a vault-relative path, with no symlink anywhere on the path.
- It defines `main(context, argv)`.
- The vault is named in your [user configuration](../reference/configuration.md#user-configuration).

## A minimal working example

This file is tested as part of the [getting-started tutorial](../getting-started.md#8-add-your-own-commands-with-an-extension).

```python
# tools/nexo_ext.py, inside the vault
"""Minimal Nexo vault extension."""
import argparse


def main(context, argv):
    parser = argparse.ArgumentParser(prog="nexo run")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("count", help="count Markdown notes in the vault")
    greet = commands.add_parser("greet", help="print the configured greeting")
    greet.add_argument("name")
    args = parser.parse_args(argv)
    if args.command == "count":
        notes = [p for p in context.vault.rglob("*.md") if ".nexo" not in p.parts]
        print(len(notes))
        return 0
    print("{}, {}!".format(context.settings.get("greeting", "Hello"), args.name))
    return 0
```

Declare it while adopting (or later by editing `.nexo/config.toml`):

```sh
nexo vault adopt /data/Notes --extension tools/nexo_ext.py
```

Name the vault in `$HOME/.config/nexo/config.toml`:

```toml
vault = "/data/Notes"

[extension]
greeting = "Hi"
```

Run it:

```console
$ nexo run count
1
$ nexo run greet Ada
Hi, Ada!
$ nexo run --help
usage: nexo run [-h] {count,greet} ...

positional arguments:
  {count,greet}
    count        count Markdown notes in the vault
    greet        print the configured greeting

options:
  -h, --help     show this help message and exit
```

## The contract between Nexo and an extension

| Item | Behavior |
|---|---|
| Arguments | Everything after `nexo run` is passed as `argv`, untouched, including `--help`. Parse it yourself; `argparse` with `prog="nexo run"` gives consistent help. |
| `context.vault` | Absolute `Path` of the configured vault. |
| `context.settings` | The `[extension]` table of the user configuration, as a `dict` (empty if absent). Put machine-specific values here, not in the vault. |
| `context.config_path` | `Path` of the user configuration file that named the vault. |
| Return value | An `int` becomes Nexo's exit code. Any other value (including `None`) means 0. |
| Output | The extension prints whatever it wants; Nexo adds nothing. Offer a `--json` flag if agents will call it. |
| Bytecode | Nexo imports the file without writing `__pycache__` into the vault. |
| Locking | `nexo run` holds no vault lock. An extension that writes several files must provide its own safety. |
| Failures before `main` | Exit code 2 with a message: missing or invalid configuration, the vault declares no extension, the file is a symlink, outside the vault, or has no `main`. |

## Trust model

Loading an extension executes code with your permissions. Nexo therefore loads only the extension of the vault **you** named in your own configuration file. A vault that Nexo finds on disk, that you cloned, or that you pass on the command line is never executed, and no other Nexo command runs vault code. Review an extension as you would any script before adding its vault to your configuration.

## Tips

- **Keep it testable.** Put helpers in modules next to the extension and import them with a path relative to `__file__`. Keep the extension's tests in the vault and run them with `python -m unittest discover -s tools/tests`.
- **Wrap tools, do not reimplement them.** A `backup` command that calls your backup program with the right arguments is a good extension; a backup engine is not.
- **Use Nexo's commands from the extension** through `subprocess` and `--json` when you need Nexo operations, such as `nexo vault audit --json` before a change.
- **Several machines.** The vault is the same everywhere; differences such as a projects folder or a backup repository go in each machine's `[extension]` table.

See also [Existing vaults](../how-to/existing-vaults.md) and [Backup and recovery](backup-and-recovery.md) for a backup command example.
