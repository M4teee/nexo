# Installing Nexo with an AI agent

You can ask any coding agent that has shell access to install or upgrade Nexo for you. Instead of relying on agent-specific instructions, the repository ships one canonical entry point — [`AGENTS.md`](../../AGENTS.md) — that points every agent to [`docs/install/standard.md`](standard.md) and `./install.sh` (`.\install.cmd` on Windows).

## How agents discover the instructions

| Agent / tool | Entry file in this repository | How it reaches the standard |
|---|---|---|
| Claude Code | [`CLAUDE.md`](../../CLAUDE.md) | Imports `@AGENTS.md` |
| Gemini | [`GEMINI.md`](../../GEMINI.md) | Points directly to `AGENTS.md` and `docs/install/standard.md` |
| Codex, OpenCode, Cursor, others | [`AGENTS.md`](../../AGENTS.md) | Reads Part 1 ("Installing Nexo for a user") directly |

Because the workflow is the deterministic installer (`./install.sh`, or `.\install.cmd` on Windows), the agent does not improvise virtual environments, copy plugin files by hand, or edit Obsidian JSON files itself.

## Recommended prompt

From any folder, give your agent this prompt; it clones the repository, reads `AGENTS.md` and runs the standard:

> Download Nexo from https://github.com/M4teee/nexo, read its AGENTS.md, and install and configure it completely on my machine, following the official installation standard.

If the agent is already open inside a clone of the repository, this is enough:

> Install and configure Nexo completely on my machine, following the official installation standard.

If you already know the vault path you want to use, you can include it in the same message (for example, `Use ~/Documents/Nexo as my vault.`, or `Use %USERPROFILE%\Documents\Nexo as my vault.` on Windows).

### Sandboxed agents (Codex and others)

Agents that run commands in a sandbox (Codex's default mode, for example) cannot write outside their workspace or reach the network unless you approve it. The installer needs both, once: `pip` installs Nexo into `~/.local/share/nexo/venv` (and may download `setuptools`), and it writes the launcher to `~/.local/bin`, the configuration to `~/.config/nexo/` and the vault wherever you choose (on Windows, `~` is `%USERPROFILE%`, or `$HOME` in PowerShell). Approve the agent's request to run `./install.sh` (`.\install.cmd` on Windows) outside the sandbox, or run it in a mode with full access. Nothing else is downloaded.

## What the agent must ask you

Per [`AGENTS.md`](../../AGENTS.md) and [the installation standard](standard.md):

1. **Your vault path.** The agent must never guess which folder is your vault. If you did not provide a path, it must ask.
2. **Approval before adopting an existing folder.** When `--check --vault <path>` reports a non-empty folder that is not yet a Nexo vault, the installer refuses it. The agent must ask whether you want to adopt it (`--adopt`, which keeps all existing notes and structure) or pick a new path.
3. **Permission before installing system software.** If a prerequisite such as Python 3.11+ is missing, the agent must ask before running any package-manager install command. **Obsidian** is never downloaded by the installer or an agent — you always download it yourself from <https://obsidian.md>.

## What to expect

The agent looks at your system, shows you the packages and the plan, installs after you approve, and finishes with the installer's report: what was installed, what was configured, the vault path and every manual action, word for word. It may say that Nexo is installed only if no stage failed.

[`AGENTS.md`](../../AGENTS.md) forbids it to delete, move or edit your notes, to overwrite a vault or a configuration, to touch other plugins, to read secrets, and to use shortcuts such as `rm -rf` or `git reset --hard`.

## Skills and later changes

The conversation itself follows the [conversational setup protocol](protocol.md). Packages bring agent skills; Nexo installs them where each agent discovers user skills:

| Agent | Skills folder | Verified |
|---|---|---|
| Claude Code | `~/.claude/skills/<skill>/` | yes (folder used by Claude Code for personal skills) |
| OpenAI Codex | `$CODEX_HOME/skills/<skill>/`, default `~/.codex/skills/` | yes (folder used by Codex for user skills) |
| Gemini CLI, OpenCode, Cursor, others | none | they follow `AGENTS.md` / `GEMINI.md`; no skills are installed for them |

Start a new agent session after installing skills. On Windows, `~` is `%USERPROFILE%` (`$HOME` in PowerShell), and Nexo links skills with directory junctions instead of symbolic links (no administrator rights or Developer Mode needed). Later, ask your agent to add, remove or update Nexo packages: the `nexo-setup` skill runs `nexo packages` with the same plan-and-approve steps.

## Limitations

- Individual AI agents (Claude Code, Codex, Gemini, OpenCode, Cursor, etc.) were **not** all tested end-to-end against this guide.
- "Verified" means the skills folder matches the agent's own discovery rules on a real installation; whether the agent then chooses a skill for a request is up to the agent.
- What is tested is the deterministic installer (`./install.sh` / `.\install.cmd`) and its test suite. Any agent that reads `AGENTS.md` and can run shell commands can drive the same standard workflow; if an agent skips `--check` or tries to bypass the installer, stop it and point it back to `docs/install/standard.md`.
