# Getting started

Half an hour with Nexo: first the semester of an invented student, so you can see a plan react to a missed evening without risking anything of yours, then your own degree. For each step you will find **what you say** to your agent and **what it runs**; you can also type the commands yourself.

The outputs are real, from Nexo 0.2.0 on 22 December 2026. The demo moves its dates to the day you create it, so yours will differ. Long outputs are cut where you see `…`.

## Before you start

You need Python 3.11 or newer. If Nexo is [installed](installation.md), use `nexo`. To try it from a clone without installing anything:

```sh
git clone https://github.com/M4teee/nexo.git && cd nexo
alias nexo="PYTHONPATH='$PWD/src' python3 -m nexo"
```

Then work in a folder you can delete afterwards:

```sh
mkdir ~/nexo-tutorial && cd ~/nexo-tutorial
```

```powershell
# Windows (PowerShell; or run directly from the clone with $env:PYTHONPATH = "src"; py -m nexo ..., or in CMD: set PYTHONPATH=src)
git clone https://github.com/M4teee/nexo.git; cd nexo
$NexoSrc = "$PWD\src"; function nexo { $env:PYTHONPATH = $NexoSrc; py -m nexo @args }
mkdir "$HOME\nexo-tutorial"; cd "$HOME\nexo-tutorial"
```

## 1. A semester in progress

```console
$ nexo demo demo
Demo vault: /…/nexo-tutorial/demo
Everything in it is invented. Delete the folder when you are done.
…
$ nexo degree open --vault demo
```

The degree graph opens in your browser: subjects by year, colored by status. Click one to see what it needs and what it unlocks. `nexo calendar open --vault demo` shows the semester. Both stop with Ctrl-C.

If you use Obsidian, open the `demo` folder as a vault and enable community plugins: *Nexo: Degree plan* and *Nexo: Study calendar* in the command palette show the same pages in tabs. Obsidian looks for the installed `nexo` command, so this part needs the installation.

## 2. What can I take next?

> **You:** What can I enroll in next term?

```console
$ nexo degree status --vault demo
…
Mandatory subjects passed: 11 of 32
Credits: 72 of 242
In progress: CS303 Computer Networks, CS304 Theory of Computation, IND301 Economics for Engineers
Can enroll: CS305 Software Engineering II (term 2), EL505 Data Engineering, EL506 Mobile Development, MAT202 Numerical Methods (term 2), PHY201 Physics II (term 1)
Can take the final: CS204 Operating Systems, CS301 Databases, MAT103 Calculus II, PHY101 Physics I
Average: 8 over 10 graded subjects (7.08 counting failed finals)
! CS306 is planned for 2027-2 but needs CS204 passed first (not planned)
Rules of the plan that Nexo does not check:
  - Promotion requires a grade of 7 or more in every partial exam; otherwise the course is approved and the final is pending.
```

The answer is computed from the plan and the history, not remembered by the model. Rules that Nexo cannot check are listed, so you know what to look at yourself. With `--term 1` it lists only what starts in that term.

> **You:** I passed the Operating Systems final yesterday with a 7.

```console
$ nexo degree record CS204 final passed --grade 7 --date 2026-12-21 --vault demo
…
  CS204 Operating Systems: course-approved → passed
  no longer a warning: CS306 is planned for 2027-2 but needs CS204 passed first (not planned)
Preview: nothing written (add --yes to record it).
```

This was a preview, with what the change means for your degree. **Every change to your degree, calendar and projects works like this**: the agent shows you the result, and repeats it with `--yes` when you agree. Commands that only add a new note or link write at once.

```console
$ nexo degree record CS204 final passed --grade 7 --date 2026-12-21 --vault demo --yes
```

Run `degree status` again: 12 of 32, and `CS306` no longer has a warning.

## 3. A plan that survives a bad week

> **You:** What do I study these days?

