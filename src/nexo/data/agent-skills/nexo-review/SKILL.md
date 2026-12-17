---
name: nexo-review
description: Review a completed change against its task contract and return evidence-based findings.
---

# Review a change

## Objective

Find concrete correctness, safety, scope, and documentation failures before integration. Do not edit files.

## Scope

Read the task objective and contract, the active worktree diff from the declared base, relevant project instructions, and the review context from `nexo project review-context <task.json> --path <checkout> --json`. Do not inspect unrelated private files.

## Severity

- **Blocking:** data loss, security/privacy exposure, broken core behavior, or a violated hard scope constraint.
- **Important:** likely defect or missing required behavior that should be fixed before integration.
- **Minor:** limited impact; fix when inexpensive or record for later.

## Evidence and output

For each finding, give severity, file and line, a concrete failure scenario, evidence, and a suggested correction. Do not report style preferences without a user-visible consequence. Report commands actually run and their results.

## Verdict

End with exactly one verdict: `APPROVED` or `OBSERVED`. Use `OBSERVED` for any blocking or important finding. If there are no actionable findings, use `APPROVED`.
