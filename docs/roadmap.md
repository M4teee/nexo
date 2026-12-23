# Roadmap and status

## Current status: 0.2.0 alpha

Everything listed as *Available* in [Features](features.md) is implemented and covered by the test suite, which CI runs on Linux and macOS with Python 3.11 to 3.15. The package is installed from a clone: it is not on PyPI. Each version is a [GitHub release](https://github.com/M4teee/nexo/releases).

Nexo is for students who keep their degree in Obsidian and work with an AI agent. A proposal that does not help that person goes in an optional package, in a vault extension, or nowhere.

## What stays compatible before 1.0

- **Your data.** Any 0.x version reads the vaults, plans, calendars and projects written by an earlier one. When a format has to change, the version that changes it converts the data (`nexo vault migrate` for the vault's state), and the changelog says so.
- **Commands and JSON output.** They can change in a minor version (0.2 to 0.3), never in a patch version. Changes that break a script are listed under *Changed* or *Removed* in the [changelog](../CHANGELOG.md).
- **Support.** Fixes go to the latest version only. One person maintains Nexo in their free time: expect an answer in days, not hours, and no guarantee. If the project stops, your data stays readable without it: Markdown notes and JSON files in your vault.

## What must be true for 1.0

1. A complete term of use by students other than the author, with their problems fixed.
2. The full installation, the pages and both plugins checked by hand in Obsidian on macOS and on a Linux desktop.
3. Published on PyPI and as a GitHub release, with an upgrade tested from the previous published version.
4. No change to data formats or commands for one minor version.

## Next

1. A trial term with the first students, and the fixes it asks for.
2. Publish `nexo-kit` on PyPI ([release steps](../CONTRIBUTING.md#releasing)).

No date is promised for either.

## Deliberately outside the core

These were considered and kept out of the package to keep it small and dependency-free. They can be built as [vault extensions](guides/extensions.md) or as separate tools:

| Topic | Why it is not in the core |
|---|---|
| Full-text or semantic search, RAG, embeddings | needs indexes or dependencies that depend on the vault and the machine |
| Backups and scheduling | depend on the user's tools and operating system |
| Launching and supervising AI workers | belongs to runtimes such as Orca or an agent's own subagents; Nexo ships the method and the policy ([orchestration](orchestration.md)) |
| Themes and other Obsidian plugins | belong in Obsidian. The exceptions are the two plugins the template ships, [Nexo Navigator](obsidian.md) and [Nexo City](city.md), and the `nexo.css` snippet |

## Not supported

- **Windows.** Crash recovery depends on POSIX operations (descriptor-relative access, `O_NOFOLLOW`, atomic rename, hard links, `flock`). Support could be reconsidered with native CI and a recovery design for Windows; there is no plan for it now.

## Proposing changes

Open an issue describing the problem before writing code for a new feature. Changes to the design must update [Architecture](architecture.md); see [Contributing](../CONTRIBUTING.md).
