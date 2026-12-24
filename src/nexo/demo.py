"""An invented student's vault (`nexo demo`): a degree plan with its history and the current semester's calendar.

Everything is synthetic (``data/demo``): no real curriculum, grades, schedules or person. Dates follow the clock, so the
demo always shows a semester in progress.
"""

import json
import re
import shutil
import sys
from datetime import date, timedelta
from importlib import resources
from pathlib import Path

from . import academic_calendar as cal
from . import degree
from .errors import ConflictError
from .osfiles import WINDOWS
from .transaction import quoted
from .vault import initialize_vault

DATA = resources.files("nexo") / "data" / "demo"
PLAN_ID = "example-systems-2024"
FIRST_MONDAY = date(2027, 3, 1)  # of the semester in semester.json
PRESENT = 2025  # the year of the history whose second term is in progress
# The semester's subjects are the ones in progress in the degree: id and name of each, and what its content is called.
SAME_SUBJECTS = {"calc": ("CS303", "Computer Networks"), "phys": ("IND301", "Economics for Engineers"),
                 "prog": ("CS304", "Theory of Computation"), "hist": ("reading-group", "Reading group")}
SAME_IDS = {"calc": "net", "phys": "econ", "prog": "toc", "hist": "reading"}  # what the ids of the content start with
SAME_CONTENT = (("Mechanics", "Chapter"), ("Linked lists", "Automata"), ("Trees", "Grammars"))

# (subject, kind, outcome, grade, period, date, extra)
HISTORY = [
    ("MAT101", "course", "passed", 6, "2023-1", None, {}),
    ("MAT102", "course", "promoted", 8, "2023-1", None, {}),
    ("CS101", "course", "promoted", 9, "2023-1", None, {}),
    ("GEN101", "course", "passed", 7, "2023-1", None, {}),
    ("MAT101", "final", "failed", 2, "2023-2", "2023-07-20", {}),
    ("MAT101", "final", "passed", 6, "2023-2", "2023-12-11", {}),
    ("MAT103", "course", "failed", None, "2023-2", None, {"note": "left after the second partial"}),
    ("PHY101", "course", "passed", 7, "2023-2", None, {}),
    ("CS102", "course", "promoted", 8, "2023-2", None, {}),
    ("MAT104", "course", "passed", 6, "2023-2", None, {}),
    ("MAT104", "final", "absent", None, "2024-1", "2024-02-20", {}),
    ("MAT104", "final", "passed", 7, "2024-1", "2024-03-05", {}),
    ("MAT103", "course", "passed", 7, "2024-1", None, {}),
    ("CS201", "course", "promoted", 9, "2024-1", None, {}),
    ("CS202", "course", "passed", 8, "2024-1", None, {}),
    ("ENG201", "equivalence", "passed", None, "2024-1", "2024-04-02", {"source": "Language institute certificate"}),
    ("CS202", "final", "passed", 8, "2024-2", "2024-07-15", {}),
    ("CS203", "course", "promoted", 10, "2024-2", None, {}),
    ("CS204", "course", "passed", 6, "2024-2", None, {}),
    ("MAT201", "course", "passed", 7, "2024-2", None, {}),
    ("PHY101", "final", "failed", 3, "2025-1", "2025-02-18", {}),
    ("CS301", "course", "passed", 8, "2025-1", None, {}),
    ("CS302", "course", "promoted", 8, "2025-1", None, {}),
    ("CS303", "course", "in-progress", None, "2025-2", None, {}),
    ("IND301", "course", "in-progress", None, "2025-2", None, {}),
    ("CS304", "course", "in-progress", None, "2025-2", None, {}),
]
PLANNING = [("PHY201", "2026-1"), ("MAT202", "2026-1"), ("CS306", "2026-2"), ("CS305", "2026-2")]


def _moved(ops, offset):
    """The change list with every date moved by ``offset``."""
    return json.loads(re.sub(r"\d{4}-\d{2}-\d{2}", lambda m: (date.fromisoformat(m.group(0)) + offset).isoformat(),
                             json.dumps(ops)))


