---
name: nexo-setup
description: Install, change, update, repair or inspect Nexo itself through its installer - packages, agent skills, orchestration setup, plugins. Use for "add the academic package", "update Nexo", "Nexo is broken", "remove Nexo City", or "which Nexo skills do I have?".
---

# Configure Nexo

Nexo decides how changes are made; you decide with the user what to change. Follow Nexo's conversational setup protocol (`docs/install/protocol.md` in the Nexo repository, or <https://github.com/M4teee/nexo/blob/main/docs/install/protocol.md>). This is its short form.

## When to use

The user wants to install more of Nexo, remove part of it, see what is installed, update or repair it. Not for working with notes: other skills do that.

## Inputs

What the user wants, in their words. Everything else comes from Nexo's own reports.

## Workflow

1. **Discover.** Run `nexo packages status --json`. If `nexo` is missing, Nexo is not installed: tell the user and follow the repository's `AGENTS.md` instead. The report names the installed packages, the vault, the detected agents and the repository Nexo was installed from (`source`).
2. **Present few choices.** Run `nexo packages catalog --json`. Describe categories in one line each, then the packages relevant to the request. Ask at most two or three questions at a time. Recommend from what the user does (studying, research, software), never from reading their notes: with `academic` offer `degree` and `calendar` too; to people who build software or run long projects, `work`.
3. **Preview.** Run `nexo packages plan --add <ids> [--remove <ids>] --json`. Explain the plan: packages added automatically as dependencies, files and links that will be created, existing items kept as conflicts, manual steps that remain.
4. **Authorize.** Ask for explicit approval of that plan. Removals and anything touching an existing user file need their own clear yes.
5. **Apply.** Run `nexo packages add <ids> --yes` or `nexo packages remove <ids> --yes` with exactly the approved ids.
6. **Validate.** Run `nexo packages verify --json` and report each problem it lists. New skills appear in a new agent session.
7. **Report.** What changed, what was kept, every manual step word for word.

**First steps of a package.** `discovery`, `degree`, `calendar`, `work` and `orchestration` have something to set up after installing them (a folder, a profile, workers). Follow [the first steps](references/packages.md), only for the packages the user has just added or asks about.

**Which skill does what.** Answer from the `components` of `nexo packages catalog --json`: each skill has a summary and belongs to a package. Name only what the report lists.

**Updating Nexo**: in the `source` repository, run `git pull` and then `./install.sh --vault <vault> --yes` (`.\install.cmd` on Windows) after the user approves. A skill that Nexo no longer ships is removed in the update, unless the user edited it. **Repairs**: `nexo vault recover <vault>`, or rerun the installer. **"Undo that"**: `nexo vault rollback <vault> --json` lists the changes that can be undone (updates, calendar, degree, projects, discovery); show which one, then repeat it with its id.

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
