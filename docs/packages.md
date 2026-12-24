# Nexo packages

Nexo organizes its capabilities into modular packages declared in [`src/nexo/data/catalog.toml`](../src/nexo/data/catalog.toml). `./install.sh` (`.\install.cmd` on Windows) and `nexo packages` read the same catalog so humans and AI agents choose, preview, add, or remove features through one deterministic workflow (see the [conversational setup protocol](install/protocol.md)).

To add or remove a package, ask your agent ("add the academic package", "what do I have installed?"); it previews the change and runs the installer after you approve.

## Starter (recommended) configuration

Running `./install.sh --vault ~/Documents/Nexo` (`.\install.cmd --vault "$HOME\Documents\Nexo"` on Windows) on a new setup (or passing `--packages recommended`) installs the starter set, for a student:

- **`core`** (required, cannot be removed)
- **`knowledge`** (capture, research and session skills)
- **`academic`** (courses, class notes, study sessions)
- **`degree`** (the degree roadmap)
- **`calendar`** (the study calendar)
- **`obsidian`** (Nexo Navigator, with the pages in tabs, and the Nexo CSS snippet)

The others (`discovery`, `development`, `work`, `orchestration` and `city`) can be added during setup or at any time later. If you do not study, pass only what you want, for example `--packages knowledge,obsidian` (on Windows, replace `./install.sh` with `.\install.cmd` and `~/Documents/Nexo` with `"$HOME\Documents\Nexo"`):

```sh
# During installation from a clone
./install.sh --check --vault ~/Documents/Nexo --packages recommended,work
./install.sh --vault ~/Documents/Nexo --packages recommended,work

# After installation
nexo packages plan --add work --json
nexo packages add work --yes
nexo packages remove work --yes
```

Dependencies listed under `requires` are resolved automatically (for example, selecting `academic` includes `knowledge` and `core`; selecting `city` includes `obsidian` and `core`).

## Package catalog

All packages support macOS (`darwin`), Linux (`linux`), and Windows (experimental). See [Platforms](platforms.md).

### Core (`category = "core"`)

#### `core` — Nexo core *(required, recommended)*
The `nexo` CLI, your vault, its safety mechanisms, and the setup skill.
- **Requires:** none
- **Components:** `cli` (builtin), `vault` (builtin), `config` (builtin), `nexo-setup` (skill)
- **Prerequisites:** `python3` (required — Python 3.11 or newer runs Nexo)

### Productivity (`category = "productivity"`)

#### `knowledge` — Knowledge management *(recommended)*
Skills to capture, research, organize, resume, and close work in your vault.
- **Requires:** `core`
- **Components:** `nexo-capture`, `nexo-research`, `nexo-audit`, `nexo-resume`, `nexo-close` (skills)
- **Prerequisites:** none

#### `discovery` — Discovery and research pipeline *(optional)*
A [discovery inbox](discovery.md) where you paste links and ideas without sorting them, and a research skill that later verifies, compares, tries to refute and recommends each one; you accept, reject or defer, and the reasons are kept. Optional proactive discovery. The installer sets up the inbox (`60-Discovery/` on standard vaults; on adopted vaults, the folder given with `--discovery-folder`); when the package is added without the installer, the agent runs `nexo discover init`.
- **Requires:** `core`
- **Components:** `nexo-discover` (skill, with `references/research-method.md` and `references/worker-brief.md`)
- **Prerequisites:** none (research needs an agent with web access)

### Academic (`category = "academic"`)

#### `academic` — Academic workflows *(recommended)*
Courses, class notes from slides, PDFs and transcripts of recorded lectures, study sessions that start from memory, graded attempts, mock exams, and a bank of missed questions with spaced review, for students of any discipline. Includes two standard-library programs: a text extractor (`extract.py`: PPTX, DOCX, PDF, SRT, VTT, plain text) and the question bank (`review.py`).
- **Requires:** `knowledge` (and transitively `core`)
- **Components:** `nexo-course`, `nexo-process-class`, `nexo-study` (skills)
- **Prerequisites:** `pdftotext` (optional — extracts text from PDFs via poppler; PPTX and DOCX need nothing)

#### `degree` — Degree roadmap *(recommended)*
The [degree roadmap](degree.md): import your official degree plan (PDF, web page, spreadsheet or by hand), review every subject, year and prerequisite with your agent before it is confirmed, fill your history from your transcript if you are already studying, record course results, promotions, finals, grades, failed attempts and equivalencies, plan your own path, move to new curriculum versions without losing history, and explore and edit it all in an interactive graph — in Obsidian (*Nexo: Degree plan*, with the `obsidian` package) or in your browser (`nexo degree open`, no Obsidian needed): build or correct the plan, record grades and plan periods without a terminal. The installer creates the degree folder (`25-Courses/Degree/` on standard vaults; `--degree-folder` on adopted ones). Offered to students together with `academic`, but independent of it.
- **Requires:** `core`
- **Components:** `nexo-degree` (skill, with references for importing the plan, its format, and the transcript)
- **Prerequisites:** `pdftotext` (optional — reads plans published as PDF when the agent cannot read PDFs itself)

#### `calendar` — Study calendar *(recommended)*
The [study calendar](calendar.md): classes, exams, finals and deadlines in one calendar, and a daily study plan made by Nexo's deterministic scheduler from each subject's content (theory units, practical work, assignments), your availability and your deadlines; it adapts when sessions are missed, take longer or exams move, keeping every plan version and every record. Month, week and agenda views with filters and drag-and-drop rescheduling in Obsidian (*Nexo: Study calendar*, with the `obsidian` package) or in your browser (`nexo calendar open`). The installer creates the calendar folder (`25-Courses/Calendar/` on standard vaults; `--calendar-folder` on adopted ones). Independent of `degree` and `academic`; uses the degree roadmap's subjects when it is there. Removing it keeps the calendar folder and its history.
- **Requires:** `core`
- **Components:** `nexo-calendar` (skill, with `references/changes.md`)
- **Prerequisites:** none

