# Roadmap and status

## Current status: 0.1.0 alpha

Everything listed as *Available* in [Features](features.md) is implemented and covered by the test suite (Linux and macOS, Python 3.11 to 3.13 in CI configuration). The CLI and the vault format may still change before 1.0; changes will be listed in the [changelog](../CHANGELOG.md), and vault state changes will come with a `nexo vault migrate` step.

What 0.1.0 does **not** have yet:

- a published package (it is installed from a clone);
- a GitHub release with the template ZIP.

The repository is public, and CI runs the test suite on GitHub for every push to `main` and every pull request.

## Next steps

These are release tasks, not new features:

1. Create the first GitHub release with the wheel, the source distribution and `nexo-vault-template.zip` ([release steps](../CONTRIBUTING.md#releasing)).
2. Publish `nexo-kit` on PyPI.

No date is promised for any of them.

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
