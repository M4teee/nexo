# Platforms and limitations

This page records what is supported, what is tested, and where Nexo stops by design. Installation platform rules come from [the installation standard](install/standard.md#platforms).

## Operating systems

| Platform | Status | Notes |
|---|---|---|
| **macOS** (Apple silicon and Intel) | Supported, tested | Primary development platform; includes built-in JavaScriptCore (`jsc`) for City pre-checks and JS tests |
| **Linux** | Supported by design | Same POSIX code paths; CI runs the test suite and wheel smoke tests on Ubuntu (`ubuntu-latest`). The full `./install.sh` workflow has not been run end-to-end on a physical Linux desktop with Obsidian. Without `node`, stage 8 (City pre-check) is `skipped`, while Nexo City still runs inside Obsidian |
| **exFAT, FAT32 and some network drives** | Not supported | They have no hard links, which undoing an interrupted change needs. Nexo refuses before it writes; keep the vault on the computer's own disk |
| **Windows** | Not supported | Crash-safe vault transactions rely on POSIX file operations (`flock`, descriptor-relative operations, `O_NOFOLLOW`, hard links). `./install.sh` stops at stage 1 with a clear message |

On Windows, the Nexo CLI and `./install.sh` do not run. If you only want Nexo Navigator in Obsidian on Windows, you can install it manually from its ZIP archive (see [Obsidian plugin: manual installation](obsidian.md#manual-installation-zip)).

## Obsidian and mobile

| Surface | Support | Notes |
|---|---|---|
| **Obsidian desktop (1.4+)** | Supported | Required for **Nexo Navigator** (`nexo-navigator`) and **Nexo City** (`nexo-city`). Nexo City also requires WebGL |
| **Obsidian mobile** | Notes only (no plugins) | Both `nexo-navigator` and `nexo-city` declare `isDesktopOnly: true` and are not offered on mobile. Vault notes are plain Markdown and work normally on mobile |
| **Plain editors (no Obsidian)** | Supported for CLI | Every `nexo` command operates on plain Markdown folders |

## AI coding agents

| Aspect | Status |
|---|---|
| Deterministic installer (`./install.sh`) | Tested via automated test suite |
| Entry points (`AGENTS.md`, `CLAUDE.md` → `@AGENTS.md`, `GEMINI.md` → pointer) | Shipped in repository |
| Individual agents (Claude Code, Codex, Gemini, OpenCode, Cursor, …) | **Not** individually tested end-to-end |

Because [`AGENTS.md`](../AGENTS.md) delegates every step to `./install.sh` and [`docs/install/standard.md`](install/standard.md), any agent that can read the repository and run shell commands can follow the same workflow. See [Installing with an AI agent](install/agents.md).

## Other known limitations

- **Network during CLI install:** Nexo makes no network calls at runtime, but `./install.sh` stage 3 runs `pip install` in `$NEXO_HOME/venv`, which may need network access to fetch `setuptools`.
- **Heuristic privacy scanner:** `nexo privacy scan` catches common secret patterns, sensitive filenames, and personal paths; a clean scan does not guarantee that no private data remains.
- **Not a backup system:** Vault transactions guard against crashes and interrupted writes, not disk failure or accidental deletion in another app. Keep independent backups ([Backup and recovery](guides/backup-and-recovery.md)).
- **Adopted vaults (`layout = "custom"`):** Keep their own folder structure; template-specific commands (`nexo vault note`, `nexo vault index`) do not apply to them.
- **Simulated Obsidian UI tests:** Automated behavior and layout tests for Nexo Navigator run in a browser engine against a simulated Obsidian API, not inside a live Obsidian process.
