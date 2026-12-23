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
   | `keep_settings` | A file where Obsidian keeps your own choices (which plugins and theme are on); an update never replaces it. |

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

4. To undo an update or a resolution, [roll it back](#undo-a-change).

If a file changes while Nexo plans or applies an update, the update stops with exit code 3 and nothing is overwritten; run it again. On Windows, if another program holds a file open, Nexo retries for a few seconds, then stops and rolls back; close the program and repeat (or run `nexo vault recover Notes` if the rollback itself was blocked).

If a Nexo process is interrupted, the next Nexo command rolls the interrupted transaction back; `nexo vault recover Notes` does only that. Recovery exits with code 4 and changes nothing more when it cannot prove that a file is its own:

- *"A concurrent replacement was preserved"*: another program replaced a file Nexo had just written. The previous version is back in place and the other program's version is in `.nexo/transactions/<id>/restore/<slot>/displaced`. Copy what you need from it, then run `nexo vault recover Notes --accept-conflicts`: it closes the interrupted change and deletes nothing.

Run `nexo vault audit Notes` afterwards.

## Undo a change

Updates, resolutions, rebuilt indexes and every change to the calendar, the degree, your projects or the discovery inbox can be undone while their files are as Nexo left them. Without an id, the command only lists them, newest first, with what each one changed (`exams mid date: 2027-04-02 → 2027-04-09`):

```sh
nexo vault rollback Notes                   # what can be undone
nexo vault rollback Notes <transaction-id>  # undo one
```

Undo the newest change of a file first: an older one is refused (exit code 3) because its files changed since. Nexo keeps the copies of the ten newest updates and resolutions, and of the ten newest changes of the other kinds together; undoing one does not use up a place.

One request can be more than one change: "I can't study tonight" records the exception and then accepts a new plan. To undo it whole, undo both, the newest first. `init`, `adopt`, `migrate` and `obsidian install` cannot be undone this way.

## State format

If a release changes Nexo's own state format, `nexo vault migrate Notes` shows the plan and `--apply` performs it.

Keep your usual backups: transactions protect against interrupted writes, not against disk loss.
