"""The demo vault: every day of the year, valid, invented and matched between the degree and the calendar."""

import io
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

from nexo import academic_calendar as cal
from nexo import calendar_views, degree, demo
from nexo.audit import audit_vault
from nexo.cli import main
from nexo.osfiles import WINDOWS


TUTORIAL = Path(__file__).resolve().parents[1] / "docs" / "getting-started.md"
RUN = """
import datetime, sys
class day(datetime.date):
    today = classmethod(lambda cls: cls(2026, 12, 22))
class moment(datetime.datetime):  # the plan also counts the hours of today that are gone
    now = classmethod(lambda cls, tz=None: cls(2026, 12, 22, 9, tzinfo=tz))
datetime.date, datetime.datetime = day, moment
from nexo.cli import main
sys.exit(main(sys.argv[1:]))
"""


@unittest.skipUnless(TUTORIAL.is_file(), "the documentation is not part of the installed package")
class TutorialTests(unittest.TestCase):
    def test_every_output_of_the_tutorial_is_what_nexo_prints(self):
        blocks = re.findall(r"```(console|csv|json)\n(.*?)```", TUTORIAL.read_text(encoding="utf-8"), re.S)
        checked = 0
        with tempfile.TemporaryDirectory() as tmp:
            here = Path(tmp).resolve() / "nexo-tutorial"
            here.mkdir()
            env = dict(os.environ, NEXO_CONFIG=str(here / "none.toml"), PYTHONPATH=os.pathsep.join(filter(None, (str(Path(cal.__file__).parents[1]), os.environ.get("PYTHONPATH")))))
            for kind, text in blocks:
                if kind != "console":
                    (here / {"csv": "plan.csv", "json": "transcript.json"}[kind]).write_text(text, encoding="utf-8")
                    continue
                for command, shown in re.findall(r"^\$ nexo (.*)\n((?:(?!\$ ).*\n)*)", text, re.M):
                    if " open " in command:
                        continue
                    done = subprocess.run([sys.executable, "-c", RUN, *shlex.split(command)], cwd=here, env=env, capture_output=True, text=True)
                    with self.subTest(command=command):
                        self.assertEqual((done.returncode, done.stderr), (0, ""))
                        printed, rest = done.stdout.replace(str(here.parent), "/…"), 0
                        if WINDOWS:  # the tutorial shows the paths of macOS and Linux
                            printed = printed.replace("\\", "/")
                        for part in re.split(r"^[ ]*…\n", shown, flags=re.M):  # an ellipsis alone in its line leaves lines out
                            self.assertIn(part, printed[rest:])
                            rest = printed.index(part, rest) + len(part)
                        checked += 1
        self.assertGreaterEqual(checked, 15)


class DemoTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def test_the_demo_shows_a_semester_in_progress_whatever_the_date(self):
        for day in (date(2026, 12, 22), date(2027, 2, 28), date(2028, 2, 29), date(2027, 7, 1)):
            with self.subTest(day=day.isoformat()):
                vault = self.root / day.isoformat()
                demo.build(vault, day)
                audit = audit_vault(vault)
                self.assertTrue(audit["ok"], audit)
                running = {sid for sid, s in degree.status(vault)["subjects"].items()
                           if s["state"] == "in-progress"}
                self.assertEqual({"CS303", "CS304", "IND301"}, running)
                board = calendar_views.status(vault, today=day)
                self.assertLessEqual(running, {s["degree_subject"] for s in board["subjects"]})
                self.assertEqual([], board["replan"]["reasons"])
                sessions = [e for e in calendar_views.agenda(vault, first=day - timedelta(days=14), last=day + timedelta(days=14),
                                                  today=day)["entries"] if e.get("item")]
                self.assertTrue(any(e["date"] >= day.isoformat() for e in sessions), "nothing left to study")
                self.assertTrue(any(e["status"] == "completed" for e in sessions), "nothing studied yet")

    def test_the_command_refuses_a_folder_with_something_in_it(self):
        (self.root / "mine.md").write_text("mine", encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(["demo", str(self.root), "--json"])
        self.assertNotEqual(0, code)
        self.assertIn("not empty", json.loads(out.getvalue())["error"])
        self.assertEqual(["mine.md"], [p.name for p in self.root.iterdir()])

    def test_the_command_says_how_to_open_it(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(0, main(["demo", str(self.root / "v")]))
        self.assertIn("nexo calendar open --vault", out.getvalue())

    def test_from_a_clone_it_shows_commands_that_work_there(self):
        with mock.patch("shutil.which", return_value=None):
            shown = demo.build(self.root / "a folder")["try"][0]
        shell = ["powershell", "-NoProfile", "-Command"] if WINDOWS else ["sh", "-c"]
        done = subprocess.run([*shell, shown.replace("degree open", "degree status")], capture_output=True, text=True,
                              cwd=self.root, env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Can enroll", done.stdout)


if __name__ == "__main__":
    unittest.main()
