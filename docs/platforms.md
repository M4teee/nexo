# Platforms and limitations

This page records what is supported, what is tested, and where Nexo stops by design. Installation platform rules come from [the installation standard](install/standard.md#platforms).

## Operating systems

| Platform | Status | Notes |
|---|---|---|
| **macOS** (Apple silicon and Intel) | Supported, tested | Primary development platform; includes built-in JavaScriptCore (`jsc`) for City pre-checks and JS tests |
| **Linux** | Supported by design | Same POSIX code paths; CI runs the test suite and wheel smoke tests on Ubuntu (`ubuntu-latest`). The full `./install.sh` workflow has not been run end-to-end on a physical Linux desktop with Obsidian. Without `node`, stage 8 (City pre-check) is `skipped`, while Nexo City still runs inside Obsidian |
| **Windows 11** (x64 and ARM64) | Experimental | Native, without WSL. CI runs the test suite and a real installation, from PowerShell and CMD, on Windows Server x64 (`windows-latest`). The [checks by hand](#what-has-to-be-checked-by-hand-on-windows) on a computer with Obsidian are still to be done, and ARM64 has not been tried |
| **Windows 10** | Not tested | Nothing in Nexo asks for Windows 11, but Microsoft ended its support in October 2025 |
| **WSL** | As Linux | For a vault inside WSL. If Obsidian runs in Windows, install Nexo in Windows: a vault under `/mnt/c` is not tested |

**Experimental** means that it is complete and tested automatically, and that you should keep a backup and expect to find something: please [report it](https://github.com/M4teee/nexo/issues). It becomes *supported* when the checks by hand pass.

### Where the vault can be

| Disk | macOS and Linux | Windows |
|---|---|---|
| The computer's own disk | Yes | Yes (NTFS or ReFS) |
| A folder that OneDrive synchronizes | — | Yes, with its files kept on the device (*Always keep on this device*). OneDrive can hold a file for a moment: Nexo waits about three seconds, then undoes the change and says so |
| exFAT and FAT32 drives | No: they have no hard links | No: they do not keep the identity of a file that moves |
| Network folders, drives that a cloud program creates (Google Drive) | Not supported | Not supported |

Nexo tries what it needs before each change, and refuses a disk that cannot undo it before writing anything.

### What is different on Windows

- **Installer:** `.\install.cmd`, with the options of `./install.sh`. It needs no administrator rights and no change of the execution policy.
- **Places:** the same as on the other systems, inside your user folder (`%USERPROFILE%\.local`, `%USERPROFILE%\.config\nexo`). Not `AppData`: the Python of the Microsoft Store sees a private copy of it.
- **Skills** are linked with directory junctions, which need no administrator rights.
- **JSON in a command:** Windows PowerShell 5.1 drops the double quotes inside an argument. Agents and people write the change in a file and use `batch FILE` instead; for `nexo degree edit`, which has no `batch`, write each inner quote as `\"`.
- **Check commands of a project** (`nexo work`) run without a shell. `npm test` works; a command that ends in a `.cmd` script cannot carry the characters `" % ! & | < > ^ ( )`. A program named without its folder is looked for in `PATH`, not in the current folder.
- **Names:** Nexo refuses to create a file that Windows cannot hold (`aux.md`, `a:b.md`). A vault that comes from a Mac with such names has to be renamed there first.
- **Vaults in Git:** Git for Windows usually converts line ends when it checks files out (`core.autocrlf`), and Nexo then sees its own templates as edited by you: updates arrive as `.nexo-new` files instead of being applied. Add a `.gitattributes` with `* text=auto eol=lf` to the vault.
- **Long paths:** Nexo reads and writes its own copies beyond 260 characters. Obsidian and other programs may not open notes that deep unless Windows allows [long paths](https://learn.microsoft.com/windows/win32/fileio/maximum-file-path-limitation); `nexo doctor --json` says whether it does (`long_paths`).

### What has to be checked by hand on Windows

On a Windows 11 computer with Obsidian, with a user without administrator rights and, better, with a space or an accent in their name:

1. `.\install.cmd --check`, then the installation, in PowerShell 5.1; the plan and the report can be read, and `nexo` works in a new terminal after the step for `PATH`.
2. Obsidian opens the vault; Nexo Navigator, the degree plan, the study calendar and Nexo City open and save.
3. With a note open in Obsidian and the vault inside OneDrive, change the calendar and undo it.
4. Claude Code and Codex see the linked skills in a new session.
5. An update (`git pull`, `.\install.cmd`), `--uninstall` and `--restore`.
6. The same installation with the Python of the Microsoft Store.

## Obsidian and mobile

| Surface | Support | Notes |
|---|---|---|
| **Obsidian desktop (1.4+)** | Supported | Required for **Nexo Navigator** (`nexo-navigator`) and **Nexo City** (`nexo-city`). Nexo City also requires WebGL |
| **Obsidian mobile** | Notes only (no plugins) | Both `nexo-navigator` and `nexo-city` declare `isDesktopOnly: true` and are not offered on mobile. Vault notes are plain Markdown and work normally on mobile |
| **Plain editors (no Obsidian)** | Supported for CLI | Every `nexo` command operates on plain Markdown folders |

## AI coding agents

| Aspect | Status |
|---|---|
| Deterministic installer (`./install.sh`, `.\install.cmd`) | Tested via automated test suite |
| Entry points (`AGENTS.md`, `CLAUDE.md` → `@AGENTS.md`, `GEMINI.md` → pointer) | Shipped in repository |
| Individual agents (Claude Code, Codex, Gemini, OpenCode, Cursor, …) | **Not** individually tested end-to-end |

Because [`AGENTS.md`](../AGENTS.md) delegates every step to `./install.sh` and [`docs/install/standard.md`](install/standard.md), any agent that can read the repository and run shell commands can follow the same workflow. See [Installing with an AI agent](install/agents.md).

## Other known limitations

- **Network during CLI install:** Nexo makes no network calls at runtime, but `./install.sh` stage 3 runs `pip install` in `$NEXO_HOME/venv`, which may need network access to fetch `setuptools`.
- **Heuristic privacy scanner:** `nexo privacy scan` catches common secret patterns, sensitive filenames, and personal paths; a clean scan does not guarantee that no private data remains.
- **Not a backup system:** Vault transactions guard against crashes and interrupted writes, not disk failure or accidental deletion in another app. Keep independent backups ([Backup and recovery](guides/backup-and-recovery.md)).
- **Adopted vaults (`layout = "custom"`):** Keep their own folder structure; template-specific commands (`nexo vault note`, `nexo vault index`) do not apply to them.
- **Simulated Obsidian UI tests:** Automated behavior and layout tests for Nexo Navigator run in a browser engine against a simulated Obsidian API, not inside a live Obsidian process.
