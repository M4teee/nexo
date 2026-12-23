# Projects and task contracts

Nexo helps when several people or agents work on one Git repository in parallel worktrees: each task gets a contract, and before merging you check that the worker stayed inside it.

Your agent can run all of this for you: ask it to bound a task (skill `nexo-task-contract`), to check the result before merging, or to review it (`nexo-review`). The commands below are what it runs.

## Profile (optional)

```sh
nexo project init --name "My project"     # creates .nexo-project.toml; commit it
nexo project check --json
nexo project context --base main          # context pack for an agent
```

Worktrees read the profile from their own checkout, or from the main checkout if they do not have one.

If your vault has a [project workspace](../work.md), `init` also registers the project there and creates its private notebook, without writing any of that in the repository; `--no-notebook` leaves it out. The profile can say which documents are public, and `nexo project docs check` compares ([public and private documents](../project-documentation.md)).

## Contract workflow

1. Create the worker's worktree, then a contract for its starting commit. Store contracts where the worker cannot edit them, outside its checkout:

   ```sh
   git worktree add ../wt-parser -b parser
   nexo project contract --path ../wt-parser --objective "Fix the parser" --output ../contracts/parser.json
   ```

2. Edit the contract: `allowed_paths` starts empty, which allows nothing. Add the paths the task may change, forbidden paths, shared files with their single owner, deliverables, verification commands, and completion criteria. The [CLI reference](../reference/cli.md#contract-format) describes the format and path rules.

3. Give the worker the contract text and the `nexo-task-contract` skill (`nexo agent install .` installs the skills).

4. Before merging:

   ```sh
   nexo project scope ../contracts/parser.json --path ../wt-parser --json
   nexo project review-context ../contracts/parser.json --path ../wt-parser --json > review.json
   ```

   Create the contract on a clean checkout: files left uncommitted before the work started would count as the worker's, and `nexo project contract` warns about them.

   `scope` reports every path changed since the base commit, whether committed, staged, unstaged, or untracked, and ignored files under forbidden paths. A file that one commit changed and a later one restored counts too (`undone_paths`), because merging brings both commits. `src/*.py` allows files only, not a folder with such a name, and forbidden paths ignore letter case. It flags paths outside the contract and changes that alter how Git behaves: `.gitignore`/`.gitattributes`/`.gitmodules` at any depth, Git config, `info/exclude`, hooks, symlinks leaving the repository, and embedded repositories. Exit code `1` means at least one violation.

5. Hand `review.json` to a reviewer, ideally another person or a model from a different provider, together with the `nexo-review` skill. Merge only after both checks pass.

## Decisions and wrap-ups

```sh
nexo project decision --title "Use SQLite" --context "Need local storage" --decision "SQLite via stdlib"
nexo project wrapup Notes --task "Fix parser" --objective "…" --completed "…" --tests "…" --results "…" \
  --decisions "…" --open-issues "…" --risks "…" --lessons "…" --next-action "…" --integration-updates "…"
```

A decision goes to `DECISIONS.md` of the project's private notebook. With `--public` it is a file in `docs/decisions/` of the active checkout, for a decision that contributors must know. Wrap-ups go to the vault. None of them overwrites what exists.
