# Nexo skills

Nexo ships provider-independent agent skills defined in [`src/nexo/data/catalog.toml`](../src/nexo/data/catalog.toml). Each skill is a plain Markdown `SKILL.md` file (plus optional standard-library helper scripts) that tells any coding agent how to run a workflow safely on a standard or adopted Nexo vault.

## Skills catalog

| Skill | Package | Purpose | Inputs | Outputs | Dependencies | Agents |
|---|---|---|---|---|---|---|
| `nexo-setup` | `core` | Configure Nexo conversationally: inspect, add, update, or remove packages through `./install.sh` / `nexo packages` | User request in plain language; installer/package JSON reports | Updated installation verified by `nexo packages verify`, plus report | `core` (`nexo` CLI) | Any agent with shell access |
| `nexo-capture` | `knowledge` | Sort items from `10-Inbox/` or user uploads into Knowledge, References, Resources, Projects, or Courses | Vault path; inbox files, URLs, notes, or ideas | New/extended notes, organized files, refreshed indexes (standard layout) | `knowledge`, `core` (`nexo`) | Any agent with file & shell tools |
| `nexo-research` | `knowledge` | Research a question, cross-check primary sources, and save a cited Knowledge note | Topic/question, purpose, vault path, optional sources | Linked note in `30-Knowledge/` with tagged claims + notes in `40-References/` | `knowledge`, `core` (`nexo`); web or user docs | Any agent with file, shell & web/doc tools |
| `nexo-audit` | `knowledge` | Audit vault structure, links, stale status notes, drafts, duplicates, and `.nexo-new` conflicts | Vault path; optional target folder/area | Findings table, approved fixes, before/after `nexo vault audit` counts | `knowledge`, `core` (`nexo`) | Any agent with file & shell tools |
| `nexo-resume` | `knowledge` | Recover verified context, pending tasks, and stale-status warnings for a vault, area, course, or Git project | Target vault/area/course/project path | Concise (<= 6 bullets) brief + proposed session plan | `knowledge`, `core` (`nexo`); optional `git` | Any agent with file & shell tools |
| `nexo-close` | `knowledge` | Verify work, update status in place, record decisions/learnings, refresh indexes, and prepare commit/push without running them | Target project and/or vault path; push intent | Verification results, updated notes, commit/push readiness summary | `knowledge`, `core` (`nexo`); optional `git` | Any agent with file & shell tools |
| `nexo-degree` | `degree` | Import and verify the official degree plan with the user, record course results, promotions, finals, grades, failed attempts and equivalencies, plan periods, migrate to a new curriculum version, open the degree graph | Vault path; the plan source (PDF, URL, spreadsheet, existing plan, the user's description); `nexo degree status`/`check` reports | Draft plan checked and reviewed, confirmed plan in `Plans/`, changes through `nexo degree` commands, answers that separate status, availability and planning | `degree`, `core` (`nexo`); optional `pdftotext` | Any agent with file and shell tools; web access for online plans |
| `nexo-calendar` | `calendar` | Set up the study calendar, build each subject's content from syllabi and notes, load classes, exams and availability, generate and revise the study plan, record sessions, explain choices | Vault path; the user's syllabus, schedule and exam dates; `nexo calendar status`/`sources`/`agenda` reports | Calendar inputs, accepted plan versions and log records through `nexo calendar` commands; agendas and explanations | `calendar`, `core` (`nexo`) | Any agent with file and shell tools |
| `nexo-discover` | `discovery` | Research the discovery inbox: verify claims, compare alternatives and existing coverage, attempt refutation, recommend; record the user's decisions; optional proactive discovery | Vault path; `nexo discover plan`/`status` reports; settings and criteria; web access | Research records in the discovery `Records/` folder, numbered recommendations, status changes via `nexo discover mark` | `discovery`, `core` (`nexo`); optional `orchestration` workers | Any agent with file, shell and web tools |
| `nexo-course` | `academic` | Create, update, or archive a course under `25-Courses/<Course>/` (`Home.md`, syllabus, units, bibliography) | Vault path, course name; optional syllabus/bibliography | Course directory (`theory/`, `practice/`, `exams/`, `sources/`) + `Home.md` | `academic`, `knowledge`, `core`; optional `pdftotext` | Any agent with file & shell tools |
| `nexo-process-class` | `academic` | Convert class material (PDF, PPTX, DOCX, TXT/MD) into a complete, verified study note with a coverage log | Vault path, course, source file(s), optional page range | Study note (`status: draft`), `*.progress.md` coverage log, `Home.md` link | `academic`, `knowledge`, `core`; `python3` (`extract.py`), optional `pdftotext` | Any agent with file & shell tools (vision helps for diagrams) |
| `nexo-study` | `academic` | Interactive study sessions: explain theory, guide assignments, review attempts, exercises, mock exams, quizzes, formula sheets | Vault path, course, topic/problem/attempt, mode | Grounded explanations, hints, feedback; optional saved notes on request | `academic`, `knowledge`, `core`; optional `pdftotext` | Any agent with file tools (vision for handwritten photos) |
| `nexo-work` | `work` | Set up projects conversationally with a standard kickoff, join course projects to their assignment, split work into branches and agents, turn discussions into requirements and decisions, plan tasks, generate and refine grounded implementation prompts, run workflows with gates and approvals, delegate stages by role, record evidence Nexo runs, report verified progress | Vault path; the user's goals; repository (optional); `nexo work show`/`plan`/`context` reports | Projects, tasks, artifacts, prompt versions, sessions, runs and evidence through `nexo work` commands; progress reports separating claims from evidence | `work`, `core` (`nexo`); optional `orchestration`, `development`, Git | Any agent with file and shell tools |
| `nexo-task-contract` | `development` | Create a task contract (`base_revision`, allowed/forbidden paths) and verify scope before integration | Git checkout, task objective, contract output path outside checkout | Task contract JSON + `nexo project scope` pass/fail report | `development`, `core` (`nexo`, `git`) | Any agent with file & shell tools |
| `nexo-review` | `development` | Independently review a change against its task contract without editing files | Task contract, diff from base, `nexo project review-context` | Classified findings (Blocking / Important / Minor) + `APPROVED` / `OBSERVED` verdict | `development`, `core` (`nexo`, `git`) | Any agent with read & shell tools |
| `nexo-wrapup` | `development` | Persist the verified outcome, tests, decisions, risks, and next action of a completed task | Vault path (optional) and task summary fields | Structured wrap-up note in the vault via `nexo project wrapup` (or final report) | `development`, `core` (`nexo`, `git`) | Any agent with shell tools |
| `nexo-orchestrate` | `orchestration` | Orchestrate as the primary model: delegate bounded subtasks by profile, brief workers with contracts, integrate, and verify by risk | Project checkout, task objective, `nexo orchestrate` policy & worker configuration | Routing decisions, worker briefs, verified integration, per-subtask report (and profile/worker updates on approval) | `orchestration`, `development`, `core` (`nexo`, `git`); optional `orca` | Any agent with file & shell tools (auto-launches via Orca or Claude Code subagents; manual handoff otherwise) |

All skills target the standard Nexo layout (`00-System/`, `10-Inbox/`, `20-Projects/`, `25-Courses/`, `30-Knowledge/`, `40-References/`, `50-Resources/`, `90-Archive/`). On adopted vaults (`layout = "custom"`), skills ask where notes and folders belong instead of assuming standard paths.

## How skills are installed

Skill installation is driven by [`src/nexo/data/catalog.toml`](../src/nexo/data/catalog.toml) through `./install.sh` or `nexo packages` (see the [conversational setup protocol](install/protocol.md) and [Packages](packages.md)):

1. Each selected package resolves its skill components from `catalog.toml`.
2. Nexo copies each skill directory (`SKILL.md` and any helper files such as `extract.py`) to `$NEXO_HOME/skills/<id>/` (default `~/.local/share/nexo/skills/<id>/`).
3. Nexo links each installed skill into the user-level skills folder of every selected agent with a verified discovery folder:
   - **Claude Code:** `~/.claude/skills/`
   - **OpenAI Codex:** `$CODEX_HOME/skills/` (default `~/.codex/skills/`)
4. Agents without a verified skills folder (such as Gemini CLI, OpenCode, or Cursor) still use Nexo through `AGENTS.md` / `GEMINI.md`.

Safety guarantees:

- Existing user-authored skills with the same name are never overwritten; they are reported as conflicts.
- Skills edited by the user after installation are never replaced on update (new versions are left beside them) and never deleted on package removal.
- Start a new agent session after installing or updating skills so the agent discovers them.

For Git projects that want repository-local development and orchestration skills (`nexo-task-contract`, `nexo-review`, `nexo-wrapup`, `nexo-orchestrate`), `nexo agent install <repo>` also installs them under `<repo>/.nexo/skills/`.

## Contributing a new skill

Adding a skill requires no changes to the installer:

1. **Create the skill folder** at `src/nexo/data/skills/<id>/SKILL.md` for a vault skill, or `src/nexo/data/agent-skills/<id>/SKILL.md` for a project skill installed by `nexo agent install` (plus any Python 3.11 standard-library helper scripts if needed).
2. **Follow the required format:**
   - YAML frontmatter with `name: <id>` (matching the directory and catalog id) and a one-paragraph `description` (what it does, when to use it, trigger phrases).
   - Standard sections: `## When to use`, `## Inputs`, `## Workflow`, `## Outputs`, `## Safety`, `## Limitations`, `## Dependencies`, `## Agents`.
   - Call only real commands from `src/nexo/cli.py`; keep each `SKILL.md` concise (~120 lines or fewer) and handle both `standard` and `custom` vault layouts.
3. **Register it in `src/nexo/data/catalog.toml`:** add a `[component.<id>]` entry (`kind = "skill"`, `path = "skills/<id>"`, `summary = "..."`) and include `<id>` in the appropriate `[[package]]`'s `components` list.
4. **Respect privacy rules:** write in generic English for any discipline; never include personal names, machine-specific home paths, emails, credentials, specific universities/courses, or private vault extension commands (`nexo run <private>`).
5. **Verify:**
   ```sh
   PYTHONPATH=src python3 -m unittest tests/test_skills.py
   PYTHONPATH=src python3 -m nexo privacy scan .
   ```
