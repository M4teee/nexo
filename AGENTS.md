# Nexo — instructions for AI agents

Nexo runs a student's degree from an Obsidian vault, together with their AI agent: a provider-independent CLI, agent skills, a vault template and two Obsidian plugins (Nexo Navigator and the optional Nexo City). This file is the entry point for any coding agent (Claude Code, Codex, Gemini, OpenCode, Cursor…). It has two parts: **installing Nexo for a user**, and **contributing to this repository**.

## Part 1 · Installing Nexo for a user

When the user asks to download, install, set up, upgrade or repair Nexo (if you are not inside a clone yet: `git clone https://github.com/M4teee/nexo.git` into a folder the user agrees on, then `cd` into it and continue here), follow the official standard in [`docs/install/standard.md`](docs/install/standard.md). Do not improvise another setup: no hand-made venvs, no copying plugin files, no editing Obsidian's settings by hand. The executable workflow is `./install.sh`; it implements every stage of the standard and is safe to rerun. Agree on what to install with the user by following the [conversational setup protocol](docs/install/protocol.md): it maps every question and every change to an installer operation (`--check`, `--catalog`, `--packages`, `--remove`, `--status`) or, for the AI orchestration profile and workers, to `nexo orchestrate set`.

1. **Inspect before acting.** Read `docs/install/standard.md`. Check the OS (`uname -s`), whether `nexo` already exists (`command -v nexo && nexo --version`), whether `~/.config/nexo/config.toml` exists, and which vault the user means. Never guess a vault: ask for its path if the user did not give one. Do not read the vault's notes; the installer does what is needed.
2. **Choose and plan.** Present the package categories from `./install.sh --catalog --json` (core is always installed; the recommended set is the default) and ask what the user needs, a few questions at a time. Run `./install.sh --check --vault <path> --packages <ids> --json` and show the user what it will do. If the path is an existing folder that is not a Nexo vault, the installer refuses it: ask the user whether to adopt it (`--adopt` keeps all its notes and structure) or to choose a new path. Adoption is the user's decision, never yours.
3. **Install.** After the user approves that plan, run `./install.sh --vault <path> --packages <ids> --yes` (in a sandboxed agent, ask the user to approve running it with write access outside the workspace and network for `pip`) (add `--adopt` only with the user's approval). Prerequisite failures name the exact fix; installing system software (Python, Obsidian) needs the user's permission, and Obsidian is always downloaded by the user from <https://obsidian.md>.
4. **Recover, don't work around.** If a stage fails, read its message, fix the cause, and run the same command again: every stage is idempotent and resumes. Use only the recovery paths in the standard (`nexo vault recover`, `nexo vault rollback`, `./install.sh --restore`). If something cannot be fixed safely, stop and explain.
5. **Report.** Finish with the installer's report, in your own words but complete: what was installed, what was configured, every manual action (word for word), and the vault path. Say "installed" only when the report has no failed stage; otherwise say what is missing.

Never, during an installation: delete, move, rename or rewrite the user's notes or attachments; overwrite an existing vault or configuration file; touch other Obsidian plugins, themes or their settings; run `--force`-style flags, `rm -rf`, `git reset --hard` or `git clean`; read secrets (`.env*`, `~/.ssh`, keychains, tokens); upload or publish anything; print private note contents in your answer. A `.nexo-new` file is a conflict for the user to review, not something to delete.

## Part 2 · Contributing to this repository

Product principle: end users talk to an AI agent, and the agent runs Nexo for them. Design every feature so an agent can drive it end to end (`--json` output, preview without `--yes`, then apply after the user approves, actionable errors), let skills carry the workflow, and write user documentation that leads with what to tell the agent; CLI commands are the agent's interface, shown as what the agent runs. Users may still use the CLI directly.

Keep user vaults outside this repository. Never copy personal notes, credentials, private machine paths, real vault structures or academic materials into product artifacts; use synthetic fixtures (`city/tools/demo_vault.py`, temporary directories).

- Development environment: `./install.sh --dev` (or `python -m pip install -e .`).
- Plugins: after editing `obsidian-plugin/` run `python scripts/build_obsidian_plugin.py`; after editing `city/` run `python scripts/build_city_plugin.py`. After changing a command run `python scripts/build_cli_reference.py`. The bundles and the reference are committed and tests fail when they are stale. Visual changes: `obsidian-plugin/tests/*.html` (see `CONTRIBUTING.md`).
- Verify: `python3 scripts/run_tests.py && PYTHONPATH=src python3 -m nexo privacy scan . && git diff --check` (Python 3.11+)

Before editing: read `docs/architecture.md`; if `.agents/local/` exists (maintainer notes, not versioned), read its `estado.md` and `decisiones.md`. Follow `CONTRIBUTING.md`: standard library only at runtime, Python 3.11+. Preserve unrelated changes. Do not commit, publish or install globally unless asked.

After editing: report the actual results of the verification command. Update `docs/architecture.md` when a change alters the design, `docs/install/standard.md` when it changes installation, and `CHANGELOG.md` for user-visible changes.
