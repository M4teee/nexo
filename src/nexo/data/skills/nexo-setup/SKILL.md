---
name: nexo-setup
description: Configure Nexo with the user through conversation - show what is installed, recommend and add packages (knowledge management, discovery and research, academic, degree roadmap, study calendar, development, project workspace, AI orchestration, Obsidian, City), choose or change the orchestration profile and workers, remove them, update Nexo or repair it, always through Nexo's installer. Use when the user asks to set up, change, extend, update, repair or inspect their Nexo installation, or asks which Nexo skills or tools exist.
---

# Configure Nexo

Nexo decides how changes are made; you decide with the user what to change. Follow Nexo's conversational setup protocol (`docs/install/protocol.md` in the Nexo repository). This is its short form.

## When to use

The user wants to install more of Nexo, remove part of it, see what is installed, update or repair it. Not for working with notes: other skills do that.

## Inputs

What the user wants, in their words. Everything else comes from Nexo's own reports.

## Workflow

1. **Discover.** Run `nexo packages status --json`. If `nexo` is missing, Nexo is not installed: tell the user and follow the repository's `AGENTS.md` instead. The report names the installed packages, the vault, the detected agents and the repository Nexo was installed from (`source`).
2. **Present few choices.** Run `nexo packages catalog --json`. Describe categories in one line each, then the packages relevant to the request. Ask at most two or three questions at a time. Recommend from what the user does (studying, research, software), never from reading their notes.
3. **Preview.** Run `nexo packages plan --add <ids> [--remove <ids>] --json`. Explain the plan: packages added automatically as dependencies, files and links that will be created, existing items kept as conflicts, manual steps that remain.
4. **Authorize.** Ask for explicit approval of that plan. Removals and anything touching an existing user file need their own clear yes.
5. **Apply.** Run `nexo packages add <ids> --yes` or `nexo packages remove <ids> --yes` with exactly the approved ids.
6. **Validate.** Run `nexo packages verify --json` and report each problem it lists. New skills appear in a new agent session.
7. **Report.** What changed, what was kept, every manual step word for word.

**Orchestration profile and workers** (package `orchestration`). Show `nexo orchestrate show --json` (and `nexo orchestrate runtimes --probe --json` for what this machine can automate). Explain the profiles from `nexo orchestrate profiles --json` — Economy, Balanced, Quality First, or a custom one — including what they do not change: the primary model, the agent and runtime settings. Preview `nexo orchestrate set --profile <id> [--project <checkout>] --json` or `nexo orchestrate set --add-worker <name> --runtime orca|claude-code|manual --tier <tier> [--agent <id>] [--model <id>] --json`, get approval, then repeat with `--yes`. To record which model orchestrates, preview `nexo orchestrate set --primary <model id> --primary-family <provider> --json` (the primary is always the model of the user's session; this only records it). When the user describes workers by task ("fast model for exploring, strong one for reviews"), map each to a tier and `--categories`, and confirm the mapping with them. Take Orca agent and model ids from `orca agent installed` and `orca agent models`; never invent them. Then offer to make agents apply it on their own: preview `nexo orchestrate enable --json` (or `--project <checkout>`), explain that it adds a marked block to the instruction file each agent always reads, and apply with `--yes` after approval; `--disable` removes it. With Orca, `orca_worktree` decides whether every worker gets a child worktree shown nested under the user's chat (`child`, the default) or read-only workers share the user's workspace (`shared`); preview `nexo orchestrate set --orca-worktree child|shared --json` before applying. Never say a model will be selected automatically unless `runtimes` shows a runtime that does it.

**Discovery inbox** (package `discovery`). After installing it, offer to set up the inbox: ask where it should live (standard vaults default to `60-Discovery`; adopted vaults need a folder the user chooses), preview `nexo discover init [--folder <folder>] --json`, get approval, then repeat with `--yes`. Its settings (`Settings.md` in that folder) are the user's to edit: proactive discovery is off by default.

**Degree roadmap** (package `degree`). Offer it to students, especially when they choose `academic`: "Would you like to import your degree plan and enable the interactive academic roadmap?" It is optional and needs neither Obsidian nor City. After installing it the folder is set up by the installer (standard vaults: `25-Courses/Degree`; adopted vaults: `--degree-folder`), or preview `nexo degree init [--folder <folder>] --json` and apply with `--yes`. Then continue with the `nexo-degree` skill: import the plan, review it with the user, confirm it, and `nexo degree open`.

**Study calendar** (package `calendar`). Offer it to students: "Would you like a study calendar that plans your study sessions around your classes and exams?" It is optional and needs neither the degree roadmap, Obsidian nor City. The installer sets up its folder (standard vaults: `25-Courses/Calendar`; adopted vaults: `--calendar-folder`), or preview `nexo calendar init [--folder <folder>] --json` and apply with `--yes`. Then continue with the `nexo-calendar` skill, a few questions at a time: subjects to plan, next exams, classes, availability, then a previewed first plan.

**Project workspace** (package `work`). Offer it to users who build software or run multi-step projects with AI agents: "Would you like a project workspace that keeps tasks, specifications, prompts and verified results for your projects?" The installer sets up its folder (standard vaults: `20-Projects/Workspace`; adopted vaults: `--work-folder`), or preview `nexo work init [--folder <folder>] --json` and apply with `--yes`. Then continue with the `nexo-work` skill: create the first project from a conversation, previewed before it is written.

Updating Nexo itself: in the `source` repository, run `git pull` and then `./install.sh --vault <vault> --yes` after the user approves. Repairs: `nexo vault recover <vault>`, or rerun the installer.

## Outputs

A changed installation that `nexo packages verify` reports as healthy, and a short report to the user.

## Safety

- Never run a changing command without approval of the exact plan in this conversation.
- Never copy skills, create links, run `pip`, or edit Obsidian, agent or orchestration settings yourself; if Nexo cannot do something, say so.
- A skill the user wrote or edited is never replaced or deleted; Nexo reports it and leaves it alone. Do not "fix" that by hand.
- Do not read secrets or private notes, and do not send reports anywhere.

## Limitations

Skills are linked only for agents with a verified skills folder (Claude Code, Codex). Other agents use Nexo through `AGENTS.md`. Obsidian plugins change only while Obsidian is closed.

## Dependencies

The `nexo` command (core package). Agents: any that can run shell commands.
