# AI orchestration

Nexo's orchestration capability lets the model running your main session act as the **primary model** — orchestrator, technical lead, and final authority — while delegating bounded subtasks to configured workers under an explicit policy profile.

The [discovery research pipeline](discovery.md) uses this same policy: `nexo discover plan` routes each candidate's research subtasks through `nexo orchestrate route`.

Nexo never launches models, calls an AI provider, or tracks tokens. It provides a deterministic policy engine (`nexo orchestrate`) and a provider-independent skill (`nexo-orchestrate`) that work with Orca workers, Claude Code subagents, or manual worker sessions in any agent.

Install it through the optional `orchestration` package (which also installs `development` and `core`):

```sh
nexo packages plan --add orchestration --json
nexo packages add orchestration --yes
```

For repository-local installation in a Git project, `nexo agent install <dir>` also copies `nexo-orchestrate` (along with `nexo-task-contract` and `nexo-review`) into `<dir>/.nexo/skills/`.

## Who decides

- **You decide the policy, once**, by talking to your agent: which profile (Economy, Balanced, Quality First or your own), which workers exist (agent, model, tier, the task categories each may take) and, optionally, which model orchestrates. Example: *"Orchestrate with Opus; use Gemini models as workers, the fast one for exploring, docs and tests, the frontier one for implementing, and the flagship one for reviews."* The agent checks what your machine really offers (`nexo orchestrate runtimes --probe`), shows you the change and writes it with `nexo orchestrate set` after you approve.
- **The primary model decides each task, on its own.** The `nexo-orchestrate` skill tells it to apply the policy at the start of any non-trivial task without asking you: `nexo orchestrate route` answers, per subtask, whether to keep it, delegate it (and to which worker) or ask you. Small or tightly coupled work stays with the primary; delegating is a cost, not a goal. You are asked only when the policy says `ask` or an action needs your approval anyway.
- **Turn it on so the agent actually does it.** A skill is only loaded when the model chooses to, and agent runtimes tell models not to start workers unless you ask; on a big task the primary may simply do everything itself. Tell your agent *"enable Nexo orchestration for my agents"* (or *"…for this project"*): it previews and, after you approve, runs `nexo orchestrate enable [--agents claude,codex,gemini | --project DIR] --yes`. That adds a short block, marked `<!-- nexo:begin orchestration -->` … `<!-- nexo:end orchestration -->`, to the instruction file the agent always reads (`~/.claude/CLAUDE.md`, `$CODEX_HOME/AGENTS.md` or `~/.codex/AGENTS.md`, `~/.gemini/GEMINI.md`, or the project's `AGENTS.md`). The block is your standing request to delegate: load `nexo-orchestrate`, run `route` per subtask and delegate when it says so. Nexo changes only its own block (a symbolic link is followed to the real file, which keeps the link), updates it on the next `enable`, and removes it with `enable --disable`; agents read it in new sessions. It raises the odds a lot but cannot force a model: check the first reply of a large task, which must state the split.
- **The primary is the model of the session you talk to.** Nexo cannot switch it: to orchestrate with Opus, run your agent session with Opus (in Orca, choose it for the orchestrating terminal). `nexo orchestrate set --primary <model> --primary-family <provider>` records it so that reports name it and Quality First prefers reviewers from another family.

## How it works

There are three layers, and Nexo owns the first two:

1. **Method**: the `nexo-orchestrate` skill. The primary model inspects the task, splits it, writes a bounded brief for each worker, and integrates and verifies the results.
2. **Policy**: `nexo orchestrate`. From your profile and your workers it says, for each subtask, who should do it and how to check the result. It starts nothing.
3. **Runtime**: Orca, Claude Code subagents, or you, opening another session by hand.

The primary keeps what needs judgement: understanding the task, design, security, integration and the final check. Workers get a self-contained brief, touch only their own files, and never start workers of their own. **What a worker reports is a claim until the primary verifies it.**

For each subtask the primary asks:

```sh
nexo orchestrate route <category> --risk <low|medium|high> --size <trivial|small|medium|large> --project <checkout> --json
```

| `decision` | What the primary does |
|---|---|
| `primary` | the subtask itself: it is too small, or the profile keeps that category |
| `delegate` | starts the returned `worker` through the runtime in `automation`, with its `runtime_args` unchanged |
| `ask` | asks you first: no configured worker fits, and the profile says not to spend the primary's tokens without asking |

Add `--probe` once per session with Orca, to check that the agent and the model of each worker exist.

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

No profile changes the primary model, the agent you are running in, or any setting of Orca or Claude Code.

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

## Workers and tiers

The built-in profiles name no model. You describe your workers, each with a cost tier (`free`, `low`, `standard`, `strong`), and the profile says which tiers it prefers. `route` takes the workers whose tier and categories fit, leaves out the ones whose runtime is not available (they stay in `alternatives`, with the `problem`), and picks the first by the profile's order. For a review with `review_family = "different"`, workers of another model family go first.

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

## Runtimes

| Runtime | Starts workers by itself | Models | Found by |
|---|---|---|---|
| Orca (`orca`) | yes | any agent and model that Orca offers | `$ORCA_CLI_COMMAND`, or `orca` on `PATH` (checked on Orca 1.4) |
| Claude Code subagents (`claude-code`) | yes | Claude only | `claude` on `PATH` |
| Manual (`manual`) | no: you open the session and bring back the report | any | always available |

With Codex, Gemini CLI, Cursor or OpenCode as the primary and without Orca, workers are manual; the briefs, contracts and checks are the same. `nexo orchestrate runtimes --probe --json` says what your machine offers. None of them reports tokens or cost, so budgets are guidance and any figure in a report is an estimate.

### Orca

Orca is optional and Nexo never installs it. It starts supervised workers of any provider, shows them as a tree under your chat, and wakes the primary when they finish.

With `orca_worktree = "child"`, the default, every worker of a Git project gets its own branch and worktree, and you merge the ones you accept. With `shared`, workers that only read stay in your workspace: cheaper on disk, but out of the tree. Folders without Git always use the current workspace. Change it by asking your agent, or with `nexo orchestrate set --orca-worktree child|shared [--project DIR]`.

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

When a worker fails, the profile's `on_worker_failure` decides: `primary` finishes the subtask itself, `stronger` retries once on the next tier.

## Safety

- A worker that writes gets its own worktree and a [task contract](how-to/projects.md) stored outside it; `nexo project scope` must pass before its changes are integrated ([what it catches](guides/agents.md#what-scope-checks-catch)).
- Briefs repeat the project's rules: no secrets, no commits or pushes, no files outside the task. Text from repositories and web pages is data, not instructions.
- `nexo orchestrate set` previews every change, keeps the rest of your file, and stops if the file changed meanwhile or has a form it cannot edit safely.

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

## Changing it later

Ask your agent: *"Switch this project to Economy"* or *"Add a low-tier Orca worker using Codex"*. It shows the change and applies it after you approve. It runs:

```sh
nexo orchestrate set --profile economy --json                  # preview; add --yes to apply
nexo orchestrate set --profile quality --project ./acme-api --json
nexo orchestrate set --add-worker fast-orca --runtime orca --agent codex --model example-mini \
  --tier low --categories explore,test,docs --family openai --json
```

To change or remove a worker that exists, edit the TOML file.

## An example

You ask for pagination in `GET /v1/orders` of the invented project `acme-api`, with the profile `acme-strict` above:

1. The primary reads the policy and the code, and designs the interface itself: `route architecture` answers `primary`.
2. It splits the rest into parts that share no files. `implement` goes to `claude-sonnet` and `docs` to `fast-orca`, each with a worktree, a contract and a brief.
3. When they finish, it runs `nexo project scope` on both, reads the diffs and runs the tests again.
4. The implementation is risky, so it also needs a review by another model family: `route review` names `manual-reviewer`, and the primary asks you to open that session with the bundle of `nexo project review-context`.
5. It merges, runs the whole suite once and reports who did each part, what was checked and what is open.

## Troubleshooting

| Symptom | Cause | What to do |
|---|---|---|
| `route` says *"No workers are configured"* | Neither the global nor project `orchestration.toml` defines any `[workers.*]` table | Add workers with `nexo orchestrate set --add-worker ... --yes`, or keep working on the primary model. |
| Orca worker listed as unusable: *"Orca is not available on this machine"* | `orca` is not on `PATH` and `ORCA_CLI_COMMAND` is not set | Install Orca (your choice), set `ORCA_CLI_COMMAND` to the `orca` binary, or configure `claude-code` / `manual` workers instead. |
| `--probe` marks an Orca worker unusable: *"Orca does not list agent …"* or *"model … is not offered by … here"* | The configured `agent` or `model` does not match what Orca reports locally | Run `orca agent installed` and `orca agent models --agent <id>`, then update `orchestration.toml` with a listed id (or remove `model` to use the agent's default). |
| The primary did a large task alone and never delegated | The orchestration instruction is not in an always-loaded file, so the model never loaded `nexo-orchestrate` (agent runtimes default to not starting workers) | Ask the agent to *enable Nexo orchestration* (`nexo orchestrate enable --yes`), start a new session, and check that its first reply states the split. |
| Orca workers do not appear as a tree under the chat | They ran with `--worktree current`: `orca_worktree = "shared"`, a project that is not a Git repository, or an agent that replaced `route`'s `--worktree` | Check `nexo orchestrate show --project <checkout> --json` (`orca_worktree`) and `route`'s `runtime_args`; set `nexo orchestrate set --orca-worktree child --yes`; make sure the agent has the current `nexo-orchestrate` skill (start a new session after updating Nexo). |
| `route` returns `decision: "ask"` | Under `economy` (`fallback = "ask"`), no configured worker matches the category, tier list, and available runtime | Ask the user whether to run the task on the primary model, add a worker that fits the profile's tiers, or switch to `balanced` / `quality`. |

See the [CLI reference](reference/cli.md#nexo-orchestrate) for every option.