def build_degree(folder, today=None):
    """Set up the degree roadmap of an existing vault with the example plan and history."""
    today = today or date.today()
    years = today.year - PRESENT - (today.month < 7)

    def later(text):
        return re.sub(r"^\d{4}", lambda m: str(int(m.group(0)) + years), text) if text else text

    degree.init(folder, yes=True)
    with resources.as_file(DATA / "degree.json") as plan:
        degree.import_plan(plan, folder, yes=True, today=today)
    degree.confirm(PLAN_ID, folder, yes=True, today=today)
    ops = [dict(action="record", subject=sid, kind=kind, outcome=outcome, grade=grade, period=later(period),
                date=later(when), **extra) for sid, kind, outcome, grade, period, when, extra in HISTORY]
    ops += [{"action": "schedule", "subject": sid, "planning": "planned", "period": later(period)} for sid, period in PLANNING]
    ops += [{"action": "schedule", "subject": "MAT301", "planning": "deferred"}]
    degree.change_batch(ops, folder, yes=True)


def build_calendar(folder, today=None, match_degree=False):
    """Set up the study calendar of an existing vault: a semester that started two weeks ago, planned and studied."""
    today = today or date.today()
    start = today - timedelta(days=today.weekday() + 14)
    ops = _moved(json.loads((DATA / "semester.json").read_text(encoding="utf-8")), start - FIRST_MONDAY)
    if match_degree:
        for op in ops:
            if op["action"] == "subject":
                op["id"], op["name"] = SAME_SUBJECTS[op["id"]]
                if op["id"].isupper():
                    op["degree_subject"] = op["id"]
            elif op.get("subject"):
                op["subject"] = SAME_SUBJECTS[op["subject"]][0]
            for old, new in SAME_CONTENT:
                if op.get("title"):
                    op["title"] = op["title"].replace(old, new)
        ops = json.loads(re.sub(r'"({})-'.format("|".join(SAME_IDS)), lambda m: '"{}-'.format(SAME_IDS[m.group(1)]), json.dumps(ops)))
    cal.init(folder, yes=True)
    cal.change_batch(ops, folder, yes=True, today=start)
    first = cal.plan(folder, yes=True, today=start)
    # most sessions done, one missed, one partial, some longer than planned
    for n, sess in enumerate(s for s in first["sessions"] if s["date"] < today.isoformat()):
        status, extra = "completed", {}
        if n == 2:
            status = "missed"
        elif n == 5:
            status, extra = "partial", {"minutes": 30, "remaining": 45}
        elif n % 4 == 0:
            extra = {"minutes": sess["minutes"] + 20, "understanding": 3}
        cal.change(dict({"action": "log", "session": sess["id"], "status": status}, **extra), folder, yes=True,
                   today=date.fromisoformat(sess["date"]))
        if status != "missed" and n % 3:   # some of it was counted with the study timer
            cal.change({"action": "pomodoro", "session": sess["id"], "count": max(1, round(sess["minutes"] / 30)), "date": sess["date"]},
                       folder, yes=True, today=date.fromisoformat(sess["date"]))
    cal.plan(folder, yes=True, today=today, reason="weekly revision")


def build(folder, today=None):
    """Create the demo vault in a new or empty folder."""
    folder = Path(folder).expanduser().absolute()
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        raise ConflictError("{} already exists and is not empty; choose another folder for the demo.".format(folder))
    initialize_vault(folder)
    build_degree(folder, today)
    build_calendar(folder, today, match_degree=True)
    # From a clone, before installing, there is no `nexo` command: show one that works.
    source = Path(__file__).resolve().parents[1]
    nexo, where = "nexo", quoted(str(folder))
    if not shutil.which("nexo") and WINDOWS:  # for PowerShell, the terminal that Windows opens
        nexo = '$env:PYTHONPATH = "{}"; & "{}" -m nexo'.format(source, sys.executable)
    elif not shutil.which("nexo"):
        nexo = "PYTHONPATH={} {} -m nexo".format(quoted(str(source)), quoted(sys.executable))
    return {"ok": True, "vault": str(folder), "status": "created",
            "note": "Everything in it is invented. Delete the folder when you are done.",
            "try": ["{} degree open --vault {}".format(nexo, where),
                    "{} calendar open --vault {}".format(nexo, where),
                    "open the folder as a vault in Obsidian"]}


def render(result):
    return "\n".join(["Demo vault: {}".format(result["vault"]), result["note"], "", "Try:"]
                     + ["  " + line for line in result["try"]])
