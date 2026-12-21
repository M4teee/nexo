#!/usr/bin/env python3
"""Build a synthetic vault with a degree plan and a realistic academic history, for demos and visual checks.

Usage: PYTHONPATH=src python scripts/degree_demo.py <new folder> [--open]

Everything is invented (tests/fixtures/degree/example-systems-2024.json): no real curriculum, grades or person.
"""

import argparse
import os
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nexo import degree  # noqa: E402
from nexo.vault import initialize_vault  # noqa: E402

PLAN = ROOT / "tests" / "fixtures" / "degree" / "example-systems-2024.json"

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
]
PLANNING = [("PHY201", "2026-1"), ("CS304", "2026-1"), ("MAT202", "2026-1"), ("CS306", "2026-2"), ("CS305", "2026-2")]


def build(folder):
    folder = Path(folder).expanduser().absolute()
    initialize_vault(folder)
    degree.init(folder, yes=True)
    degree.import_plan(PLAN, folder, yes=True)
    degree.confirm("example-systems-2024", folder, yes=True)
    for sid, kind, outcome, grade, period, when, extra in HISTORY:
        op = dict(action="record", subject=sid, kind=kind, outcome=outcome, grade=grade, period=period, date=when, **extra)
        result = degree.change(op, folder, yes=True)
        if result.get("status") != "applied":
            raise SystemExit("could not record {}: {}".format(op, result))
    for sid, period in PLANNING:
        degree.change({"action": "schedule", "subject": sid, "planning": "planned", "period": period}, folder, yes=True)
    degree.change({"action": "schedule", "subject": "MAT301", "planning": "deferred"}, folder, yes=True)
    return folder


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder")
    parser.add_argument("--open", action="store_true", help="serve the degree graph afterwards")
    args = parser.parse_args()
    if os.path.exists(args.folder):
        raise SystemExit("{} exists; choose a new folder".format(args.folder))
    vault = build(args.folder)
    print("demo vault: {}".format(vault))
    print("today: {}".format(date.today()))
    if args.open:
        from nexo import degree_app
        degree_app.serve(vault, 0, browser=False)


if __name__ == "__main__":
    main()
