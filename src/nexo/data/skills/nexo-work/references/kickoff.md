# Kickoff: the standard start

Every project starts the same way, so nobody plans or codes on a guess. `nexo work kickoff --project <id> --json` returns the checklist computed from what is recorded: `ready`, and per item its `state` (done, missing, optional), the question for the user (`ask`), the change that settles it (`how`) and what is wrong (`detail`). Runs of `feature`, `secure-feature` and `coursework` refuse to start until it is ready. `quick`, `bugfix`, `refactor`, `docs` and the other templates do not need it, and neither do `light` projects (unless they belong to a course).

## How to run it

1. Create the project (`project.create`), then read the checklist.
2. Fill in what you can prove yourself from the repository, the assignment or the conversation, as drafts. Never fill in an answer nobody gave.
3. Ask the user only what is left, a few questions at a time, in the checklist's order. An unknown that stops the design is an `open-question` with tag `blocking`; it closes when the answer is recorded.
4. Show the brief, the definition of done, the test strategy and (course projects) the requirements together, short enough to read. Record the approvals after the user agrees.
5. Run the checklist again and start the workflow only when `ready` is true. If the user wants to start anyway: `"skip_kickoff": "<their reason>", "by": "user"`.

| Item | Recorded as |
|---|---|
| Brief | artifact `brief`, with the seven headings in `brief_outline` |
| Deliveries (required only in a course) | `milestone.add` with deliverables, criteria, target |
| Definition of done | artifact `dod` |
| How it is tested | artifact `test-strategy`: the command, the levels, what is manual |
| Repository | `project.update` `repository`: a Git checkout **outside the vault** (create it only with the user's approval) |
| Worker commits (optional) | `project.update` `worker_commits`: may a worker commit in its own branch? Never a push |

## Course projects

A project for a course joins three places, each with one job:

| Place | Holds | Who writes it |
|---|---|---|
| `25-Courses/<Course>/` | the assignment, rubric, theory and practice | `nexo-course`, `nexo-process-class`, the user |
| the project workspace | requirements, decisions, tasks, evidence | this skill |
| the project's own repository | code, tests, the README | the lanes |

1. **Find the course.** If its folder does not exist, create it first with `nexo-course`. Put a loose assignment file in its `practice/` folder.
2. **Create the project** with `course` and `sources`:

```json
{"action": "project.create", "id": "campus-shuttle", "name": "Campus Shuttle", "type": "software",
 "course": "25-Courses/Software Engineering", "target": "2027-06-18", "repository": "<absolute path>",
 "sources": [{"path": "25-Courses/Software Engineering/practice/Assignment.pdf", "role": "assignment"},
             {"path": "25-Courses/Software Engineering/theory/Layers.md", "role": "theory", "note": "unit 4"}]}
```

   Source roles: assignment, rubric, theory, practice, reference. Nexo stores the paths, never the content. Use type `academic` for a written project without code.
3. **Turn the assignment into requirements**, one per item, with where it comes from: `"meta": {"source": "Assignment.pdf, p. 2, item 3"}`. With several deliveries add `"milestone": "M-1"` to `meta`. What the assignment does not say is a question, not a requirement.
4. **Record the course's rules** as a `constraint` with tag `course-rules`: individual or group and who does what, what the course says about using AI, required or forbidden technologies, how it is submitted and graded. If the course limits AI use, that limit decides what you do in this project: say so to the user, and help only within it.
5. **Link both ways.** `Project.md` links to the course by itself. Offer to add a link to it under **Projects** in the course's `Home.md`, and the delivery dates to the study calendar (`nexo-calendar`) if the user has it.
6. **Start** `run.start` with template `coursework` and the delivery's `milestone` (flag `security` when it has accounts, personal data or untrusted input). In the design stage read the theory once and record what applies as `note` artifacts linked to the requirements: briefs quote those notes, so workers never read the PDFs.

`nexo work coverage --project <id>` shows each requirement, its tasks and their state. The plan stage does not pass while a requirement has no task, and the delivery stage does not pass until all their tasks are done. The student reviews, understands and submits the work; you never submit it.
