<p align="center">
  <img src="docs/assets/banner/nexo-banner.png" alt="Nexo: your degree in Obsidian, run with your AI agent" width="100%">
</p>

<p align="center">
  <b>Alpha</b> · MIT · Python 3.11+ · macOS, Linux and Windows (experimental) · no runtime dependencies · no network calls
</p>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="docs/getting-started.md">Getting started</a> ·
  <a href="docs/features.md">Features</a> ·
  <a href="docs/architecture.md">Architecture</a> ·
  <a href="docs/reference/cli.md">CLI reference</a> ·
  <a href="docs/README.md">All documentation</a>
</p>

---

**Nexo runs your degree from an Obsidian vault, together with your AI agent.** It knows which subjects you can take next, plans what to study today around your classes and exams, turns lecture material into notes, and keeps the projects you have to hand in. Everything lives in plain files on your computer.

**You talk to your agent; the agent runs Nexo.** Language models are good at understanding "I failed the Physics final" and bad at keeping a year of dates, prerequisites and progress consistent. So the agent (Claude Code, Codex, OpenCode…) understands you, and Nexo does what has to be exact: it checks every change against your plan, shows it before writing, and can undo it.

<p align="center">
  <img src="docs/assets/degree/graph.png" alt="The degree graph: subjects in columns by official year, colored by status; Operating Systems is selected, with its prerequisite chain, what it unlocks and its detail panel" width="100%">
</p>

| You say | What happens |
|---|---|
| "Import my degree plan" · "Load my transcript" | The official plan becomes a graph by year, and you review it before it counts |
| "I passed the Calculus final with a 7" · "What can I enroll in?" | History, prerequisites and finals are kept and checked |
| "Plan my study for the midterm" · "I missed yesterday's session" | A scheduler spreads the content over your free time and repairs the plan |
| "Turn these slides into notes" · "Quiz me on unit 3" | Notes checked page by page; questions from memory first, mistakes come back later |
| "I have to build an app for this course, here is the assignment" | Each item of the assignment gets a task, and a task is done only when its check passed or you reviewed it |

## Try it in a minute

You need Python 3.11 or newer. Nothing is installed; the demo is an invented student in a folder of its own:

```sh
git clone https://github.com/M4teee/nexo.git && cd nexo
PYTHONPATH=src python3 -m nexo demo ~/nexo-demo
PYTHONPATH=src python3 -m nexo calendar open --vault ~/nexo-demo     # or: degree open
```

<p align="center">
  <img src="docs/assets/calendar/week.png" alt="The study calendar's week view: classes in color, study sessions around them, and the panel of a session with the reasons why it is there" width="100%">
</p>

## Install

Give your agent this prompt, from any folder:

> Download Nexo from https://github.com/M4teee/nexo, read its AGENTS.md, and install and configure it completely on my machine, following the official installation standard.

It asks what you want and where your vault is, shows the plan, and installs after you approve. Or run the same installer yourself:

```sh
./install.sh --check --vault ~/Documents/Nexo      # the plan; writes nothing
./install.sh --vault ~/Documents/Nexo              # installs it

.\install.cmd --vault "$HOME\Documents\Nexo"        # the same on Windows, in PowerShell
```

Already have a vault? Add `--adopt`: Nexo adds a `.nexo/` folder and leaves your notes and structure as they are. Guides: [with an agent](docs/install/agents.md), [new vault](docs/install/fresh-install.md), [existing vault](docs/install/existing-vault.md), [upgrade, undo and uninstall](docs/install/upgrade-and-recovery.md).

## What you get

The starter set installs the first group; the rest are [packages](docs/packages.md) you add when you need them.

| | What it does | |
|---|---|---|
| **[Degree roadmap](docs/degree.md)** | Official plan, history, prerequisites, finals and your own path, as a graph, list or roadmap | starter |
| **[Study calendar](docs/calendar.md)** | Classes, exams and deadlines, and a deterministic study plan that explains every session, and a study timer that feeds it | starter |
| **[Courses and study](docs/skills.md#studying)** | Notes from slides, PDFs and transcripts; study sessions, mock exams, spaced review of mistakes | starter |
| **[Vault](docs/guides/vault-tutorial.md)** | A clean Obsidian template, indexes, health checks, and skills to capture, research and close work | starter |
| **[Navigator](docs/obsidian.md)** | An Obsidian sidebar with a focus mode, and the pages above in tabs | starter |
| **[Project workspace](docs/work.md)** | Assignments and other projects: requirements, tasks grouped in deliveries, prompts, workflows, checks that Nexo ran | add |
| **[Public and private documents](docs/project-documentation.md)** | The repository keeps the documentation for others; your plans, decisions and status stay in a notebook in your vault | add |
| **[Repository tasks](docs/how-to/projects.md)** | For any Git project: which paths a worker may touch, checked before you merge | add |
| **[Orchestration](docs/orchestration.md)** · **[Discovery inbox](docs/discovery.md)** | When to delegate to cheaper models; links to evaluate later | add |
| **[Nexo City](docs/city.md)** | Your vault as a 3D city. Read-only, and just for the pleasure of it | add |

## What makes it safe to let an agent write

- **Preview, then apply.** Changes to your degree, calendar, projects and packages show what they do first and are written only with `--yes`; the agent asks you in between. `nexo vault rollback` lists the latest ones in plain words and undoes them.
- **All or nothing.** A change that touches several files is journaled and rolls back after a crash, a Ctrl-C or a concurrent edit.
- **Your edits win.** Nexo replaces only what it generated. An update that meets a file you edited leaves a `.nexo-new` copy beside it.
- **Checked results.** Prerequisites, dates and the state of a task are computed from the records, never taken from the agent's word. In a project, a task is done with a check that Nexo ran or your own review, and in a Git repository a check stops counting when the code it ran on changes.

<p align="center">
  <img src="docs/assets/diagrams/transaction.png" alt="Diagram: a vault transaction takes the lock, recovers interrupted work, stages before-images, journals, applies, validates and commits; any failure rolls back to the previous state." width="100%">
</p>

These rules protect you from mistakes, not from an agent that sets out to deceive: whoever can run commands as you can also edit the files or say that you approved something. [Security](SECURITY.md) and [Architecture](docs/architecture.md) say exactly what is and is not covered.

## Status and limits

Nexo is an alpha by one author. The [roadmap](docs/roadmap.md) says what must be true before 1.0 and what stays compatible until then.

- **macOS, Linux and Windows 11.** Windows is experimental: tested in CI, not yet on a computer with Obsidian. Linux is tested in CI, not on a desktop with Obsidian. [What is tested where](docs/platforms.md)
- **Desktop only.** The Obsidian plugins do not run on mobile; the notes do.
- **Agents.** The skills follow the open `SKILL.md` format. No agent was tested end to end with every skill ([platforms](docs/platforms.md)).
- **Not on PyPI.** You install it from a clone or from a [GitHub release](https://github.com/M4teee/nexo/releases).
- Transactions are not backups, and the privacy scan is a heuristic.

## Contributing

`./install.sh --dev` (`.\install.cmd --dev`) prepares an environment, builds the plugins and runs the 1,000+ tests. See [CONTRIBUTING.md](CONTRIBUTING.md), and the [changelog](CHANGELOG.md) for what changed.

[MIT](LICENSE). Third-party code and adapted material: [THIRD-PARTY.md](THIRD-PARTY.md).