```console
$ nexo calendar agenda --days 3 --vault demo
Tue 2026-12-22
  14:00-17:00 class                  Theory of Computation · Lecture
  18:00-18:30 review      planned    Computer Networks · Review · Unit 2  [net-u2@r2]
  18:40-19:40 theory      planned    Economics for Engineers · Chapter 1  [econ-u1@3]
Wed 2026-12-23
  08:00-10:00 class                  Computer Networks · Tutorial
  18:00-18:30 practice    planned    Computer Networks · Practical 1  [net-tp1@2]
  18:40-19:10 assignment  planned    Theory of Computation · Assignment 1 · Automata  [toc-a1@4]
…
```

The code in brackets is the id of the session.

> **You:** I can't study tonight. And they moved the Networks midterm to the 30th.

```console
$ nexo calendar change '{"action": "exception", "id": "tonight", "from": "2026-12-22", "to": "2026-12-22", "windows": []}' --vault demo --yes
$ nexo calendar change '{"action": "exam", "id": "net-mid", "date": "2026-12-30"}' --vault demo --yes
$ nexo calendar plan --vault demo
Plan version 3 from 2026-12-22 to 2027-02-18 (repair): 70 sessions, 3125 min.
Compared with the active plan: 63 kept, 6 moved, 1 new, 0 removed.
Because: exam net-mid moved from 2027-01-01 to 2026-12-30; availability, classes or settings changed
Changes:
  moved    Computer Networks · Review · Unit 2: 2026-12-22 18:00 → 2026-12-25 18:30
  moved    Economics for Engineers · Chapter 1: 2026-12-22 18:40 → 2026-12-26 10:40
  moved    Computer Networks · Prepare · Midterm 1: 2026-12-30 18:00 → 2026-12-27 10:40
  moved    Economics for Engineers · Chapter 2: 2026-12-26 10:40 → 2026-12-30 18:00
  moved    Economics for Engineers · Chapter 2: 2026-12-27 10:40 → 2026-12-31 20:30
  moved    Economics for Engineers · Review · Chapter 2: 2026-12-31 20:30 → 2027-01-02 10:50
  new      Computer Networks · Prepare · Midterm 1: 2026-12-29 19:10
The whole plan:
…
Status: planned. Show the user this plan; accept it with --yes (same options).
```

> On **Windows PowerShell 5.1**, double quotes inside inline JSON arguments are dropped, so `nexo calendar change '{...}'` fails there. Write the changes as a JSON list in a file (say `changes.json`) and run `nexo calendar batch changes.json --vault demo --yes` (PowerShell 7.3+ and Git Bash take the inline form).

Of 70 sessions, 63 stay where they were: Nexo repairs the plan instead of making another one. The midterm is nearer, so its preparation takes the days before it, and Economics waits, its second chapter still after the first. If something does not fit before its date, the preview says what, how many minutes are missing and what you could do; it never drops it in silence. Accept it, and ask why a session is where it is:

```console
$ nexo calendar plan --vault demo --yes
$ nexo calendar explain toc-a1@4 --vault demo
{
  …
  "why": [
    "Theory of Computation needs 9% of your free time until 2026-12-27 (due 2026-12-28 23:59).",
    "Day budget 60 of 180 free min (pace 26% + 15% buffer).",
    "Kept where it was: still valid in this revision."
  ]
}
```

What you did or missed is recorded with `nexo calendar log`, by session: `completed`, `partial --minutes 40`, `missed`.

> **You:** I want this on my phone.

```console
$ nexo calendar export --output study.ics --vault demo
```

Import `study.ics` in any calendar app. It is a copy: export it again when the plan changes.

## 4. Your own degree

Your agent does this from the PDF of your official plan. Here you give it a table, so that you can see every step. Create a vault and save the first subjects of a degree as `plan.csv`:

