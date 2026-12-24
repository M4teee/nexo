#!/usr/bin/env python3
"""Build a synthetic vault with a project workspace in progress, for demos, screenshots and visual checks.

Usage: PYTHONPATH=src python scripts/work_demo.py <new folder> [--open]

Everything is invented (tests/fixtures/work/demo-project.json): a made-up notes API with a tiny repository created
inside the folder. The feature workflow is taken to its review stage the way an agent would: discovery, approved
requirements, a decision, an approved implementation prompt, an implementation session, one failing test run that
sends the run back to implementation, the fix, and a passing test run captured by Nexo.

A second project, "Campus Shuttle", belongs to an invented course (tests/fixtures/work/course-project.json): the
assignment and theory live in the course folder, the code in its own repository, and the kickoff is complete. It waits
at the planning stage, with its lanes computed and one item of the assignment still without a task.
"""

import argparse
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nexo import work  # noqa: E402
from nexo.vault import initialize_vault  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "work" / "demo-project.json"
COURSE_FIXTURE = FIXTURE.with_name("course-project.json")
P = "notes-api"
COURSE = "25-Courses/Software Engineering"
COURSE_NOTES = {
    "Home.md": "---\ntype: course\nstatus: active\n---\n\n# Software Engineering\n\nAn invented course.\n\n## Projects\n\n"
               "- [[20-Projects/Workspace/campus-shuttle/Project|Campus Shuttle]]\n",
    "practice/Assignment.md": "# Assignment\n\n1. Students book and cancel a seat.\n2. Only the owner sees a booking.\n"
                              "3. Occupancy report per route.\n4. Written report with the design decisions.\n",
    "practice/Rubric.md": "# Rubric\n\nDesign 40, working app 40, defence 20.\n",
    "theory/Layered architecture.md": "# Layered architecture\n\nPresentation, domain, data access.\n",
}

EXPORT_BUG = '''import csv
import io


def export_csv(notes):
    out = io.StringIO()
    writer = csv.writer(out)
    for note in notes:
        writer.writerow([note["id"], note["title"], note["body"]])
    return out.getvalue()
'''

EXPORT_FIXED = '''import csv
import io


def export_csv(notes):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["id", "title", "body"])
    for note in notes:
        writer.writerow([note["id"], note["title"], note["body"]])
    return out.getvalue()
'''

TEST = '''import unittest

from notes.export import export_csv


class ExportTest(unittest.TestCase):
    def test_header_row(self):
        text = export_csv([{"id": 1, "title": "Hello", "body": "World"}])
        self.assertEqual(text.splitlines()[0], "id,title,body")


if __name__ == "__main__":
    unittest.main()
'''


def git_init(repo):
    (repo / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")
    for args in (["init", "-q"], ["add", "."], ["-c", "user.name=Demo", "-c", "user.email=demo@example.org",
                                                 "commit", "-q", "-m", "Initial commit"]):
        subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)
    return repo


def course_project(target, vault):
    """A course in the vault, its repository beside it, and the project that joins them."""
    for name, text in COURSE_NOTES.items():
        path = vault / COURSE / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    repo = target / "campus-shuttle"
    (repo / "shuttle").mkdir(parents=True)
    (repo / "shuttle" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "README.md").write_text("# Campus Shuttle\n\nA synthetic course project for Nexo's demo.\n", encoding="utf-8")
    git_init(repo)
    ops = json.loads(COURSE_FIXTURE.read_text(encoding="utf-8"))
    ops[0]["repository"] = str(repo)
    result = work.change_batch(ops, None, vault, yes=True)
    if not result.get("ok"):
        raise SystemExit(json.dumps(result, indent=2)[:4000])


def repository(folder):
    repo = folder / "notes-api"
    (repo / "notes").mkdir(parents=True)
    (repo / "tests").mkdir()
    (repo / "notes" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "notes" / "export.py").write_text(EXPORT_BUG, encoding="utf-8")
    (repo / "tests" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "tests" / "test_export.py").write_text(TEST, encoding="utf-8")
    (repo / "README.md").write_text("# Notes API\n\nA synthetic project for Nexo's demo.\n", encoding="utf-8")
    return git_init(repo)


def apply(vault, *ops):
    result = work.change_batch(list(ops), P, vault, yes=True)
    if not result.get("ok", True) or result.get("applied") is False:
        raise SystemExit(json.dumps(result, indent=2)[:4000])
    return result


