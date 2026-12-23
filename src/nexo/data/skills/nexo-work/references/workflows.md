# Workflows, gates and evidence

## Templates (`nexo work templates`)

| Id | For | Stages |
|---|---|---|
| quick | small, low-risk changes | investigate → implement → test → review → close |
| bugfix | bugs | reproduce → diagnose → fix → verify → review (medium/high risk) → close |
| feature | features | discovery → requirements → architecture (standard/rigorous) → plan → implementation → integration (large) → verification → review → acceptance → closure |
| secure-feature | high risk, security | research → requirements → threat-model → architecture → implementation → security-testing → independent review → acceptance |
| refactor | behaviour-preserving changes | baseline → plan → refactor → regression → review |
| research | technology decisions | question → investigate → recommend → decide |
| migration | data or schema | plan → implement → rehearse → apply (approval) → verify |
| docs | documentation | audit → write → review |
| onboarding | an existing repository | analyse → baseline (optional) → questions (optional) |
| release | releases | verify → notes → approve (Nexo never publishes) |
| coursework | a delivery of a course project | design → plan → implementation → testing → security (flag `security`) → review → documentation → delivery |
| writing | papers and reports | outline → research → draft → review → submit |

`nexo work recommend` suggests one. Stages with `when` are skipped when the run's rigor, risk, size or flags do not match. `feature`, `secure-feature` and `coursework` need a complete [kickoff](kickoff.md) (`kickoff = true` in the template). Save your own version with `template.save` (a new id; `base` keeps where it came from).

## Stage contracts and gates

`nexo work get <W> --project <id> --json` shows the current stage (`stage`), its gate (`gate.missing`, `gate.satisfied`, `gate.approval`) and missing inputs (`needs_missing`). A stage completes when:

- every kind in `needs` exists in the project (not rejected);
- every kind in `produces` has an artifact linked to the run (`"run": "W-n"`) or passed as `outputs`; `prompt` means an approved prompt linked to the run;
- every kind in `evidence` has a newest decisive record linked to the run that passed — automated kinds (test, build, lint, typecheck, scope, security, performance) only when Nexo ran them;
- `tasks`: `planned` (the run has tasks), `implemented` (all at review or later), `done` (all done);
- `coverage`: `planned` (every requirement of the delivery has a task), `accepted` (all those tasks are done);
- and, when `approval` is set or an action is in the project's approval list, the user approved it.

Otherwise `run.complete` answers `gate_unmet` with what is missing and the stage stays active. That is not a failure.

## Loops and recovery

`run.fail` sends the run back to the stage's `on_fail` (always an earlier stage), reopening it and every stage after it, with all attempts kept. After `max_iterations` returns the run waits for the user (`waiting_input`); `run.retry` with `"by": "user"` tries once more. A run refuses to start more than 60 stage attempts in total. Without `on_fail` a failed stage fails the run; fix the cause and `run.retry`. `run.rerun <stage>` reopens a finished stage and those after it without touching earlier ones. Every state is written after each transition, so an interrupted session resumes where the files say.

## Roles and delegation

Roles (`nexo work roles`) are responsibility profiles mapped to orchestration categories; they are not agents. `nexo work assign` asks `nexo orchestrate route` who should do the work under the user's profile and writes the brief; it records the assignment with `--yes` and never starts anything. The runtime that starts workers is Orca (`worker-start` with the arguments returned), the agent's own subagents, or the user. Writing workers get owned paths, a task contract, their own worktree, and a scope check before acceptance.

## Evidence

`nexo work evidence run --project <id> --task <T> --kind test --yes -- python -m unittest` runs without a shell in the repository (or `--cwd` inside it), with a timeout; exit code 0 is `passed`, anything else `failed`, a command that cannot start is `not_run`. The last 4 000 characters of output are kept, with secrets redacted. `nexo work evidence scope --task <T> --contract <file> --path <worker checkout> --yes` records the contract scope check. A pass counts only if the command is one of the project's agreed `check_commands` for that kind (the preview says `"agreed": false` otherwise), run in the folder it was agreed for (`cd <folder> && <command>` for one below the root). Outside a Git repository a pass cannot be tied to the code: the result carries a warning, tell the user. Before trusting a check, ask whether it could have failed:

- **A fix**: run its test on the code without the fix first and see it fail for the expected reason. In the `bugfix` template this is the `reproduce` stage.
- **An empty result**: 0 tests collected, everything skipped, an empty report or a metric without samples means "not checked". Record it as such.
- **A pipe**: `tests | tail` ends with the exit code of `tail`. Give `evidence run` the command alone; it already keeps the end of the output.
- **A threshold**: decide the number before measuring, and do not lower it to pass.

Reported evidence (`evidence.add`) is kept as a claim for automated kinds. A manual check or a review verifies a task only when it is the user's (`"by": "user"`, after they said so). A review by an agent leaves the task `reviewed`, enough only with `light` rigor: report it as "reviewed by an agent", never as verified. Do not edit files while a check runs: that pass does not count. Neither does one whose command leaves new files that Git does not ignore (a report, a build): agree with the user to ignore them or to write them elsewhere. Each agreed command decides with its latest result; `not_run` in the task's verification names the ones never run for it: run them if the task can affect them.
