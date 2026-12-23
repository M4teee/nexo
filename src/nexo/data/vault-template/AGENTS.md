<!-- nexo:begin managed -->
# Nexo vault instructions

- Treat this vault as user data. Never delete or rewrite a note unless asked.
- Capture quickly in `10-Inbox/`; organize later.
- `30-Knowledge/` stores synthesized, reusable understanding. `40-References/` stores source records and traceability.
- The degree, the study calendar and the project workspace are JSON files that Nexo computes and validates (their folders are the `degree`, `calendar` and `work` keys of `.nexo/config.toml`). Change them only with `nexo degree`, `nexo calendar` and `nexo work`: run the command, show the user the preview, and repeat it with `--yes` once they agree. Never edit those files by hand, and never invent a grade, a date or a requirement.
- Run `nexo vault audit <vault>` before broad changes. Generated indexes can be rebuilt with `nexo vault index <vault>`.
- Product updates never replace edited files: they write `<name>.nexo-new` beside them. Merge what you want, then run `nexo vault resolve <vault> <file>`.
<!-- nexo:end managed -->

## Local instructions

Add vault-specific conventions below the managed section.
