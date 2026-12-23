# Degree roadmap

Import your university's official degree plan (or build it yourself in the graph), check it with your agent, and see it as an interactive graph grouped by official year. Record what actually happens — courses passed, promotions, final exams, grades, failed attempts, equivalencies — and plan your own path, which rarely follows the official order. Nexo keeps the official plan and your trajectory apart, keeps every attempt, and tells you what you can enroll in or take a final for.

<p align="center">
  <img src="assets/degree/graph.png" alt="The degree graph in Nexo City's style: a top bar with the Graph, List, Roadmap and History tabs, a status filter under it, and subjects in columns by official year and term, colored by status; Operating Systems is selected, its prerequisite chain is drawn in white and the subjects it unlocks in amber; the progress panel on the left shows credits and progress by year, and the subject's panel on the right lists its status, requirements, what remains, what it unlocks and its history." width="100%">
</p>

You talk to your agent; the agent runs Nexo. The feature has three parts:

- the `nexo-degree` skill (package `degree`): how your agent imports and verifies a plan with you, records your history and answers questions;
- the `nexo degree` commands (part of the core CLI), which the agent runs: they validate plans, compute every subject's status and availability, and write every change through a journaled vault transaction;
- the degree graph, where you do everything yourself without a terminal — build or correct the plan, record grades, plan periods. It opens inside Obsidian (command *Nexo: Degree plan*, with the [Obsidian package](obsidian.md)) or, without Obsidian, in your browser (`nexo degree open`). It is the same page in both places, in Nexo City's visual language.

## Six different things

| Concept | What it is | Where it lives | Who changes it |
|---|---|---|---|
| **Official degree structure** | the curriculum as the university defines it: subjects, official years and terms, credits, prerequisites, rules | `Plans/<plan-id>.json`, one per curriculum version | imported as a draft, reviewed with you, then confirmed and never rewritten |
| **Personal roadmap** | your intentions: which subjects you plan for which period, what you postpone | `Progress.json` → `subjects` | you, any time (`schedule`) |
| **Academic history** | what happened: every course attempt, final exam and equivalence, with outcomes, grades, dates or periods, failures included | `Progress.json` → `events` | you; corrections keep the previous values, mistakes are voided with a reason, nothing is deleted |
| **Current subject status** | computed from the history: passed, course approved with the final pending, in progress, failed (to retake), or not started | computed, never stored | — |
| **Enrollment availability** | whether the enrollment requirements are met *now* | computed | — |
| **Final-exam availability** | whether the course is approved and the final-exam requirements are met *now* | computed | — |

A subject can be academically incomplete but available (you can enroll), or passed while the subjects it leads to stay locked by other requirements. Planning a subject never makes it available, and availability never plans it.

## Setting it up

Tell your agent, for example:

> I'm setting up Nexo for university. Import my degree plan: here is the PDF of the official plan.

When you install or initialize the academic workflows, the agent offers it: *"Would you like to import your degree plan and enable the interactive academic roadmap?"* It is optional. With your approval it:

1. installs the package (`nexo packages add degree --yes`, or `./install.sh --packages degree`), which also creates the degree folder: `25-Courses/Degree/` on a standard vault; on an adopted vault the agent asks where (`--degree-folder` / `nexo degree init --folder`);
2. reads the plan from where you point it: the official PDF or web page (preferred), a local document, a spreadsheet, a plan already imported, or what you tell it if there is no document;
3. writes a draft and checks it (`nexo degree check`): unknown subjects, duplicates, prerequisite cycles, subjects no student could ever reach, suspicious requirements;
4. **reviews it with you** before anything is confirmed: subjects year by year, every requirement in words, what came from the source, what it assumed, and open questions; you correct it;
5. imports the draft (`nexo degree import`) and, when you agree it matches the official source, confirms it (`nexo degree confirm`); the first confirmed plan becomes the active plan;
6. asks whether you are already studying and, if so, fills your history from your transcript (below);
7. opens the graph if you want (in Obsidian, *Nexo: Degree plan*; otherwise `nexo degree open`).

