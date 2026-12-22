# Project instructions

This repository is independent of any Nexo vault. Keep this file focused on conventions that apply to this project.

## Before changing files

- Read the project README, architecture notes, and local instructions relevant to the task.
- For significant work, agree on a task contract (`.nexo/skills/nexo-task-contract/SKILL.md`): base revision, allowed paths, shared-file ownership, deliverables, verification, and completion criteria.
- Inspect the active Git worktree. Do not assume the main checkout is the active one.

## Verification and persistence

- Run the verification commands required by this project and report their actual results.
- Before integration, check the task scope against its declared base and review the change (`.nexo/skills/nexo-review/SKILL.md`).
- Finish significant work by recording its outcome (last part of the same task contract skill).
- Workers must not edit shared status, changelog, or manifest files without explicit exclusive ownership.
- For any non-trivial task, decide yourself whether delegating to workers pays off by following `.nexo/skills/nexo-orchestrate/SKILL.md`; do not ask the user whether to orchestrate. The policy is `.nexo/orchestration.toml` or the user's global one (`nexo orchestrate show`).

Nexo commands are optional. This repository must remain usable without Nexo or an AI agent.
