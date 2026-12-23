# Installation

The single source of truth for installing Nexo — CLI, vault, Nexo Navigator, Nexo City, and the Nexo CSS snippet — is the [installation standard](install/standard.md). Every installation runs through `./install.sh` on macOS and Linux (or `.\install.cmd` on Windows), whether you run it yourself or ask an AI agent to run it for you.

## Ask your agent (recommended)

Give your coding agent (Claude Code, Codex, Gemini, OpenCode, Cursor…) this prompt, from any folder:

> Download Nexo from https://github.com/M4teee/nexo, read its AGENTS.md, and install and configure it completely on my machine, following the official installation standard.

It asks what you need and where your vault is, shows you the plan and runs the installer after you approve. Later, ask it to add or remove packages, update or repair Nexo the same way. See [Installing with an AI agent](install/agents.md).

## Quick install from the terminal

```sh
git clone https://github.com/M4teee/nexo.git
cd nexo
./install.sh --check --vault ~/Documents/Nexo      # plan only; writes nothing
./install.sh --vault ~/Documents/Nexo              # install or upgrade; safe to rerun
```

On Windows (PowerShell 5.1, PowerShell 7, or CMD; `./install.sh` also works in Git Bash using Windows Python):

```powershell
git clone https://github.com/M4teee/nexo.git
cd nexo
.\install.cmd --check --vault "$HOME\Documents\Nexo"  # in CMD, use %USERPROFILE%\Documents\Nexo
.\install.cmd --vault "$HOME\Documents\Nexo"
```

`.\install.cmd` takes the exact same options as `./install.sh` and needs no change of execution policy and no administrator rights.

Requirements: **Python 3.11+** (on Windows, install from <https://www.python.org/downloads/windows/> or `winget install Python.Python.3.13`; the installer never installs Python), **macOS, Linux, or Windows 11** (x64 or ARM64, experimental — see [Platforms](platforms.md)), and **Obsidian 1.4+ desktop** (recommended; downloaded from <https://obsidian.md>). Git 2.31+ is optional and used by `nexo project` commands. On Windows, keep your vault on a local NTFS or ReFS disk (OneDrive-synced folders work; FAT32/exFAT drives, network shares, and cloud drives mounted as a FAT32 drive letter such as Google Drive are not supported). If Obsidian runs in Windows, install Nexo natively in Windows, not in WSL.

## Guides by situation

| Guide | Use when |
|---|---|
| [Installation standard](install/standard.md) | Canonical reference: all 12 stages, options, components, safety rules, completion criteria |
| [Fresh install](install/fresh-install.md) | Setting up Nexo for the first time and opening your vault in Obsidian |
| [Existing vault](install/existing-vault.md) | Adopting an existing Obsidian vault (`--adopt`) or upgrading an existing Nexo vault |
| [Upgrade and recovery](install/upgrade-and-recovery.md) | Upgrading, resuming after a failure, rolling back updates, restoring backups, uninstalling |
| [Installing with an AI agent](install/agents.md) | Letting Claude Code, Codex, Gemini, OpenCode, or Cursor run the standard via `AGENTS.md` |

## Manual installation without the installer (advanced)

If you prefer to install only the Python CLI into an environment you manage yourself (note: Nexo is not on PyPI yet; distribution `nexo-kit`, command `nexo`):

```sh
git clone https://github.com/M4teee/nexo.git
cd nexo
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
nexo --version && nexo doctor
```

```powershell
# Windows (PowerShell; if it does not let you run scripts, use CMD and .venv\Scripts\activate.bat)
git clone https://github.com/M4teee/nexo.git
cd nexo
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install .
nexo --version
nexo doctor
```

You can also run the CLI straight from a checkout without installing:

```sh
PYTHONPATH=src python3 -m nexo --version
```

```powershell
# Windows (PowerShell; in CMD run: set PYTHONPATH=src && py -m nexo --version)
$env:PYTHONPATH = "src"; py -m nexo --version
```

Or generate a standalone vault template ZIP (which includes `.nexo/`, both plugins, and `nexo.css`) without installing anything:

```sh
PYTHONPATH=src python3 -m nexo template archive nexo-vault-template.zip
```

```powershell
# Windows (PowerShell)
$env:PYTHONPATH = "src"; py -m nexo template archive nexo-vault-template.zip
```

## Contributor setup

For developing Nexo itself, run `./install.sh --dev` (`.\install.cmd --dev` on Windows) to create `.venv`, install `nexo` in editable mode, verify plugin builds, and run the test suite. See [Development](development.md) and [CONTRIBUTING.md](../CONTRIBUTING.md).

## Next

Continue with [Getting started](getting-started.md).