### Development (`category = "development"`)

#### `development` — Software development *(optional)*
Bounded tasks with a contract, a scope check and a wrap-up note, and reviews by someone who does not know the conversation, for Git projects, using `nexo project` commands.
- **Requires:** `core`
- **Components:** `nexo-task-contract`, `nexo-review` (skills)
- **Prerequisites:** `git` (required — `nexo project` commands read Git state)

#### `work` — Project workspace *(optional)*
The [project workspace](work.md): projects with or without a repository, tasks with dependencies, grouped in deliveries, specifications and decisions, implementation prompts written from what is recorded, with their gaps, AI workflow templates with gates and approvals, role-based delegation through the orchestration profile, and evidence Nexo runs itself. The `nexo-work` skill lets your agent discuss, plan and report with you; the [page](work.md#the-projects-page), in Obsidian (*Nexo: Projects*, with the `obsidian` package) or in your browser (`nexo work open`), is where you see what waits for you, approve it, move tasks and group them. The installer creates the workspace folder (`20-Projects/Workspace/` on standard vaults; `--work-folder` on adopted ones). Each project also gets a [private notebook](project-documentation.md), and the `nexo-docs` skill keeps your plans and decisions there and the public documentation in the repository. Removing the package keeps the workspace and its projects.
- **Requires:** `core`
- **Components:** `nexo-work` (skill, with references for changes, workflows, the kickoff, lanes and web delivery), `nexo-docs` (skill)
- **Prerequisites:** `git` (optional — repository inspection, scope checks)

### Agents (`category = "agents"`)

#### `orchestration` — AI orchestration *(optional)*
[AI orchestration](orchestration.md): your main model orchestrates while configured workers take bounded tasks under an Economy, Balanced, Quality First, or custom profile (`nexo orchestrate`). Works with Orca workers, Claude Code subagents, or manual worker sessions in any agent; Nexo never launches models or tracks tokens.
- **Requires:** `development` (and transitively `core`)
- **Components:** `nexo-orchestrate` (skill, with `references/runtimes.md` and `references/worker-brief.md`)
- **Prerequisites:** `orca` (optional — starts workers with a chosen agent and model; without it workers are subagents or started by hand)

### Obsidian (`category = "obsidian"`)

#### `obsidian` — Obsidian integration *(recommended)*
[Nexo Navigator](obsidian.md) (sidebar file navigator with focus mode; with `degree`, `calendar` and `work`, also the degree plan, study calendar and projects tabs) and the restrained light/dark Nexo CSS snippet (`nexo.css`). Standard vaults include them in the template; adopted vaults get them copied and enabled only while Obsidian is closed.
- **Requires:** `core`
- **Components:** `nexo-navigator` (obsidian-plugin), `nexo-snippet` (`nexo`, obsidian-snippet)
- **Prerequisites:** `obsidian` (optional — the desktop editor that runs the plugins)

### City (`category = "city"`)

#### `city` — Nexo City *(optional)*
[Nexo City](city.md), the read-only 3D city generated from your vault's folders, notes, links, and agent skills. Desktop only (WebGL). Standard vaults include the plugin turned off; the package turns it on.
- **Requires:** `obsidian` (and transitively `core`)
- **Components:** `nexo-city` (obsidian-plugin)
- **Prerequisites:** none beyond `obsidian` (optional `jsc` on macOS, or `node` on Linux and Windows, for the CLI preview check outside Obsidian)

## Tools and dependencies

Nexo and AI agents following `AGENTS.md` **never install system software silently**. When a prerequisite is missing, the installer reports it and tells you the exact command or download link so you decide whether to install it.

| Tool | Needed by | Required / Optional | How to install (macOS) | How to install (Linux) | How to install (Windows) |
|---|---|---|---|---|---|
| `python3` (3.11+) | `core` | **Required** | `brew install python@3.13` (or from <https://www.python.org>) | Debian/Ubuntu: `sudo apt install python3 python3-venv`<br>Fedora: `sudo dnf install python3` | <https://www.python.org/downloads/windows/> or `winget install Python.Python.3.13` |
| `git` (2.31+) | `development` (and `orchestration`) | **Required** for `development` / `orchestration`; optional otherwise | `xcode-select --install` or `brew install git` | Debian/Ubuntu: `sudo apt install git`<br>Fedora: `sudo dnf install git` | From <https://git-scm.com> |
| `orca` | `orchestration` | **Optional** (launches workers with chosen agent/model; works without it via subagents or manual sessions) | Installed separately by the user if desired (Nexo does not install Orca) | Installed separately by the user if desired (Nexo does not install Orca) | Installed separately by the user if desired (Nexo does not install Orca) |
| `pdftotext` (poppler) | `academic` (`nexo-process-class`, `extract.py`), `degree` (PDF plans) | **Optional** (needed for PDFs; PPTX/DOCX need nothing) | `brew install poppler` | Debian/Ubuntu: `sudo apt install poppler-utils`<br>Fedora: `sudo dnf install poppler-utils` | Optional (needed only for PDFs; PPTX/DOCX need nothing) |
| Obsidian (1.4+ desktop) | `obsidian`, `city` | **Optional** (recommended editor; required to run plugins) | Download directly from <https://obsidian.md> | Download directly from <https://obsidian.md> | Download directly from <https://obsidian.md> |

See [Skills](skills.md) for every skill included in these packages and [Conversational setup protocol](install/protocol.md) for how agents present and apply package selections.
