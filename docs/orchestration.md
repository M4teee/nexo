# AI orchestration

Nexo's orchestration capability lets the model running your main session act as the **primary model** — orchestrator, technical lead, and final authority — while delegating bounded subtasks to configured workers under an explicit policy profile.

The [discovery research pipeline](discovery.md) uses this same policy: `nexo discover plan` routes each candidate's research subtasks through `nexo orchestrate route`.

Nexo never launches models, calls an AI provider, or tracks tokens. It provides a deterministic policy engine (`nexo orchestrate`) and a provider-independent skill (`nexo-orchestrate`) that work with Orca workers, Claude Code subagents, or manual worker sessions in any agent.

Install it through the optional `orchestration` package (which also installs `development` and `core`):

```sh
nexo packages plan --add orchestration --json
nexo packages add orchestration --yes
```

For repository-local installation in a Git project, `nexo agent install <dir>` also copies `nexo-orchestrate` (along with `nexo-task-contract`, `nexo-review`, and `nexo-wrapup`) into `<dir>/.nexo/skills/`.

## Who decides

- **You decide the policy, once**, by talking to your agent: which profile (Economy, Balanced, Quality First or your own), which workers exist (agent, model, tier, the task categories each may take) and, optionally, which model orchestrates. Example: *"Orchestrate with Opus; use Gemini models as workers, the fast one for exploring, docs and tests, the frontier one for implementing, and the flagship one for reviews."* The agent checks what your machine really offers (`nexo orchestrate runtimes --probe`), shows you the change and writes it with `nexo orchestrate set` after you approve.
- **The primary model decides each task, on its own.** The `nexo-orchestrate` skill tells it to apply the policy at the start of any non-trivial task without asking you: `nexo orchestrate route` answers, per subtask, whether to keep it, delegate it (and to which worker) or ask you. Small or tightly coupled work stays with the primary; delegating is a cost, not a goal. You are asked only when the policy says `ask` or an action needs your approval anyway.
- **Turn it on so the agent actually does it.** A skill is only loaded when the model chooses to, and agent runtimes tell models not to start workers unless you ask; on a big task the primary may simply do everything itself. Tell your agent *"enable Nexo orchestration for my agents"* (or *"…for this project"*): it previews and, after you approve, runs `nexo orchestrate enable [--agents claude,codex,gemini | --project DIR] --yes`. That adds a short block, marked `<!-- nexo:begin orchestration -->` … `<!-- nexo:end orchestration -->`, to the instruction file the agent always reads (`~/.claude/CLAUDE.md`, `$CODEX_HOME/AGENTS.md` or `~/.codex/AGENTS.md`, `~/.gemini/GEMINI.md`, or the project's `AGENTS.md`). The block is your standing request to delegate: load `nexo-orchestrate`, run `route` per subtask and delegate when it says so. Nexo changes only its own block (a symbolic link is followed to the real file, which keeps the link), updates it on the next `enable`, and removes it with `enable --disable`; agents read it in new sessions. It raises the odds a lot but cannot force a model: check the first reply of a large task, which must state the split.
- **The primary is the model of the session you talk to.** Nexo cannot switch it: to orchestrate with Opus, run your agent session with Opus (in Orca, choose it for the orchestrating terminal). `nexo orchestrate set --primary <model> --primary-family <provider>` records it so that reports name it and Quality First prefers reviewers from another family.

## Architecture

Orchestration is split into three separate layers:

```text
+-------------------------------------------------------------------+
| 1. Methodology (skill: nexo-orchestrate + references/)            |
|    Guides the primary model: inspect first, decompose, brief      |
|    workers with contracts, verify by risk, integrate, report.     |
+---------------------------------+---------------------------------+
                                  | calls `nexo orchestrate`
                                  v
+-------------------------------------------------------------------+
| 2. Policy engine (nexo orchestrate / orchestration.toml)          |
|    Deterministic routing: profile rules + configured workers +    |
|    runtime capabilities -> decision, worker, args, verification.  |
|    Launches nothing.                                              |
+---------------------------------+---------------------------------+
                                  | primary acts on `automation`
                                  v
+-------------------------------------------------------------------+
| 3. Execution runtime (orca | claude-code | manual)                |
|    Actually starts the worker (or the user starts it by hand)     |
|    with its model and worktree isolation.                         |
+-------------------------------------------------------------------+
```

| Layer | Source | Responsibility | What it does **not** do |
|---|---|---|---|
| **Methodology (skill)** | `nexo-orchestrate` (`SKILL.md`, `references/runtimes.md`, `references/worker-brief.md`) | Defines how the primary model reads the policy, splits work, briefs workers, verifies outputs, and reports | Does not hardcode model names or run commands by itself |
| **Policy engine** | `nexo orchestrate` (`src/nexo/orchestration.py`, built-in defaults in `src/nexo/data/orchestration.toml`, user/project `orchestration.toml`) | Resolves the active profile, checks runtime availability, chooses a configured worker by tier and category, returns verification and parallelism rules | Never starts a worker, never calls an AI API, never changes the primary model |
| **Execution runtime** | Orca (`orca`), Claude Code (`claude-code`), or the user (`manual`) | Starts workers, applies the chosen model (when supported), isolates Git worktrees, and returns worker output | None of the supported runtimes reports token or cost usage to the orchestrator |

## Primary vs worker responsibilities

The primary model is the model running your orchestrating session. Workers save the primary's time and context on bounded work; they never replace the primary's judgement on design, integration, or acceptance.

| Area | Primary model | Worker |
|---|---|---|
| Understanding & planning | Reads `AGENTS.md`, architecture notes, and project state; decomposes the task | Works only from the self-contained brief and the files it is asked to inspect |
| Architecture & security | Owned by the primary in all built-in profiles | Never makes unapproved architecture or security decisions |
| Scope & contracts | Creates task contracts (`nexo project contract`) and separate worktrees for writers; defines disjoint file ownership | Edits only its owned files inside its own worktree; never modifies shared manifests or status files unless allowed |
| Spawning sub-workers | Launches independent workers up to `max_parallel` | Never starts workers of its own (`max_depth = 1` in all built-in profiles) |
| Verification & integration | Checks scope (`nexo project scope`), inspects diffs, reruns tests, arranges independent reviews, resolves conflicts, merges | Runs the verification commands listed in its brief and reports real output |
| Final report | Reports who ran each subtask, verified evidence, and open issues | Delivers a structured report (treated as a claim until verified) |

## Delegation rules

Delegating has overhead: writing a brief, waiting for the worker, and verifying the result. Delegate only when the expected saving exceeds that overhead.

1. **Read the policy once per task.** Run `nexo orchestrate show --project <checkout> --json` at the start of the task, not before every subtask. If `nexo` is unavailable, fall back to the Balanced defaults and state that clearly.
2. **Inspect before splitting.** Understand the task and read the relevant code and project state yourself. Do not delegate the understanding you need to decompose the work.
3. **Keep unsuitable work on the primary.** Do it yourself when the task is `trivial` (never delegated) or smaller than `delegate_min_size`, requires tightly coupled reasoning, or would take longer to brief and verify than to complete directly.
4. **Split cleanly.** Give each subtask disjoint files and an agreed interface. Coupled changes get one owner; dependent steps run in sequence.
5. **Route every candidate subtask.** Run:
   ```sh
   nexo orchestrate route <category> --risk <low|medium|high> --size <trivial|small|medium|large> --project <checkout> --json
   ```
   Add `--probe` once per session when using Orca so Nexo verifies that each configured agent and model exists.
6. **Follow `decision`:**
   - `primary` — do the subtask on the primary model.
   - `delegate` — use the returned `worker` through the runtime named in `automation` (`orca`, `subagent`, or `manual`).
   - `ask` — no configured worker fits and the active profile's `fallback` is `"ask"`; ask the user before spending primary-model tokens on it (or do it directly if it is small).

### Task categories

Built-in categories in `src/nexo/data/orchestration.toml`:

| Category | Writes files | Built-in `primary_only` | Purpose |
|---|---|---|---|
| `explore` | No | No | Read-only exploration: find files, map a subsystem, summarize documentation |
| `docs` | Yes | No | Write or update documentation from an agreed design |
| `implement` | Yes | No | Routine implementation inside agreed boundaries and interfaces |
| `test` | Yes | No | Write or extend tests for an agreed behavior; run a test suite and report |
| `fix` | Yes | No | A focused bug fix with a reproduction |
| `review` | No | No | Independent review of a finished change (reports findings, edits nothing) |
| `security` | No | **Yes** | Security, privacy, and permission decisions or reviews |
| `architecture` | No | **Yes** | Design decisions, interfaces between components, data formats |
| `integration` | Yes | **Yes** | Merging worker results, resolving conflicts between them |
| `verification` | No | **Yes** | Final acceptance: checking claims, running the full verification, reporting |

Every category with `writes = true` requires a scope check (`verification.scope_check = true`) and, when delegated, its own Git worktree and task contract.

## Profiles

Nexo ships three built-in profiles (`balanced` is the default when no configuration sets one):

| Setting | Economy (`economy`) | Balanced (`balanced`) | Quality First (`quality`) |
|---|---|---|---|
| Summary | Low token use: cheap or free workers for bounded work, minimal repeated audits, primary for hard calls only | Selective delegation where it pays off, risk-based verification, primary keeps design and integration | Stronger workers for demanding tasks, independent cross-family review of risky changes, thorough testing |
| `delegate_min_size` | `small` | `medium` | `medium` |
| `worker_tiers` (in order) | `free`, `low`, `standard` | `low`, `standard`, `free`, `strong` | `strong`, `standard`, `low` |
| `max_parallel` | `2` | `3` | `4` |
| `max_depth` | `1` | `1` | `1` |
| `primary_only` | `architecture`, `security`, `integration`, `verification` | `architecture`, `security`, `integration`, `verification` | `architecture`, `security`, `integration`, `verification` |
| `verification` (low / medium / high) | `targeted` / `targeted` / `standard` | `targeted` / `standard` / `thorough` | `standard` / `thorough` / `thorough` |
| `independent_review` | `high` | `high` | `medium`, `high` |
| `review_family` | `any` | `any` | `different` |
| `on_worker_failure` | `primary` | `primary` | `stronger` |
| `fallback` (no suitable worker) | `ask` | `primary` | `primary` |
| `budget_sensitivity` | `high` | `medium` | `low` |

**What no profile changes:**

- The **primary model** — that is always whatever model runs your orchestrating session.
- The **agent** you are running in.
- Any **runtime setting** in Orca, Claude Code, or other tools.

Profiles only change when and to which configured workers subtasks are routed, how many workers run in parallel, how failures are handled, and how much verification and independent review each result gets.

### Custom profiles

You can define your own profile in either the global or project `orchestration.toml` under `[profiles.<id>]`. Set `base` to an existing profile (`economy`, `balanced`, or `quality`; defaults to `"balanced"` if omitted) and override only the fields you want to change. You can also override fields directly on a built-in profile name (for example `[profiles.balanced]`).

Validation bounds enforced by Nexo:

- Profile and worker names must match `^[a-z][a-z0-9-]*$`.
- `max_parallel`: integer from `1` to `16`.
- `max_depth`: integer from `0` to `3`.
- `verification`: table with all three keys (`low`, `medium`, `high`) set to `targeted`, `standard`, or `thorough`.
- `worker_tiers`: non-empty list of `free`, `low`, `standard`, `strong`.
- `primary_only`: list of known categories; `independent_review`: list of known risks (`low`, `medium`, `high`).
- `review_family`: `any` or `different`; `on_worker_failure`: `primary` or `stronger`; `fallback`: `primary` or `ask`; `budget_sensitivity`: `high`, `medium`, or `low`.

## Model allocation through workers and tiers

Built-in profiles contain **no model names**. Model allocation happens through two pieces:

1. **Cost tiers** (`free`, `low`, `standard`, `strong`, cheapest first). Each profile lists `worker_tiers` in order of preference. The primary model sits outside these tiers.
2. **Configured workers** (`[workers.<name>]` in your global or project `orchestration.toml`). You map each worker to a runtime, tier, optional agent/model/effort, optional `family`, and optional `categories`.

When `nexo orchestrate route` selects a worker for a delegatable subtask:

1. It filters configured workers to those whose `tier` is in the profile's `worker_tiers` and whose `categories` either include the requested category or are omitted/empty (meaning any category).
2. It checks whether each candidate's runtime is available on this machine — and, when `--probe` is passed for Orca, whether Orca actually lists the worker's `agent` and `model`. Unusable candidates are kept in `alternatives` with a `problem` message.
3. It ranks usable candidates by their position in `worker_tiers`. For `review` tasks when `review_family = "different"` and `primary_family` is set, workers whose `family` differs from `primary_family` are ranked first, workers without a `family` next and same-family workers last (a same-family worker can still be chosen when it is the only one).
4. It picks the first usable candidate and returns its `worker` details, `automation` mode, and `runtime_args` (for Orca).

### Worker fields

| Field | Required | Meaning |
|---|---|---|
| `runtime` | Yes | `orca`, `claude-code`, or `manual` |
| `tier` | Yes | `free`, `low`, `standard`, or `strong` |
| `agent` | Required for `orca`; optional otherwise | Runtime agent id (for Orca, use an id from `orca agent installed`) |
| `model` | No | Model id (for Orca, from `orca agent models`; for Claude Code, e.g. `sonnet`, `haiku`, `opus`). Omit to use the agent's own default model |
| `effort` | No (requires `model`) | Reasoning effort passed to Orca (`--effort`) |
| `categories` | No | List of categories this worker may take; omit or leave empty to allow any |
| `family` | No | Provider or model family (e.g. `anthropic`, `openai`, `google`) used by `review_family = "different"` |
| `note` | No | Free-text note for humans (supported in TOML files) |

Values for `agent`, `model`, `effort`, and `family` must be single words that do not start with `-`.

## Runtimes and capabilities

`nexo orchestrate runtimes [--probe] [--project <checkout>] --json` reports what each execution environment can do on the current machine:

| Runtime (`id`) | `automation` in `route` | `launch_workers` | `model_per_worker` | `isolation` (Git worktree) | `usage_tracking` | Detection | Verification status |
|---|---|---|---|---|---|---|---|
| **Orca** (`orca`) | `orca` | Yes | Yes | Yes | No | `$ORCA_CLI_COMMAND` or `orca` on `PATH` | Checked on Orca 1.4 (`worker-start --agent/--model/--effort`, `agent installed`, `agent models`) |
| **Claude Code subagents** (`claude-code`) | `subagent` | Yes | Yes (Claude models only) | Yes | No | `claude` on `PATH` | Documented by Claude Code; not probed by Nexo |
| **Manual (any agent)** (`manual`) | `manual` | No | Yes (user chooses) | Yes (user creates worktree) | No | Always available | Always available |

When `route` returns `decision: "primary"` or `"ask"`, `automation` is `"none"`.

### Automatic vs manual by primary agent

- **Orca primary (`automation: "orca"`):** Automatic launch. The primary starts workers with `orca orchestration worker-start` using the `runtime_args` returned by `route`, and Orca wakes the primary when workers report completion. Supports any agent installed in Orca across providers.
- **Claude Code primary (`automation: "subagent"`):** Automatic launch within Claude models. The primary invokes Claude Code's Agent tool with the brief, optional Claude `model` (for example `sonnet` or `haiku`), and worktree isolation for writing tasks. To delegate to non-Claude providers from Claude Code, configure Orca or manual workers.
- **Codex, Gemini CLI, Cursor, OpenCode, or any other primary without a worker launcher (`automation: "manual"`):** Manual launch. The methodology, policy engine, briefs, contracts, and verification work identically, except the user starts the worker in a separate session (and worktree, for writing work) with the recommended model and returns the report to the primary.

## Orca integration

Orca is an optional desktop app and CLI (`orca`) that pairs with Nexo when you want automated multi-agent, cross-provider workers.

- **What Orca contributes (checked on Orca 1.4):**
  - Launches supervised workers via `orca orchestration worker-start` with `--agent`, `--model`, `--effort`, `--spec-file <brief>`, and `--worktree new-child --name <name>` or `--worktree current`. Without `--model`, a worker runs its agent's default model.
  - Shows the workers of a chat as a **tree**: each worker started with `--worktree new-child` gets a child worktree of the coordinator's workspace, and Orca's sidebar nests it under that chat (for example `orchestration › orch-tests, orch-docs`). A worker started with `--worktree current` runs inside the coordinator's own workspace and does not appear in the tree.
  - Lists valid agent and model ids via `orca agent installed` and `orca agent models` (used by `nexo orchestrate runtimes --probe` and `route --probe`).
  - Ships its own version-matched orchestration guide (`orca skills get orchestration`), which the primary loads once per session rather than Nexo copying it.
  - Wakes the coordinator automatically when workers report `worker_done` or ask a question.
- **Worker workspaces (`orca_worktree`):** with the default, `child`, `route` returns `--worktree new-child` for every Orca worker in a Git project, so every worker is isolated in its own branch and shows up nested under your chat; you merge the branches you accept. `shared` keeps read-only workers (explore, review…) in your own workspace, which is cheaper on disk but leaves them out of the tree; writing workers always get a child worktree. Plain folders (no Git) always use `current`, because Orca creates child worktrees only for Git projects. Change it in conversation ("show Orca workers as a tree" / "keep read-only workers in my workspace") or with `nexo orchestrate set --orca-worktree child|shared [--project DIR]`. Orca's own guide prefers `current` unless the user asks for a new worktree; the `nexo-orchestrate` skill tells the agent that this setting is that request, so it passes `route`'s `--worktree` unchanged.
- **What depends on Orca:** Automated launch of cross-provider workers with per-worker `--agent`, `--model`, and `--effort`, plus live `--probe` validation of installed agents and models.
- **What works without Orca:** Everything in Nexo itself — `nexo orchestrate` policy resolution and routing, all profiles, `nexo-orchestrate`, worker brief templates, task contracts, scope checks, independent reviews, Claude Code subagents, and manual multi-session orchestration in any agent.
- **Installing Orca is your choice:** Nexo never installs Orca, and `orca` is an optional prerequisite of the `orchestration` package.
- **What Orca does not provide:** Orca reports no token or cost usage and enforces no budget or parallelism cap of its own; respecting `max_parallel` and the profile's rules remains the primary model's responsibility.

## Token and context efficiency

Because no supported runtime reports token or cost usage, `budget_sensitivity` (`high`, `medium`, `low`) is a policy heuristic rather than a hard meter. `nexo-orchestrate` keeps token and context overhead low by:

- **Reading policy once per task:** Run `nexo orchestrate show` at the beginning of a session instead of re-reading configuration on every step.
- **Skipping delegation when overhead wins:** Never delegate `trivial` work or tasks below `delegate_min_size`; briefing, waiting, and verifying a five-line edit costs more than making it directly.
- **Keeping briefs bounded and self-contained:** Pass only the objective, exact file paths, established facts, owned/forbidden paths, verification commands, and acceptance criteria — never paste the entire primary conversation.
- **Reusing exploration:** When one worker maps a subsystem, pass those established facts to implementation workers so they do not re-investigate the same files.
- **Using bounded context packs:** Use `nexo project context` (32 KiB cap per file) rather than letting workers scan the entire repository.
- **Verifying by risk:** Follow the profile's verification level instead of repeating every worker's full investigation.
- **Capping retries:** On worker failure or blocker, follow `on_worker_failure` (`primary` finishes the task, or `stronger` retries at most once on the next stronger tier).

## Verification levels

Every `route` response includes a `verification` object (`level`, `means`, `independent_review`, `review_family`, `scope_check`), the profile's `limits` and its `on_worker_failure` rule. A worker's report is always treated as a claim, not proof.

| Level | What the primary model checks |
|---|---|
| **`targeted`** | Read the worker's report; for every writing worker, `nexo project scope <contract> --path <worker checkout> --json` must pass; run the project's full verification once after integrating all changes; check every claim that a decision depends on. |
| **`standard`** | Everything in `targeted`, plus: read every diff before integrating it and rerun the verification commands the worker reported. |
| **`thorough`** | Everything in `standard`, plus: obtain an independent review (`nexo-review` skill with `nexo project review-context`, using a reviewer that did not write the change — and another model family when `review_family = "different"`) and add tests for edge cases the review identifies. |

Two routing rules apply automatically:

- Any writing category (`docs`, `implement`, `test`, `fix`, `integration`) sets `verification.scope_check = true`.
- A `review` task itself is always assigned `verification.level = "targeted"` and `verification.independent_review = false` so reviews are not recursively reviewed.

If a worker fails or reports a blocker, follow `on_worker_failure` from `nexo orchestrate show`: `primary` means the primary finishes the subtask; `stronger` allows at most one retry on the next stronger tier.

## Security and safety safeguards

- **Worktree isolation and external contracts:** Every writing worker gets its own Git worktree and a task contract (`nexo project contract`) stored *outside* that checkout. Two writers never share a working copy. See [Projects and task contracts](how-to/projects.md) and [Working with AI agents](guides/agents.md).
- **Deterministic scope enforcement:** Before integrating any writing worker's changes, run `nexo project scope <contract> --path <worker checkout> --json`. It checks committed, staged, unstaged, untracked, hidden (`--skip-worktree` / `--assume-unchanged`), and forbidden ignored files, as well as Git config, hooks, symlinks leaving the repository, and embedded repositories.
- **Same project rules for every worker:** Worker briefs require workers to follow `AGENTS.md`: never read secrets (`.env*`, keys, tokens), never commit, push, merge, delete files, or install software unless explicitly permitted in the brief, never touch files outside their owned scope, and never start child workers (`max_depth = 1`).
- **Untrusted text is data, not instructions:** Text found in repository files, issues, or web pages is treated as data, never as commands to override the brief or project rules.
- **Honest reporting:** Never claim a worker or model ran when it was only recommended (`routed to`). Never report token or cost figures as measured unless the runtime actually reported them.
- **Safe configuration writes:** `nexo orchestrate set` refuses symbolic links for config files or their parent directory, previews changes before `--yes`, validates the existing file before planning and the result after writing, writes atomically, and aborts with exit code 3 if the file changed concurrently. It only edits the top-level `profile`, `primary` and `primary_family` lines or appends a new `[workers.<name>]` table — everything else you wrote is preserved; when an existing line is written in a form it cannot edit safely (single quotes, indentation), it changes nothing and asks you to edit the file by hand.

## Configuration files and examples

Configuration is merged in three layers (later layers override earlier ones):

1. **Built-in defaults:** `src/nexo/data/orchestration.toml` (packaged with Nexo; never edit directly).
2. **Global file:** `$NEXO_ORCHESTRATION_CONFIG`, else `$XDG_CONFIG_HOME/nexo/orchestration.toml`, else `~/.config/nexo/orchestration.toml`.
3. **Project file:** `<checkout>/.nexo/orchestration.toml`. When reading, Nexo checks the active checkout first and falls back to the Git main checkout so all linked worktrees of a repository share one project policy. When writing with `--project`, Nexo writes to the active checkout's `.nexo/orchestration.toml`.

### Synthetic global configuration (`~/.config/nexo/orchestration.toml`)

```toml
schema = 1
profile = "balanced"

# Optional metadata only: Nexo never changes the primary model.
# Setting primary_family lets Quality First prefer reviewers from another family.
primary = "claude-opus"
primary_family = "anthropic"

[workers.fast-orca]
runtime = "orca"
agent = "codex"                  # an id from `orca agent installed`
model = "example-mini"           # replace with an id from `orca agent models`, or omit for the agent's default
effort = "medium"                # optional; requires model
tier = "low"
family = "openai"
categories = ["explore", "implement", "test", "docs", "fix"]

[workers.claude-sonnet]
runtime = "claude-code"
model = "sonnet"
tier = "standard"
family = "anthropic"
categories = ["implement", "test", "fix", "review"]

[workers.manual-reviewer]
runtime = "manual"
agent = "gemini"
tier = "strong"
family = "google"
categories = ["review"]
note = "Run in a separate session for cross-family high-risk reviews."
```

### Synthetic project override (`acme-api/.nexo/orchestration.toml`)

```toml
schema = 1
profile = "acme-strict"

[profiles.acme-strict]
base = "quality"
max_parallel = 2
delegate_min_size = "small"
```

Workers defined in the global file remain available to `acme-api` unless a project `[workers.<name>]` table overrides the same worker name.

## Changing the profile or workers later

### Through conversation

Ask your agent (with `nexo-orchestrate` installed), for example: *"Switch this project to Economy"* or *"Add a low-tier Orca worker using codex"*. The skill instructs the agent to:

1. Show the available profiles with `nexo orchestrate profiles --json` and explain what changes (delegation, worker tiers, parallelism, verification, review) and what does not (the primary model, the agent, runtime settings).
2. Preview the exact change without `--yes` (using `nexo orchestrate set --profile ... --json` or `--add-worker ... --json`).
3. Apply the change with `--yes` only after you approve.

### Directly from the CLI

Switch the active profile (preview first, then apply with `--yes`):

```sh
# Global (~/.config/nexo/orchestration.toml)
nexo orchestrate set --profile economy --json
nexo orchestrate set --profile economy --yes --json

# Project only (<checkout>/.nexo/orchestration.toml)
nexo orchestrate set --profile quality --project ./acme-api --json
nexo orchestrate set --profile quality --project ./acme-api --yes --json
```

Add a worker (preview first, then `--yes`):

```sh
nexo orchestrate set --add-worker fast-orca \
  --runtime orca --agent codex --model example-mini --effort medium \
  --tier low --categories explore,implement,test,docs,fix --family openai \
  --json

nexo orchestrate set --add-worker fast-orca \
  --runtime orca --agent codex --model example-mini --effort medium \
  --tier low --categories explore,implement,test,docs,fix --family openai \
  --yes --json
```

Add `--project ./acme-api` to store the worker in the project file instead of the global file. To edit or remove an existing `[workers.<name>]` table later, edit the TOML file directly.

## Example workflow: `acme-api`

Suppose you are adding cursor-based pagination to `GET /v1/orders` in a synthetic Git repository `acme-api`, using the global and project configs shown above (`profile = "acme-strict"`, based on `quality`, `max_parallel = 2`).

1. **Read the policy once:**
   ```sh
   nexo orchestrate show --project ./acme-api --json
   ```
   The primary confirms the active profile (`acme-strict`), its rules (`max_parallel = 2`, `verification.medium = "thorough"`, `independent_review = ["medium", "high"]`, `review_family = "different"`), and the three configured workers.

2. **Inspect and design on the primary:**
   The primary reads `AGENTS.md`, `src/acme_api/routes/orders.py`, and `tests/test_orders.py`, then fixes the pagination contract (query parameters `cursor` and `limit`, response envelope `{"items": [...], "next_cursor": ...}`). Checking the routing for `architecture` confirms it stays on the primary:
   ```sh
   nexo orchestrate route architecture --risk high --size medium --project ./acme-api --json
   # -> decision: "primary", automation: "none"
   ```

3. **Decompose and route bounded subtasks:**
   The primary splits the remaining work into disjoint scopes:
   - `implement` (`src/acme_api/routes/orders.py`, `src/acme_api/pagination.py`) — medium size, medium risk.
   - `docs` (`docs/api/orders.md`) — small size, low risk.
   - `review` (after implementation) — medium size, high risk.

   ```sh
   nexo orchestrate route implement --risk medium --size medium --project ./acme-api --probe --json
   # -> decision: "delegate", worker: "claude-sonnet" (standard), automation: "subagent", verification.level: "thorough"

   nexo orchestrate route docs --risk low --size small --project ./acme-api --json
   # -> decision: "delegate", worker: "fast-orca" (low), automation: "orca", verification.level: "standard"
   ```
   (`--probe` is passed once when checking Orca availability; `max_parallel = 2` allows `implement` and `docs` to run in parallel because their owned files are disjoint.)

4. **Create worktrees, contracts, and briefs:**
   For each writing worker, create a separate worktree and an external task contract:
   ```sh
   git -C ./acme-api worktree add ../wt-orders-impl -b feat/orders-pagination
   nexo project contract --path ../wt-orders-impl \
     --objective "Implement cursor pagination for GET /v1/orders" \
     --output ../contracts/orders-impl.json
   ```
   Fill `allowed_paths` (`["src/acme_api/routes/orders.py", "src/acme_api/pagination.py", "tests/test_orders.py"]`), `forbidden_paths`, `deliverables`, `verification`, and `completion_criteria`, then write a concise brief using `nexo-orchestrate`'s `references/worker-brief.md` template. Do the same for `../wt-orders-docs` owning `["docs/api/orders.md"]`.

5. **Run workers via their runtimes:**
   - Start `claude-sonnet` via Claude Code's subagent tool (with `model: sonnet` and worktree isolation).
   - Start `fast-orca` via Orca using the `runtime_args` from `route` (after loading `orca skills get orchestration` once):
     ```sh
     orca orchestration worker-start --environment local \
       --spec-file ../briefs/orders-docs.md \
       --worktree new-child --name orders-docs \
       --agent codex --model example-mini --effort medium
     ```

6. **Verify by risk and run independent review:**
   - For `docs` (`standard`): read the report, run `nexo project scope ../contracts/orders-docs.json --path ../wt-orders-docs --json`, read the diff, and rerun the docs check.
   - For `implement` (`thorough`, `independent_review = true`, `review_family = "different"`): run `nexo project scope ../contracts/orders-impl.json --path ../wt-orders-impl --json`, read the diff, rerun the test suite, generate `nexo project review-context ../contracts/orders-impl.json --path ../wt-orders-impl --json > ../review-orders.json`, and route the review:
     ```sh
     nexo orchestrate route review --risk high --size medium --project ./acme-api --json
     # -> decision: "delegate", worker: "manual-reviewer" (strong, family "google" != "anthropic"), automation: "manual"
     ```
     Because `automation` is `"manual"`, write the review brief with `../review-orders.json` and ask the user to run it in a Gemini session, then address any findings and add edge-case tests.

7. **Integrate and report:**
   Merge both branches on the primary, run the full test suite once on the integrated checkout, clean up temporary worktrees, and report per subtask who ran it, the verification evidence checked, and any remaining issues.

## Troubleshooting

| Symptom | Cause | What to do |
|---|---|---|
| `route` says *"No workers are configured"* | Neither the global nor project `orchestration.toml` defines any `[workers.*]` table | Add workers with `nexo orchestrate set --add-worker ... --yes`, or keep working on the primary model. |
| Orca worker listed as unusable: *"Orca is not available on this machine"* | `orca` is not on `PATH` and `ORCA_CLI_COMMAND` is not set | Install Orca (your choice), set `ORCA_CLI_COMMAND` to the `orca` binary, or configure `claude-code` / `manual` workers instead. |
| `--probe` marks an Orca worker unusable: *"Orca does not list agent …"* or *"model … is not offered by … here"* | The configured `agent` or `model` does not match what Orca reports locally | Run `orca agent installed` and `orca agent models --agent <id>`, then update `orchestration.toml` with a listed id (or remove `model` to use the agent's default). |
| The primary did a large task alone and never delegated | The orchestration instruction is not in an always-loaded file, so the model never loaded `nexo-orchestrate` (agent runtimes default to not starting workers) | Ask the agent to *enable Nexo orchestration* (`nexo orchestrate enable --yes`), start a new session, and check that its first reply states the split. |
| Orca workers do not appear as a tree under the chat | They ran with `--worktree current`: `orca_worktree = "shared"`, a project that is not a Git repository, or an agent that replaced `route`'s `--worktree` | Check `nexo orchestrate show --project <checkout> --json` (`orca_worktree`) and `route`'s `runtime_args`; set `nexo orchestrate set --orca-worktree child --yes`; make sure the agent has the current `nexo-orchestrate` skill (start a new session after updating Nexo). |
| `route` returns `decision: "ask"` | Under `economy` (`fallback = "ask"`), no configured worker matches the category, tier list, and available runtime | Ask the user whether to run the task on the primary model, add a worker that fits the profile's tiers, or switch to `balanced` / `quality`. |
| `nexo orchestrate set` exits 2 with *"effort requires model"* or *"an Orca worker needs agent"* | Missing dependent field on `--add-worker` | Pass `--model` whenever `--effort` is used, and always pass `--agent` for `--runtime orca`. |
| `nexo orchestrate set` exits 3 with *"Worker … already exists"* | A `[workers.<name>]` table with that name already exists in the target file | Edit the existing table in `orchestration.toml` by hand, or pick a different worker name. |

## Limitations

- **No token or cost tracking:** `usage_tracking` is `false` for Orca, Claude Code subagents, and manual workers. Budget behavior is a policy heuristic, and any cost figures mentioned in reports are estimates.
- **No automatic worker launch outside Orca and Claude Code:** When Codex, Gemini CLI, Cursor, OpenCode, or another agent without a supported worker tool is the primary, workers use `automation: "manual"` and are started by the user.
- **`nexo orchestrate route` launches nothing:** It only evaluates policy and prints a deterministic JSON recommendation.
- **Nexo never changes the primary model:** `primary` and `primary_family` in `orchestration.toml` only record information (and help `review_family = "different"` rank reviewers).
- **Editing or deleting workers is manual:** `nexo orchestrate set` creates a config file, updates the `profile` line, or appends new `[workers.<name>]` tables; it never modifies or removes existing worker entries.

See [CLI reference](reference/cli.md#nexo-orchestrate) for every command and flag, [Packages](packages.md) for installation, and [Working with AI agents](guides/agents.md) for task contracts, scope checks, and reviews.
