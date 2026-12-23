# Fresh install

This guide walks through a first installation of Nexo, from a clone to a working vault in Obsidian. The authoritative specification for every stage and flag is [the installation standard](standard.md).

The more comfortable way is to let an AI agent do all of this: see [Installing with an AI agent](agents.md). The steps below are what the agent runs, for when you prefer to run them yourself or want to know what happens.

## Requirements

- **macOS, Linux, or Windows 11** (x64 or ARM64; Windows support is experimental — see [Platforms](../platforms.md)). On Windows, keep the vault on a local NTFS or ReFS disk (folders synced by OneDrive work; FAT32/exFAT drives, network shares, and cloud drives mounted as a FAT32 drive letter such as Google Drive are not supported). WSL counts as Linux: if Obsidian runs in Windows, install Nexo natively in Windows, not in WSL.
- **Python 3.11 or newer** — checked by the installer, never installed automatically. On Windows, install it from <https://www.python.org/downloads/windows/> or with `winget install Python.Python.3.13`.
- **Obsidian 1.4 or newer (desktop)** — recommended for editing notes and required for the plugins. Download it yourself from <https://obsidian.md>.
- **Git 2.31 or newer** — optional, needed for `nexo project` commands.

`pip` may download `setuptools` while installing the local package into its virtual environment; after that, Nexo makes no network calls.

## 1. Clone and check the plan

```sh
git clone https://github.com/M4teee/nexo.git
cd nexo
./install.sh --check --vault ~/Documents/Nexo
```

```powershell
# Windows (PowerShell 5.1, PowerShell 7, or CMD; ./install.sh also works in Git Bash)
git clone https://github.com/M4teee/nexo.git
cd nexo
.\install.cmd --check --vault "$HOME\Documents\Nexo"   # in CMD, use %USERPROFILE%\Documents\Nexo
```

`--check` runs stages 1–2 (OS and prerequisites) and prints what every later stage would do, without writing anything to disk. If Python 3.11+ is missing, it stops and prints the command or download to install it for your OS. `.\install.cmd` takes the exact same options as `./install.sh` and needs no change of execution policy and no administrator rights.

## 2. Run the installer

Quit Obsidian first if it is running so the installer can enable the plugins and snippet automatically, then run:

```sh
./install.sh --vault ~/Documents/Nexo
```

```powershell
# Windows (PowerShell)
.\install.cmd --vault "$HOME\Documents\Nexo"
```

