# Project instructions

This repository is independent of any Nexo vault. Keep this file focused on conventions that apply to this project.

## Before changing files

- Read the project README, architecture notes, and local instructions relevant to the task.
- For significant work, agree on a task contract (`.nexo/skills/nexo-task-contract/SKILL.md`): base revision, allowed paths, shared-file ownership, deliverables, verification, and completion criteria.
- Inspect the active Git worktree. Do not assume the main checkout is the active one.

## Documentation

- This repository's documents are for its users and contributors. Before writing one, check who needs it and whether a document already covers it; update that one.
- Plans, status, research, ideas, decisions and notes for the owner are private. They go in the project's notebook in the owner's vault (`nexo project docs status` says where), or in your final report if there is none. Never commit them, and never leave a report of your work in the repository.
- Public documents say what the software does today. No instructions to the owner, unfinished proposals or diary of the development.
- If you cannot tell whether something is public, treat it as private and ask. `nexo project docs check` finds documents that nobody declared public.

## Verification and persistence

- Run the verification commands required by this project and report their actual results.
- Before integration, check the task scope against its declared base and review the change (`.nexo/skills/nexo-review/SKILL.md`).
- Finish significant work by recording its outcome in the owner's vault or in your report (last part of the same task contract skill).
- Workers must not edit shared status, changelog, or manifest files without explicit exclusive ownership.
- For any non-trivial task, decide yourself whether delegating to workers pays off by following `.nexo/skills/nexo-orchestrate/SKILL.md`; do not ask the user whether to orchestrate. The policy is `.nexo/orchestration.toml` or the user's global one (`nexo orchestrate show`).

Nexo commands are optional. This repository must remain usable without Nexo or an AI agent.
