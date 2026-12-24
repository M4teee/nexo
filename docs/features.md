# Features

What Nexo does, and the limits of each part. Everything here is implemented and covered by the test suite. You ask your AI agent in plain language and it runs the commands; each guide explains the details, and the [CLI reference](reference/cli.md) lists every command.

| Status | Meaning |
|---|---|
| **Core** | Always installed. |
| **Package** | You choose it during installation, or later ([packages](packages.md)). |

## Your degree and your study

| Feature | Status | What it covers | Limits |
|---|---|---|---|
| [Degree plan](degree.md) | Package `degree` | Import and review of the official plan, transcript, prerequisites and finals, what you can take and what it unlocks, your own path, changes of plan, an interactive graph with an editor | Reading a plan from a PDF or a web page depends on your agent and the source, so you review it before it counts |
| [Study calendar](calendar.md) | Package `calendar` | Classes, exams, deadlines and availability; a study plan with reviews and exam preparation; the record of what you did; revisions that change little; the reason for each session; a study timer whose pomodoros count in the plan; a copy for your phone | Exports a file; it does not sync live with other calendars |
| [Projects](work.md) | Package `work` | Course assignments and your own projects: requirements, tasks, deliveries, decisions, prompts, workflows with approvals, and evidence from checks that Nexo ran | No Gantt charts, time tracking, several users or issue trackers |
| [Public and private documents](project-documentation.md) | Package `work` | A private notebook in the vault for each project, a check of what a repository publishes, and the move of private notes out of it | Reads declarations and names; it does not understand the text |
| [Study skills](skills.md) | Packages `knowledge`, `academic` | Notes from slides, PDFs and transcripts; study sessions with questions from memory; a bank of mistakes with spaced review; research with sources | The quality depends on your agent |
| [Discovery](discovery.md) | Package `discovery` | An inbox for links and ideas, research records, recommendations and your decisions | Needs an agent with web access |

## Obsidian

| Feature | Status | What it covers | Limits |
|---|---|---|---|
| [Nexo Navigator](obsidian.md) | Package `obsidian` | A sidebar that can show only one folder, and tabs for the degree, the calendar and projects | Desktop only |
| [Nexo City](city.md) | Package `city` | Your vault as a 3D city, read-only and customizable | Desktop only, needs WebGL |

## The vault

| Feature | Status | What it covers | Limits |
|---|---|---|---|
| Vaults | Core | A clean template, or [an existing vault](how-to/existing-vaults.md) adopted without moving any file; notes, indexes and an audit | Notes and indexes only in vaults made from the template |
| [Updates](how-to/updates.md) | Core | New versions of the template never overwrite what you edited: they leave their version beside yours as `<name>.nexo-new` | |
| [Undo and recovery](guides/backup-and-recovery.md) | Core | An interrupted change is rolled back by the next command; `nexo vault rollback` undoes finished ones | Keeps the 10 newest updates and the 10 newest changes of other kinds. It is not a backup |
| Demo | Core | `nexo demo FOLDER`: the vault of an invented student | |
| [Installer](installation.md) | Core | The whole installation in stages that can be repeated, with a plan first, backups and uninstall | macOS, Linux (tested in CI, not on a desktop with Obsidian), and Windows (experimental — see [platforms](platforms.md)) |

Nexo owns only the files that it installed; everything else is yours ([ownership](architecture.md#vault-ownership)).

## For agents and developers

| Feature | Status | What it covers | Limits |
|---|---|---|---|
| [Context packs](guides/agents.md) | Core | A bounded summary of a vault or a repository for an agent | |
| [Task contracts](how-to/projects.md) | Core | Which files a task may touch, a check of the finished change, a bundle for an independent reviewer, decision records and wrap-ups | The check stops an agent that goes out of bounds, not one that attacks Git ([details](guides/agents.md#what-scope-checks-catch)) |
| [Orchestration](orchestration.md) | Package `orchestration` | Which tasks go to cheaper models, and how their work is checked | Starts nothing by itself; costs are not measured |
| Privacy scan | Core | Credentials, sensitive files and personal paths in what Git would publish, also inside archives | A heuristic: it can miss secrets, and it does not read the Git history |
| [Extensions](guides/extensions.md) | Core | Your own commands, from a file in your vault | Runs only for the vault that your configuration names |
| Automation | Core | `--json` on every command, with [stable exit codes](reference/cli.md); no network, no AI provider, no dependencies | |

## Not included

| | Use instead |
|---|---|
| Full-text search | Obsidian's search, `rg`, or an extension |
| Backups and scheduled tasks | Your own tools, which can call `nexo` ([backups](guides/backup-and-recovery.md)) |
| Mobile (plugins) | Obsidian mobile runs notes only; plugins are desktop-only ([platforms](platforms.md)) |

The [roadmap](roadmap.md) says what is next and why some things stay out.
