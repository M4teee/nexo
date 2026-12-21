# Fresh install

This guide walks through a first installation of Nexo on macOS or Linux, from a clone to a working vault in Obsidian. The authoritative specification for every stage and flag is [the installation standard](standard.md).

The more comfortable way is to let an AI agent do all of this: see [Installing with an AI agent](agents.md). The steps below are what the agent runs, for when you prefer to run them yourself or want to know what happens.

## Requirements

- **macOS or Linux** (Windows is not supported; see [Platforms](../platforms.md)).
- **Python 3.11 or newer** — checked by the installer, never installed automatically.
- **Obsidian 1.4 or newer (desktop)** — recommended for editing notes and required for Nexo Navigator and Nexo City. Download it yourself from <https://obsidian.md>.
- **Git 2.31 or newer** — optional, needed for `nexo project` commands.

`pip` may download `setuptools` while installing the local package into its virtual environment; after that, Nexo makes no network calls.

## 1. Clone and check the plan

```sh
git clone https://github.com/M4teee/nexo.git
cd nexo
./install.sh --check --vault ~/Documents/Nexo
```

`--check` runs stages 1–2 (OS and prerequisites) and prints what every later stage would do, without writing anything to disk. If Python 3.11+ is missing, it stops and prints the command to install it for your OS.

## 2. Run the installer

Quit Obsidian first if it is running so the installer can enable the plugins and snippet automatically, then run:

```sh
./install.sh --vault ~/Documents/Nexo
```

The installer runs every stage of the [standard](standard.md#stages) in order:

- creates a dedicated virtual environment at `~/.local/share/nexo/venv` (`$NEXO_HOME/venv`) and writes the `nexo` launcher to `~/.local/bin/nexo` (`$NEXO_BIN_DIR/nexo`);
- creates the vault at `~/Documents/Nexo` with `nexo init` (standard folders, `00-System/` templates and indexes, `AGENTS.md`, `Home.md`, and `.nexo/`);
- verifies **Nexo Navigator**, **Nexo City**, and the **Nexo CSS snippet** (`nexo.css`) in `<vault>/.obsidian/`;
- runs `city/tools/preview.py` to confirm the City engine generates cleanly from the vault (when `jsc` on macOS or `node` is available);
- creates `~/.config/nexo/config.toml` pointing at the vault if no user configuration exists yet;
- validates the CLI, vault, hashes, and enable state, then saves a report under `~/.local/share/nexo/`.

Add `--open` to open the vault in Obsidian at the end, or `--yes` to skip confirmation prompts.

## 3. Read the report

Every stage ends with one of four outcomes:

| Outcome | Meaning |
|---|---|
| `ok` | Completed and verified |
| `skipped` | Not applicable (for example, the City pre-check when neither `jsc` nor `node` is installed) |
| `manual` | Needs a human step, listed verbatim in the report |
| `failed` | Did not complete; the installation is incomplete until the cause is fixed and the command is rerun |

Common manual actions after a fresh install:

- **`~/.local/bin` is not on `PATH`.** The report prints the exact `export PATH=...` line to add to your shell profile. The installer never edits shell startup files.
- **Obsidian was not found.** Download it from <https://obsidian.md>, then open your vault.
- **Obsidian was running** (adopted vaults). The plugins and snippet were copied, not enabled in Obsidian's JSON files; a new standard vault already has them enabled. Either quit Obsidian and rerun `./install.sh --vault ~/Documents/Nexo`, or enable them manually inside Obsidian.

An installation is complete when no stage is `failed` and the [completion criteria](standard.md#completion-criteria) are met. Manual actions do not make an installation incomplete, but you still need to perform them.

## 4. Open the vault in Obsidian

1. Open Obsidian and choose **Open folder as vault**, then select `~/Documents/Nexo` (or pass `--open` to `./install.sh`).
2. Obsidian opens new vaults in **Restricted mode**. Choose **Trust author and enable plugins** (or open *Settings › Community plugins* and turn off Restricted mode).
3. Verify in *Settings › Community plugins* that **Nexo Navigator** and **Nexo City** are enabled, and in *Settings › Appearance › CSS snippets* that **nexo** is turned on.

### First look

- **Nexo Navigator** opens as the active tab in the left sidebar (compass icon). Right-click any folder and choose *Focus this folder* to narrow the tree; click `VAULT` to return to the full tree. See [Obsidian plugin: Nexo Navigator](../obsidian.md).
- **Nexo City** opens from the building icon on the left ribbon or via the command palette (*Nexo City: Open the city*). Each top-level folder is an island and each note is a building; press `?` for controls. See [Nexo City](../city.md).
- **Nexo CSS snippet** applies Nexo's dark/light palette, sharp corners, and compact headings to Obsidian's default theme. Turn it off anytime in *Settings › Appearance › CSS snippets*.

## Try on a throwaway vault first

If you want to inspect everything before creating your real vault, point the installer at a temporary directory:

```sh
./install.sh --vault /tmp/nexo-trial
```

To explore Nexo City with sample notes, links, projects, and skills already populated, generate a synthetic demo vault instead and adopt it:

```sh
python3 city/tools/demo_vault.py /tmp/nexo-demo --size medium
./install.sh --vault /tmp/nexo-demo --adopt
```

When you are done, remove the temporary folder. If `~/.config/nexo/config.toml` points to the throwaway path, update or delete it before setting up your real vault.

## Next

- [Getting started](../getting-started.md) — walkthrough of daily CLI workflows
- [Existing vault](existing-vault.md) — adopting a vault you already have
- [Nexo City](../city.md) — customizing your 3D city