The installer runs every stage of the [standard](standard.md#stages) in order (on Windows, `~` is `%USERPROFILE%`, or `$HOME` in PowerShell, rather than `AppData` so the Microsoft Store build of Python does not redirect writes):

- creates a dedicated virtual environment at `~/.local/share/nexo/venv` (`$NEXO_HOME/venv`) and writes the `nexo` launcher to `~/.local/bin/nexo` (`$NEXO_BIN_DIR/nexo`; on Windows, `%USERPROFILE%\.local\bin\nexo.exe`, and the CLI in the venv is `...\nexo\venv\Scripts\nexo.exe`);
- creates the vault at `~/Documents/Nexo` (`%USERPROFILE%\Documents\Nexo` on Windows) with `nexo init` (standard folders, `00-System/` templates and indexes, `AGENTS.md`, `Home.md`, and `.nexo/`);
- installs the [starter packages](../packages.md) and links their agent skills (symbolic links on macOS/Linux, directory junctions on Windows — no administrator rights or Developer Mode needed), and creates the folders of the degree and the study calendar;
- verifies **Nexo Navigator** and the **Nexo CSS snippet** (`nexo.css`) in `<vault>/.obsidian/`;
- creates `~/.config/nexo/config.toml` (`%USERPROFILE%\.config\nexo\config.toml` on Windows) pointing at the vault if no user configuration exists yet;
- validates the CLI, vault, hashes, and enable state, then saves a report under `~/.local/share/nexo/`.

Add `--open` to open the vault in Obsidian at the end, or `--yes` to skip confirmation prompts.

## 3. Read the report

Every stage ends with one of four outcomes:

| Outcome | Meaning |
|---|---|
| `ok` | Completed and verified |
| `skipped` | Not applicable (for example, the Nexo City check when its package was not chosen, or on Windows without `node`) |
| `manual` | Needs a human step, listed verbatim in the report |
| `failed` | Did not complete; the installation is incomplete until the cause is fixed and the command is rerun |

Common manual actions after a fresh install:

- **`~/.local/bin` is not on `PATH`.** On macOS/Linux, the report prints the exact `export PATH=...` line to add to your shell profile. On Windows, it prints the exact PowerShell command that adds `%USERPROFILE%\.local\bin` to your user `PATH` (open a new terminal, and reopen your agent and Obsidian to pick it up). The installer never edits shell startup files or `PATH` itself.
- **Obsidian was not found.** Download it from <https://obsidian.md>, then open your vault.
- **Obsidian was running** (adopted vaults). The plugins and snippet were copied, not enabled in Obsidian's JSON files; a new standard vault already has them enabled. Either quit Obsidian and rerun `./install.sh --vault ~/Documents/Nexo` (`.\install.cmd --vault "$HOME\Documents\Nexo"` on Windows), or enable them manually inside Obsidian.

An installation is complete when no stage is `failed` and the [completion criteria](standard.md#completion-criteria) are met. Manual actions do not make an installation incomplete, but you still need to perform them.

## 4. Open the vault in Obsidian

1. Open Obsidian and choose **Open folder as vault**, then select `~/Documents/Nexo` (`%USERPROFILE%\Documents\Nexo` on Windows), or pass `--open` to the installer.
2. Obsidian opens new vaults in **Restricted mode**. Choose **Trust author and enable plugins** (or open *Settings › Community plugins* and turn off Restricted mode).
3. Verify in *Settings › Community plugins* that **Nexo Navigator** is enabled, and in *Settings › Appearance › CSS snippets* that **nexo** is turned on.

### First look

- **Nexo Navigator** opens as the active tab in the left sidebar (compass icon). Right-click any folder and choose *Focus this folder* to narrow the tree; click `VAULT` to return to the full tree. See [Obsidian plugin: Nexo Navigator](../obsidian.md).
- ***Nexo: Degree plan*** and ***Nexo: Study calendar***, in the command palette, open your degree graph and your calendar. They are empty until you ask your agent to load them; the installer's report ends with what to say.
- **Nexo CSS snippet** applies Nexo's dark/light palette, sharp corners, and compact headings to Obsidian's default theme. Turn it off anytime in *Settings › Appearance › CSS snippets*.

## Try on a throwaway vault first

To see the pages with data, without installing anything, build the demo (it prints how to open each page):

```sh
PYTHONPATH=src python3 -m nexo demo /tmp/nexo-demo
```

```powershell
# Windows (PowerShell; in CMD run: set PYTHONPATH=src && py -m nexo demo "%USERPROFILE%\nexo-demo")
$env:PYTHONPATH = "src"; py -m nexo demo "$HOME\nexo-demo"
```

If you want to inspect a whole installation before creating your real vault, point the installer at a temporary directory:

```sh
./install.sh --vault /tmp/nexo-trial
```

```powershell
# Windows (PowerShell)
.\install.cmd --vault "$HOME\nexo-trial"
```

To explore Nexo City with sample notes, links, projects, and skills already populated, generate a synthetic demo vault instead and adopt it:

```sh
python3 city/tools/demo_vault.py /tmp/nexo-city-demo --size medium
./install.sh --vault /tmp/nexo-city-demo --adopt --packages obsidian,city
```

```powershell
# Windows (PowerShell)
py city\tools\demo_vault.py "$HOME\nexo-city-demo" --size medium
.\install.cmd --vault "$HOME\nexo-city-demo" --adopt --packages obsidian,city
```

When you are done, remove the temporary folder. If `~/.config/nexo/config.toml` (`%USERPROFILE%\.config\nexo\config.toml` on Windows) points to the throwaway path, update or delete it before setting up your real vault.

## Next

- [Getting started](../getting-started.md) — a semester and your own degree, step by step
- [Existing vault](existing-vault.md) — adopting a vault you already have
- [Degree plan](../degree.md) and [study calendar](../calendar.md) — loading your plan, your transcript and your semester
