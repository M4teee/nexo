# Security

## Supported versions

Only the latest release receives fixes while Nexo is in alpha (0.x).

## Reporting a vulnerability

Report vulnerabilities privately with the **Report a vulnerability** button on the repository's Security tab, not in a public issue. Include the Nexo version, platform, and steps to reproduce with synthetic data. Do not send real notes or credentials.

## Threat model

Nexo runs locally, makes no network requests, and has no runtime dependencies. It assumes the person running it owns the vault and the repositories it is pointed at. It defends against:

- **Losing user data during writes.** Multi-file vault changes run under an exclusive lock with a durable journal, before-images, and rollback. Notes, decisions, wrap-ups, contracts, and agent files are created only if absent; Nexo never overwrites a file it does not manage. Recovery refuses to overwrite a file another program changed and keeps both versions.
- **Path tricks in inputs.** Vault paths are validated relative paths; symlinks inside product-managed paths are refused; template ZIP extraction rejects traversal, absolute and Windows-reserved names, duplicates, symlinks, special files, and oversized content, and validates the result before publishing it.
- **Command injection through Git.** Git runs without a shell, revisions are resolved with `--end-of-options`, and options starting with `-` are rejected.
- **Workers escaping a task contract.** `nexo project scope` checks every changed path (committed, staged, unstaged, untracked, hidden by index flags, and selected ignored paths), Git configuration, `info/exclude`, hooks, replace refs and grafts, symlinks, and embedded repositories, and refuses contracts stored inside the checkout it inspects. It inspects one checkout at the moment it runs; re-run it right before merging.

- **Running untrusted vault code.** `nexo run` executes a vault extension only for the vault named in the user's own configuration file, and only from a regular file inside it. Other Nexo commands never execute vault content. An extension runs with the user's full permissions; review it as you would any script.

It does not defend against a malicious local user with write access to the vault or repository, a compromised Python interpreter or Git binary, or data loss from failing disks. Keep backups.

## Privacy scanner

`nexo privacy scan` looks for likely credentials (private keys, GitHub, OpenAI-style, AWS, Slack, and Google tokens, credentials in URLs, credential assignments), sensitive file names and directories, `.env` files, personal absolute paths, symlinks, and machine metadata, including inside ZIP and tar archives with size limits. In a Git working tree it scans only files Git would publish. It reports a path and a rule name, never the matched value. It is a heuristic: it can miss secrets and report false positives, and it does not inspect Git history. Review diffs and history before publishing.
