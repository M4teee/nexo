# Working with AI agents

Nexo is provider-independent. It never calls an AI service; instead it gives any agent (a coding assistant, a chat model, a CI job) the same deterministic commands, instructions and checks you use yourself. Nexo is designed so that you talk to your agent and the agent runs Nexo: every command previews before writing, prints JSON and fails with an actionable message. Everything here also works with no agent at all.

## What to ask your agent

| You say | What the agent does |
|---|---|
| "Install Nexo" / "add the academic package" / "update Nexo" | Follows the [setup protocol](../install/protocol.md) (skill `nexo-setup`): plan, your approval, `./install.sh` (`.\install.cmd` on Windows) |
| "Add a note about X" / "check my vault" | `nexo vault note`, `nexo vault index`, `nexo vault audit` |
| "Save this link for later" / "research my discovery inbox" | `nexo discover add`; the `nexo-discover` skill ([Discovery](../discovery.md)) |
| "I have to build an app for this course" / "split this into branches" | the `nexo-work` skill: `nexo work kickoff`, `coverage`, `lanes`, `assign --lane` ([Course projects](../work.md#course-projects)) |
| "Set up a project for this repo" / "let's discuss this feature" / "group these tasks in a delivery" / "generate the implementation prompt" / "what's blocked?" / "is this verified?" | the `nexo-work` skill: `nexo work init`, `batch`, `change`, `get`, `plan`, `prompt`, `handoff`, `evidence run`, `open` ([Project workspace](../work.md)) |
| "Where should I write this?" / "record this decision" / "move my plans out of the repository" | the `nexo-docs` skill: `nexo project docs init`, `status`, `check`, `migrate`, `nexo project decision` ([Public and private documents](../project-documentation.md)) |
| "Set up my study calendar" / "what do I study today?" / "I missed yesterday's session" / "my exam moved" | the `nexo-calendar` skill: `nexo calendar init`, `batch`, `plan`, `agenda`, `log`, `change`, `open` ([Study calendar](../calendar.md)) |
| "Import my degree plan" / "I passed the final" / "what can I enroll in?" / "open my degree graph" | the `nexo-degree` skill: `nexo degree check`, `import`, `confirm`, `record`, `status`, `open` ([Degree roadmap](../degree.md)) |
| "Set up this repository for agents" | `nexo agent install .` |
| "Implement X" on a project | A task contract and a scope check for significant work; delegation to workers when it pays off ([Orchestration](../orchestration.md)) |
| "Does it do what we agreed?" / "review this spec first" | The `nexo-review` skill, with a reviewer that does not know the conversation when the risk calls for it |
| "Wrap up" | The `nexo-close` skill: checks, status note, decisions, proposed commit |
| "Record the outcome of this task" | The `nexo-task-contract` skill (`nexo project wrapup`) |
| "Turn these slides, or this lecture recording, into notes" / "quiz me" | The `nexo-process-class` and `nexo-study` skills ([all skills](../skills.md)) |

## What Nexo provides

| Piece | Where | Purpose |
|---|---|---|
| Vault `AGENTS.md` | vault root (template) | How to treat the vault: capture in the inbox, never rewrite notes unasked, run `audit` before broad changes, resolve `.nexo-new` files |
| Project `AGENTS.md` | created by `nexo agent install` if absent | Project conventions: contracts for significant work, verification, review, wrap-ups |
| Skills | `.nexo/skills/<name>/SKILL.md` | Step-by-step procedures any agent can follow |
| Context packs | `nexo vault context`, `nexo project context` | Bounded Markdown to hand to an agent instead of letting it read everything |
| JSON output | `--json` on every command | One JSON object per call, stable exit codes |

### The project skills

| Skill | What it asks the agent to do |
|---|---|
| `nexo-task-contract` | Create a contract outside the worker's checkout, fill in allowed and forbidden paths, shared-file owners, deliverables, verification and completion criteria; check scope before integrating; record the outcome with `nexo project wrapup` when a vault exists |
| `nexo-review` | Compare a finished change with what was agreed, or read a specification before it is implemented, without editing files; for medium and high risk the reviewer does not get the conversation; say what is missing, intentional or unexplained; classify findings with evidence; end with `APPROVED` or `OBSERVED` |
| `nexo-orchestrate` | Decide on its own whether delegating a non-trivial task pays off, route each subtask to a configured worker under the active profile, brief it with a bounded contract, then integrate and verify ([Orchestration](../orchestration.md)) |

Install them into any repository:

```console
$ nexo agent install .
{
  "installed": [
    ".nexo/skills/nexo-orchestrate/SKILL.md",
    ".nexo/skills/nexo-orchestrate/references/runtimes.md",
    ".nexo/skills/nexo-orchestrate/references/worker-brief.md",
    ".nexo/skills/nexo-review/SKILL.md",
    ".nexo/skills/nexo-task-contract/SKILL.md",
    "AGENTS.md"
  ],
  "skipped": []
}
```

Running it again skips identical files. An existing `AGENTS.md` is never replaced; a skill file that differs from the packaged one aborts the install before anything is written. Most agent tools read `AGENTS.md` at the repository root; point tools that use another file name (for example a `CLAUDE.md`) at it with a one-line include or a symlink.

## Giving an agent context

```sh
nexo vault context Notes                    # vault AGENTS.md, Home.md, system README, indexes
nexo project context --base main            # project AGENTS.md, README.md, and changes since main
```

Each file in a pack is capped at 32 KiB, and what looks like a credential is redacted. The files of a repository are quoted as data; those of your vault are not, because its `AGENTS.md` is meant to be followed. For a web chat, paste the pack; for an agent with shell access, tell it to run the command itself.

## Parallel work with task contracts

<p align="center">
  <img src="../assets/diagrams/contract.png" alt="Diagram: create a worktree, create a contract, let the worker do the task, check scope (fixing violations if any), review with review-context, then merge and record decisions and wrap-ups." width="100%">
</p>

1. **Worktree.** Give each worker its own checkout: `git worktree add ../wt-parser -b parser`.
2. **Contract.** `nexo project contract --path ../wt-parser --objective "Fix the parser" --output ../contracts/parser.json`. It records the current commit and hashes of the Git configuration, `info/exclude` and hooks. Store it outside the worker's checkout; a contract inside the checkout it governs is itself a violation.
3. **Rules.** Edit `allowed_paths` (empty allows nothing), `forbidden_paths`, `shared_files` and `owned_shared_files`, `deliverables`, `verification` and `completion_criteria`. Path rules are in the [CLI reference](../reference/cli.md#contract-format).
4. **Work.** Hand the worker the contract and the `nexo-task-contract` skill.
5. **Scope.** `nexo project scope ../contracts/parser.json --path ../wt-parser --json`. Exit code 1 lists every violation with its reason.
6. **Review.** `nexo project review-context ../contracts/parser.json --path ../wt-parser --json > review.json` bundles the contract, the scope result and the context pack. Give it to a reviewer with the `nexo-review` skill, ideally a different person or a model from another provider.
7. **Merge and record.** Merge with Git as usual. Record lasting decisions and a wrap-up:

```console
$ nexo project decision --title "Keep the CLI dependency-free" --context "The demo must run anywhere." --decision "Use only the standard library."
{
  "audience": "private",
  "path": "20-Projects/demo/DECISIONS.md",
  "project": "demo",
  "transaction": "bdafe5298a904a6e8fc3929180d295df"
}
$ nexo project wrapup Notes --task "Greeting option" --objective "Add a greeting option" \
    --completed "app.py prints the given name" --tests "python -m unittest" --results "All tests pass" \
    --decisions "Standard library only" --open-issues "None" --risks "None" \
    --lessons "Scope checks catch stray edits" --integration-updates "None" \
    --files src/app.py --next-action "Open a pull request"
{
  "path": "90-Archive/Task Wrap-ups/20261217T212703Z-greeting-option.md"
}
```

Decisions go to the project's private notebook, in the vault; with `--public`, to `docs/decisions/` in the repository. Wrap-ups go to `90-Archive/Task Wrap-ups/` in the vault. None of them overwrites what exists.

Prompts, context packs of a workspace and worker briefs carry the same rule: a worker writes the documentation for users and contributors, and reports the rest instead of leaving it in a file of the repository.

## What scope checks catch

`scope` is a check on an agent that may go out of bounds: a stray edit, a file it should not have touched, a configuration it changed. **It is not a wall against somebody who attacks Git**: see [a worker you do not trust](#a-worker-you-do-not-trust).

`scope` compares the checkout with the contract's base commit and collects changes from commits, the index, the working tree and untracked files, edits hidden with index flags or a forged index, and ignored files under forbidden paths. It also flags `.gitignore`, `.gitattributes` and `.gitmodules` changes not declared in `allowed_metadata`, symlinks leaving the repository, replace refs and grafts, and embedded repositories, bare ones included. A merge or rebase that is not finished is a violation (`unfinished_operation`). It looks inside submodules the same way: the contract's rules apply to the files in them (`vendor/lib/x.py`), those of the commits that the repository records for them included, and a commit that is not on this computer is a violation (`submodule_commit_not_here`). A folder it cannot read, or a damaged repository, is an error, never a pass. `--path` must be the root of the worker's checkout.

It compares from a temporary Git folder of its own, with none of the repository's hooks, filters or monitors, so nothing the worker wrote runs during the check. Filters in your global Git configuration (Git LFS as it is normally installed) still apply. One configured only in the repository, such as `nbstripout --install`, does not: what it would clean counts as a change.

It looks at the repository itself, the content of the Git objects it is about to compare, the Git configuration and the files it names, `info/exclude`, `info/attributes`, `shallow` and hooks, links among them included, and those of its submodules, **first**. A repository that the base did not have counts here too. If they are not the ones the contract recorded, it stops there and says so, without comparing files: that configuration decides what a comparison shows, and can name programs that Git runs. Look at what changed, restore it or declare it in `allowed_git_metadata`, and check again. Two caches of Git that can say something else than the commits stop it too: an index whose folders do not match its files (`index_does_not_match_its_files`; `git read-tree HEAD` writes a new one) and a commit graph (`commit_graph_does_not_match`; `git commit-graph write --reachable` does). What a branch follows (`git push -u`, `git worktree add` with a remote branch) does not count when it is a remote that was already configured. A new remote, `git config` and `git submodule update --init` do: run them before you create the contract. Git fetches nothing while it compares, so a partial clone that lacks the base is an error.

What it does not see:

- **A shared `.git` prepared for later.** Forged objects in commits older than the base, two copies of one object, a half-done merge or another configuration planted in *another* worktree, `rr-cache`, or a branch set to follow a different one, which `git pull` would then bring.
- **What the attributes of the base undo.** With `ident` or `text` in `.gitattributes`, Git takes a file as unchanged when only the text of `$Id$` or its line ends differ. That cannot reach a commit, but it is on the disk.
- **Other branches and stashes.** Worktrees share them: a worker can move a branch or leave work in a stash. Merge the `commit` that the report names, not whatever the branch says later.
- **Ignored files.** What a `.gitignore` of the base already ignored is not listed, unless a forbidden path or `check_ignored_paths` names it.
- **A folder called `.git` that is not a repository.** Git does not list what is in it, and it cannot reach a commit.
- **Your own global ignore file.** An untracked file that your `core.excludesFile` ignores is not listed, as in `git status`. It cannot reach a commit unnoticed, but it is there.
- **Your own global filters.** A `clean` filter in your personal Git configuration, applied by your global attributes file, can make an edit look unchanged before it is committed. Nobody but you should be able to write there; a worker with access to your home folder can.
- **What the code does.** A change inside the allowed paths can still be wrong or hostile. Read the diff before you merge, and before you run its build or its tests.

It inspects one checkout at the moment it runs. Run it again right before merging.

### A worker you do not trust

Worktrees share one `.git`, the worker can write in it, and there is always one more file there that your next command obeys. Bring its commit into a clean clone, look at the changes there, and merge and push from that clone, not from the shared repository:

```bash
git clone --no-local <your repository> review
cd review
git fetch <worker checkout> <commit>
git diff --stat <base_revision> <commit>
```

`--no-local` matters: without it Git copies the objects as they are; with it, Git works out the name of each one again and refuses a forged one. Take the base from your contract. Better still, clone from the server, if the base is there.

## Agents and the vault

- Agents should create notes with `nexo vault note` (standard vaults) or write Markdown directly following the vault's `AGENTS.md`.
- Before broad changes, `nexo vault audit --json`; after them, `nexo vault index` on standard vaults.
- For personal operations (search, imports, backups), expose them as [extension](extensions.md) commands so agents call a stable `nexo run <command>` instead of improvising.
