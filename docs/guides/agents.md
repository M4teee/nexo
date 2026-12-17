# Working with AI agents

Nexo is provider-independent. It never calls an AI service; instead it gives any agent (a coding assistant, a chat model, a CI job) the same deterministic commands, instructions and checks you use yourself. Everything here also works with no agent at all.

## What Nexo provides

| Piece | Where | Purpose |
|---|---|---|
| Vault `AGENTS.md` | vault root (template) | How to treat the vault: capture in the inbox, never rewrite notes unasked, run `audit` before broad changes, resolve `.nexo-new` files |
| Project `AGENTS.md` | created by `nexo agent install` if absent | Project conventions: contracts for significant work, verification, review, wrap-ups |
| Skills | `.nexo/skills/<name>/SKILL.md` | Step-by-step procedures any agent can follow |
| Context packs | `nexo vault context`, `nexo project context` | Bounded Markdown to hand to an agent instead of letting it read everything |
| JSON output | `--json` on every command | One JSON object per call, stable exit codes |

### The three skills

| Skill | What it asks the agent to do |
|---|---|
| `nexo-task-contract` | Create a contract outside the worker's checkout, fill in allowed and forbidden paths, shared-file owners, deliverables, verification and completion criteria; check scope before integrating |
| `nexo-review` | Review a finished change against its contract without editing files; classify findings as blocking, important or minor, with evidence; end with `APPROVED` or `OBSERVED` |
| `nexo-wrapup` | Record objective, work, files, tests with real results, decisions, risks, lessons and next action, with `nexo project wrapup` when a vault exists |

Install them into any repository:

```console
$ nexo agent install .
{
  "installed": [
    ".nexo/skills/nexo-review/SKILL.md",
    ".nexo/skills/nexo-task-contract/SKILL.md",
    ".nexo/skills/nexo-wrapup/SKILL.md",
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

Each file in a pack is capped at 32 KiB. For a web chat, paste the pack; for an agent with shell access, tell it to run the command itself.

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
  "active_root": "/…/demo",
  "path": "docs/decisions/2026-12-17-keep-the-cli-dependency-free.md"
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

Decisions go to `docs/decisions/` in the project; wrap-ups go to `90-Archive/Task Wrap-ups/` in the vault. Neither overwrites an existing file.

## What scope checks catch

`scope` compares the checkout with the contract's base commit and collects changes from commits, the index, the working tree and untracked files, plus files hidden with `--skip-worktree` or `--assume-unchanged` and ignored files under forbidden paths. It also flags `.gitignore`, `.gitattributes` and `.gitmodules` changes not declared in `allowed_metadata`, changed Git configuration, `info/exclude` or hooks, symlinks leaving the repository, replace refs and grafts, and embedded repositories.

It inspects one checkout at the moment it runs. Run it again right before merging.

## Agents and the vault

- Agents should create notes with `nexo vault note` (standard vaults) or write Markdown directly following the vault's `AGENTS.md`.
- Before broad changes, `nexo vault audit --json`; after them, `nexo vault index` on standard vaults.
- For personal operations (search, imports, backups), expose them as [extension](extensions.md) commands so agents call a stable `nexo run <command>` instead of improvising.
