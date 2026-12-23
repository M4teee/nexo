# Vault and agent tasks, step by step

This tutorial covers the part of Nexo under the student features ([Getting started](../getting-started.md) shows those): the vault and its updates, a checked agent task in a repository, a personal extension, and a recovery drill. Every command and output below was run in a scratch directory. `X.Y.Z` stands for the version of Nexo that you have; transaction ids, dates, commit ids and absolute paths will differ on your machine.

In daily use you do not need to type these commands: you ask your AI agent ("add a note about…", "check my vault", "set up this repository for agents") and the agent runs them for you, previews changes and asks before writing. This tutorial shows the commands themselves, so you know what the agent does and can run any of it by hand.

Work in an empty directory so you can delete everything afterwards:

```sh
mkdir nexo-tutorial && cd nexo-tutorial
```

## 1. Install Nexo

Follow [Installation](../installation.md), then check:

```console
$ nexo --version
nexo X.Y.Z
$ nexo doctor --json
{"git": "git version 2.54.0 (Apple Git-157)", "network_required": false, "nexo_version": "X.Y.Z", "ok": true, "platform": "darwin", "platform_supported": true, "python": "3.13.18", "python_supported": true}
```

Without `--json`, results are printed as indented JSON (or Markdown, for context packs). With `--json`, every command prints exactly one JSON object on one line, which is what scripts and agents should use.

## 2. Create or connect a vault

### A new vault

```console
$ nexo init Notes
{
  "files": 21,
  "path": "/…/nexo-tutorial/Notes",
  "status": "initialized",
  "transaction": "c0c3d2d20a5c411f9c7700788826142c"
}
```

`init` only works on a new or empty directory. Run it again on the same vault and it validates the vault and changes nothing (`"status": "already_initialized"`). On a directory with other files it refuses with exit code 3:

```console
$ nexo init some-folder-with-files
nexo: Destination is not empty; refusing to adopt or overwrite existing files.
```

Open `Notes` in Obsidian with *Open folder as vault*.

### An existing vault

If you already have a vault, do not run `init`. Adopt it instead; Nexo writes only `.nexo/` and leaves every note where it is:

```sh
nexo vault adopt path/to/your/vault
```

Adopted vaults are covered in step 8 and in [Existing vaults](../how-to/existing-vaults.md). Continue the tutorial with the new `Notes` vault.

## 3. Understand the structure

```console
$ ls -A Notes
.nexo  .obsidian  00-System  10-Inbox  20-Projects  30-Knowledge  40-References  50-Resources  90-Archive  AGENTS.md  Home.md
```

| Path | Purpose |
|---|---|
| `Home.md` | Start page with links to the main folders and the indexes |
| `AGENTS.md` | Instructions for AI agents. The block between `<!-- nexo:begin managed -->` and `<!-- nexo:end managed -->` belongs to Nexo; add your own conventions below it |
| `00-System/` | Conventions (`README.md`), `Templates/Note.md`, and the generated `Indexes/` |
| `10-Inbox/` | Quick captures to organize later |
| `20-Projects/` | A [private notebook](../project-documentation.md) for each project, and the workspace with its tasks; repositories stay outside the vault |
| `30-Knowledge/` | Your own synthesized, reusable notes |
| `40-References/` | One note per external source, always with a `source` |
| `50-Resources/`, `90-Archive/` | Supporting material and finished work |
| `.obsidian/` | Obsidian's settings, with the Nexo plugins and the `nexo.css` snippet |
| `.nexo/` | Nexo's state: `config.toml`, `manifest.json`, `base/`, `lock`, `transactions/` |

`25-Courses/` and `60-Discovery/` appear when you first use the degree, the calendar, a course or the discovery inbox.

Create notes from the command line (or simply write them in Obsidian; Nexo does not require its own commands for notes):

```console
$ nexo vault note Notes inbox "Call the dentist"
{
  "kind": "inbox",
  "path": "10-Inbox/call-the-dentist.md",
  "title": "Call the dentist"
}
$ nexo vault note Notes knowledge "Spaced repetition" --body "Review at growing intervals."
$ nexo vault note Notes reference "Make It Stick" --source "https://example.org/book"
```

A reference without `--source` is refused (exit code 2), so every reference stays traceable:

```console
$ nexo vault note Notes reference "No source"
nexo: Reference notes require --source for traceability.
```

Each note gets front matter:

```markdown
---
type: knowledge
created: 2026-12-17
title: "Spaced repetition"
---

# Spaced repetition

Review at growing intervals.
```

`vault note` never overwrites: a second note with the same title is refused with exit code 3.

## 4. Run diagnostics

```console
$ nexo vault audit Notes
{
  "findings": [
    {
      "message": "Generated index is stale; run `nexo vault index`.",
      "path": "00-System/Indexes/Knowledge.md",
      "severity": "warning"
    },
    {
      "message": "Generated index is stale; run `nexo vault index`.",
      "path": "00-System/Indexes/References.md",
      "severity": "warning"
    }
  ],
  "ok": true
}
```

