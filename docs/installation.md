# Installation and setup

## Requirements

| Requirement | Version | Needed for |
|---|---|---|
| Python | 3.11 or newer | everything (`tomllib` is in the standard library from 3.11) |
| Git | 2.31 or newer | `nexo project …` commands and `privacy scan` inside a working tree |
| Operating system | macOS or Linux | crash recovery uses POSIX file operations; Windows is not supported |
| Obsidian | any; 1.4+ desktop for the plugin | optional: Nexo works on plain folders, Obsidian is just the editor |

Nexo has no runtime dependencies and makes no network calls.

## Install from a clone

Nexo is not published on PyPI yet. The distribution is called `nexo-kit`; the command and the Python package are both `nexo`.

```sh
git clone https://github.com/M4teee/nexo.git
cd nexo
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
```

Check the installation:

```console
$ nexo --version
nexo 0.1.0
$ nexo doctor
{
  "git": "git version 2.54.0 (Apple Git-157)",
  "network_required": false,
  "nexo_version": "0.1.0",
  "ok": true,
  "platform": "darwin",
  "platform_supported": true,
  "python": "3.13.18",
  "python_supported": true
}
```

`doctor` exits with 1 if Python or the platform is unsupported. The Git and Python versions shown depend on your machine.

### Use `nexo` outside the virtual environment

To call `nexo` from any shell without activating the environment, link the launcher into a directory on your `PATH`:

```sh
mkdir -p "$HOME/.local/bin"
ln -s "$PWD/.venv/bin/nexo" "$HOME/.local/bin/nexo"
```

After pulling a newer version of the repository, run `python -m pip install .` again in the same environment.

### Run without installing

From a clone, every command also works as a module:

```sh
PYTHONPATH=src python3 -m nexo --version
```

## Vault template only

If you only want the vault structure, build the template ZIP from the clone. Nothing is installed:

```sh
PYTHONPATH=src python3 -m nexo template archive nexo-vault-template.zip
```

Extract it anywhere and open the folder in Obsidian (*Open folder as vault*). The ZIP includes Nexo's `.nexo/` state, so you can manage the vault with the CLI later. To extract and validate in one step:

```sh
nexo template extract nexo-vault-template.zip Notes
```

Once GitHub releases are published, each release will include this ZIP.

## Obsidian plugin only

To use the Nexo Navigator plugin without the CLI, in any Obsidian vault, run the installer from a clone. It needs only Python 3.8 or newer (no Node.js):

```sh
git clone https://github.com/M4teee/nexo.git && cd nexo
./install.sh
```

It finds the vault, backs up a previous installation outside it, installs, enables and verifies the plugin. Windows (`py scripts\install.py`), the ZIP for manual installation, updates, backups and uninstalling are in the [Obsidian plugin guide](obsidian.md#install). Vaults created with `nexo init` already include the plugin.

## Contributor setup

`./install.sh --dev` creates `.venv`, installs Nexo in editable mode, builds the plugin and runs the test suite (Python 3.11+). See [CONTRIBUTING.md](../CONTRIBUTING.md).

## First configuration

Nexo needs no configuration for vaults created with `nexo init` or for projects. The only user configuration file is optional and is read only by `nexo run`, to find the vault whose extension may run. See [Configuration](reference/configuration.md).

## Optional: agent instructions

To give AI agents Nexo's portable instructions in a repository:

```sh
nexo agent install path/to/repository
```

See [AI agents](guides/agents.md).

## Uninstall

```sh
python -m pip uninstall nexo-kit    # inside the environment used for installation
```

Uninstalling does not touch your vaults. A vault remains a normal folder of Markdown files; you can delete its `.nexo/` directory if you never want to manage it with Nexo again.

## Next

Continue with [Getting started](getting-started.md).
