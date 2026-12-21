# Conversational setup protocol

This protocol is how any AI agent configures Nexo with a user through conversation. The agent decides **what** should happen together with the user; Nexo decides **how** approved changes are executed, through the one installer described in the [installation standard](standard.md). The protocol adds no second installation path: every operation below is an option of `./install.sh` or the equivalent `nexo packages` command, both backed by the same code (`src/nexo/packages.py`) and the same [package catalog](../packages.md).

An agent following this protocol never writes Nexo files itself, never edits Obsidian or agent configuration by hand, and never runs a changing command the user has not approved in the conversation.

## Operations

All operations print one JSON object with `--json` and exit with Nexo's codes (0 ok, 1 ran with problems, 2 invalid input, 3 conflict, 4 recovery needed). Read operations write nothing anywhere.

| # | Operation | Command (from the clone) | After installation, from anywhere | Writes |
|---|---|---|---|---|
| 1 | Discover environment and existing installation | `./install.sh --check --json` | `nexo packages status --json` | no |
| 2 | Read the catalog and detected agents | `./install.sh --catalog --json` | `nexo packages catalog --json` | no |
| 3 | Plan a configuration | `./install.sh --check --vault PATH --packages IDS [--agents IDS] --json` | `nexo packages plan --add IDS [--remove IDS] [--agents IDS] --json` | no |
| 4 | Apply an approved plan | `./install.sh --vault PATH --packages IDS [--agents IDS] --yes` | `nexo packages add IDS [--agents IDS] --yes` | yes |
| 5 | Remove optional packages | `./install.sh --vault PATH --remove IDS --yes` | `nexo packages remove IDS --yes` | yes |
| 6 | Status and integrity | `./install.sh --status --json` | `nexo packages status --json` / `nexo packages verify --json` | no |
| 7 | Upgrade | `git pull`, then `./install.sh --vault PATH --yes` | — | yes |
| 8 | Recover | see [recovery](standard.md#recovery) | `nexo vault recover PATH` | yes |
| 9 | Orchestration profile and workers (package `orchestration`) | — | `nexo orchestrate profiles\|runtimes --json`; preview `nexo orchestrate set --profile ID [--project DIR] --json`, apply with `--yes` (same for `--add-worker`) | only with `--yes` |
| 10 | Discovery inbox (package `discovery`) | — | preview `nexo discover init [--folder DIR] --vault PATH --json`, apply with `--yes` | only with `--yes` |
| 11 | Degree roadmap (package `degree`) | `./install.sh --vault PATH --packages degree [--degree-folder DIR] --yes` | preview `nexo degree init [--folder DIR] --vault PATH --json`, apply with `--yes`; then the `nexo-degree` skill (import, review, confirm) | only with `--yes` |
| 12 | Study calendar (package `calendar`) | `./install.sh --vault PATH --packages calendar [--calendar-folder DIR] --yes` | preview `nexo calendar init [--folder DIR] --vault PATH --json`, apply with `--yes`; then the `nexo-calendar` skill (subjects, content, availability, first plan) | only with `--yes` |

`IDS` is a comma-separated list of package ids (`knowledge,academic`) or `recommended`. `--packages` only adds: packages already installed stay installed. Without `--packages`, a first installation uses the recommended selection and a later run keeps the installed set. `--packages` replaces that default, so a first installation that wants the starter set plus academic workflows passes `--packages recommended,academic`. `--agents` names the agents whose skill folders get the skills (`claude,codex`); by default, every detected agent with a verified skills folder.

## The conversation

The agent moves through these steps in order. It may skip a step whose answer it already has, but it never skips step 6.

1. **Discover.** Run operation 1 and read the result: OS, prerequisites, whether Nexo, a vault or a configuration already exist, which agents are installed and which packages are present. Do not read the user's notes.
2. **Know yourself.** Decide which of these the agent can do: run shell commands, ask the user questions, show long text. An agent that cannot run commands follows the same steps by telling the user which command to run and reading back its output.
3. **Introduce.** In a few sentences, say what Nexo is and what is already on this machine. Then run operation 2 and present the **categories**, not every component: core (always), knowledge management, discovery and research, academic (course workflows, the degree roadmap and the study calendar), development, AI orchestration, Obsidian, City. One line each, from the catalog's `summary`, marking which are recommended.
4. **Ask what the user wants.** Ask at most two or three questions at a time, for example: what the vault is for (study, work, research, software, personal notes), whether they already have an Obsidian vault, which agents they use. Recommend packages from the answers: a student gets `academic` and is offered `degree` ("Would you like to import your degree plan and enable the interactive academic roadmap?") and `calendar` ("Would you like a study calendar that plans your study sessions around your classes and exams?"), both optional and independent of each other; someone who writes software gets `development`; someone who keeps finding tools, articles or ideas they want evaluated later gets `discovery`; someone who works with several AI agents or models, or wants to spend fewer tokens of an expensive model, gets `orchestration`; almost everyone gets the recommended set. Explain a package in detail (`description`, `components`, `prerequisites`) only when the user asks or when it matters for a decision.
5. **Choose the vault.** Ask for the path. Never guess. If operation 3 reports an existing non-Nexo folder, explain adoption (its notes and structure are kept; only `.nexo/`, plugins and settings entries are added) and ask whether to adopt it or choose another path.
6. **Preview and authorize.** Run operation 3 with the chosen packages and present the plan in plain language: packages and why each is included (dependencies resolved automatically, e.g. "City needs the Obsidian integration"), what will be created or changed and where, existing resources affected (an existing skill with the same name is kept and reported, never replaced), manual steps that will remain. Ask for explicit approval of this plan. Adoption and removals need their own explicit yes.
7. **Apply.** Run operation 4 (or 5) with exactly the approved selection and `--yes`. In a sandboxed agent, ask the user to allow the command to write outside the workspace and to use the network for `pip`.
7b. **Orchestration (only when `orchestration` was installed).** Run operation 9 read-only first: `nexo orchestrate runtimes --probe --json` tells what this machine can automate (Orca starts workers with a chosen agent and model; Claude Code uses its own subagents; anything else means workers the user starts by hand). Present the profiles from `nexo orchestrate profiles --json` in one line each: **Economy** (cheap or free workers for bounded work, fewest primary tokens), **Balanced** (the default: selective delegation, risk-based verification), **Quality First** (stronger workers, independent review of risky changes), **Custom** (the user's own rules). Say what a profile changes (when and to which configured workers work is delegated, parallelism, verification) and what it does not (the primary model, the agent, any runtime setting), and that models are used only from the workers the user configures. Ask which profile, whether it applies everywhere or to one project, and which workers they have (for Orca, offer the ids from `orca agent installed` and `orca agent models`; never invent model names). With Orca, mention that by default every worker gets a child worktree shown as a tree under their chat (`orca_worktree = "child"`), and offer `shared` if they prefer read-only workers in their own workspace. Then offer `nexo orchestrate enable` (preview, then `--yes`): without that always-loaded instruction, agents often do large tasks themselves because their runtimes default to not starting workers. Skip worker questions if the user prefers the sensible default: no workers, so everything stays with the primary model until they add some. Preview each `nexo orchestrate set` without `--yes`, get approval, then apply with `--yes`.
7c. **Discovery inbox (only when `discovery` was installed).** The installer sets up the inbox in stage 5: on a standard vault in `60-Discovery/` (or the folder given with `--discovery-folder`); on an adopted vault only when you pass `--discovery-folder`, so ask the user which folder to use before step 6. When `discovery` is added later without the installer, preview operation 10 without `--yes`, get approval, apply with `--yes`. Mention that proactive discovery is off until they change `proactive` in the folder's `Settings.md`.
7d. **Degree roadmap (only when `degree` was installed).** The installer sets up the degree folder in stage 5 (`25-Courses/Degree/` on a standard vault, or `--degree-folder`; on an adopted vault only with `--degree-folder`, so ask first and suggest a new folder inside the area where the user keeps their courses or degree material, never an existing folder with their files). When `degree` is added later without the installer, preview operation 11 without `--yes`, get approval, apply. Then, if the user wants, continue with the `nexo-degree` skill: find the official plan (local file, URL, spreadsheet or by hand), extract it, review subjects, years and prerequisites with the user, confirm it; if the user is already studying, ask for their transcript and fill the history from it (previewed, recorded after their approval); and open the graph (in Obsidian, tell the user to run *Nexo: Degree plan*; otherwise `nexo degree open`). A user who prefers to type the plan themselves gets the graph right away: it creates and edits the plan without a terminal. Nothing about the plan is confirmed without the user's review.
7e. **Study calendar (only when `calendar` was installed).** The installer sets up the calendar folder in stage 5 (`25-Courses/Calendar/` on a standard vault, or `--calendar-folder`; on an adopted vault only with `--calendar-folder`, so ask first and suggest a new folder, never an existing folder with the user's files). When `calendar` is added later without the installer, preview operation 12 without `--yes`, get approval, apply. Then, if the user wants, continue with the `nexo-calendar` skill progressively: `nexo calendar sources` (subjects from the degree roadmap and course folders, when present), which subjects to plan automatically, their next exams and deadlines, the class schedule and study availability; the content of each subject from the syllabus or notes, shown to the user before it is written; then a previewed first plan, accepted only after the user's approval. Advanced settings can wait. Removing the package never deletes the calendar folder or its history.
8. **Validate.** Read the report. Run operation 6 to confirm that each skill is linked where its agents discover it. Tell the user to start a new agent session for newly installed skills to appear.
9. **Report.** What was installed and configured, every manual action word for word, and how to change it later ("ask me to add or remove a Nexo package").
10. **Recover.** If a stage failed: explain the message, fix the cause if it is safe and within the approved plan (otherwise ask), and run the same command again. Use only the recovery commands of the standard.

Later conversations ("add the academic package", "remove development", "update Nexo", "what do I have installed?") start at step 1 and go straight to the relevant operation, always through step 6 before any change. The `nexo-setup` skill, installed with the core package, carries this protocol for agents that read skills.

## Rules

- **Authorization.** Operations 4, 5, 7 and 8, and 9, 10 and 11 with `--yes`, change the machine; run them only after the user approved that exact change in the conversation. Never pass `--adopt`, `--remove` or `--yes` on your own initiative.
- **One execution path.** Do not run `pip`, copy skill folders, create symbolic links, edit `community-plugins.json`, `appearance.json` or agent configuration files yourself. If the installer cannot do something, say so; do not work around it.
- **Existing resources.** A user's own skill, plugin or file with a name Nexo wants is never overwritten: the plan and the report list it as a conflict. Skills the user edited after installation are not replaced by updates (the new version is left beside them) and not deleted by removals.
- **Privacy.** Do not read note contents to recommend packages; ask the user. Reports contain paths on the user's machine; do not send them anywhere.
- **Idempotency.** Every operation can be repeated. Applying the same plan twice changes nothing the second time; an interrupted apply is finished by running it again.

## Outputs agents rely on

- `--catalog --json`: `{ "packages": [{ id, name, category, summary, description, required, recommended, requires, components, prerequisites, installed, installed_version }], "components": {...}, "agents": [{ id, name, detected, skills_dir, verified, usable }] }`.
- `--check --json` (plan): the stage list of the standard plus `packages: { selected, resolved, added_by_dependency, already_installed, to_install, to_remove, conflicts }` and `agents`.
- `--status --json`: installed packages with versions, each skill with its integrity (`ok`, `modified`, `missing`, `not-installed`) and its links per agent (`ok`, `missing`, `foreign`, `manual`).

Field lists are stable additions to the formats in the standard; agents must ignore fields they do not know.

## Agent compatibility

| Agent | Reads the protocol through | Skills installed into | Status |
|---|---|---|---|
| Claude Code | `CLAUDE.md` → `AGENTS.md` | `~/.claude/skills/` | supported; discovery folder verified |
| OpenAI Codex | `AGENTS.md` | `$CODEX_HOME/skills/` (default `~/.codex/skills/`) | supported; discovery folder verified |
| Gemini CLI | `GEMINI.md` → `AGENTS.md` | none (instructions only) | protocol usable; skills not installed |
| Others with a shell (OpenCode, Cursor…) | `AGENTS.md` | none (instructions only) | protocol usable; untested |

"Verified" means the folder was confirmed against the agent's own discovery code on a real installation; whether a given model then chooses to use a skill is up to the agent. See [agent compatibility](agents.md).