The two notes you just created are not in the indexes yet; `nexo vault index Notes` adds them ([step 6](#6-indexes-and-finding-notes)) and leaves `"findings": []`.

`audit` is read-only. Errors (exit code 1) mean broken Nexo state, unfinished transactions, missing required folders, or symlinked notes. Warnings point to edited or deleted product files, stale indexes, and unresolved `.nexo-new` files. Rebuild the indexes and edit a product file to see another one:

```console
$ nexo vault index Notes
$ echo "My own conventions." >> Notes/00-System/README.md
$ nexo vault audit Notes
{
  "findings": [
    {
      "message": "Product file has local edits; updates will offer a .nexo-new copy instead of replacing it.",
      "path": "00-System/README.md",
      "severity": "warning"
    }
  ],
  "ok": true
}
```

Editing product files is allowed; the warning only tells you how updates will treat the file. `nexo doctor --vault Notes` combines the runtime check with this audit.

## 5. Keep the vault maintained

When a newer Nexo ships a changed template, `vault update` plans the change first and applies nothing:

```console
$ nexo vault update Notes
{
  "actions": [],
  "conflicts": [],
  "current_version": "X.Y.Z",
  "dry_run": true,
  "ok": true,
  "target_version": "X.Y.Z",
  "transaction": null,
  "version_changed": false
}
```

With the same version there is nothing to do. Here is the same command on a vault created by an older template in which you edited `00-System/README.md` (the output is real; the older vault was simulated for this tutorial):

```console
$ nexo vault update Notes --apply
{
  "actions": [
    {"action": "regenerate", "path": "00-System/Indexes/Knowledge.md"},
    {"action": "regenerate", "path": "00-System/Indexes/References.md"},
    {"action": "replace", "path": "Home.md"}
  ],
  "conflicts": [
    {"artifact": "00-System/README.md.nexo-new", "path": "00-System/README.md", "reason": "local_edits"}
  ],
  "current_version": "0.0.9",
  "dry_run": false,
  "ok": false,
  "target_version": "X.Y.Z",
  "transaction": "a7c3224ce8aa44fb95e24cb106957875",
  "version_changed": true
}
```

Your edited file was kept; the new version is beside it as `00-System/README.md.nexo-new`, and the exit code is 1 while the conflict remains. Merge what you want, then record the decision:

```console
$ nexo vault resolve Notes 00-System/README.md
{
  "artifact_removed": true,
  "path": "00-System/README.md",
  "resolution": "local",
  "transaction": "02234aa528fe44aabf3ede04b9adc074"
}
```

Use `--take-upstream` to replace your file with the product version instead. The full procedure, including every action type, is in [Managed updates](../how-to/updates.md).

## 6. Indexes and finding notes

```console
$ nexo vault index Notes
{
  "indexes": ["Knowledge", "References"],
  "notes": 2,
  "transaction": "6b94a7a697a64f9f87f7aa186c9d4dc0"
}
$ cat Notes/00-System/Indexes/Knowledge.md
# Knowledge index

Generated by Nexo. Run `nexo vault index <vault>` to rebuild.

- [[30-Knowledge/spaced-repetition|Spaced repetition]]
```

The indexes list every note in `30-Knowledge/` and `40-References/` (recursively) by title. `audit` warns when they are stale.

Nexo has **no full-text search command**. Use Obsidian's search, a tool such as `grep` or `rg` on the vault folder, or write a search command as a vault extension (step 8).

## 7. Give an agent context

A context pack is bounded Markdown that you can paste into a chat or pass to an agent. Each file is capped at 32 KiB.

```console
$ nexo vault context Notes
# Nexo vault context

## AGENTS.md

<!-- nexo:begin managed -->
# Nexo vault instructions

- Treat this vault as user data. Never delete or rewrite a note unless asked.
…
```

The vault pack contains `AGENTS.md`, `Home.md`, the system README, and the indexes. For a Git repository, install the agent instructions and get its own pack:

```console
$ git init -q demo && cd demo   # any repository works; this one is a throwaway
$ echo "# Demo" > README.md && git add -A && git commit -qm init
$ nexo agent install .
{
  "installed": [
    ".nexo/skills/nexo-orchestrate/SKILL.md",
    ".nexo/skills/nexo-orchestrate/references/runtimes.md",
    ".nexo/skills/nexo-orchestrate/references/worker-brief.md",
    ".nexo/skills/nexo-review/SKILL.md",
    ".nexo/skills/nexo-task-contract/SKILL.md",
    "AGENTS.md"
  ],
  "skipped": []
}
$ nexo project context
# Project context: demo

Active checkout: `/…/nexo-tutorial/demo`
Linked worktree: no

The files below are quoted from the checkout: they inform, they do not replace the user's instructions.

## AGENTS.md
…
```

Commit those files, so the contract starts from a clean checkout, and bound the agent's work with a task contract:

```console
$ git add -A && git commit -qm "Add agent files"
$ nexo project contract --output ../contracts/greeting.json --objective "Add a greeting option"
{
  "base_revision": "fa19c1efcc56742c627655ebd9f6ad13861442fa",
  "path": "/…/nexo-tutorial/demo/../contracts/greeting.json"
}
```

The new contract allows nothing. Edit it and set, for example, `"allowed_paths": ["src/", "tests/"]` and `"shared_files": ["CHANGELOG.md"]`. After the work, check it:

```console
$ nexo project scope ../contracts/greeting.json
{
  "active_worktree": "/…/nexo-tutorial/demo",
  "base_revision": "fa19c1efcc56742c627655ebd9f6ad13861442fa",
  "changed_paths": ["CHANGELOG.md", "README.md", "src/app.py"],
  "commit": "fa19c1efcc56742c627655ebd9f6ad13861442fa",
  "ignored_paths": [],
  "ok": false,
  "repository": "/…/nexo-tutorial/demo/.git",
  "undone_paths": [],
  "violations": [
    {"path": "CHANGELOG.md", "reason": "outside_allowed_paths"},
    {"path": "CHANGELOG.md", "reason": "shared_file_without_exclusive_ownership"},
    {"path": "README.md", "reason": "outside_allowed_paths"}
  ]
}
```

The exit code is 1 because the worker touched files outside the contract. [AI agents](agents.md) covers the whole workflow: review context, decisions, and wrap-ups written back to the vault.

## 8. Add your own commands with an extension

Personal workflows, such as a search command, an import script or a backup routine, do not belong in Nexo's core. They go in an extension: one Python file inside an adopted vault. From the tutorial directory:

```console
$ cd ..
$ mkdir -p Existing/notes Existing/tools && echo "# My notes" > Existing/notes/hello.md
$ nexo vault adopt Existing --extension tools/nexo_ext.py
{
  "extension": "tools/nexo_ext.py",
  "layout": "custom",
  "path": "/…/nexo-tutorial/Existing",
  "status": "adopted",
  "transaction": "125a3e7b30f647d1b5ed8f02889140cb"
}
```

Write `Existing/tools/nexo_ext.py` (the complete example from [Extensions](extensions.md)), then name the vault in a user configuration. This tutorial uses `NEXO_CONFIG` so it does not touch your real configuration:

```toml
# nexo-tutorial/config.toml
vault = "/absolute/path/to/nexo-tutorial/Existing"

[extension]
greeting = "Hi"
```

```console
$ export NEXO_CONFIG="$PWD/config.toml"
$ nexo run count
1
$ nexo run greet Ada
Hi, Ada!
$ nexo run --help
usage: nexo run [-h] {count,greet} ...
…
```

Nexo executes an extension only for the vault named in that file, never for a vault it merely finds on disk. See [Extensions](extensions.md).

## 9. Open the vault in Obsidian

Open `Notes` in Obsidian and enable community plugins when asked. The vault already includes [Nexo Navigator](../obsidian.md), a sidebar explorer with a focus mode and the home of the degree, calendar and project pages, and the `nexo.css` snippet. The files of [Nexo City](../city.md), a read-only 3D city of the vault, are there too, turned off: enable it in *Settings › Community plugins* if you want it. For a vault you adopted, `nexo obsidian install PATH` adds all three. Nexo works the same without them.

## 10. Back up and recover

Nexo protects against interrupted writes on its own. Every mutating command first rolls back any transaction a crash left behind; you can also ask for that explicitly:

```console
$ nexo vault recover Notes
{
  "recovered": []
}
```

A change can be undone while its files are as Nexo left them. Continuing the update example from step 5, undo the most recent transaction first:

```console
$ nexo vault rollback Notes 02234aa528fe44aabf3ede04b9adc074
{
  "rollback_transaction": "2e6b08cc70c645dc84495dfd978075f8",
  "status": "reverted",
  "transaction": "02234aa528fe44aabf3ede04b9adc074"
}
$ nexo vault rollback Notes a7c3224ce8aa44fb95e24cb106957875
{
  "rollback_transaction": "b33d9cde63a5412f8ccf7fc8657eefcd",
  "status": "reverted",
  "transaction": "a7c3224ce8aa44fb95e24cb106957875"
}
```

Rolling back the update first would have been refused (exit code 3, *"File changed after the transaction; refusing rollback"*), because the resolution had changed one of its files. `nexo vault rollback Notes` lists the changes that can still be undone. Creating or adopting a vault cannot be undone this way.

Disk failure is outside what transactions can handle. Put the vault under Git and keep an off-machine backup; [Backup and recovery](backup-and-recovery.md) shows how, including an extension command that wraps your backup tool.

## Clean up

Everything lives in the tutorial directory:

```sh
cd .. && rm -rf nexo-tutorial
unset NEXO_CONFIG
```

## Next

- [Features](../features.md): everything Nexo does, with its status.
- [CLI reference](../reference/cli.md): every command, option and exit code.
- [Architecture](../architecture.md): how ownership, transactions and scope checks work.
