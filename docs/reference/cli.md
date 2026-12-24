# CLI reference

These commands are primarily the interface that AI agents and scripts use: when you ask your agent to install a package, capture a link or check a project, it runs them for you, previews changes and asks before writing. You can run every command yourself as well; this page is the complete reference for both.

## Contents

- [Global behavior](#global-behavior) · [Synopsis](#synopsis) · [Vault](#vault) · [Extension](#extension) · [Projects](#projects) · [Contract format](#contract-format) · [Other commands](#other-commands) · [nexo packages](#nexo-packages) · [nexo orchestrate](#nexo-orchestrate) · [nexo obsidian install](#nexo-obsidian-install) · [Output examples](#output-examples)

## Global behavior

All commands are noninteractive. Paths may be absolute or relative to the current directory. With `--json`, a command prints exactly one JSON object on stdout (errors included, with `ok: false`, `error`, and `exit_code`); without it, results are printed as indented JSON, Markdown (context packs) or a plain-text summary (`nexo discover status`), and errors go to stderr.

| Exit code | Meaning |
|---|---|
| 0 | Success. |
| 1 | The command ran and found problems: audit errors, privacy findings, scope violations, unresolved update conflicts, an unsupported runtime in `doctor`, skills or links that need repair in `packages status`/`verify`, or problems in `discover status`. |
| 2 | Invalid arguments, invalid input, a path that is not what the command needs, or an unexpected internal error (reported with `internal error` in the message). |
| 3 | Conflict: Nexo refused to overwrite something, or another Nexo process holds the vault lock (waits up to 10 s). |
| 4 | An interrupted transaction needs recovery, or recovery stopped to protect data. |

## Synopsis

Written from the parser by `scripts/build_cli_reference.py`. Every command also accepts `-h`/`--help`, and every command except `nexo run` accepts `--json`.

```text
nexo [--version] COMMAND ...

nexo init PATH
nexo demo FOLDER

nexo vault audit [PATH]
nexo vault validate [PATH]
nexo vault index [PATH]
nexo vault context [PATH]
nexo vault recover [--accept-conflicts] [PATH]
nexo vault adopt [--extension EXTENSION] PATH
nexo vault note [--body BODY] [--source SOURCE] PATH {inbox,knowledge,reference} TITLE
nexo vault update [--apply] PATH
nexo vault resolve [--take-upstream] PATH FILE
nexo vault migrate [--apply] PATH
nexo vault rollback PATH [TRANSACTION_ID]

nexo project init --name NAME [--vault VAULT] [--no-notebook] [--path PATH]
nexo project check [--path PATH]
nexo project context [--base BASE] [--path PATH]
nexo project contract --output OUTPUT --objective OBJECTIVE [--path PATH]
nexo project scope [--path PATH] CONTRACT
nexo project review-context [--path PATH] CONTRACT
nexo project decision --title TITLE --context CONTEXT --decision DECISION [--alternatives ALTERNATIVES]
    [--consequences CONSEQUENCES] [--public] [--project PROJECT] [--vault VAULT] [--path PATH]
nexo project docs init [--name NAME] [--folder FOLDER] [--yes] [--project PROJECT] [--vault VAULT]
    [--path PATH]
nexo project docs status [--project PROJECT] [--vault VAULT] [--path PATH]
nexo project docs check [--strict] [--path PATH]
nexo project docs migrate [--remove] [--yes] [--project PROJECT] [--vault VAULT] [--path PATH] [FILE ...]
nexo project wrapup --task TASK --objective OBJECTIVE --completed TEXT ... --tests TEXT ... --results TEXT ...
    --decisions TEXT ... --open-issues TEXT ... --risks TEXT ... --lessons TEXT ...
    --integration-updates TEXT ... [--files PATH ...] --next-action NEXT_ACTION VAULT

nexo agent install TARGET

nexo obsidian install [--no-enable] [--plugins IDS] [--no-snippet] PATH

nexo packages catalog [--vault VAULT]
nexo packages status [--vault VAULT]
nexo packages verify [--vault VAULT]
nexo packages plan [--add IDS] [--remove IDS] [--agents IDS] [--vault VAULT]
nexo packages apply [--no-obsidian] [--add IDS] [--remove IDS] [--agents IDS] [--yes] [--vault VAULT]
nexo packages add [--agents IDS] [--yes] [--vault VAULT] IDS
nexo packages remove [--agents IDS] [--yes] [--vault VAULT] IDS

nexo orchestrate profiles [--project PROJECT]
nexo orchestrate show [--project PROJECT]
nexo orchestrate runtimes [--probe] [--project PROJECT]
nexo orchestrate route [--risk {low,medium,high}] [--size {trivial,small,medium,large}] [--project PROJECT]
    [--probe] CATEGORY
nexo orchestrate set [--profile PROFILE] [--add-worker NAME] [--primary MODEL] [--primary-family FAMILY]
    [--orca-worktree {child,shared}] [--runtime {orca,claude-code,manual}] [--agent AGENT] [--model MODEL]
    [--effort EFFORT] [--tier {free,low,standard,strong}] [--categories IDS] [--family FAMILY] [--yes]
    [--project PROJECT]
nexo orchestrate enable [--agents IDS] [--project PROJECT] [--disable] [--yes]

nexo discover init [--folder FOLDER] [--yes] [--vault VAULT]
nexo discover add [--title TITLE] [--note NOTE] [--vault VAULT] TEXT
nexo discover status [--state STATE] [--vault VAULT]
nexo discover lookup [--vault VAULT] TEXT
nexo discover record [--title TITLE] [--resource RESOURCE] [--origin {inbox,agent,conversation}]
    [--vault VAULT] TARGET
nexo discover mark --reason REASON [--recommendation RECOMMENDATION] [--confidence {low,medium,high}]
    [--vault VAULT] TARGET STATE
nexo discover plan [--project PROJECT] [--vault VAULT]

nexo degree init [--folder FOLDER] [--yes] [--vault VAULT]
nexo degree check FILE
nexo degree convert --output OUTPUT --id ID --degree DEGREE [--institution INSTITUTION]
    [--version PLAN_VERSION] [--duration DURATION] TABLE
nexo degree import [--replace] [--yes] [--vault VAULT] FILE
nexo degree confirm [--activate] [--yes] [--vault VAULT] PLAN
nexo degree use [--map OLD=NEW ...] [--note NOTE] [--yes] [--vault VAULT] PLAN
nexo degree status [--term {1,2,3,4,5,6}] [--vault VAULT]
nexo degree show [--vault VAULT] SUBJECT
nexo degree record [--grade GRADE] [--period PERIOD] [--date DATE] [--source SOURCE] [--note NOTE]
    [--exception EXCEPTION] [--free] [--yes] [--vault VAULT] SUBJECT {course,final,equivalence} OUTCOME
nexo degree amend [--outcome OUTCOME] --reason REASON [--grade GRADE] [--period PERIOD] [--date DATE]
    [--source SOURCE] [--note NOTE] [--exception EXCEPTION] [--free {yes,no}] [--yes] [--vault VAULT] EVENT
nexo degree void --reason REASON [--yes] [--vault VAULT] EVENT
nexo degree schedule [--period PERIOD] [--note NOTE] [--yes] [--vault VAULT] SUBJECT {planned,deferred,none}
nexo degree condition [--date DATE] [--note NOTE] [--yes] [--vault VAULT] CONDITION {met,unmet}
nexo degree extra --name NAME [--credits CREDITS] [--counts] [--institution INSTITUTION] [--note NOTE] [--yes]
    [--vault VAULT] ID
nexo degree edit [--expected EXPECTED] [--yes] [--vault VAULT] OP
nexo degree batch [--expected EXPECTED] [--yes] [--vault VAULT] FILE
nexo degree api [--vault VAULT]
nexo degree open [--port PORT] [--no-browser] [--vault VAULT]

nexo calendar init [--folder FOLDER] [--yes] [--vault VAULT]
nexo calendar status [--vault VAULT]
nexo calendar agenda [--from FIRST] [--to LAST] [--days DAYS] [--subject SUBJECT ...] [--type TYPES ...]
    [--status STATUSES ...] [--search SEARCH] [--auto-only] [--version PLAN_VERSION] [--vault VAULT]
nexo calendar export [--output OUTPUT] [--from FIRST] [--to LAST] [--days DAYS] [--vault VAULT]
nexo calendar change [--expected EXPECTED] [--yes] [--vault VAULT] OP
nexo calendar batch [--expected EXPECTED] [--yes] [--vault VAULT] FILE
nexo calendar plan [--from FIRST] [--full] [--reason REASON] [--allow-conflicts] [--expected EXPECTED] [--yes]
    [--vault VAULT]
nexo calendar log [--minutes MINUTES] [--remaining REMAINING] [--done] [--understanding {1,2,3,4,5}]
    [--difficulty {1,2,3,4,5}] [--until UNTIL] [--date DATE] [--note NOTE] [--yes] [--vault VAULT] SESSION
    {completed,partial,missed,cancelled,deferred,in-progress}
nexo calendar move --date DATE [--start START] [--minutes MINUTES] [--yes] [--vault VAULT] SESSION
nexo calendar history [--vault VAULT]
nexo calendar explain [--vault VAULT] SESSION
nexo calendar focus [--days DAYS] [--vault VAULT]
nexo calendar sources [--vault VAULT]
nexo calendar api [--vault VAULT]
nexo calendar open [--port PORT] [--no-browser] [--vault VAULT]

nexo work init [--folder FOLDER] [--yes] [--vault VAULT]
nexo work status [--vault VAULT]
nexo work show [--project PROJECT] [--vault VAULT]
nexo work get [--project PROJECT] [--vault VAULT] ID
nexo work tasks [--status STATUS] [--priority PRIORITY] [--role ROLE] [--assignee ASSIGNEE]
    [--milestone MILESTONE] [--label LABEL] [--verification VERIFICATION] [--run RUN] [--search SEARCH]
    [--due-before DUE_BEFORE] [--ready] [--archived] [--sort SORT] [--group GROUP] [--limit LIMIT]
    [--project PROJECT] [--vault VAULT]
nexo work board [--project PROJECT] [--vault VAULT]
nexo work plan [--run RUN] [--project PROJECT] [--vault VAULT]
nexo work kickoff [--project PROJECT] [--vault VAULT]
nexo work coverage [--milestone MILESTONE] [--project PROJECT] [--vault VAULT]
nexo work lanes [--run RUN] [--probe] [--project PROJECT] [--vault VAULT]
nexo work trace [--project PROJECT] [--vault VAULT] ID
nexo work impact [--project PROJECT] [--vault VAULT] ID
nexo work context [--include-private] [--project PROJECT] [--vault VAULT]
nexo work activity [--limit LIMIT] [--target TARGET] [--project PROJECT] [--vault VAULT]
nexo work change [--expected EXPECTED] [--project PROJECT] [--yes] [--vault VAULT] OP
nexo work batch [--expected EXPECTED] [--project PROJECT] [--yes] [--vault VAULT] FILE
nexo work prompt [--version PROMPT_VERSION] [--diff N] [--check] [--project PROJECT] [--vault VAULT] ID
nexo work handoff [--project PROJECT] [--vault VAULT] SESSION
nexo work inspect [--vault VAULT] PATH
nexo work templates [--show TEMPLATE_ID] [--version TEMPLATE_VERSION] [--diff TEMPLATE_DIFF] [--vault VAULT]
nexo work roles [--vault VAULT]
nexo work recommend [--type PROJECT_TYPE] [--size {small,medium,large}] [--risk {low,medium,high}]
    [--kind KIND] [--flag FLAGS ...] [--vault VAULT]
nexo work assign [--stage STAGE] [--task TASK] [--lane LANE] [--role ROLE] [--probe] [--project PROJECT]
    [--yes] [--vault VAULT] RUN
nexo work evidence run [--kind KIND] [--name NAME] [--task TASKS ...] [--artifact ARTIFACTS ...]
    [--run RUN_ID] [--stage STAGE] [--cwd CWD] [--timeout TIMEOUT] [--project PROJECT] [--yes] [--vault VAULT]
    -- COMMAND
nexo work evidence scope --task TASK --contract CONTRACT [--path PATH] [--project PROJECT] [--yes]
    [--vault VAULT]
nexo work api [--vault VAULT]
nexo work open [--port PORT] [--no-browser] [--vault VAULT]

nexo run COMMAND [ARGS...]
nexo doctor [--vault VAULT]

nexo privacy scan [--denylist DENYLIST] PATH

nexo template archive [--force] OUTPUT
nexo template extract ARCHIVE DESTINATION
```

In `wrapup`, every option except `--task`, `--objective` and `--next-action` is repeatable; all are required except `--files`.

## Vault

| Command | Effect |
|---|---|
| `nexo init PATH` | Create a vault in a new or empty directory. Re-running on a vault validates it and changes nothing. Refuses a non-empty directory. |
| `nexo vault adopt PATH [--extension FILE]` | Manage an existing directory with its own layout: write `.nexo/config.toml` (`layout = "custom"`, optional vault-relative `extension`) and an empty manifest, nothing else. Re-running with the same options changes nothing; different options or a standard vault exit 3. |
| `nexo vault validate PATH` | Read-only check of Nexo's own state (config, manifest, base hashes); prints the layout and versions. Exit 0 when valid. The installer uses it. |
| `nexo vault audit PATH` | Read-only report. Errors: broken Nexo state, unfinished transactions, missing required folders, symlinked notes, and data files of the calendar, the projects or the degree that cannot be read (`user_data`). Warnings: discovery records with a problem, edited or deleted product files, stale indexes, unresolved `.nexo-new` files. |
| `nexo vault note PATH KIND TITLE [--body TEXT] [--source TEXT]` | Create `10-Inbox/`, `30-Knowledge/`, or `40-References/<slug>.md` (`KIND` is `inbox`, `knowledge`, or `reference`). References require `--source`. Never overwrites. |
| `nexo vault index PATH` | Rebuild `00-System/Indexes/Knowledge.md` and `References.md` from notes in `30-Knowledge/` and `40-References/` (recursively; `README.md` and dot-files skipped). |
| `nexo vault context PATH` | Print a bounded Markdown context pack (vault `AGENTS.md`, `Home.md`, system README, indexes). |
| `nexo vault update PATH [--apply]` | Plan a product update; with `--apply`, run it as one transaction. Result lists `actions` (`add`, `replace`, `merge_managed_block`, `regenerate`, `keep_deleted`, `keep_settings`, `release`) and `conflicts` (each with a `.nexo-new` artifact). |
| `nexo vault resolve PATH FILE [--take-upstream]` | Mark a conflicted file as resolved, keeping the local file (default) or replacing it with the product version. Removes `FILE.nexo-new` only if it is unmodified. |
| `nexo vault rollback PATH [TRANSACTION_ID]` | Undo a finished change (`update`, `resolve`, `index`, `discover`, `degree`, `calendar` or `work`) if none of its files changed since; without an id, list what can be undone (read-only). The 10 newest updates and resolutions keep the data needed, and so do the 10 newest changes of the other kinds. |
| `nexo vault migrate PATH [--apply]` | Plan or apply a forward-only migration of Nexo's state schema. |
| `nexo vault recover [PATH] [--accept-conflicts]` | Roll back an interrupted transaction (also done automatically by every mutating command). See [Managed updates](../how-to/updates.md) when it exits with 4; `--accept-conflicts` closes that change once you copied what you need, deleting nothing. |

Adopted (`layout = "custom"`) vaults skip the folder and index checks of `audit`; `note` and `index` exit 2 on them, and `update` only moves the recorded product version.

## Extension

| Command | Effect |
|---|---|
| `nexo run [COMMAND [ARGS...]]` | Load the `extension` declared by the vault named in the user configuration and call its `main(context, argv)` with the remaining arguments untouched, `--help` included. The extension owns its output and its exit code. Exit 2 if the configuration is missing or invalid, the vault declares no extension, or the extension is a symlink, outside the vault, or has no `main`. |

The user configuration is `$NEXO_CONFIG`, else `$XDG_CONFIG_HOME/nexo/config.toml`, else `$HOME/.config/nexo/config.toml`. It must set `vault`; its optional `[extension]` table is passed as `context.settings`. `context.vault` is the vault's absolute path. Bytecode is not written into the vault.

## Projects

Project commands take `--path DIR` (default: the current directory) to select the checkout.

| Command | Effect |
|---|---|
| `nexo project init --name NAME` | Create `.nexo-project.toml` in the checkout. If the vault has a project workspace, register the project there and create its private notebook; `--no-notebook` leaves the vault alone. |
| `nexo project check` | Validate the profile and report `git status` of the active checkout. |
| `nexo project context [--base REV]` | Print the profile name (or the directory name without a profile), `AGENTS.md`, `README.md`, and, with `--base`, a diff summary since `REV`. Git makes it with the repository's own configuration, filters included: check a checkout you do not trust with `scope` first. |
| `nexo project contract --objective TEXT --output FILE` | Create a contract for the current `HEAD` with empty rules (nothing allowed). `FILE` must not exist and should be outside the checkout. |
| `nexo project scope CONTRACT` | Check the checkout against the contract. Exit code 1 when `violations` is not empty. |
| `nexo project review-context CONTRACT` | Contract, scope result, and context pack in one object for a reviewer. |
| `nexo project decision --title T --context C --decision D` | Add an entry to `DECISIONS.md` of the project's private notebook. With `--public`, create `docs/decisions/<date>-<slug>.md` in the checkout instead. |
| `nexo project docs init` | Preview the project's [private notebook](../project-documentation.md); `--yes` creates the notes that are missing, and registers the project if the workspace does not have it. `--folder` chooses the place. |
| `nexo project docs status` | Notes of the notebook: written, empty or missing, date of the last change, and what needs attention. |
| `nexo project docs check [--strict]` | Audience of each Markdown file that Git would publish, and what crosses the boundary. Does not read the vault. Exit code 1 with an error; with `--strict`, also with a warning. |
| `nexo project docs migrate [FILE ...]` | Without files, what to review. With files, preview an exact copy to `references/imported/` of the notebook; `--yes` copies, and `--remove` then deletes the originals that the last commit has. |
| `nexo project wrapup VAULT --task T --objective O --next-action A --completed … --tests … --results … --decisions … --open-issues … --risks … --lessons … --integration-updates … [--files …]` | Write a wrap-up note to `90-Archive/Task Wrap-ups/` in a vault. List options are repeatable. |

### Contract format

```json
{
  "schema_version": 1,
  "objective": "Fix the parser",
  "base_revision": "<full commit id>",
  "allowed_paths": ["src/parser/", "tests/test_parser.py"],
  "forbidden_paths": ["src/parser/vendor/"],
  "shared_files": ["CHANGELOG.md"],
  "owned_shared_files": [],
  "deliverables": ["Parser handles empty input"],
  "verification": ["python -m unittest"],
  "completion_criteria": ["All tests pass"],
  "allowed_metadata": [],
  "check_ignored_paths": [],
  "allowed_git_metadata": [],
  "git_metadata_hashes": {"common_config": "…", "worktree_config": null, "info_exclude": "…", "hooks": "…", "info_attributes": null}
}
```

Path rules: `src` matches `src` and everything below it; `src/` matches only paths below `src`; `*` and `?` match within one path segment; `**` matches any number of segments; other characters, including `[`, are literal. Violation reasons: `outside_allowed_paths`, `forbidden_path`, `shared_file_without_exclusive_ownership`, `git_metadata_change_not_declared` (a `.gitignore`, `.gitattributes`, or `.gitmodules` not listed in `allowed_metadata`), `git_metadata_changed_from_contract` (Git config, `info/exclude`, `info/attributes` or hooks; waived per key by `allowed_git_metadata`), `git_config_inside_worktree` (the configuration includes a file of the checkout, which the worker can edit), `symlink_outside_repository` (in the working tree, the index, or `HEAD`), `git_object_replacement` (`refs/replace/` or `info/grafts` present), `embedded_repository`, `submodule_commit_not_here`, `git_object_is_not_its_name`, `index_does_not_match_its_files`, `commit_graph_does_not_match`, `unfinished_operation` (a merge, rebase or similar that is half done), `contract_inside_worktree`, `unsafe_path`. Paths that a commit after the base touched and a later commit undid count too, because merging brings both commits; the report lists them in `undone_paths` (squash the commits to remove them). Edits hidden with `--skip-worktree` or `--assume-unchanged`, and `.gitignore` files that ignore themselves, are still reported. When the Git configuration is not the one the contract recorded, nothing else is compared, because that configuration decides what a comparison shows: the report carries `not_compared` with the reason. `schema_version` must be `1`.

## Other commands

| Command | Effect |
|---|---|
| `nexo agent install DIR` | Create `AGENTS.md` if absent and `.nexo/skills/{nexo-orchestrate,nexo-review,nexo-task-contract}/` (including `nexo-orchestrate/references/`). Identical files are skipped; a differing skill aborts the install before anything is written. To renew the skills of a repository after updating Nexo, commit, delete `.nexo/skills/` and run it again. |
| `nexo doctor [--vault PATH]` | Python, platform, and Git support, plus an optional vault audit. |
| `nexo privacy scan PATH [--denylist FILE]` | Scan a directory, file, or archive. In a Git working tree, only files Git would publish are scanned. Findings name a path and a rule, never the matched value. `FILE` lists relative paths that must not be published, one per line. |
| `nexo template archive OUTPUT [--force]` | Write the reproducible template ZIP. |
| `nexo template extract ARCHIVE DESTINATION` | Extract a template ZIP into a new directory and verify it is a valid vault. |

### nexo packages

Packages are defined in `src/nexo/data/catalog.toml` and described in [Packages](../packages.md); how agents use these commands with a user is the [conversational setup protocol](../install/protocol.md).

| Command | Effect |
|---|---|
| `catalog` | Packages (with `installed` and `installed_version`), components, categories and detected agents. Writes nothing. |
| `status` | Installed packages and versions, the vault, the detected agents, each installed skill's integrity and links, problems, and `source` (the clone `./install.sh` ran from). Writes nothing. |
| `verify` | Integrity of each installed skill (`ok`, `modified`, `missing`, `not-installed`) and of its link per agent (`ok`, `missing`, `foreign`, `manual`). Exit 1 when something needs repair. |
| `plan` | What `apply` with the same options would do: `packages` (`selected`, `already_installed`, `to_install`, `added_by_dependency`, `to_remove`), `actions`, `conflicts`, `manual`. Writes nothing. |
| `add IDS`, `remove IDS`, `apply` | Execute the plan; require `--yes`. `IDS` is a comma-separated list or `recommended`; dependencies are added automatically, required packages cannot be removed, and removing a package that another one needs is refused. `apply` without ids repairs missing links and updates unmodified skills; `--no-obsidian` leaves Obsidian plugins in adopted vaults to the installer (stage 6). |

`--agents IDS` chooses the agents that get skill links (default: those used before plus every detected agent with a verified skills folder). Skills are copied to `$NEXO_HOME/skills/<id>/` and linked into the agent folders; existing items Nexo did not create, skills edited by the user and symbolically linked skills folders are reported, never changed.

### nexo orchestrate

Built-in orchestration profiles, task categories, verification levels, and runtime capabilities are defined in `src/nexo/data/orchestration.toml` and explained in [AI orchestration](../orchestration.md). None of these commands launches a model or a worker.

| Command | Effect |
|---|---|
| `profiles [--project DIR]` | List all profiles (built-in and custom), which one is active, where it came from, and what profiles do and do not change. Writes nothing. |
| `show [--project DIR]` | Show the effective merged policy, configured workers (with layer source), config file paths, categories, and verification levels. Writes nothing. |
| `runtimes [--probe] [--project DIR]` | Report runtime capabilities (`orca`, `claude-code`, `manual`) and local availability. With `--probe`, asks Orca (read-only) for installed agents (`orca agent installed`) and models (`orca agent models`) for configured Orca workers. Writes nothing. |
| `route CATEGORY [--risk {low,medium,high}] [--size {trivial,small,medium,large}] [--project DIR] [--probe]` | Deterministically decide `primary`, `delegate`, or `ask` under the active policy, along with `worker`, `automation` (`orca`, `subagent`, `manual`, `none`), `runtime_args` (for Orca), `verification`, `limits`, `alternatives`, and `notes`. `--risk` and `--size` default to `medium`. Launches nothing. |
| `set --profile ID [--project DIR] [--yes]` | Preview (without `--yes`) or apply (`--yes`) a profile change to the global or project `orchestration.toml`, preserving other settings. |
| `set --primary MODEL [--primary-family FAMILY] [--project DIR] [--yes]` | Preview or record the primary model and its family as top-level `primary` and `primary_family` lines, keeping every other line. Informational: the primary is the model of the orchestrating session. |
| `enable [--agents IDS \| --project DIR] [--disable] [--yes]` | Preview, add, update or (with `--disable`) remove the standing orchestration instruction, a block between `<!-- nexo:begin orchestration -->` and `<!-- nexo:end orchestration -->`, in the always-loaded instruction file of each agent (`claude`: `~/.claude/CLAUDE.md`, `codex`: `$CODEX_HOME/AGENTS.md` or `~/.codex/AGENTS.md`, `gemini`: `~/.gemini/GEMINI.md`; default: every agent whose folder exists) or in a project's `AGENTS.md`. Everything outside the block is kept byte for byte; symbolic links are followed; damaged markers stop it (exit code 3). |
| `set --orca-worktree {child,shared} [--project DIR] [--yes]` | Preview or record `orca_worktree`: `child` (default) makes `route` give every Orca worker in a Git project its own child worktree (`--worktree new-child`), which Orca shows nested under the coordinating chat; `shared` keeps read-only workers in the coordinator's workspace (`--worktree current`). |
| `set --add-worker NAME --runtime {orca,claude-code,manual} --tier {free,low,standard,strong} [--agent ID] [--model ID] [--effort LEVEL] [--categories IDS] [--family NAME] [--project DIR] [--yes]` | Preview (without `--yes`) or append (`--yes`) a `[workers.NAME]` table. `--runtime orca` requires `--agent`; `--effort` requires `--model`. Refuses to overwrite an existing worker name (exit code 3). |

Configuration lookup order (later layers win): built-in defaults, global file (`$NEXO_ORCHESTRATION_CONFIG`, else `$XDG_CONFIG_HOME/nexo/orchestration.toml`, else `~/.config/nexo/orchestration.toml`), and project file (`<checkout>/.nexo/orchestration.toml`, read from the active checkout else the Git main checkout so linked worktrees share it). `--project` writes to the active checkout's `.nexo/orchestration.toml`.

### nexo discover

The discovery inbox and research records, explained in [Discovery](../discovery.md). `--vault` defaults to the vault in the user configuration. These commands never fetch a URL, call a model or run anything; writes take the vault lock and go through a journaled transaction (or an exclusive create) that refuses to overwrite a file changed meanwhile.

| Command | Effect |
|---|---|
| `nexo discover init [--folder FOLDER] [--yes]` | Plan (without `--yes`) or create the discovery folder: `Inbox.md`, `Settings.md`, `Records/README.md`, and `discovery = "FOLDER"` in `.nexo/config.toml`. Default folder on standard vaults: `60-Discovery`; adopted vaults need `--folder`. Existing files are kept. Exit 3 if discovery is already set up in another folder. |
| `nexo discover add TEXT [--title T] [--note N]` | Append a link or an idea to the inbox under today's `## YYYY-MM-DD` heading. A link already in the inbox or in a record is reported (`"added": false`, `duplicate_of`) and not added. Appends to the bytes as read. Unusable links (scheme, non-public host, credentials), comment markers in the text, a file that is not UTF-8 and an inbox ending inside an unclosed comment or code block exit 2. |
| `nexo discover status [--state STATE]` | Parse the inbox and records: `entries` (id, line, kind, url, key, title, note, captured, related, state, record, duplicate_of), `invalid` lines with a reason, `records`, `counts` per state, `problems`, and `settings` (with `errors` and `criteria`). Without `--json`, a short plain-text summary. Exit 1 when records or settings have problems. Writes nothing. |
| `nexo discover lookup TEXT` | Whether a link or idea is already known (`known`, matching `entries` and `records`). Writes nothing. |
| `nexo discover record TARGET [--title] [--resource TYPE] [--origin ORIGIN]` | Create `Records/<id>.md` in state `researching` for an inbox entry id, a link or an idea. Exit 3 if a record for it exists. |
| `nexo discover mark TARGET STATE --reason R [--recommendation ID] [--confidence C]` | Change a record's status (by id, path or link) following the allowed transitions, update its properties and append the reason to its `History`. `evaluated` needs a recommendation and a confidence; reopening (`researching`) clears them. Exit 2 for a disallowed transition. |
| `nexo discover plan [--project DIR]` | Candidates for this session (records `researching`, then pending entries, up to `max_candidates`), each with its research subtasks and the `nexo orchestrate route` decision for each; `remaining`, `awaiting_decision`, `invalid`, `proactive` settings, `criteria` and the delegation `rules`. Launches nothing; writes nothing. |

States: `researching`, `evaluated`, `accepted`, `rejected`, `deferred`, `implemented` (`pending` is derived). Recommendations: `adopt`, `adopt-subset`, `build-native`, `use-externally`, `already-covered`, `better-alternative`, `not-worth-it`, `unsafe`, `insufficient-evidence`, `revisit-later`.

### nexo degree

The degree plan, academic history and degree graph, explained in [Degree roadmap](../degree.md). `--vault` defaults to the vault in the user configuration. Changing commands preview without `--yes` and write with it, through a journaled transaction that also regenerates `Roadmap.md` (unless it was edited by hand). They never fetch a URL or call a model.

| Command | Effect |
|---|---|
| `nexo degree init [--folder FOLDER] [--yes]` | Plan or create the degree folder (`README.md`, `Progress.json`, `Plans/`, `Sources/`) and `degree = "FOLDER"` in `.nexo/config.toml`. Default on standard vaults: `25-Courses/Degree`; adopted vaults need `--folder`. Existing files are kept. Exit 3 if it is set up in another folder. |
| `nexo degree check FILE` | Validate a draft plan anywhere on disk: `errors` (unknown subjects or conditions, duplicates, self-references, prerequisite cycles, unreachable subjects), `warnings`, the `review` items, a `plan` summary and every subject's requirements in words. Exit 1 with errors. Writes nothing. |
| `nexo degree convert TABLE --output FILE --id ID --degree NAME` | Build a draft plan from a CSV/TSV table (columns in the plan format reference) and validate it. The output is created exclusively (exit 3 if it exists). |
| `nexo degree import FILE [--replace]` | Store a valid draft as `Plans/<id>.json` with status `draft`. An existing draft needs `--replace`; a confirmed plan is never replaced (exit 3). Invalid drafts are refused (exit 1). |
| `nexo degree confirm PLAN [--activate]` | Mark a draft as confirmed (immutable afterwards) and lists its open review items; it becomes the active plan when none is active. Exit 2 when another plan is active and `--activate` is given: use `use`. |
| `nexo degree use PLAN [--map OLD=NEW ...]` | Make a confirmed plan the active one. With a previous active plan, preview the subject mapping (`given`, `same id`, `same name`, `no equivalent`), subjects with history and no equivalent, and subjects merged into one; apply records the migration. Events are never rewritten. |
| `nexo degree status` | Plans, the active plan and its content, the progress file, every subject's `state`, `academic` dimensions, `enroll` and `final` availability with what is missing, `planning`, `unlocks` and `remaining`, a `summary` (progress, credits, years, groups, conditions, `enroll_open` (with `--term`, only what begins in that term), `final_open`, `in_progress`, `complete`), planning conflicts and other `warnings`, history outside the plan, and the data `revision`. Without `--json`, a short summary. Writes nothing. |
| `nexo degree show SUBJECT` | One subject: its plan entry, status, requirements and what is missing in words, and its history. |
| `nexo degree record SUBJECT KIND OUTCOME` | Add an event. Kinds and outcomes: `course` (`in-progress`, `passed`, `promoted`, `failed`, `withdrawn`, `expired`), `final` (`passed`, `failed`, `absent`; `--free` for a free exam), `equivalence` (`passed`, `course`; `--source`). Inconsistencies come back as `errors` with `status: refused` and exit 1 unless `--exception` explains them; `warnings` never block. |
| `nexo degree amend EVENT --reason R ...` | Change an event's outcome, grade, period, date, free flag, source or note; the previous values and the reason are kept in its `revisions`. Same checks as `record`. |
| `nexo degree void EVENT --reason R` | Mark an event as a mistake. It stays in the file and the summary. |
| `nexo degree schedule SUBJECT {planned,deferred,none} [--period P]` | Personal planning; `--period ""` clears the period. A passed subject cannot be planned. |
| `nexo degree condition ID {met,unmet}` | Mark a plan condition. |
| `nexo degree extra ID --name NAME [--credits N --counts]` | Add a subject outside the plan; record its events like any other. |
| `nexo degree edit OP_JSON [--expected REV]` | The graph's plan editor as a command. `OP_JSON` is one change: `create` (degree, institution, version, duration_years; only with no active plan), `revise` (a draft `<id>-rN` copying the active plan, or the existing one), `meta`, `subject` (add or replace one subject; `"new": true` refuses an id in use), `every` (`promotion`, `final_exam`, `free_exam`: true, false or null on every subject, or on the ids in `subjects`), `remove`, `link`/`unlink` (`subject`, `requires`, `which`: enroll or final, `level`: course or passed), `reset`, `apply` (confirm the draft and make it active, moving the history as `use` does). Only drafts change. Returns the plan's remaining `issues`; `--expected` refuses if the draft changed since that revision (exit 3). `status --json` lists the draft under `draft` only from the graph. |
| `nexo degree batch FILE [--expected REV]` | Many history changes at once, all or nothing: `FILE` (or `-` for stdin) holds a JSON list of the changes `record`, `amend`, `void`, `schedule`, `condition` and `extra` take, as objects with an `action` (for example a transcript, oldest first). Each change is checked against the history after the ones before it. The preview lists every change with its errors and warnings; nothing is written if any has errors without an `exception`. With `--yes`, everything is written in one transaction. Up to 500 changes. |
| `nexo degree open [--port PORT] [--no-browser]` | Serve the degree graph on `127.0.0.1` until Ctrl-C. Prints the address with its access token first (one JSON line with `--json`) and opens the browser unless `--no-browser`. |

### nexo calendar

The [study calendar](../calendar.md). `init` creates the calendar folder (`25-Courses/Calendar` on standard vaults, `--folder` on adopted ones) and records it as `calendar` in `.nexo/config.toml`. `change` applies one change given as JSON and `batch` a list of them, all or nothing: inputs (`subject`, `item`, `class`, `exam`, `event`, `availability`, `exception`, `settings`, `remove`, `archive`), the study log (`log`, `study`, `amend`, `void`) and the active plan (`move`, `lock`, `unlock`, `add`); the fields are in [the change reference](../../src/nexo/data/skills/nexo-calendar/references/changes.md). `plan` previews the study plan from `--from` (default today), keeping still-valid sessions of the active version unless `--full`, and accepts it as a new version with `--yes`; a plan where required work does not fit is accepted only with `--allow-conflicts`. `log` and `move` are shortcuts for the `log` and `move` changes. `export` writes classes, exams, deadlines and planned sessions as an iCalendar file (`--output FILE`, which must not exist unless `export` wrote it; without it, on stdout), from today to the end of the plan unless `--from`, `--to` or `--days` say otherwise. `status`, `agenda`, `history`, `explain` and `sources` are read-only; `agenda` filters by subject, type (`classes`, `exams`, `finals`, `deadlines`, `study`, `theory`, `practice`, `reviews`, `events`) and status (`completed`, `pending`, `missed`, `partial`, `rescheduled`), and `--version N` shows a plan version as it was planned. Every write previews without `--yes`; `--expected` refuses the write when the calendar changed since that revision was read (exit code 3). `open` serves the calendar page on `127.0.0.1` until Ctrl-C; `api` answers one request of that page read from stdin (Nexo Navigator's *Study calendar* tab).

### nexo work

`kickoff` lists what must be settled before feature work starts, `coverage` each requirement with its tasks, and `lanes` how the open work splits into branches and agents; the three only read.

The [project workspace](../work.md). `init` creates the workspace folder (`20-Projects/Workspace` on standard vaults, `--folder` on adopted ones) and records it as `work` in `.nexo/config.toml`. `change` applies one change given as JSON (`{"action": "task.add", ...}`) and `batch` a list of them, all or nothing; the actions and their fields are in [the change reference](../../src/nexo/data/skills/nexo-work/references/changes.md): `project.*`, `task.*`, `milestone.*`, `artifact.*`, `evidence.add`, `prompt.*`, `session.*`, `run.*`, `assignment`, `template.save`, `role.save`. Every write previews without `--yes`; `--expected` refuses it when the project changed since that revision was read (exit code 3); a workflow stage whose gate is not met answers `gate_unmet` with what is missing. `status`, `show`, `get`, `tasks`, `board`, `plan`, `trace`, `impact`, `context`, `activity`, `prompt`, `handoff`, `inspect`, `templates`, `roles` and `recommend` are read-only. `assign` routes work through `nexo orchestrate route` and writes the worker brief; it starts nothing. `evidence run` runs the command after `--` without a shell in the project's repository and records its exit code; `evidence scope` records a task contract's scope check. `open` serves the workspace page on `127.0.0.1` until Ctrl-C; `api` answers one request of that page read from stdin (Nexo Navigator's *Projects* tab).

### nexo obsidian install

`nexo obsidian install PATH [--no-enable] [--plugins IDS] [--no-snippet]` copies the bundled plugins (Nexo Navigator and Nexo City, or only the comma-separated `IDS`) into `PATH/.obsidian/plugins/<id>/` and the `nexo.css` snippet into `PATH/.obsidian/snippets/`. Unless `--no-enable` is given, it adds the plugin ids to `.obsidian/community-plugins.json` and `nexo` to `enabledCssSnippets` in `.obsidian/appearance.json`, keeping every entry and key already there (a file that is not the expected JSON is refused before anything is written). Plugins' `data.json` is never touched. It runs as one transaction and changes nothing when everything is current (`"status": "up_to_date"`). Vaults created with `nexo init` already include all of this; on a standard vault, newer versions arrive with `nexo vault update`, so the command refuses and says so. Edit `.obsidian` while Obsidian is closed (the installer checks this), or reload it afterwards. See [Obsidian](../obsidian.md) and [Nexo City](../city.md).

## Output examples

Real output, with `X.Y.Z` for the version of Nexo that you have; ids, dates and paths differ on every machine. The [vault tutorial](../guides/vault-tutorial.md) shows these commands in context.

`nexo init Notes`

```json
{"files": 21, "path": "/…/Notes", "status": "initialized", "transaction": "c0c3d2d20a5c411f9c7700788826142c"}
```

`nexo vault note Notes inbox "Call the dentist"`

```json
{"kind": "inbox", "path": "10-Inbox/call-the-dentist.md", "title": "Call the dentist"}
```

`nexo vault index Notes`

```json
{"indexes": ["Knowledge", "References"], "notes": 2, "transaction": "6b94a7a697a64f9f87f7aa186c9d4dc0"}
```

`nexo vault audit Notes` with an edited product file

```json
{"findings": [{"message": "Product file has local edits; updates will offer a .nexo-new copy instead of replacing it.", "path": "00-System/README.md", "severity": "warning"}], "ok": true}
```

`nexo vault update Notes --apply` on an older vault with one edited file (exit code 1)

```json
{"actions": [{"action": "regenerate", "path": "00-System/Indexes/Knowledge.md"}, {"action": "regenerate", "path": "00-System/Indexes/References.md"}, {"action": "replace", "path": "Home.md"}], "conflicts": [{"artifact": "00-System/README.md.nexo-new", "path": "00-System/README.md", "reason": "local_edits"}], "current_version": "0.0.9", "dry_run": false, "ok": false, "target_version": "X.Y.Z", "transaction": "a7c3224ce8aa44fb95e24cb106957875", "version_changed": true}
```

`nexo vault resolve Notes 00-System/README.md`

```json
{"artifact_removed": true, "path": "00-System/README.md", "resolution": "local", "transaction": "02234aa528fe44aabf3ede04b9adc074"}
```

`nexo vault rollback Notes 02234aa528fe44aabf3ede04b9adc074`

```json
{"rollback_transaction": "2e6b08cc70c645dc84495dfd978075f8", "status": "reverted", "transaction": "02234aa528fe44aabf3ede04b9adc074"}
```

`nexo vault migrate Notes`

```json
{"actions": [], "dry_run": true, "from_schema": 1, "status": "current", "to_schema": 1}
```

`nexo vault recover Notes`

```json
{"recovered": []}
```

`nexo vault adopt Existing --extension tools/nexo_ext.py`

```json
{"extension": "tools/nexo_ext.py", "layout": "custom", "path": "/…/Existing", "status": "adopted", "transaction": "125a3e7b30f647d1b5ed8f02889140cb"}
```

`nexo project init --name demo`

```json
{"active_root": "/…/demo", "profile": "/…/demo/.nexo-project.toml", "status": "initialized"}
```

`nexo project check`

```json
{"active_root": "/…/demo", "canonical_root": "/…/demo", "is_worktree": false, "name": "demo", "ok": true, "profile": "/…/demo/.nexo-project.toml", "status": ["## main"]}
```

`nexo project docs check`

```json
{"counts": {"private": 0, "public": 1, "unclassified": 1}, "documents": [{"audience": "public", "path": "README.md", "reason": "well-known name"}, {"audience": null, "path": "docs/guide.md", "reason": "undeclared"}], "errors": 0, "findings": [{"message": "Nothing says who it is for: add its path or its folder to [docs] public in .nexo-project.toml, or take it to the vault with `nexo project docs migrate`.", "path": "docs/guide.md", "rule": "unclassified", "severity": "warning"}], "ok": true, "path": "/…/demo", "warnings": 1}
```

`nexo project scope ../contracts/greeting.json` with no violations

```json
{"active_worktree": "/…/demo", "base_revision": "fa19c1efcc56742c627655ebd9f6ad13861442fa", "changed_paths": ["src/app.py"], "ignored_paths": [], "ok": true, "repository": "/…/demo/.git", "undone_paths": [], "violations": []}
```

`nexo privacy scan leak --denylist deny.txt` (exit code 1)

```json
{"findings": [{"kind": "local_denylist", "path": "a.md"}, {"kind": "personal_absolute_path", "path": "b.md"}], "ok": false, "scanned": 2}
```

`nexo template archive t.zip` and `nexo template extract t.zip X`

```json
{"bytes": 564637, "files": 44, "path": "/…/t.zip"}
{"files": 44, "path": "/…/X"}
```

An error with `--json` (exit code 2)

```json
{"error": "Vault directory does not exist: /nonexistent", "exit_code": 2, "ok": false}
```

### Privacy rule names

`private_key`, `github_token`, `openai_style_key`, `aws_access_key`, `slack_token`, `google_api_key`, `url_credentials`, `credential_assignment`, `personal_absolute_path`, `sensitive_path`, `machine_metadata`, `symlink`, `local_denylist`, `too_large_to_scan`, `unreadable`, and for archives `archive_too_deep`, `archive_unsafe_path`, `archive_too_many_files`, `archive_special_file`, `archive_too_large`, `unreadable_archive`.
