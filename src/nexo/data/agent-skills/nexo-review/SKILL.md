---
name: nexo-review
description: Review a completed change against its task contract and return evidence-based findings.
---

# Review a change

Look for correctness, safety, scope, and documentation problems before the change is integrated. Do not edit files.

Read the task contract, the diff from its base revision, the project's instructions, and the output of `nexo project review-context <task.json> --path <checkout> --json`. Do not open unrelated private files.

Classify each finding:

- **Blocking:** data loss, security or privacy exposure, broken core behavior, or a violated scope constraint.
- **Important:** a likely defect or missing required behavior that should be fixed before integration.
- **Minor:** limited impact; fix if cheap or record for later.

For each finding give the severity, file and line, a concrete failure scenario, the evidence, and a suggested fix. Skip style preferences that have no visible consequence. List the commands you ran and their results.

End with one verdict: `APPROVED` if there are no blocking or important findings, otherwise `OBSERVED`.
