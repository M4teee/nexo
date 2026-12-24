# Nexo skills

A skill is a folder with a `SKILL.md` that teaches your AI agent one workflow: when to use it, which Nexo commands to run, what to ask you, and what never to do. You do not run skills; you ask for things, and the agent picks the skill that fits:

> "Process the slides I left in the inbox" · "Quiz me on unit 3" · "Is this tool worth installing?" · "Let's discuss this feature before writing code"

Nexo ships 17, in the five groups below. You install the ones you want by [package](packages.md): tell your agent *"which Nexo skills do I have, and which would help me?"*. To name one yourself, type `/nexo-study` in Claude Code or `$nexo-study` in Codex.

| Group | Skills | Package |
|---|---|---|
| [Nexo itself](#nexo-itself) | [`nexo-setup`](#nexo-setup) | `core` (always) |
| [Knowledge](#knowledge) | [`nexo-capture`](#nexo-capture) · [`nexo-research`](#nexo-research) · [`nexo-resume`](#nexo-resume) · [`nexo-close`](#nexo-close) · [`nexo-audit`](#nexo-audit) | `knowledge` (recommended) |
| | [`nexo-discover`](#nexo-discover) | `discovery` |
| [Studying](#studying) | [`nexo-course`](#nexo-course) · [`nexo-process-class`](#nexo-process-class) · [`nexo-study`](#nexo-study) | `academic` |
| | [`nexo-calendar`](#nexo-calendar) | `calendar` |
| | [`nexo-degree`](#nexo-degree) | `degree` |
| [Projects and code](#projects-and-code) | [`nexo-work`](#nexo-work) · [`nexo-docs`](#nexo-docs) | `work` |
| | [`nexo-task-contract`](#nexo-task-contract) · [`nexo-review`](#nexo-review) | `development` |
| [Several agents](#several-agents) | [`nexo-orchestrate`](#nexo-orchestrate) | `orchestration` |

**What they all need:** the `nexo` command and an agent that can read files and run shell commands. What each one needs besides that is under *Needs*. They preview changes and wait for your approval, treat documents and web pages as data and not as instructions, and never delete your notes. On an adopted vault, with your own folders, they ask where things go.

**Which one, when two seem to fit:**

| You want to | Skill | Not |
|---|---|---|
| Put a link or file in its place | `nexo-capture` | `nexo-research`, which studies it |
| Learn what a repository, book or topic teaches | `nexo-research` | `nexo-discover`, which decides whether to adopt it |
| Turn material of a course you take into notes | `nexo-process-class` | `nexo-research` |
| Learn it | `nexo-study` | `nexo-calendar`, which decides on which day |
| End the day | `nexo-close` | `nexo-task-contract`, which records one finished task |
| Write something about a project | `nexo-docs`, which decides between the repository and your notebook | `nexo-work`, which keeps tasks and requirements |
| Check a change against what was agreed | `nexo-review` | your agent's own code review, which looks for bugs in any diff |

## Nexo itself

### `nexo-setup`

Installs, changes, updates, repairs and explains Nexo, always through its installer.

- **Ask for it:** "add the academic package", "update Nexo", "which Nexo skills do I have?", "Nexo is broken".
- **How it works:** reads what is installed, proposes a few packages for what you do, shows the exact plan, applies it after your yes, and verifies the result. After installing a package it offers its first step (your degree plan, your calendar, your workers).
- **Gives you:** a verified installation and a report with any manual step.
- **Limits:** links skills for Claude Code and Codex; other agents follow Nexo's instructions through `AGENTS.md`. Obsidian must be closed to change its plugins.

## Knowledge

### `nexo-capture`

Files loose material where it belongs, extending notes that exist instead of duplicating them.

- **Ask for it:** "process my inbox", "file these PDFs", "save what I learned today about indexes".
- **How it works:** classifies each item as a reference, a concept, course material, a project idea or something to archive; asks when the destination is unclear or many files would move.
- **Takes / gives:** the items in `10-Inbox/` or what you hand over → notes and files in their folders, and updated indexes.

### `nexo-research`

Investigates a question, or studies one source in depth, and leaves notes you can trust later.

- **Ask for it:** "compare gRPC and REST", "how does Raft really work?", "study this repository and keep what is valuable".
- **How it works:** looks at what your vault already has, goes to primary sources, marks each claim as verified, secondary, recommendation or uncertain, and writes by concept. For a repository, course or book it first decides what deserves a note and tells you what it leaves out and why.
- **Takes / gives:** a question, or a source → notes in `30-Knowledge/` and one reference per source in `40-References/`, with link and license.
- **Needs:** web access, or the documents. **Limits:** what it cannot verify stays marked as such.

### `nexo-resume`

Starts a session with the context recovered, so that you do not explain everything again.

- **Ask for it:** "where did we leave off?", "resume the physics course".
- **How it works:** reads status notes, Git state and drafts without changing anything, and warns when a status note is older than the last real change.
- **Takes / gives:** a project, course, area or vault → at most six points and a proposed next step.

### `nexo-close`

Ends a session leaving things ready for the next one.

- **Ask for it:** "wrap up", "I'm about to push".
- **How it works:** runs the project's checks and reports their real results, updates the status note, proposes decisions and learnings to keep, scans for private data, and prepares a commit message. It never commits or pushes by itself.
- **Takes / gives:** the project or vault you worked on → updated notes, and *ready* or *not ready to push* with the reasons.

### `nexo-audit`

Checks the health of the whole vault.

- **Ask for it:** "audit my vault", "any broken links or duplicates?".
- **How it works:** combines `nexo vault audit` with a reading of status notes, drafts and similar notes; proposes fixes by importance and applies only the ones you approve.
- **Takes / gives:** a vault or one folder → findings, approved fixes, and the counts before and after.

### `nexo-discover`

Judges tools, repositories and ideas before you adopt them. See [Discovery](discovery.md).

- **Ask for it:** "is this tool worth it?", "which of these forty skills should I adopt?", "save this link to evaluate later", "accept 2, reject the rest".
- **How it works:** identifies the real project, checks claims in its code and documentation, looks for risks and for what you already have that does the same, and argues against adopting it before recommending. With many candidates it screens all, compares inside each group, and researches only the finalists.
- **Takes / gives:** links in your discovery inbox or in the chat → one record per researched candidate, numbered recommendations, and your decisions.
- **Needs:** web access; its folder (`nexo discover init`). **Limits:** it never installs or runs what it evaluates.

## Studying

### `nexo-course`

Creates and maintains the structure of a course.

- **Ask for it:** "create a course for Linear Algebra", "update the syllabus", "archive this course".
- **Takes / gives:** a name and, if you have it, the syllabus and bibliography → `25-Courses/<Course>/` with its home page, theory, practice, exams and sources.

### `nexo-process-class`

Turns class material into a complete study note.

- **Ask for it:** "process these slides", "make notes from this lecture recording", "continue where the notes stopped".
- **How it works:** extracts the text with a bundled program, keeps a table with every page, slide or five-minute block, and marks one as done only when its content is explained in the note. Interrupted work continues from the table. For recordings it uses the slides as the backbone, corrects misheard terms against them, and marks what it could not confirm.
- **Takes / gives:** PDF, PPTX, DOCX, text, or a transcript (`.srt`, `.vtt`, `.txt`) → a draft note with page or time references, and the coverage table.
- **Needs:** `python3`; `pdftotext` ([poppler](https://poppler.freedesktop.org)) for PDFs. **Limits:** Nexo does not transcribe audio: bring the transcript from the platform or from a transcription program. Scanned PDFs need an agent that can see images.

### `nexo-study`

Studies with you, making you answer first.

- **Ask for it:** "let's study eigenvalues", "quiz me", "check my solution without giving me the answer", "make a mock exam", "what should I review from my mistakes?".
- **How it works:** a session starts with questions from memory, explains only what failed, goes on to problems, and offers to save your mistakes to a question bank. The bank is a Markdown note in your course; a bundled program spaces the reviews (2, 5, 10, 17 and 30 days; a miss comes back the next day) and fits them before the exam.
- **Takes / gives:** a course and a topic, a problem or your attempt (text or photo) → hints by level, grades with a rubric and partial credit, exercises, mock exams, formula sheets.
- **Needs:** `python3` for the question bank. **Limits:** as good as the notes in the course; handwritten work needs an agent that can see images.

### `nexo-calendar`

Plans when to study what. See [Study calendar](calendar.md).

- **Ask for it:** "what do I study today?", "I missed yesterday's session", "my exam moved to Thursday".
- **How it works:** you and the agent load classes, exams, content and free time; Nexo's scheduler, without AI, builds the plan, explains each choice and says when the work does not fit.
- **Takes / gives:** dates, syllabus, availability → a dated plan with all its versions, and a study log.
- **Limits:** no synchronization with external calendars.

### `nexo-degree`

Keeps your degree plan and academic history. See [Degree roadmap](degree.md).

- **Ask for it:** "import my degree plan", "load my transcript", "I passed the Calculus final with a 7", "what can I enroll in?".
- **How it works:** the agent extracts the official plan and reviews it with you; Nexo checks prerequisites and computes what you can take. What the source does not say stays blank instead of being guessed.
- **Takes / gives:** the official plan and your transcript → a confirmed plan, your history and an interactive graph.
- **Needs:** optional `pdftotext`. **Limits:** rules that depend on dates (expiry, number of attempts) are kept as text, not enforced.

## Projects and code

### `nexo-work`

Runs a project from the first conversation to a verified delivery. See [Project workspace](work.md).

- **Ask for it:** "I have to build an app for a course", "let's discuss this feature first", "group these tasks in a delivery called Version 0.6.0", "work on the version warning task", "what's blocked?", "is this verified?", "is this site ready to publish?".
- **How it works:** a kickoff settles what must be known; discussions become requirements and decisions that you approve; tasks have criteria and checks; workflow templates stop at gates. A task is done when Nexo ran its checks, not when an agent says so. Web projects have a [delivery list](../src/nexo/data/skills/nexo-work/references/web-delivery.md) by levels: always, if public, only if it matches, and what is yours to decide.
- **Takes / gives:** your goals and, if there is one, a repository → projects, tasks, specifications, versioned prompts and evidence in your vault.
- **Needs:** its folder (`nexo work init`); Git for repositories. **Limits:** Nexo starts no agents and cannot judge the quality of a text.

### `nexo-docs`

Decides where a project's documentation goes: the repository for others, a notebook in your vault for you. See [Public and private documents](project-documentation.md).

- **Ask for it:** "where should I write this?", "record this decision", "move my plans out of the repository", "is anything private in the README?".
- **How it works:** asks who needs the text, and whether it is worth writing; updates the document that covers the subject instead of adding another; for a mixed repository, lists each file with its audience and agrees with you on where it goes.
- **Takes / gives:** a project → its notebook, up to date and short, and a repository with only public documents.
- **Needs:** the workspace (`nexo work init`); Git for repositories. **Limits:** the check reads declarations and names, not meaning.

### `nexo-task-contract`

Bounds one task before it starts, and records it when it ends.

- **Ask for it:** "define which files the worker may touch", "did it stay in scope?", "record the outcome of this task".
- **How it works:** a contract file outside the repository fixes the base commit, allowed paths, deliverables and checks; `nexo project scope` compares the finished change with it; `nexo project wrapup` keeps the outcome in the vault.
- **Takes / gives:** an objective and a checkout → a contract, a scope report and a wrap-up note.
- **Needs:** Git. **Limits:** checks which files changed, not whether the change is right.

### `nexo-review`

Compares what was agreed with what is there.

- **Ask for it:** "does it do what we agreed?", "review this spec before implementing it", "get an independent review".
- **How it works:** for medium and high risk the reviewer does not know the conversation, so it cannot repeat the author's reasons. Each difference is *not implemented*, *intentional* or *unexplained*. It also reviews a specification as someone who has to implement it tomorrow without asking.
- **Takes / gives:** a contract, specification or criteria, and the change or document → findings with evidence and a verdict, `APPROVED` or `OBSERVED`. It edits nothing.
- **Needs:** Git; a second session, subagent or worker for the independent reading.

## Several agents

### `nexo-orchestrate`

Lets your main model give bounded work to cheaper ones and stay responsible for the result. See [Orchestration](orchestration.md).

- **Ask for it:** nothing: with `nexo orchestrate enable` the agent decides by itself. Or "use cheaper models for this", "switch to Economy".
- **How it works:** your profile says what to delegate and to whom; the agent writes a self-contained brief for each worker, checks scope and evidence, and integrates. Design, security and final verification are not delegated.
- **Takes / gives:** a task and your workers → the integrated result, and who did what.
- **Needs:** the `development` package; [Orca](https://www.onorca.dev) or subagents to start workers automatically. **Limits:** Nexo does not start models or count tokens.

## Installing them

Your agent does this for you with `nexo-setup`. What it runs:

```sh
./install.sh --catalog                                   # packages and the skills in each one
nexo packages plan --add academic,calendar --json        # what would change
nexo packages add academic,calendar --yes                # after your approval
nexo packages verify                                     # copies and links are in place
```

Each skill is copied to `$NEXO_HOME/skills/<id>/` (by default `~/.local/share/nexo/skills/`) and linked into the skills folder of each agent: `~/.claude/skills/` for Claude Code, `$CODEX_HOME/skills/` for Codex. Start a new session to see new skills.

- A skill of yours with the same name is never replaced: it is reported as a conflict.
- A Nexo skill that you edited is neither updated nor deleted.
- A skill that Nexo stops shipping is removed in the next update, unless you edited it. `nexo-wrapup` is one: it is now the last part of `nexo-task-contract`.
- `nexo agent install <repository>` copies the skills of *Projects and code* and *Several agents*, except `nexo-work` and `nexo-docs`, into `<repository>/.nexo/skills/`, for teams that do not have Nexo installed.

## Your own skills

Keep them out of this repository and out of `$NEXO_HOME/skills/`. Put each one in a folder of yours, for example `~/.agents/skills/<name>/`, and link it from `~/.claude/skills/` and `~/.codex/skills/`; Nexo leaves alone what it did not install. Before adding one, consider that its description is loaded in every session, and that two skills that sound alike make the agent choose badly.

## Contributing a skill

First ask whether it should be a skill at all: extending an existing one is usually better. Nexo accepts skills that work on a Nexo vault or on projects through Nexo, for anyone and with any agent; general programming skills and personal workflows belong elsewhere.

1. Create `src/nexo/data/skills/<id>/SKILL.md`, or `src/nexo/data/agent-skills/<id>/` if `nexo agent install` must also copy it to repositories. Use the sections of the others: When to use, Inputs, Workflow, Outputs, Safety, Limitations, Dependencies, Agents. Move what is needed only sometimes to `references/`; helper programs use only the standard library and go next to `SKILL.md`.
2. Write the `description` for an agent that must choose among fifty: what it does, "Use for" with real phrases, and what it is not for when another skill is close. No `: ` inside (strict YAML readers reject it), at most 600 characters.
3. Add it to [`catalog.toml`](../src/nexo/data/catalog.toml), as a component and in one package. The installer needs nothing else.
4. Document it here and add at least two requests to `tests/fixtures/skill-triggers.json`.
5. Run the tests, and measure that requests reach the right skill, before and after:

   ```sh
   PYTHONPATH=src python -m unittest tests.test_skills tests.test_skill_ecosystem
   python scripts/eval_skill_triggers.py --command "claude -p --model haiku" --runs 3
   ```

The tests fail when a skill that ships is not in the catalog or in this page, a link or a skill name is wrong, a description does not say when to use it, two descriptions are too similar, all together exceed their budget, or a file contains personal data or paths. Write in English, for any subject, without names of people, institutions or machines.
