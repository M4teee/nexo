# Public and private documents of a project

A project needs two sets of documents, and mixing them spoils both. Nexo keeps them apart from the first day:

| | Public | Private |
|---|---|---|
| **For** | People who use the software, integrate it or contribute | You, the owner of the project |
| **Lives in** | The project's repository | The project's **notebook**: a folder of notes in your vault |
| **Says** | How to install, use, configure and extend it; the design that a contributor needs; what changed in each version | What you want from it, where it stands, what comes next, what you decided and why, what you investigated, what worries you |
| **Written by** | You and your contributors, for strangers | You and your agent, for you in a year |

Neither replaces the other, and nothing goes from the notebook to the repository by itself. There is no third category: Nexo's own records (tasks, evidence, history) are data in the [project workspace](work.md), which is also in your vault.

## What to ask your agent

| You say | What it does |
|---|---|
| "Set up a project for this repository" | Creates the project and its notebook, after showing you both |
| "Create the private notebook of this project" | The same for a project that has none |
| "Where does this go, in the README or in my notes?" | Decides by who needs it, and updates the document that covers it |
| "Record that we chose SQLite, and why" | Adds an entry to `DECISIONS.md` |
| "This repository mixes my plans with the documentation: separate them" | Lists what is out of place, agrees on each file with you, and moves it |
| "Is anything private in what I am about to push?" | Runs the checks below |

The `nexo-docs` skill ([package `work`](packages.md)) teaches it to do so, and the other skills follow the same rule: closing a session updates the notebook, not the repository.

## The notebook

On a standard vault it is `20-Projects/<Project>/`, beside the folder of the workspace:

```text
20-Projects/
├── Notes API/                 the notebook: yours, in Markdown
│   ├── README.md              the way in: where each thing is
│   ├── PROJECT.md             what it is, for whom, goals, scope, principles
│   ├── STATUS.md              where it stands, what comes next, what is blocked
│   ├── ROADMAP.md             what you decided to do, in order
│   ├── ARCHITECTURE.md        how you understand the inside, and its limits
│   ├── DECISIONS.md           what you chose, instead of what, and why
│   ├── RESEARCH.md            what was investigated, and the conclusion
│   ├── IDEAS.md               possibilities, without commitment
│   ├── RISKS.md               what could go wrong, and what is done about it
│   ├── HISTORY.md             turning points and lessons
│   └── references/README.md   outside sources worth keeping
└── Workspace/notes-api/       the data: tasks, requirements, evidence
```

Every project starts with the same files, so you always know where to look. They begin with a line about what goes in them and nothing else: an empty note is fine, and an invented one is not.

- **There is no task list.** Tasks, requirements and evidence are in the workspace, and the notebook links to its overview. Two lists would soon disagree.
- **Notes are rewritten, not appended to.** `STATUS.md` says how things are today, in a minute of reading. Only the decisions and the history grow.
- **Each fact has one place.** An idea starts in `IDEAS.md`; what you find out goes to `RESEARCH.md`; it enters `ROADMAP.md` when you decide to do it. Not every idea has to make the trip. In the [projects page](work.md#the-projects-page) you can read the notebook, note an idea in one line and turn it into a task.

**Change it as you like.** Edit, add notes and folders, or put the notebook elsewhere: Nexo writes each note once and never replaces it, and updates do not touch it. If you move or rename the folder in Obsidian, Nexo finds it by the `project` property of its `README.md`; `nexo project docs init` records the new place. If you delete a note, it comes back only when you run that command.

### Creating it

A new project gets its notebook when it is created, with `nexo work` or with `nexo project init`. For one that already exists:

```sh
nexo project docs init --path ~/code/notes-api          # what it would create
nexo project docs init --path ~/code/notes-api --yes
nexo project docs status --path ~/code/notes-api        # which notes are empty, and what needs attention
```

It needs the project workspace (`nexo work init`). If the workspace does not know the repository, the first command registers it. The project is recognised by its Git repository, so it works from any worktree and does not depend on the name of a folder. For a project without a repository, use `--project <id>`. If you move the repository, tell the project where it is now (`nexo work change`, action `project.update`).

Nexo refuses to create a notebook inside the project's own repository, because Git would publish it. If you keep your vault in Git too, its repository has to be private: Nexo does not check that.

## Who a document is for

In the vault everything is private. In the repository, a Markdown file is public only when something says so. The first that applies decides:

1. **Its own properties:** `audience: public` or `audience: private` at the top of the file.
2. **The project's list**, in [`.nexo-project.toml`](reference/configuration.md#project-profile), so that no file needs properties:

   ```toml
   [docs]
   public = ["docs/", "docs/roadmap.md"]
   ```

3. **Its name**, when it means the same everywhere: `README.md`, `CONTRIBUTING.md`, `CHANGELOG.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, `AGENTS.md`, `SKILL.md` and similar, and what is in `.github/`. Not inside a folder with a name such as the ones below.

Anything else has **no declared audience**. Nexo does not assume that it is public: it tells you. A file or folder called `roadmap`, `status`, `ideas`, `notes`, `plans` or the like is reported even inside a public folder, until a rule names it, as in the example. A public roadmap is a good document when you write it for the public; the usual accident is publishing your own.

## Checking a repository

```sh
nexo project docs check                 # from the repository
nexo project docs check --strict        # for CI: any finding fails
```

| Finding | Level | What to do |
|---|---|---|
| A document says that it is private, and Git would publish it | Error | Take it to the vault |
| `audience` is neither public nor private | Error | Correct it |
| A link to a note of a vault (`obsidian://`) | Error | Remove it: nobody else can open it |
| No declared audience | Warning | Add it to `[docs] public`, or take it to the vault |
| A name that suggests the owner's notes | Warning | The same, naming the file |
| A line that seems addressed to the owner | Warning | Move it to the notebook, or rewrite it for the reader |
| A link that leads to no file, a rule that names nothing, no README, a file that could not be read | Warning | Correct it |

Errors end with exit code 1. The command reads only what Git would publish, the version already staged included, and **never opens your vault**, so it can run in CI, and its findings name a file and a line without quoting them. `nexo privacy scan` looks for credentials and personal paths, and also stops at a document marked as private: every note of a notebook carries that mark, so a copy that ends in a repository is noticed.

What it cannot do is understand the text. A private plan in a file that is listed as public passes, unless one of its lines gives it away. Read what you publish.

## Cleaning an existing repository

1. `nexo project docs migrate` lists what to look at: the files declared private, the ones nobody declared, and the public ones with lines for the owner.
2. Decide file by file. Public: add it to the list. Private: move it. Both: keep the public part and take the rest to the notebook.
3. `nexo project docs migrate docs/ideas.md PLAN.md` shows the copy it would make, and `--yes` makes it: byte by byte, to `references/imported/` in the notebook. With `--remove` it then deletes the originals from the checkout, only when the vault has the same content and so does the last commit.
4. Move what is useful to the notes and delete the copies. `nexo project docs status` reminds you while there are any.

Running it again continues where it stopped, copies nothing twice, and stops if the vault has a different file with that name. It never commits.

**Removing a file does not remove it from the history of Git.** Whoever has the repository can still read it. If it was only a plan, that is usually acceptable. If it had a credential, replace the credential first: that is what protects you. Rewriting the history of a published repository breaks the copies of everyone else, and hosting services keep the old commits for a while; decide it with the people who use the repository, and follow the guide of your host.