### Already studying: load your transcript

Most people set this up halfway through their degree. Give your agent your transcript — the PDF your university's system exports (analítico, kardex, record of studies) — and tell it, for example:

> Fill my degree history from my transcript: here is the PDF.

The agent keeps the file in `Sources/`, matches every line to a subject of your plan (by code, then by name; it asks about the ones it cannot match), and writes the history in the order it happened: subjects passed without failed attempts as promoted when the plan allows it, failed finals before the final you passed, course approvals (regularities) with the expiry date in a note, each record with its grade, date and the transcript's reference. It never fills in a grade or date the transcript does not show. Then it shows you the whole list with any problem Nexo finds, and records it only after you approve it — all at once, in one transaction (`nexo degree batch`). Finally it compares the result with the transcript's totals.

If your plan says nothing about promotion and in your degree every subject can be promoted (common in engineering), tell the agent; it sets that for every subject in one change. In the graph, the editor's *Every subject* does the same.

Without an official document, or to type the plan yourself, ask instead: *"Set up my degree roadmap empty and open the graph."* The graph then asks for the degree's name and lets you add subjects and requirements (see [Editing the plan in the graph](#editing-the-plan-in-the-graph)).

The folder:

```text
25-Courses/Degree/
├── README.md          what this folder is
├── Plans/             official curriculum versions (JSON), never rewritten once confirmed
├── Progress.json      your roadmap, history, conditions, subjects outside the plan, plan changes
├── Roadmap.md         a summary Nexo regenerates after every change (readable in Obsidian)
└── Sources/           the official documents the plans came from
```

The folder is recorded as `degree` in the vault's `.nexo/config.toml`. Its files are not in the vault manifest: they belong to you, `nexo vault update` never touches them, and removing the package never deletes them.

## Importing a plan

Supported sources, and how they are read:

| Source | How |
|---|---|
| PDF (official plan, resolution, syllabus booklet) | the agent extracts the text (`pdftotext -layout`, optional, or its own PDF reading) and writes the draft |
| Web page | the agent fetches it and writes the draft |
| Spreadsheet (CSV, TSV; Excel or Sheets exported as CSV) | `nexo degree convert table.csv --output draft.json --id ... --degree ...` builds the draft deterministically. Columns: `id` and `name`, and optionally `code`, `year`, `term` (a number, or `annual` for a subject that lasts the whole year), `credits`, `hours`, `kind`, `group`, `promotion`, `final_exam`, `free_exam`, `notes`, and the prerequisites as subject ids in `enroll_course`, `enroll_passed`, `final_course` and `final_passed`. Any other column is reported and left as a review item |
| Markdown or text | the agent reads it and writes the draft |
| A plan already in `Plans/` | adopt it (confirm it) or correct it (a draft can be replaced with `--replace`; a confirmed plan becomes a new version) |
| Nothing | the agent builds the plan with you, subject by subject |

Rules the agent follows: official sources first; the original document is kept in `Sources/`; nothing missing is invented — unknown values stay `null` and are listed in the plan's `review` as `missing`, interpretations as `assumption`, contradictions as `ambiguity`; the time a course approval lasts goes in `course_valid_months`, and rules that cannot be expressed (attempt limits) are kept as text in `rules`. The format is in the [plan format reference](../src/nexo/data/skills/nexo-degree/references/plan-format.md).

## Prerequisite semantics

Each subject has two separate requirement expressions:

- `requires.enroll` — what you need to **enroll in the course**;
- `requires.final` — what you need to **sit for the final exam**. It also applies when you pass by promotion (Nexo warns if you record a promotion while it is unmet, and records it).

Each expression combines:

| Expression | Met when |
|---|---|
| `{"subject": "MAT1", "level": "course"}` | MAT1's course is approved (or MAT1 is passed) |
| `{"subject": "MAT1", "level": "passed"}` | MAT1 is passed: final passed, promoted, equivalence, or course approved when it has no final |
| `{"all": [...]}` or a list | every item |
| `{"any": [...]}` | at least one item |
| `{"credits": 120}` | the credits of your passed subjects (and of counted subjects outside the plan) reach 120 |
| `{"count": 3, "level": "passed", "from": [...]}` | 3 of the listed subjects (without `from`: 3 of the plan's other subjects; the subject itself never counts) |
| `{"year": 2, "level": "passed"}` | every mandatory subject of official year 2 (except the subject that has the requirement) |
| `{"condition": "english"}` | you marked the plan condition (language test, internship, thesis defense) as met |

No university's rules are built in: whether a prerequisite needs the course or the final, whether a subject can be promoted (`promotion`), whether it has a final at all (`final_exam`) or can be taken as a free exam (`free_exam`) all come from the plan, and unknown is a value of its own.

Validation explains problems instead of producing misleading unlocks. A **prerequisite cycle** ("A needs B, B needs A") is reported with its path, at the right level: A's final needing B's course while B's enrollment needs A's course is *not* a cycle (course A, course B, then final A). Subjects that no trajectory could ever pass (an impossible credit requirement, or depending on a cycle) are reported too. A plan with errors cannot be imported or confirmed.

## Academic states and history

History is a list of events; status is computed from all of them, so a later success never erases an earlier failure.

| Event | Outcomes |
|---|---|
| `course` attempt | `in-progress`, `passed` (course approved, final pending), `promoted` (subject passed without a final), `failed`, `withdrawn` (counted as an attempt, not as a failure), `expired` (the approval ended before you passed the final: the course must be taken again) |
| `final` exam | `passed`, `failed`, `absent`; optionally a free exam (`--free`) |
| `equivalence` | `passed` (subject credited) or `course` (only the course credited); with where it comes from |

Each event can carry a grade (number or the institution's text), a date and/or a period, a note, and an exception. None of them is required, and none is ever filled in for you.

Computed per subject:

| | Values |
|---|---|
| status | `passed`, `course-approved` (final pending), `in-progress`, `failed` (to retake), `available`, `locked` |
| course | `none`, `in-progress`, `passed`, `promoted`, `failed`, `equivalence`, `not-taken` (passed through a free exam) |
| final | `pending`, `passed`, `failed`, `not-required` |
| passed by | `final`, `promotion`, `equivalence`, `course` (no final) |
| attempts | course attempts and failures, final attempts and failures |
| enroll / final | met or not, what is missing, and whether it is open now |
| what remains | the steps left to pass it |
| unlocks | subjects whose enrollment or final requirements name it |

`nexo degree status --term 1` lists only what can be enrolled in that term of the year: subjects of the term, annual ones (they begin in term 1) and those whose plan gives no term. Without `--term`, each open subject shows its own.

`nexo degree status` also gives two averages over the grades you recorded, one with the grades that passed each subject and one that counts failed finals too, to compare with your transcript. Institutions compute averages in different ways: if neither matches, trust the transcript.

**Consistency checks.** Nexo refuses, unless you give an explicit exception, a final for a promoted subject, a final for a subject without a final, a final without an approved course (unless it is a free exam), a promotion the plan forbids, a second passed final, a new course attempt for a passed subject, and a second course in progress. An exception is recorded with your explanation (`--exception "..."`), so legitimate cases — an old regime, a registrar's decision, an old record — are never blocked. A failed course after an approved one is refused with a hint, because it usually means that the approval expired. Missing prerequisites in the recorded history, a missing grade, a final passed with no more than another one was failed with, or a future date are warnings only: history is often recorded out of order or incomplete.

**Corrections.** `amend` changes an event's outcome, grade, date, period, note, free flag or source and keeps the previous values with the date and reason; `void` marks an event as a mistake (it stays in the file and the summary, struck through). Nothing is deleted. An amended event is checked against the history recorded before it, so correcting an old grade is not refused because of what came later; changing an outcome warns about the later events of the same subject. An exception already on the event keeps covering it; a new exception replaces it and the previous one is kept in the revisions. Events are read in the order they happened. When one has a date and another only a period, the year decides between them, and the order in which you recorded them when the year is the same. An attempt in progress stays open until a later course outcome for the same subject closes it.

## Personal roadmap

Plan subjects for personal periods (`2026-1`, `2027-2`, any label; they sort naturally, so `2026-2` comes before `2026-10`), defer them, or clear them. Take subjects from any official year at the same time, earlier or later; the official year never moves. In the graph, the **Roadmap** tab shows one lane per period with what you took (from your history) and what you planned, plus lanes for available-but-unplanned, planned without a period and deferred subjects; drag subjects between lanes. Planned subjects whose enrollment requirements are not met by what is done, in progress or planned for an earlier period are flagged as **planning conflicts** (an `any` requirement is met by any one of its options).

Electives are subjects with `kind: "elective"` in a `group` with a minimum number of subjects or credits; choosing one is planning or passing it. Subjects outside the plan (an exchange, another degree, an extra course) are added with `nexo degree extra` and recorded like any other; their credits count toward credit requirements only with `--counts`.

## Curriculum versions and degree changes

A confirmed plan is never rewritten. When the university changes the curriculum, or you change plan or degree, the agent imports the new plan with a new id (and `"supersedes"`), reviews and confirms it, then previews the move:

```sh
nexo degree use example-engineering-2026 --map MAT1=MATH-101 --map OLD9= --json   # preview
nexo degree use example-engineering-2026 --map MAT1=MATH-101 --map OLD9= --yes
```

Subjects are mapped by explicit `--map OLD=NEW` (from the official equivalence table), then by the same id, then by the same name; `OLD=` means no equivalent. Two old subjects may lead to the same new one, and the preview says so; one old subject that became two is mapped to one of them and the other is recorded as an equivalence. The preview lists every mapping and the subjects with history that would have no equivalent. Applying it changes the active plan and records the migration; **events are not rewritten** — each keeps the plan and subject it was recorded under, and status follows the recorded maps. History with no equivalent stays visible as *outside the plan*. Your planning moves along the map; planning for subjects with no equivalent (or whose equivalent already has planning) is kept in the migration record instead. Old plans stay in `Plans/`.

## The graph

**In Obsidian.** Run *Nexo: Degree plan* from the command palette (⌘P / Ctrl-P), or click the graduation cap in the left ribbon. The graph opens in an Obsidian tab, following Obsidian's language and its light or dark theme. It needs the `obsidian` package (Nexo Navigator) next to `degree`; there is nothing to start or stop: each change runs `nexo degree api` and is saved when you make it. When your agent records something while the tab is open, the tab shows it. If Obsidian cannot find the `nexo` command, the tab says so; repair Nexo with your agent, or set its path in *Settings › Nexo Navigator › Nexo command*.

**In a browser.** Ask your agent: *"Open my degree graph."* It runs `nexo degree open` in the background: a small server on `127.0.0.1` (any free port, or `--port`) that prints the address and opens your browser (`--no-browser` only prints it). The address carries a one-time token, so bookmark nothing; ask again whenever you want it. Every change is saved when you make it; closing the tab loses nothing, and stopping the server (the agent, or Ctrl-C) closes the app.

The page is built from Nexo City's parts: a rail on the left (the progress panel, search, edit plan, theme), the top bar with the tabs, a status filter under it, the board, and a panel for the selected subject. A subject's colour is its status and appears only on the subject: green passed, amber final pending, white in progress, outlined available, dashed locked, red to retake.

- **Graph.** Columns by official year (entry or admission courses, year `0`, first; subjects without an official year last), rows by term, one card per subject with its status, grade, failed attempts and plan. Select a subject to light up its full prerequisite chain (white) and everything it unlocks (amber); connections are hidden otherwise so large plans stay readable (the zoom column's last button shows every connection). Enrollment requirements are solid lines, final-exam requirements dashed. Drag to pan, Ctrl/⌘ + wheel or the buttons to zoom, `/` to search, Esc to clear, `f` to fit.
- **Filters** by status, final open or planned (under the top bar); search by name or code and a progress panel by year, credits, groups and conditions (left).
- **Detail panel**: status by dimension, requirements with what is met, what remains, what it unlocks, the full history, and actions: record a course result, a final exam, an equivalence; plan; correct or void any record; mark conditions. Double-click a subject to record its next result directly. Each change is checked first; errors ask for an explanation to record an exception, warnings ask for a second click.
- **List**, **Roadmap** and **History** tabs.
- English or Spanish (from Obsidian's or the browser's language), dark or light theme, usable on narrow screens.

### Editing the plan in the graph

**Edit plan** (the pencil in the rail) turns the graph into an editor; with no plan yet the graph starts there, after asking for the degree's name, institution, plan year and number of years.

- **Add a subject**: *+ Add subject* at the bottom of a year column (code, name, year, term, credits, mandatory/elective/optional, elective group, whether it has a final, can be promoted or taken free — each can stay *unknown* — and notes). Double-click a subject, or *Edit subject*, to change it; *Delete* removes it together with the requirements that name it.
- **Every subject**: from the plan's panel, set whether every subject can be promoted, has a final or can be taken free, in one change.
- **Connect subjects**: drag the ◆ on the right edge of a subject onto the subject that needs it, then choose whether it is needed to enroll or to take the final, and whether the course approved or the subject passed is required. The detail panel lists each requirement with × to remove it and a picker to add one.
- **Apply**: edits go to a draft (`Plans/<id>-r2.json`, …) while the graph shows how your history would look under it; the plan you follow and your history do not change. *Apply changes* (*Confirm plan* the first time) confirms the draft and makes it the plan you follow, moving your history to it exactly like a curriculum change: records of a deleted subject stay in your history, outside the plan. *Discard changes* sets the draft back to the plan you follow; *Done* leaves the draft for later.

Requirements with options or counts (`any`, `count`, credits, whole years, conditions), group minimums, plan conditions and rules are shown but changed through your agent. Agents use the same operations with `nexo degree edit '<json>'`. A whole change can be undone with `nexo vault rollback` while nothing changed the files since ([Managed updates](how-to/updates.md#undo-a-change)); a wrong record is better corrected with `amend` or `void`, which keep the previous values.

The page loads nothing from the internet. In Obsidian it talks only to the `nexo` command, through the Nexo Navigator plugin; in the browser, its API accepts only requests with the random token from the printed address, from the loopback address, as JSON; a change made elsewhere since the page last read your data is refused ("reload and try again") instead of being overwritten.

## Data storage, backup and recovery

Plans and progress are plain JSON and the summary is Markdown, inside your vault: readable without Nexo, portable, and backed up with the vault (Git, Time Machine, a sync service). No database. Every write takes the vault lock and runs as a journaled transaction that writes `Progress.json` and `Roadmap.md` together and refuses to overwrite a file changed since it was read; an interrupted write is rolled back by the next Nexo command or `nexo vault recover`. `Roadmap.md` carries a hash of what Nexo wrote: once you edit it by hand, Nexo stops updating it and says so (delete or rename it to get the summary back). Nexo never rewrites a `Progress.json` it cannot read completely: it reports the problem instead.

## Troubleshooting

| Message | Meaning and fix |
|---|---|
| "The degree roadmap is not set up in this vault" | ask your agent to set it up (`nexo degree init`) |
| "No active plan yet" | import and confirm a plan |
| "prerequisite cycle: A (enroll) → B (enroll) → A (enroll)" | the draft has a loop; check the source table, usually a misread column |
| "Plan X is confirmed and never rewritten" | import the corrected plan with a new id and move to it with `nexo degree use` |
| "… already passed", "promoted: it needs no final exam" (refused) | probably a mistake; if it really happened, repeat with `--exception "why"` |
| "Your academic data changed since it was read" | something else (another window, your agent) changed it; the page reloads, try again |
| "Roadmap.md was edited by hand" | Nexo left your edits alone; delete or rename the file to get the generated summary back |
| "Progress.json has problems" | the file was edited by hand into an invalid state; fix the reported field or restore it from a backup |
| The graph does not open | ask your agent to open it again; it runs `nexo degree open --no-browser` and gives you the address (the token is part of it) |
| "Nexo's command line was not found" (Obsidian) | ask your agent to repair Nexo, or set the path of `nexo` in *Settings › Nexo Navigator › Nexo command* (the installer puts it in `~/.local/bin`) |
| "The installed nexo is older than this plugin" (Obsidian) | ask your agent to update Nexo |
| "Missing or wrong token" in the page | the server was restarted; use the new address |
| *Apply changes* lists problems | the draft has a cycle, an unknown reference or no subjects; fix them in the editor (they are listed in the detail panel) |
| "This draft has errors the editor cannot fix" | a draft written by hand or by an agent is invalid; ask your agent to correct `Plans/<id>.json` |

## Limitations

- **Course approvals that expire.** With `course_valid_months` in the plan, Nexo warns when an approval may have ended; it does not end it, because extensions and calendars vary. You record `expired` when it happens.
- Other rules that depend on time or attempts (a maximum number of final attempts, prerequisites that change by term) are text in `rules`. `nexo degree status` lists them, so the answer to "what can I take?" never hides them.
- One degree per degree folder. Two degrees at once need two folders (a second vault, or set the other one up with `--folder` in another vault).
- Free exams are supported per subject; plan-wide policies about them are text.
- Checking that a plan was extracted correctly from a PDF is the agent's work with you; Nexo can only check that it is consistent.
- The graph runs in Obsidian on the desktop, or in a browser on the same machine as Nexo; it does not run in Obsidian mobile. `Roadmap.md` is readable anywhere your vault syncs.
- Messages computed by the CLI (warnings, refusals) are in English; the interface itself follows Obsidian's or the browser's language (English or Spanish).
- The graph's editor changes subjects and simple requirements; complex requirements, group minimums, conditions and rules go through the agent. A subject's code cannot change once it exists (history refers to it): delete it and add it again, or ask the agent for a plan change with a mapping.

## What is tested

`tests/test_degree.py` covers, on invented plans, validation, cycles and unreachable subjects, table conversion, versions and moving history between them, every kind of record with its corrections, enrollment and finals, credits and conditions, loading a transcript at once, the editor, the local server and the commands; `tests/test_install_script.py` covers installing and removing the package. The graph's look and drag actions are checked by hand on the demo vault, and the Obsidian tab was checked in Obsidian 1.15.

## For developers

- `src/nexo/degree_plan.py` (pure): plan normalization and validation (requirement trees, references, reachability fixpoint and cycle search on the course/passed level graph), and plans from tables.
- `src/nexo/degree_record.py` (pure): progress normalization, `Evaluation` (status from events, requirement checking with what is missing), planning conflicts and recording rules (`check_event`).
- `src/nexo/degree.py`: the commands that read and write the vault (`init`, `check_file`, `convert`, `import_plan`, `confirm`, `use`, `status`, `show`, `change`) and the summary renderer; `src/nexo/degree_editor.py`: the plan editor (`edit_plan`).
- `src/nexo/degree_app.py`: the standard-library HTTP server; `src/nexo/data/degree-app/` the page (`index.html`, `app.js`, `app.css`, no build step). The page holds no academic rules: it renders `status` (with the draft preview) and sends changes to `change` (`/api/change`) and `edit_plan` (`/api/plan`).
- `scripts/degree_demo.py <new folder> [--open]` builds a synthetic vault with a plan and a realistic history for visual checks.
- `src/nexo/data/demo/degree.json` is a synthetic 38-subject plan.