def build(target):
    target = target.resolve()
    vault = target / "vault"
    initialize_vault(vault)
    work.init(vault, yes=True)
    work.change_batch(json.loads(FIXTURE.read_text(encoding="utf-8")), None, vault, yes=True)
    repo = repository(target)
    apply(vault, {"action": "project.update", "repository": str(repo), "stack": ["python", "sqlite"]})

    # Ideation: the outcome is recorded, not the conversation.
    apply(vault,
          {"action": "session.start", "kind": "ideation", "title": "Export design", "runtime": "claude-code"},
          {"action": "session.report", "id": "S-1", "state": "closed",
           "summary": "CSV with a header row, UTF-8, stable column order; JSON export later.",
           "artifacts": ["REQ-1", "ADR-1"]})

    # Feature workflow W-1 for T-2: discovery, requirements (approved by the user), architecture.
    apply(vault, {"action": "run.complete", "run": "W-1", "outputs": ["SPEC-1"], "note": "problem confirmed"})
    apply(vault, {"action": "run.complete", "run": "W-1", "outputs": ["REQ-1"]},
          {"action": "run.approve", "run": "W-1", "by": "user"})
    apply(vault, {"action": "run.complete", "run": "W-1", "outputs": ["ADR-1"]})

    # T-1 (the format) is done and verified by a review.
    apply(vault,
          {"action": "task.criteria", "id": "T-1", "criterion": "c1", "met": True},
          {"action": "task.move", "id": "T-1", "to": "in_review"},
          {"action": "evidence.add", "kind": "review", "status": "passed", "summary": "format agreed", "tasks": ["T-1"], "by": "user"},
          {"action": "task.move", "id": "T-1", "to": "done"})

    # Plan: an implementation prompt generated from the project, approved by the user.
    apply(vault, {"action": "prompt.generate", "type": "feature", "task": "T-2", "run": "W-1"})
    apply(vault, {"action": "prompt.approve", "id": "P-1", "version": 1, "by": "user", "accept_gaps": True})
    apply(vault, {"action": "run.complete", "run": "W-1"})

    # Implementation in a separate session, started from the approved prompt.
    apply(vault,
          {"action": "session.start", "kind": "implementation", "prompt": "P-1", "runtime": "claude-code",
           "parent": "S-1", "task": "T-2", "run": "W-1"},
          {"action": "task.move", "id": "T-2", "to": "in_progress"})
    apply(vault,
          {"action": "session.report", "id": "S-2", "summary": "GET /export implemented.",
           "implemented": ["export_csv"], "files": ["notes/export.py"], "tests": ["tests pass"], "state": "reported"},
          {"action": "task.move", "id": "T-2", "to": "in_review"})
    apply(vault, {"action": "run.complete", "run": "W-1"})

    # Verification: Nexo runs the tests. The first run fails (no header row) and the run goes back.
    test = [sys.executable, "-m", "unittest", "-q"]
    apply(vault, {"action": "project.update", "check_commands": {"test": [shlex.join(test)]}, "by": "user"})
    work.evidence_run(P, test, tasks=["T-2"], run="W-1", vault=vault, yes=True)
    apply(vault, {"action": "run.fail", "run": "W-1", "note": "test_header_row fails: no header row"})
    (repo / "notes" / "export.py").write_text(EXPORT_FIXED, encoding="utf-8")
    apply(vault, {"action": "run.complete", "run": "W-1", "note": "header row added"})
    work.evidence_run(P, test, tasks=["T-2"], run="W-1", vault=vault, yes=True)
    apply(vault, {"action": "run.complete", "run": "W-1"})
    apply(vault, {"action": "task.criteria", "id": "T-2", "criterion": "c1", "met": True})

    # Something else is moving: the search index is in progress.
    apply(vault, {"action": "task.move", "id": "T-4", "to": "in_progress"})
    # Ideas in the notebook: possibilities, not tasks.
    for idea in ("**Export as Markdown.** One file per note, to read them anywhere", "Remind me of notes I have not opened in a year"):
        work.add_idea(P, idea, vault)
    course_project(target, vault)
    return vault


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--open", action="store_true", help="open the workspace afterwards")
    args = parser.parse_args()
    if args.folder.exists() and any(args.folder.iterdir()):
        parser.error("{} is not empty".format(args.folder))
    vault = build(args.folder)
    print("Demo vault: {}".format(vault))
    if args.open:
        os.execvp(sys.executable, [sys.executable, "-m", "nexo", "work", "open", "--vault", str(vault)])


if __name__ == "__main__":
    main()
