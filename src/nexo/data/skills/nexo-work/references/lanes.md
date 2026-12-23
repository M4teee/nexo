# Lanes: branches and agents

`nexo work lanes --project <id> [--run <W>] --json` computes how the open tasks split into branches and agents. Use its answer instead of inventing a split; if the user wants another one, change the tasks (parents, owned paths, estimates) or the orchestration profile, not the answer.

## The rule: a lane per feature, not per phase

| Work | Where | Why |
|---|---|---|
| Kickoff, plan, prompts, design | lead: the user's chat, no branch | one shared context; the result is decisions in the workspace, not code |
| A feature **and its tests** | one lane: a worker in a child worktree | whoever wrote it already has the context to test it |
| Independent checks | a child of the feature's lane, only for high risk or rigorous runs | a second pair of eyes that did not write it is worth a second context there |
| Documentation | one lane at the end if it is big enough, otherwise the lead | it describes the integrated result |
| Security, integration, acceptance | lead | the policy never delegates them |
| Independent review | a read-only worker on the integrated result, when `review.independent` | it edits nothing, so it needs no branch to merge |

A branch per phase (prompts, planning, implementation, testing) makes every agent load the same context again and hand it over at each step, which costs more tokens than it saves. Running the tests is not a lane either: Nexo does it (`nexo work evidence run`).

Tasks below the profile's delegation size stay with the lead (`lead.tasks`, each with its `why`). Lanes whose owned paths overlap or are not declared run one after another; features that wait for each other share a lane.

## Running them

Work from a chat in the project's own repository, so Orca nests the lanes under it. From another workspace add `--repo path:<repository>` to the start command.

1. **Show the lanes** with the plan and get the user's approval once for all: lanes, order (`rounds`), who does each and what stays with you.
2. **Brief each lane of the round:** `nexo work assign <W> --lane <lane> --project <id> --yes --json` records the assignment and returns `brief`, with the text of the requirements, decisions, notes and rules the worker needs. Save it to a file outside the checkout, add only what is missing, and create the task contract with the lane's `paths` (`nexo project contract`).
3. **Start the round together** with each `start.command` (put the brief's path in it), then end your turn. A runtime other than Orca has `command: null`: use subagents, or ask the user to start it.
4. **When a lane reports:** record it (`assignment` `reported`), check the scope (`nexo work evidence scope`), read the diff, integrate it into your branch, run the tests through Nexo (the scope check alone does not verify the task) and mark the assignment `accepted`. Integrate one lane at a time in the order of `integration`. If `worker_commits` is not true, the lane left its changes uncommitted: apply its diff.
5. **Checks lanes** start after their feature reports, from its branch. Run `start.nest` afterwards so Orca shows it under the feature.
6. **Run `lanes` again** before the next round: finished tasks leave the layout.

Fixes for a lane go back to the same worker (it still has the context), not to a new one. Never merge into the main branch, push or delete worktrees without the user's approval.