```csv
id,name,year,term,credits,enroll_course,enroll_passed,final_passed
MAT1,Calculus I,1,1,8,,,
ALG1,Algebra,1,1,6,,,
PRO1,Programming I,1,1,8,,,
MAT2,Calculus II,1,2,8,MAT1,,MAT1
PRO2,Programming II,1,2,8,PRO1,,PRO1
PHY1,Physics I,2,1,8,MAT2,MAT1,MAT2
```

`enroll_course` says which courses must be approved to enroll, `enroll_passed` which subjects must be passed (final included), and `final_passed` which ones you need before the final exam.

> **You:** Import my degree plan.

```console
$ nexo init Notes
$ nexo degree init --vault Notes --yes
$ nexo degree convert plan.csv --output draft.json --id my-degree --degree "My degree"
$ nexo degree import draft.json --vault Notes --yes
$ nexo degree confirm my-degree --vault Notes --yes
```

`convert` prints every requirement in words and warns about what is missing (here, the institution, the year of the plan and its source). This is the moment to compare it with the official document: a confirmed plan is not edited, a correction is a new version.

> **You:** Here is my transcript, load it.

The agent turns it into a list of what happened, in order. Save this as `transcript.json`:

```json
[
  {"action": "record", "subject": "MAT1", "kind": "course", "outcome": "passed", "period": "2026-1"},
  {"action": "record", "subject": "MAT1", "kind": "final", "outcome": "failed", "grade": 3, "date": "2026-07-20"},
  {"action": "record", "subject": "MAT1", "kind": "final", "outcome": "passed", "grade": 7, "date": "2026-08-03"},
  {"action": "record", "subject": "PRO1", "kind": "course", "outcome": "promoted", "grade": 9, "period": "2026-1"}
]
```

```console
$ nexo degree batch transcript.json --vault Notes
ok   1. record MAT1 course passed
        warning: no grade recorded (it can be added later)
ok   2. record MAT1 final failed 3 2026-07-20
ok   3. record MAT1 final passed 7 2026-08-03
ok   4. record PRO1 course promoted 9

What it means:
  MAT1 Calculus I: available → passed
  PRO1 Programming I: available → passed
  MAT2 Calculus II: locked → available
  PRO2 Programming II: locked → available

Preview of 4 changes; nothing written (add --yes to record them).
$ nexo degree batch transcript.json --vault Notes --yes
$ nexo degree status --vault Notes
…
Mandatory subjects passed: 2 of 6
Credits: 16 of 46
In progress: none
Can enroll: ALG1 Algebra (term 1), MAT2 Calculus II (term 2), PRO2 Programming II (term 2)
Can take the final: none
Average: 8 over 2 graded subjects (6.33 counting failed finals)
```

Compare the averages with the ones in your transcript: if they match, nothing was lost on the way. The failed final stays in the history.

## 5. When something is wrong

A mistake is corrected with its reason and stays visible: `nexo degree void e0002 --reason "wrong subject" --vault Notes` (each event has an id, shown by `nexo degree show MAT1 --vault Notes`), or `amend` to change a grade or a date. A plan version is never rewritten either: `nexo calendar history --vault demo` lists them.

The last changes can also be undone whole: `nexo vault rollback demo` lists them, and with the id of one it undoes it.

Every write is all or nothing. If the computer turns off in the middle of one, the next command puts the files back as they were. That is not a backup: put your vault under Git or in your usual [backup](guides/backup-and-recovery.md).

## Clean up

```sh
cd .. && rm -rf nexo-tutorial     # only the folder you created for this
```

```powershell
# Windows (PowerShell)
cd ..; Remove-Item -Recurse -Force nexo-tutorial
```

## Next

- [Install Nexo](installation.md) with your own vault, new or existing. Your agent does it with you.
- [Degree roadmap](degree.md) and [Study calendar](calendar.md): everything they do, and their limits.
- [Skills](skills.md): notes from slides and lectures, study sessions, and the rest of what you can ask.
- [Vault and agent tasks, step by step](guides/vault-tutorial.md): the vault's structure, updates, task contracts for a repository, extensions and recovery.
