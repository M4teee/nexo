#!/usr/bin/env python3
"""A synthetic vault with only the study calendar, for screenshots and visual checks (see `nexo demo`).

Usage: PYTHONPATH=src python scripts/calendar_demo.py <new folder> [--open]
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nexo.demo import build_calendar  # noqa: E402
from nexo.vault import initialize_vault  # noqa: E402


def build(folder):
    folder = Path(folder).expanduser().absolute()
    initialize_vault(folder)
    build_calendar(folder)
    return folder


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--open", action="store_true", help="open the calendar afterwards")
    args = parser.parse_args()
    if args.folder.exists() and any(args.folder.iterdir()):
        parser.error("{} is not empty".format(args.folder))
    vault = build(args.folder)
    print("Demo vault: {}".format(vault))
    if args.open:
        from nexo import calendar_app
        calendar_app.serve(vault, 0, browser=False)


if __name__ == "__main__":
    main()
