# Calendar changes (`nexo calendar change` and `nexo calendar batch`)

Each change is a JSON object with an `action`. `change` takes one; `batch` takes a list and applies all or none. Both
preview without `--yes`. Ids use letters, digits, `.`, `_` and `-` (no `@`) and are unique across subjects, items,
classes, exams, events and exceptions. Dates are `YYYY-MM-DD`, times `HH:MM` (24 h, local time).

## Inputs

Creating and updating are the same action: an existing id is updated with the fields given; a new id is created.

| Action | Fields (required in bold) |
|---|---|
| `subject` | **`id`**, **`name`**, `auto` (default true: planned automatically), `priority` 1–5 (3), `difficulty` 1–5 (3), `weekly_minutes`, `max_daily_minutes`, `days` (preferred weekdays), `windows` (preferred times), `balance` (theory share 0–1), `session_minutes`, `target` (a wished end date: it gives way, with a warning, when the work does not fit; for a real deadline use `due` or an exam), `degree_subject` (id in the degree roadmap), `course_folder`, `color` (`#rrggbb`), `notes`, `archived` |
| `item` | **`id`**, **`subject`**, **`title`**, `kind` (`theory`, `reading`, `practice`, `exercises`, `assignment`, `project`, `custom`; default theory), `minutes` (estimate; null uses the default), `due`, `due_time`, `start` (not before), `after` (item ids), `optional`, `order`, `unit`, `topics` (list), `source` (where it comes from), `notes`, `archived` |
| `class` | **`id`**, **`subject`**, **`day`** (`mon`…`sun`), **`start`**, **`end`**, `title`, `from`, `until`, `cancelled` (dates), `location`, `buffer_minutes` |
| `exam` | **`id`**, **`subject`**, **`date`**, `kind` (`exam`, `midterm`, `final`, `quiz`, `oral`, `presentation`), `title`, `start`, `end`, `covers` (item ids; omitted = the whole subject), `notes` |
| `event` | **`id`**, **`title`**, **`date`**, `kind` (`personal`, `milestone`, `deadline`, `other`), `start`, `end`, `subject`, `blocks` (default true: no study during it), `notes` |
| `availability` | `day` + `windows` (`[["18:00", "21:00"]]`), or `week` (`{"mon": [...], ...}`) |
| `exception` | **`id`**, **`from`**, `to`, `windows` (`[]` = unavailable), `note` — holidays and temporary changes |
| `settings` | any of `session_minutes`, `min_session_minutes`, `max_session_minutes`, `break_minutes`, `max_consecutive_minutes`, `long_break_minutes`, `max_daily_minutes` (number or per weekday), `max_subject_minutes_per_day`, `buffer` (0–1), `horizon_days`, `deadline_margin_days`, `exam_prep_days`, `exam_prep_ratio`, `review` (`none`, `light`, `spaced`), `class_buffer_minutes`, `default_minutes` (per kind), `adapt_estimates`, `auto_replan`, and `pomodoro`: any of `focus`, `short_break`, `long_break` (minutes), `rounds` (until the long break), `auto` (go on by itself), `sound` |
| `remove` | **`what`** (`subject`, `item`, `class`, `exam`, `event`, `exception`), **`id`** — refused for anything with history or references |
| `archive` | **`what`** (`subject`, `item`), **`id`**, `archived` (default true) |

## Study log

| Action | Fields |
|---|---|
| `log` | **`session`**, **`status`** (`completed`, `partial`, `missed`, `cancelled`, `deferred`, `in-progress`), `minutes` (actual), `remaining` (minutes left of the item), `item_done` (`true` closes the item, `false` says that it needs more time), `understanding` 1–5, `difficulty` 1–5, `topics`, `exercises`, `note`, `until` (deferred), `date` |
| `study` | **`item`**, `minutes`, `date`, … — study done outside any planned session |
| `pomodoro` | at most one of `session`, `item`, `subject`, `project`; `count` 1–24 (1), `minutes` of each one (default: the `focus` setting), `complete` (default true; false for one that was left early), `date`, `start`, `note`, `key` (sent twice with the same key, it counts once) |
| `amend` | **`record`**, **`reason`**, and the fields to correct (previous values are kept) |
| `void` | **`record`** (or the id of a pomodoro), **`reason`** (the record stays, marked void) |

A partial needs `minutes` or `remaining`. A completed session credits the minutes that were planned for it, whatever
it took: the actual `minutes` only measure the pace. If the user finished the session but not the content, add
`item_done: false` or use `partial` with `remaining`. Completed, partial and missed sessions must be today or earlier. A session
recorded as completed, partial, missed, cancelled or deferred is corrected with `amend`, not logged again.

The pomodoros of a session write one record of it, `in-progress` until they reach what was planned and `completed` then.
Each credits its minutes and its share of the short break. If the user or you already recorded the session, that record
stays and only the time is added. Those of an `item` credit it like `study`; those of a `subject` or a `project` count
time and nothing else.

## The active plan

`move` and `add` take a date from today on, not before the active plan starts; study that already happened is a `study` or
`log` record.

| Action | Fields |
|---|---|
| `move` | **`session`**, **`date`**, `start` (default: first free time), `minutes`, `lock` (default true) |
| `lock` / `unlock` | **`session`** — a locked session stays where it is in every revision; if it is after the exam or the due date the plan warns and does not count it: tell the user. A session that the user added without an `item` cannot be unlocked |
| `add` | **`subject`** or **`item`**, **`date`**, **`start`**, **`minutes`**, `title`, `type` — a session you place yourself (locked) |

Example list for `batch`:

```json
[
  {"action": "availability", "week": {"mon": [["18:00", "21:00"]], "sat": [["10:00", "13:00"]]}},
  {"action": "subject", "id": "calc", "name": "Calculus I", "priority": 4},
  {"action": "item", "id": "calc-u1", "subject": "calc", "kind": "theory", "title": "Unit 1 · Limits", "order": 1},
  {"action": "item", "id": "calc-tp1", "subject": "calc", "kind": "practice", "title": "Practical 1", "minutes": 90, "after": ["calc-u1"]},
  {"action": "class", "id": "calc-lec", "subject": "calc", "day": "mon", "start": "08:00", "end": "10:00"},
  {"action": "exam", "id": "calc-mid", "subject": "calc", "kind": "midterm", "date": "2027-04-20", "covers": ["calc-u1", "calc-tp1"]}
]
```
