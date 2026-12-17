# Use Nexo with Orca

Orca is optional. Nexo's vault and project commands work with Orca closed, and the CLI does not call Orca APIs.

This guide was checked against the installed Orca CLI **1.4.312** on 2026-12-17 using `orca --help`, the version-matched `orca skills get orca-cli` guide, and command help for repo add, worktree create, agent launch, agent installed, agent models, and status. Orca may change; confirm a command with `orca <command> --help` before adapting it.

## Register a repository

From a terminal, run:

```sh
orca repo add --path /absolute/path/to/project --json
orca repo list --json
```

The default kind is Git. Use `--kind folder` for a plain folder workspace.

## Create an isolated worktree

From an Orca-managed project context, create a worktree without starting an agent:

```sh
orca worktree create --name bounded-task --no-parent --json
```

Or choose a registered repository explicitly with `--repo path:/absolute/path/to/project`. Omit `--base-branch` to use its default base. Run `nexo project check --path <worktree>`; Nexo reads the profile from the worktree, or from the main checkout if the worktree has none, and inspects the worktree's own files and diff.

Before dispatch, create a task contract outside the worktree (`nexo project contract --path <worktree> --objective "…" --output ../contracts/task.json`) and fill in its allowed paths, as described in [Projects and task contracts](projects.md). Give each worker a separate worktree and explicit ownership of shared files. Workers return isolated changes and wrap-ups; the coordinator reviews scope and diff, integrates accepted changes, then updates shared status or changelog files.

## Start and inspect an agent

To start an agent in a new worktree, Orca 1.4.312 supports:

```sh
orca worktree create --name bounded-task --no-parent --agent <installed-agent-id> --prompt "<task contract and allowed paths>" --json
```

To start one in an existing worktree, use `orca agent launch --agent <installed-agent-id> --worktree path:/absolute/worktree --prompt "..." --json`. Discover valid IDs with `orca agent installed --json`; discover current model choices with `orca agent models --agent <id> --json`. Do not hardcode model IDs. Orca reports whether the launch opened a chat or terminal and why.

For a lost launch response, reuse the same command with the operation ID returned by Orca's error and `--retry-launch`; do not launch a duplicate. Inspect worktree and agent state before retrying an ambiguous request.

## Review, integrate, and persist

Run `nexo project review-context ../contracts/task.json --path <worktree> --json` to combine scope results, the declared contract, and project context for a separate reviewer. A human or external agent environment can review the diff; Nexo does not dispatch reviewers. Run `nexo project scope ../contracts/task.json --path <worktree>` again before integration, run the project's own verification, integrate accepted work using your chosen Git workflow, and persist a `nexo project wrapup` in the vault. Do not let parallel workers edit shared status documents concurrently.

If an agent fails or is blocked, inspect its workspace and transcript in Orca, preserve any useful isolated work, revise the contract, and relaunch only after resolving the specific blocker. Manual Git workflows and other agent tools remain supported.
