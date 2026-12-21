#!/usr/bin/env python3
"""Build a synthetic vault with a study calendar, an accepted plan and some study history, for demos and visual checks.

Usage: PYTHONPATH=src python scripts/calendar_demo.py <new folder> [--open]

Everything is invented (tests/fixtures/calendar/example-semester.json): no real subjects, schedules or person. The
fixture's dates are moved so that the semester starts on the Monday of two weeks ago.
"""

import argparse
import json
import os
import re
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nexo import academic_calendar as cal  # noqa: E402
from nexo.vault import initialize_vault  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "calendar" / "example-semester.json"
ANCHOR = date(2027, 3, 1)  # the fixture's first Monday


def shifted(ops, offset):
    text = json.dumps(ops)
    move = lambda m: (date.fromisoformat(m.group(0)) + offset).isoformat()  # noqa: E731
    return json.loads(re.sub(r"\d{4}-\d{2}-\d{2}", move, text))


def build(target):
    today = date.today()
    start = today - timedelta(days=today.weekday() + 14)
    initialize_vault(target)
    cal.init(target, yes=True)
    ops = shifted(json.loads(FIXTURE.read_text(encoding="utf-8")), start - ANCHOR)
    cal.change_batch(ops, target, yes=True, today=start)
    first = cal.plan(target, yes=True, today=start)
    # two weeks of history: most sessions done, one missed, one partial, one longer than planned
    for n, sess in enumerate(s for s in first["sessions"] if s["date"] < today.isoformat()):
        status, extra = "completed", {}
        if n == 2:
            status = "missed"
        elif n == 5:
            status, extra = "partial", {"minutes": 30, "remaining": 45}
        elif n % 4 == 0:
            extra = {"minutes": sess["minutes"] + 20, "understanding": 3}
        cal.change(dict({"action": "log", "session": sess["id"], "status": status}, **extra), target, yes=True,
                   today=date.fromisoformat(sess["date"]))
    cal.plan(target, yes=True, today=today, reason="weekly revision")
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--open", action="store_true", help="open the calendar afterwards")
    args = parser.parse_args()
    if args.folder.exists() and any(args.folder.iterdir()):
        parser.error("{} is not empty".format(args.folder))
    build(args.folder)
    print("Demo vault: {}".format(args.folder))
    if args.open:
        os.execvp(sys.executable, [sys.executable, "-m", "nexo", "calendar", "open", "--vault", str(args.folder)])


if __name__ == "__main__":
    main()
