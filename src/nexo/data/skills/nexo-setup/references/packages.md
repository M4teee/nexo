# First steps of each package

After installing a package, offer its first step. All of them are optional, previewed before they are written, and wait for the user's yes.

| Package | Ask | Preview, then the same with `--yes` | Continue with |
|---|---|---|---|
| `discovery` | Where should the inbox live? (standard vaults: `60-Discovery`; adopted ones need a folder) | `nexo discover init [--folder <folder>] --json` | `nexo-discover`. The user edits `Settings.md`; looking for candidates on its own is off by default |
| `degree` | Would you like to import your degree plan? Offer it to students, above all with `academic` | `nexo degree init [--folder <folder>] --json` (standard: `25-Courses/Degree`) | `nexo-degree`: import, review, confirm, open the graph |
| `calendar` | Would you like a calendar that plans your study around classes and exams? | `nexo calendar init [--folder <folder>] --json` (standard: `25-Courses/Calendar`) | `nexo-calendar`, a few questions at a time: subjects, next exams, classes, availability |
| `work` | Would you like a workspace that keeps tasks, specifications, prompts and verified results? | `nexo work init [--folder <folder>] --json` (standard: `20-Projects/Workspace`) | `nexo-work`: the first project, from a conversation |
| `orchestration` | See below | | |

The installer creates these folders by itself on standard vaults; on adopted ones it takes `--discovery-folder`, `--degree-folder`, `--calendar-folder` and `--work-folder`. None of these packages needs Obsidian, Nexo City or each other.

## Orchestration: profile and workers

1. **See what there is**: `nexo orchestrate show --json`, and `nexo orchestrate runtimes --probe --json` for what this machine can start by itself. Never say that a model will be chosen automatically unless `runtimes` shows something that does it.
2. **Profile**: explain Economy, Balanced, Quality First or a custom one from `nexo orchestrate profiles --json`, including what they do not change (the main model, the agent and its settings). Preview `nexo orchestrate set --profile <id> [--project <checkout>] --json`.
3. **Workers**: `nexo orchestrate set --add-worker <name> --runtime orca|claude-code|manual --tier <tier> [--agent <id>] [--model <id>] [--categories ...] --json`. When the user describes them by task ("a fast one to explore, a strong one to review"), translate each into a tier and categories and confirm it. Orca's agents and models come from `orca agent installed` and `orca agent models`; never invent them.
4. **Main model**, for the record only: `nexo orchestrate set --primary <model id> --primary-family <provider> --json`. The main model is always the one of the user's session.
5. **Make it automatic**: `nexo orchestrate enable [--project <checkout>] --json` adds a marked block to the instruction file that each agent always reads; `--disable` removes it.
6. **Orca workspaces**: `nexo orchestrate set --orca-worktree child|shared --json`. `child` (default) gives each worker its own worktree nested under the chat; `shared` lets read-only workers use the user's.
