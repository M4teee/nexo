# Runtimes: who actually starts a worker

Nexo decides *who should* do a subtask; a runtime starts the worker. `nexo orchestrate route` returns `automation` to tell you which case applies. Check what this machine supports with `nexo orchestrate runtimes --probe --json`.

## `orca` — Orca workers

Orca (a desktop app with an `orca` CLI) starts supervised worker agents, each in the current workspace or its own Git worktree, with its own agent and model, and wakes the coordinator when they report.

1. Load Orca's version-matched guide once: `orca skills get orchestration` (Orca ships it; Nexo does not copy it). Follow it for starting, messaging, waiting and cleanup.
2. Start the worker with the arguments `route` returned in `runtime_args`, for example:
   `orca orchestration worker-start --environment local --spec-file <brief.md> --worktree new-child --name <name> --agent codex --model <id>`.
   Use `--worktree current` only for read-only workers. Start independent workers together, up to the profile's `max_parallel`, then end your turn: Orca wakes you.
3. When a worker reports `worker_done`, verify as `route` said, then integrate.

What Orca does **not** do: it reports no token or cost usage and has no budget or parallelism limit of its own, so the profile's limits are yours to respect. A worker without `model` runs the agent's default model.

## `subagent` — the agent's own subagents (Claude Code)

Claude Code can start subagents itself (its Agent tool) and choose their Claude model (for example `sonnet` or `haiku`) and an isolated worktree. Pass the brief as the subagent's prompt and the worker's `model`. It cannot run models of other providers; configure those as Orca or manual workers.

## `manual` — any agent

When no runtime can start workers (Codex, Gemini CLI, Cursor, OpenCode or any agent without a worker tool), the methodology still applies: write the brief to a file, tell the user which agent and model the policy chose, and ask them to run it in a separate session (and worktree, for writing work) and paste or point you to the report. Never claim a worker ran when you only suggested it.

## `none` — you do it

`decision: primary` or `ask`: no worker is involved.
