# Managed updates

A newer Nexo release may ship a changed vault template. `nexo vault update` brings an existing vault up to date without touching anything you wrote.

Usually you just ask your agent to update the vault (or to update Nexo, which runs the installer and this update); it shows you the plan and any conflicts before applying. The steps below are what it runs.

1. Plan (read-only):

   ```sh
   nexo vault update Notes
   ```

   The plan lists `actions` and `conflicts`:

   | Action | Meaning |
   |---|---|
   | `replace` | Product file you have not edited; it is replaced. |
   | `merge_managed_block` | `AGENTS.md`: only the Nexo-managed block is replaced; your sections stay. |
   | `regenerate` | A generated index is rebuilt. |
   | `add` | New product file. |
   | `keep_deleted` | You deleted this product file; it stays deleted. |
   | `release` | The product no longer ships this file; it stays in your vault and Nexo stops managing it. |

   A conflict means you edited a file the product also changed (or a new product file's path is already taken).

2. Apply:

   ```sh
   nexo vault update Notes --apply
   ```

   The update runs as one transaction and reports its `transaction` id. For every conflict, your file is left as is and the product version is written beside it as `<name>.nexo-new`. The exit code is `1` while conflicts remain.

3. Resolve each conflict. Merge what you want from the `.nexo-new` copy into your file, then:

   ```sh
   nexo vault resolve Notes Home.md                  # keep my file
   nexo vault resolve Notes Home.md --take-upstream  # use the product version
   ```

   The `.nexo-new` copy is removed if you left it unmodified.

4. To undo an update or a resolution while its files are still unchanged:

   ```sh
   nexo vault rollback Notes <transaction-id>
   ```

If a file changes while Nexo plans or applies an update, the update stops with exit code 3 and nothing is overwritten; run it again.

If a Nexo process is interrupted, the next Nexo command rolls the interrupted transaction back; `nexo vault recover Notes` does only that. Recovery exits with code 4 and changes nothing more when it cannot prove that a file is its own:

- *"A concurrent replacement was preserved"*: another program replaced a file Nexo had just written. The previous version is back in place and the other program's version is in `.nexo/transactions/<id>/restore/<slot>/displaced`. Copy what you need from it, then delete `.nexo/transactions/<id>/`.
- *"Prepared transaction requires manual inspection"*: Nexo stopped (for example, the machine crashed) after recording a transaction but before changing any vault file. Delete `.nexo/transactions/<id>/`.

Run `nexo vault audit Notes` afterwards.

If a release changes Nexo's own state format, `nexo vault migrate Notes` shows the plan and `--apply` performs it.

Keep your usual backups: transactions protect against interrupted writes, not against disk loss.
