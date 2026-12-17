---
name: nexo-task-contract
description: Define a bounded, reviewable task for an agent or human contributor and check that a change stays inside it.
---

# Define and check a task contract

1. From the checkout that will receive the work, create the contract outside that checkout:
   `nexo project contract --objective "<objective>" --output <directory outside the checkout>/task.json`.
   It records the current commit as `base_revision` and hashes of local Git configuration, hooks, and excludes.
2. Fill in `allowed_paths` (an empty list allows nothing), `forbidden_paths`, `shared_files` with their exclusive owner in `owned_shared_files`, `deliverables`, `verification` commands, and `completion_criteria`.
   Rules are repository-relative: `src` covers `src` and everything below it, `src/` only paths below it, `*` stays within one path segment, and `**` spans segments.
3. Give each worker its own worktree and non-overlapping allowed paths. Workers must not be able to edit the contract.
4. Before integrating, run `nexo project scope <task.json> --path <worker checkout> --json`. It checks commits since the base, staged and unstaged edits, untracked files, ignored files under forbidden paths, nested `.gitignore`/`.gitattributes`/`.gitmodules`, symlinks leaving the repository, embedded repositories, and Git configuration and hooks. Exit code 1 means violations were found.
