# Installing Nexo with an AI agent

You can ask any coding agent that has shell access to install or upgrade Nexo for you. Instead of relying on agent-specific instructions, the repository ships one canonical entry point — [`AGENTS.md`](../../AGENTS.md) — that points every agent to [`docs/install/standard.md`](standard.md) and `./install.sh`.

## How agents discover the instructions

| Agent / tool | Entry file in this repository | How it reaches the standard |
|---|---|---|
| Claude Code | [`CLAUDE.md`](../../CLAUDE.md) | Imports `@AGENTS.md` |
| Gemini | [`GEMINI.md`](../../GEMINI.md) | Points directly to `AGENTS.md` and `docs/install/standard.md` |
| Codex, OpenCode, Cursor, others | [`AGENTS.md`](../../AGENTS.md) | Reads Part 1 ("Installing Nexo for a user") directly |

Because the workflow is the deterministic script `./install.sh`, the agent does not improvise virtual environments, copy plugin files by hand, or edit Obsidian JSON files itself.

## Recommended prompt

From any folder, give your agent this prompt; it clones the repository, reads `AGENTS.md` and runs the standard:

> Download Nexo from https://github.com/M4teee/nexo, read its AGENTS.md, and install and configure it completely on my machine, following the official installation standard.

If the agent is already open inside a clone of the repository, this is enough:

> Install and configure Nexo completely on my machine, following the official installation standard.

If you already know the vault path you want to use, you can include it in the same message (for example, `Use ~/Documents/Nexo as my vault.`).

### Sandboxed agents (Codex and others)

Agents that run commands in a sandbox (Codex's default mode, for example) cannot write outside their workspace or reach the network unless you approve it. The installer needs both, once: `pip` installs Nexo into `~/.local/share/nexo/venv` (and may download `setuptools`), and it writes the launcher to `~/.local/bin`, the configuration to `~/.config/nexo/` and the vault wherever you choose. Approve the agent's request to run `./install.sh` outside the sandbox, or run it in a mode with full access. Nothing else is downloaded.

## What the agent must ask you

Per [`AGENTS.md`](../../AGENTS.md) and [the installation standard](standard.md):

1. **Your vault path.** The agent must never guess which folder is your vault. If you did not provide a path, it must ask.
2. **Approval before adopting an existing folder.** When `./install.sh --check --vault <path>` reports a non-empty folder that is not yet a Nexo vault, the installer refuses it. The agent must ask whether you want to adopt it (`--adopt`, which keeps all existing notes and structure) or pick a new path.
3. **Permission before installing system software.** If a prerequisite such as Python 3.11+ is missing, the agent must ask before running any package-manager install command. **Obsidian** is never downloaded by the installer or an agent — you always download it yourself from <https://obsidian.md>.

## What the agent must do and report

The standard sequence the agent follows:

1. Inspect the environment (`uname -s`, `command -v nexo`, `~/.config/nexo/config.toml`) without reading your vault's notes.
2. Present the packages (`./install.sh --catalog`), ask what you need a few questions at a time, run `./install.sh --check --vault <path> --packages <ids>` and show you the plan.
3. After your approval, run `./install.sh --vault <path> --packages <ids> --yes` (adding `--adopt` only after your approval).
4. If a stage fails, fix the reported cause and rerun the same command (or use only the documented recovery commands: `nexo vault recover`, `nexo vault rollback`, `./install.sh --restore`).
5. Present the complete report:
   - what was installed;
   - what was configured;
   - the vault path;
   - **every manual action, word for word** (for example, adding `~/.local/bin` to `PATH`, enabling plugins while Obsidian was open, or reviewing `.nexo-new` conflicts).

The agent may say Nexo is "installed" only when no stage in the report has status `failed`.

## Safety rules the agent must obey

During installation, `AGENTS.md` forbids the agent from:

- deleting, moving, renaming, or editing your notes or attachments;
- overwriting an existing vault or configuration file;
- touching other Obsidian plugins, themes, or their settings;
- running destructive shortcuts (`--force`-style flags, `rm -rf`, `git reset --hard`, `git clean`);
- reading secrets (`.env*`, `~/.ssh`, keychains, tokens) or printing private note contents;
- deleting `.nexo-new` conflict files (those are for you to review and resolve).

## Skills and later changes

The conversation itself follows the [conversational setup protocol](protocol.md). Packages bring agent skills; Nexo installs them where each agent discovers user skills:

| Agent | Skills folder | Verified |
|---|---|---|
| Claude Code | `~/.claude/skills/<skill>/` | yes (folder used by Claude Code for personal skills) |
| OpenAI Codex | `$CODEX_HOME/skills/<skill>/`, default `~/.codex/skills/` | yes (folder used by Codex for user skills) |
| Gemini CLI, OpenCode, Cursor, others | none | they follow `AGENTS.md` / `GEMINI.md`; no skills are installed for them |

Start a new agent session after installing skills. Later, ask your agent to add, remove or update Nexo packages: the `nexo-setup` skill runs `nexo packages` with the same plan-and-approve steps.

## Limitations

- Individual AI agents (Claude Code, Codex, Gemini, OpenCode, Cursor, etc.) were **not** all tested end-to-end against this guide.
- "Verified" means the skills folder matches the agent's own discovery rules on a real installation; whether the agent then chooses a skill for a request is up to the agent.
- What is tested is the deterministic installer (`./install.sh`) and its test suite. Any agent that reads `AGENTS.md` and can run shell commands can drive the same standard workflow; if an agent skips `--check` or tries to bypass `./install.sh`, stop it and point it back to `docs/install/standard.md`.
