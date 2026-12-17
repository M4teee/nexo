---
name: nexo-wrapup
description: Persist the useful outcome of a significant task without overwriting shared project state.
---

# Wrap up a task

Record the objective, completed work, files changed, tests run with their actual results, decisions, open issues, risks, reusable lessons, the next action, and required integration updates. Include only information that will help future work. Do not claim tests that were not run.

With a Nexo vault, store it with `nexo project wrapup <vault> --task ... --objective ... --completed ... --tests ... --results ... --decisions ... --open-issues ... --risks ... --lessons ... --next-action ... --integration-updates ...` (list options are repeatable). Without a vault, return the same sections in your final report.

Only the coordinator updates shared status files, after reviewing and accepting worker results.
