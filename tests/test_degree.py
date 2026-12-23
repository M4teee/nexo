"""Degree plan, academic history, prerequisites and the local degree app (`nexo degree`).

Deterministic tests with synthetic curricula only (src/nexo/data/demo and plans built here). Whether an agent
extracts a real plan correctly from a PDF, and how the graph looks, are outside what a unit test can show: the
graph is checked visually (see docs/degree.md, "What is tested").
"""

import copy
import json
import os
import subprocess
import sys
import tempfile
import threading
import tomllib
import unittest
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

from nexo import degree as d
from nexo import degree_editor, degree_plan, degree_record
from nexo import degree_app
from nexo.config import validate_vault_config
from nexo.errors import ConflictError, ValidationError
from nexo.vault import adopt_vault, initialize_vault, validate_vault

REPO = Path(__file__).resolve().parents[1]
SRC = str(REPO / "src")
FIXTURE = REPO / "src" / "nexo" / "data" / "demo" / "degree.json"


def subj(sid, year=1, enroll=None, final=None, **extra):
    item = {"id": sid, "name": "Subject " + sid, "year": year, "credits": extra.pop("credits", 6)}
    item["requires"] = {"enroll": enroll, "final": final}
    item.update(extra)
    return item


def course(sid):
    return {"subject": sid, "level": "course"}


def passed(sid):
    return {"subject": sid, "level": "passed"}


def plan_doc(subjects, pid="test-plan", **extra):
    doc = {"schema": 1, "id": pid, "degree": "Bachelor of Testing", "institution": "Example University",
           "version": "2024", "sources": [{"title": "synthetic"}], "subjects": subjects}
    doc.update(extra)
    return doc


BASIC = [
    subj("A", 1, promotion=True),
    subj("B", 1, promotion=False),
    subj("C", 2, enroll=[course("A"), course("B")], final=[passed("A"), passed("B")]),
    subj("D", 2, enroll={"any": [passed("A"), passed("B")]}),
    subj("E", 3, enroll=[{"credits": 18}], final=[passed("C")]),
    subj("F", 3, enroll=[{"condition": "lang"}], final_exam=False),
]


class Env(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.saved = {k: os.environ.get(k) for k in ("NEXO_CONFIG", "XDG_CONFIG_HOME")}
        os.environ["NEXO_CONFIG"] = str(self.tmp / "config.toml")
        os.environ["XDG_CONFIG_HOME"] = str(self.tmp / "xdg")

    def tearDown(self):
        for key, value in self.saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self._tmp.cleanup()

    def write_plan(self, doc, name="draft.json"):
        path = self.tmp / name
        path.write_text(json.dumps(doc), encoding="utf-8")
        return path


class VaultCase(Env):
    """A standard vault with a confirmed, active plan."""

    plan = None

    def setUp(self):
        super().setUp()
        self.root = self.tmp / "vault"
        initialize_vault(self.root)
        d.init(self.root, yes=True)
        doc = self.plan or plan_doc(BASIC, conditions=[{"id": "lang", "text": "Language test"}])
        d.import_plan(self.write_plan(doc), self.root, yes=True)
        d.confirm(doc["id"], self.root, yes=True)
        self.folder = self.root / d.DEFAULT_FOLDER

    def rec(self, sid, kind, outcome, **extra):
        op = dict(action="record", subject=sid, kind=kind, outcome=outcome, **extra)
        return d.change(op, self.root, yes=True)

    def state(self):
        return d.status(self.root)

    def subject(self, sid):
        return self.state()["subjects"][sid]

    def progress_bytes(self):
        return (self.folder / d.PROGRESS).read_bytes()


# ---------------------------------------------------------------- plan import and validation

class PlanValidationTests(unittest.TestCase):
    def check(self, subjects, **extra):
        return degree_plan.normalize_plan(plan_doc(subjects, **extra))

    def test_valid_plan_and_summary(self):
        plan, errors, warnings = self.check(BASIC, conditions=[{"id": "lang", "text": "Language test"}])
        self.assertEqual(errors, [])
        summary = degree_plan.plan_summary(plan)
        self.assertEqual(summary["subjects"], 6)
        self.assertEqual(summary["years"], {"1": 2, "2": 2, "3": 2})
        self.assertEqual(summary["requirements"], 7)

    def test_fixture_is_valid(self):
        plan, errors, _ = degree_plan.normalize_plan(json.loads(FIXTURE.read_text()))
        self.assertEqual(errors, [])
        self.assertEqual(len(plan["subjects"]), 38)

    def test_missing_prerequisite_data_is_not_invented(self):
        plan, errors, warnings = self.check([subj("A"), subj("B", 2)])
        self.assertEqual(errors, [])
        self.assertIsNone(plan["subjects"][1]["requires"]["enroll"])
        self.assertIsNone(plan["subjects"][0]["promotion"])  # unknown stays unknown

    def test_unknown_references_and_duplicates(self):
        _, errors, _ = self.check([subj("A"), subj("A")])
        self.assertIn("duplicate subject id A", " ".join(errors))
        _, errors, _ = self.check([subj("B", enroll=[passed("Z")]), subj("C", enroll=[{"condition": "nope"}])])
        text = " ".join(errors)
        self.assertIn("unknown subject Z", text)
        self.assertIn("unknown condition nope", text)

    def test_self_reference(self):
        _, errors, _ = self.check([subj("A", enroll=[passed("A")])])
        self.assertTrue(any("cannot require itself" in e for e in errors))

    def test_enrollment_cycle_is_explained(self):
        _, errors, _ = self.check([subj("A", enroll=[course("B")]), subj("B", enroll=[course("A")]), subj("C", 2, enroll=[passed("A")])])
        cycles = [e for e in errors if e.startswith("prerequisite cycle")]
        self.assertEqual(len(cycles), 1)
        self.assertIn("A (enroll)", cycles[0])
        self.assertIn("B (enroll)", cycles[0])
        self.assertTrue(any(e.startswith("subject C: no trajectory") for e in errors))

    def test_cross_level_dependency_is_not_a_cycle(self):
        # A's final needs B's course and B's enrollment needs A's course: takeable in order A course, B course, A final.
        _, errors, _ = self.check([subj("A", final=[course("B")]), subj("B", enroll=[course("A")])])
        self.assertEqual(errors, [])

    def test_final_level_cycle(self):
        _, errors, _ = self.check([subj("A", final=[passed("B")]), subj("B", final=[passed("A")])])
        self.assertTrue(any("prerequisite cycle" in e and "pass" in e for e in errors))

    def test_impossible_credits(self):
        _, errors, _ = self.check([subj("A", credits=6), subj("B", 2, enroll=[{"credits": 100}])])
        self.assertTrue(any(e.startswith("subject B: no trajectory can enroll") for e in errors))

    def test_any_requirement_with_one_impossible_branch_is_reachable(self):
        _, errors, _ = self.check([subj("A", enroll=[course("B")]), subj("B", enroll=[course("A")]), subj("D"),
                                   subj("C", enroll={"any": [passed("A"), passed("D")]})])
        self.assertFalse(any("subject C" in e for e in errors))

    def test_suspicious_but_valid_plans_warn(self):
        plan, errors, warnings = degree_plan.normalize_plan({"schema": 1, "id": "w", "degree": "X", "subjects": [
            subj("A", 1, enroll=[passed("B")]), subj("B", 2), subj("C", 1, final_exam=False, promotion=True)]})
        self.assertEqual(errors, [])
        text = " ".join(warnings)
        self.assertIn("from a later year", text)
        self.assertIn("no source", text)
        self.assertIn("institution is missing", text)
        self.assertIn("promotion is meaningless", text)

    def test_requirement_shapes(self):
        errors = []
        self.assertEqual(degree_plan.normalize_requirement([passed("A")], "x", errors), passed("A"))
        self.assertEqual(degree_plan.normalize_requirement({"all": [course("A"), course("B")]}, "x", errors),
                         {"all": [course("A"), course("B")]})
        self.assertIsNone(degree_plan.normalize_requirement([], "x", errors))
        self.assertEqual(errors, [])
        degree_plan.normalize_requirement({"subject": "A", "level": "final"}, "x", errors)
        degree_plan.normalize_requirement({"weird": 1}, "x", errors)
        deep = passed("A")
        for _ in range(20):
            deep = {"all": [deep, course("B")]}
        degree_plan.normalize_requirement(deep, "x", errors)
        self.assertEqual(len(set(errors)), 3)

    def test_count_and_year_requirements(self):
        _, errors, _ = self.check([subj("A"), subj("B"), subj("C", 2, enroll={"count": 3, "from": ["A", "B"]})])
        self.assertTrue(any("needs 3 subjects" in e for e in errors))
        _, errors, _ = self.check([subj("A"), subj("C", 2, enroll={"year": 4})])
        self.assertTrue(any("no mandatory subject in year 4" in e for e in errors))

    def test_table_conversion(self):
        text = ("id;name;year;term;credits;promotion;enroll_course;enroll_passed;final_passed\n"
                "M1;Calculus I;1;1;8;no;;;\n"
                "M2;Calculus II;1;2;8,5;;M1;;M1\n"
                "P1;Physics;2;1;6;sí;M1 M2;;M1\n")
        doc = degree_plan.plan_from_table(text, {"id": "tbl", "degree": "Table degree"})
        plan, errors, _ = degree_plan.normalize_plan(doc)
        self.assertEqual(errors, [])
        by = {s["id"]: s for s in plan["subjects"]}
        self.assertEqual(by["M2"]["credits"], 8.5)
        self.assertIs(by["M1"]["promotion"], False)
        self.assertIs(by["P1"]["promotion"], True)
        self.assertEqual(by["P1"]["requires"]["enroll"], {"all": [course("M1"), course("M2")]})
        self.assertEqual(by["M2"]["requires"]["final"], passed("M1"))
        with self.assertRaises(ValidationError):
            degree_plan.plan_from_table("name;year\nX;1\n", {"id": "t", "degree": "x"})

    def test_the_separator_of_a_table_is_recognized(self):
        rows = [["id", "name", "enroll_course"], ["A", "Logic, sets; and more", ""], ["B", "Algebra", "A"]]
        for mark in (",", ";", "\t"):
            text = "\n".join(mark.join('"{}"'.format(cell) for cell in row) for row in rows)
            text = text.replace("Logic, sets; and more", "Logic")
            plan, errors, _ = degree_plan.normalize_plan(degree_plan.plan_from_table(text, {"id": "t", "degree": "x"}))
            self.assertEqual((errors, [s["name"] for s in plan["subjects"]]), ([], ["Logic", "Algebra"]), repr(mark))

    def test_text_of_what_is_missing(self):
        plan, _, _ = degree_plan.normalize_plan(plan_doc([subj("A"), subj("B")]))
        say = lambda level: degree_record.describe_missing([{"type": "subject", "id": "A", "level": level}], plan)  # noqa: E731
        self.assertIn("course approved", str(say("course")))
        self.assertNotIn("course approved", str(say("passed")))

    def test_a_term_is_an_integer_from_1_to_6(self):
        for term in (0, 7, 1.5, "1", True):
            _, errors, _ = degree_plan.normalize_plan(plan_doc([subj("A", term=term)]))
            self.assertTrue(errors, term)
        for term in (None, 1, 6):
            self.assertEqual(degree_plan.normalize_plan(plan_doc([subj("A", term=term)]))[1], [], term)

    def test_a_table_never_loses_a_column_in_silence(self):
        with tempfile.TemporaryDirectory() as tmp:
            table, out = Path(tmp) / "t.csv", Path(tmp) / "plan.json"
            table.write_text("id,name,year,prerequisites\nA,A,1,\nB,B,2,A\n", encoding="utf-8")
            result = d.convert(table, out, {"id": "t", "degree": "x"})
            self.assertIn("prerequisites", " ".join(result["warnings"]))
            self.assertEqual(result["review"][0]["kind"], "missing")
            self.assertIn("prerequisites", json.loads(out.read_text())["review"][0]["text"])


class ImportTests(Env):
    def setUp(self):
        super().setUp()
        self.root = self.tmp / "vault"
        initialize_vault(self.root)

    def test_init_plans_then_writes_and_keeps_config_on_updates(self):
        preview = d.init(self.root)
        self.assertEqual(preview["status"], "planned")
        self.assertFalse((self.root / d.DEFAULT_FOLDER).exists())
        d.init(self.root, yes=True)
        self.assertEqual(d.init(self.root)["status"], "already_set_up")
        config = tomllib.loads((self.root / ".nexo/config.toml").read_text())
        self.assertEqual(config["degree"], d.DEFAULT_FOLDER)
        from nexo.vault import config_bytes
        self.assertIn(b'degree = "25-Courses/Degree"', config_bytes(config))
        validate_vault(self.root)

    def test_config_rejects_bad_folders(self):
        base = {"schema_version": 1, "product_version": "0.1.0"}
        for bad in ("../x", ".hidden", 3):
            with self.assertRaises(ValidationError):
                validate_vault_config(dict(base, degree=bad))

    def test_custom_vault_needs_a_folder(self):
        other = self.tmp / "adopted"
        other.mkdir()
        (other / "note.md").write_text("mine")
        adopt_vault(other)
        with self.assertRaises(ValidationError):
            d.init(other, yes=True)
        d.init(other, folder="Uni/Degree", yes=True)
        self.assertTrue((other / "Uni/Degree/Progress.json").exists())
        self.assertEqual((other / "note.md").read_text(), "mine")

    def test_init_keeps_existing_files(self):
        (self.root / d.DEFAULT_FOLDER).mkdir(parents=True)
        (self.root / d.DEFAULT_FOLDER / "README.md").write_text("my readme")
        result = d.init(self.root, yes=True)
        self.assertIn(d.DEFAULT_FOLDER + "/README.md", result["keep"])
        self.assertEqual((self.root / d.DEFAULT_FOLDER / "README.md").read_text(), "my readme")

    def test_the_next_step_follows_the_plan(self):
        root = self.tmp / "vault"
        initialize_vault(root)
        d.init(root, yes=True)
        self.assertIn("nexo degree import", d.status(root)["next"])
        d.import_plan(self.write_plan(plan_doc(BASIC, conditions=[{"id": "lang", "text": "Language test"}])), root, yes=True)
        self.assertIn("nexo degree confirm test-plan", d.status(root)["next"])
        self.assertEqual(d.confirm("test-plan", root, yes=True)["plan"]["status"], "confirmed")

    def test_import_preview_draft_confirm_and_immutability(self):
        d.init(self.root, yes=True)
        draft = self.write_plan(plan_doc(BASIC, conditions=[{"id": "lang", "text": "Language test"}]))
        preview = d.import_plan(draft, self.root)
        self.assertEqual(preview["status"], "planned")
        self.assertFalse((self.root / d.DEFAULT_FOLDER / "Plans/test-plan.json").exists())
        d.import_plan(draft, self.root, yes=True)
        with self.assertRaises(ConflictError):
            d.import_plan(draft, self.root, yes=True)          # an existing draft needs --replace
        doc = plan_doc(BASIC + [subj("G", 4)], conditions=[{"id": "lang", "text": "Language test"}])
        d.import_plan(self.write_plan(doc, "fixed.json"), self.root, yes=True, replace=True)   # user correction
        self.assertEqual(d.status(self.root)["plans"][0]["subjects"], 7)
        self.assertEqual(d.confirm("test-plan", self.root)["status"], "planned")
        result = d.confirm("test-plan", self.root, yes=True)
        self.assertTrue(result["activate"])
        stored = json.loads((self.root / d.DEFAULT_FOLDER / "Plans/test-plan.json").read_text())
        self.assertEqual(stored["status"], "confirmed")
        with self.assertRaises(ConflictError):
            d.import_plan(draft, self.root, yes=True, replace=True)   # confirmed plans are never rewritten
        self.assertEqual(d.confirm("test-plan", self.root, yes=True)["status"], "already_confirmed")

    def test_invalid_draft_is_refused_without_writing(self):
        d.init(self.root, yes=True)
        result = d.import_plan(self.write_plan(plan_doc([subj("A", enroll=[passed("A")])])), self.root, yes=True)
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "invalid")
        self.assertEqual(d.status(self.root)["plans"], [])

    def test_commands_need_setup_and_an_active_plan(self):
        with self.assertRaises(ValidationError):
            d.change({"action": "record"}, self.root)
        d.init(self.root, yes=True)
        with self.assertRaises(ValidationError):
            d.change({"action": "record", "subject": "A", "kind": "course", "outcome": "passed"}, self.root)
        self.assertIn("next", d.status(self.root))

    def test_convert_never_overwrites(self):
        table = self.tmp / "t.csv"
        table.write_text("id,name,year\nA,Alpha,1\n")
        out = self.tmp / "draft.json"
        result = d.convert(table, out, {"id": "t", "degree": "Degree"})
        self.assertTrue(result["ok"])
        with self.assertRaises(ConflictError):
            d.convert(table, out, {"id": "t", "degree": "Degree"})


# ---------------------------------------------------------------- academic history and status

class HistoryTests(VaultCase):
    def test_a_slip_in_a_record_is_pointed_out(self):
        with self.assertRaisesRegex(ValidationError, "did you mean A"):
            self.rec("a", "course", "passed")
        self.rec("A", "course", "passed", grade=7)
        self.assertIn("far from the others", " ".join(self.rec("B", "course", "passed", grade=77)["warnings"]))
        self.assertIn("check it", " ".join(self.rec("A", "final", "passed", grade=0)["warnings"]))
        self.assertNotIn("check it", " ".join(self.rec("B", "final", "passed", grade=9)["warnings"]))

    def test_a_lost_course_approval_has_to_be_earned_again(self):
        self.assertEqual(self.rec("A", "course", "expired")["status"], "refused", "nothing to lose yet")
        self.rec("A", "course", "passed", grade=6, period="2022-1")
        self.rec("B", "course", "passed", grade=6, period="2022-1")
        self.rec("A", "final", "failed", grade=2, date="2022-08-01")
        self.assertTrue(self.subject("C")["enroll"]["ok"])
        refused = self.rec("A", "course", "failed", period="2024-1")
        self.assertEqual(refused["status"], "refused")
        self.assertIn("course expired", refused["errors"][0])
        self.assertTrue(self.rec("A", "course", "expired", date="2024-12-01")["applied"])
        s = self.subject("A")
        self.assertEqual((s["state"], s["academic"]["course"], s["academic"]["final"]), ("failed", "expired", "pending"))
        self.assertEqual((s["final"]["open"], s["enroll"]["open"], self.subject("C")["enroll"]["ok"]), (False, True, False))
        self.assertEqual(s["academic"]["attempts"], {"course": 1, "course_failed": 0, "final": 1, "final_failed": 1})
        self.rec("A", "course", "in-progress", period="2025-1")
        self.assertEqual(self.subject("A")["state"], "in-progress")
        self.assertEqual(self.rec("A", "course", "expired", period="2025-1")["status"], "refused")
        attempt = json.loads(self.progress_bytes())["events"][-1]["id"]
        d.change({"action": "amend", "event": attempt, "outcome": "passed", "grade": 8, "reason": "finished"}, self.root, yes=True)
        self.assertEqual((self.subject("A")["state"], self.subject("C")["enroll"]["ok"]), ("course-approved", True))

    def test_losing_a_course_does_not_undo_a_passed_subject(self):
        self.rec("A", "course", "promoted", grade=9, period="2022-1")
        self.assertEqual(self.rec("A", "course", "expired")["status"], "refused")
        plan, errors, _ = degree_plan.normalize_plan(plan_doc(BASIC, conditions=[{"id": "lang", "text": "Language test"}]))
        events = [dict(id="e{}".format(n), subject="B", plan="test-plan", kind=k, outcome=o, period=p)
                  for n, (k, o, p) in enumerate((("course", "passed", "2020-1"), ("final", "passed", "2020-2"), ("course", "expired", "2023-1")))]
        info = degree_record.Evaluation(plan, dict(degree_record.empty_progress(), active_plan="test-plan", events=events)).info["B"]
        self.assertEqual((errors, info["passed"], info["course_approved"]), ([], True, True))

    def test_an_approval_that_may_have_ended_is_mentioned_with_the_answer(self):
        plan, errors, _ = degree_plan.normalize_plan(plan_doc(BASIC, course_valid_months=30, rules=["Four attempts at each final."],
                                                    conditions=[{"id": "lang", "text": "Language test"}]))
        self.assertEqual(errors, [])
        progress = dict(degree_record.empty_progress(), active_plan="test-plan",
                        events=[dict(id="e1", subject="B", plan="test-plan", kind="course", outcome="passed", period="2020-1", date="2020-07-10")])
        said = lambda day: [w for w in degree_record.evaluate(plan, progress, day)["warnings"] if w.startswith("B:")]  # noqa: E731
        self.assertEqual(said(date(2023, 1, 31)), [])
        self.assertIn("ended on 2023-01-31", said(date(2023, 2, 1))[0])
        self.assertEqual(degree_plan.normalize_plan(plan_doc(BASIC, course_valid_months=0, conditions=[{"id": "lang", "text": "Language test"}]))[1][0][:19], "course_valid_months")
        result = dict(degree_record.evaluate(plan, progress), plan=plan, folder="x", set_up=True)
        self.assertIn("Rules of the plan that Nexo does not check:\n  - Four attempts", d.render_status(result))

    def test_averages_to_compare_with_the_transcript(self):
        self.assertEqual(self.state()["summary"]["average"], {"passed": None, "with_failed_finals": None, "graded": 0})
        self.rec("A", "course", "promoted", grade=9)
        self.rec("B", "course", "passed", grade=6)
        self.rec("B", "final", "failed", grade=2)
        self.rec("B", "final", "passed", grade=7)
        self.assertEqual(self.state()["summary"]["average"], {"passed": 8, "with_failed_finals": 6, "graded": 2})

    def test_course_passed_then_final_passed(self):
        self.assertEqual(self.subject("B")["state"], "available")
        self.rec("B", "course", "passed", grade=6, period="2025-1")
        s = self.subject("B")
        self.assertEqual(s["state"], "course-approved")
        self.assertTrue(s["final"]["open"])
        self.rec("B", "final", "passed", grade=7, date="2025-07-01")
        s = self.subject("B")
        self.assertEqual((s["state"], s["academic"]["how"], s["academic"]["grade"]), ("passed", "final", 7))
        self.assertFalse(s["final"]["open"])

    def test_promotion_without_final(self):
        self.rec("A", "course", "promoted", grade=9)
        s = self.subject("A")
        self.assertEqual((s["state"], s["academic"]["how"], s["academic"]["final"]), ("passed", "promotion", "not-required"))
        refused = d.change({"action": "record", "subject": "A", "kind": "final", "outcome": "passed"}, self.root, yes=True)
        self.assertEqual(refused["status"], "refused")
        self.assertIn("promoted", refused["errors"][0])

    def test_promotion_refused_when_the_plan_forbids_it(self):
        result = self.rec("B", "course", "promoted")
        self.assertEqual(result["status"], "refused")
        self.assertIn("cannot be promoted", result["errors"][0])

    def test_failed_course_retake_and_history_kept(self):
        self.rec("B", "course", "failed", period="2024-1")
        s = self.subject("B")
        self.assertEqual(s["state"], "failed")
        self.assertTrue(s["failed_retry"])
        self.assertTrue(s["enroll"]["open"])
        self.rec("B", "course", "in-progress", period="2024-2")
        self.assertEqual(self.subject("B")["state"], "in-progress")
        refused = self.rec("B", "course", "in-progress")
        self.assertEqual(refused["status"], "refused")
        progress = json.loads(self.progress_bytes())
        attempt = progress["events"][-1]["id"]
        d.change({"action": "amend", "event": attempt, "outcome": "passed", "grade": 6, "reason": "course finished"},
                 self.root, yes=True)
        s = self.subject("B")
        self.assertEqual(s["state"], "course-approved")
        self.assertEqual(s["academic"]["attempts"], {"course": 2, "course_failed": 1, "final": 0, "final_failed": 0})
        events = json.loads(self.progress_bytes())["events"]
        self.assertEqual(events[0]["outcome"], "failed")                       # the failure is still there
        self.assertEqual(events[1]["revisions"][0]["previous"]["outcome"], "in-progress")

    def test_multiple_failed_finals_then_pass(self):
        self.rec("B", "course", "passed")
        for grade in (2, 3):
            self.rec("B", "final", "failed", grade=grade)
        s = self.subject("B")
        self.assertEqual((s["state"], s["academic"]["final"]), ("course-approved", "failed"))
        self.assertTrue(s["failed_retry"])
        self.rec("B", "final", "absent")
        self.rec("B", "final", "passed", grade=8)
        s = self.subject("B")
        self.assertEqual((s["state"], s["academic"]["grade"]), ("passed", 8))
        self.assertEqual(s["academic"]["attempts"]["final"], 4)
        self.assertEqual(s["academic"]["attempts"]["final_failed"], 2)
        self.assertEqual(len([e for e in json.loads(self.progress_bytes())["events"] if e["kind"] == "final"]), 4)
        duplicate = self.rec("B", "final", "passed")
        self.assertEqual(duplicate["status"], "refused")

    def test_final_without_course_needs_free_exam_or_exception(self):
        refused = self.rec("B", "final", "passed")
        self.assertEqual(refused["status"], "refused")
        self.assertEqual(json.loads(self.progress_bytes())["events"], [])
        free = self.rec("B", "final", "passed", free=True, grade=5)
        self.assertEqual(free["status"], "applied")
        self.assertTrue(any("free exams" in w for w in free["warnings"]))   # the plan does not say
        s = self.subject("B")
        self.assertEqual((s["state"], s["academic"]["course"]), ("passed", "not-taken"))

    def test_exception_records_with_its_reason(self):
        result = self.rec("A", "final", "passed", exception="final taken under the old regime, confirmed by the registrar")
        self.assertEqual(result["status"], "applied")
        self.assertIn("registrar", json.loads(self.progress_bytes())["events"][0]["exception"])

    def test_equivalence(self):
        result = self.rec("C", "equivalence", "passed", source="Other University")
        self.assertEqual(result["status"], "applied")   # prerequisites are not demanded of an equivalence
        s = self.subject("C")
        self.assertEqual((s["state"], s["academic"]["how"]), ("passed", "equivalence"))
        self.rec("A", "equivalence", "course")
        s = self.subject("A")
        self.assertEqual(s["state"], "course-approved")
        self.assertTrue(any("where it comes from" in w for w in self.rec("B", "equivalence", "passed")["warnings"]))

    def test_partial_records_are_allowed_and_not_completed(self):
        result = self.rec("B", "course", "passed")
        self.assertTrue(any("no grade" in w for w in result["warnings"]))
        event = json.loads(self.progress_bytes())["events"][0]
        self.assertEqual((event["grade"], event["date"], event["period"]), (None, None, None))

    def test_subject_without_final_is_passed_by_course(self):
        d.change({"action": "condition", "condition": "lang", "met": True}, self.root, yes=True)
        self.rec("F", "course", "passed", grade=7)
        s = self.subject("F")
        self.assertEqual((s["state"], s["academic"]["how"]), ("passed", "course"))
        self.assertEqual(self.rec("F", "final", "passed")["status"], "refused")

    def test_void_and_amend_keep_everything(self):
        self.rec("B", "course", "passed", grade=6)
        events = json.loads(self.progress_bytes())["events"]
        with self.assertRaises(ValidationError):
            d.change({"action": "void", "event": events[0]["id"]}, self.root, yes=True)   # needs a reason
        d.change({"action": "void", "event": events[0]["id"], "reason": "wrong subject"}, self.root, yes=True)
        self.assertEqual(self.subject("B")["state"], "available")
        events = json.loads(self.progress_bytes())["events"]
        self.assertEqual(events[0]["void"]["reason"], "wrong subject")
        with self.assertRaises(ValidationError):
            d.change({"action": "void", "event": events[0]["id"], "reason": "again"}, self.root, yes=True)
        with self.assertRaises(ValidationError):
            d.change({"action": "amend", "event": "e9999", "grade": 4, "reason": "x"}, self.root, yes=True)

    def test_preview_writes_nothing(self):
        before = self.progress_bytes()
        result = d.change({"action": "record", "subject": "B", "kind": "course", "outcome": "passed"}, self.root)
        self.assertEqual(result["status"], "planned")
        self.assertEqual(self.progress_bytes(), before)

    def test_stale_revision_is_a_conflict(self):
        revision = self.state()["revision"]
        self.rec("B", "course", "passed")
        with self.assertRaises(ConflictError):
            d.change({"action": "record", "subject": "A", "kind": "course", "outcome": "passed"}, self.root, yes=True,
                     expected=revision)

    def test_invalid_input_is_refused(self):
        for op in ({"action": "record", "subject": "B", "kind": "course", "outcome": "great"},
                   {"action": "record", "subject": "B", "kind": "course", "outcome": "passed", "date": "2025-13-01"},
                   {"action": "record", "subject": "B", "kind": "nope", "outcome": "passed"},
                   {"action": "explode"}):
            with self.assertRaises(ValidationError):
                d.change(op, self.root, yes=True)
        for op in ({"action": "record", "subject": "ZZ", "kind": "course", "outcome": "passed"},
                   {"action": "record", "subject": "ZZ", "kind": "course", "outcome": "passed", "exception": "x"},
                   {"action": "schedule", "subject": ["B"], "planning": "planned"},
                   {"action": "void", "event": "e0001", "reason": {"why": 1}}):
            with self.assertRaises(ValidationError):    # never recorded, not even as an exception
                d.change(op, self.root, yes=True)

    def test_corrupt_progress_is_never_rewritten(self):
        path = self.folder / d.PROGRESS
        path.write_text('{"schema": 1, "events": [{"id": "x", "kind": "course"}]}')
        with self.assertRaises(ValidationError):
            self.rec("B", "course", "passed")
        self.assertIn('"id": "x"', path.read_text())


# ---------------------------------------------------------------- prerequisites and unlocking

class UnlockTests(VaultCase):
    def test_enrollment_needs_every_prerequisite(self):
        self.assertEqual(self.subject("C")["state"], "locked")
        self.rec("A", "course", "promoted")
        s = self.subject("C")
        self.assertEqual(s["state"], "locked")
        self.assertEqual(s["enroll"]["missing"], [{"type": "subject", "id": "B", "level": "course"}])
        self.rec("B", "course", "passed")
        self.assertEqual(self.subject("C")["state"], "available")

    def test_course_and_final_prerequisites_are_independent(self):
        self.rec("A", "course", "passed")        # A course approved, final pending
        self.rec("B", "course", "passed")
        self.rec("C", "course", "passed")        # C may be taken with A and B courses approved
        s = self.subject("C")
        self.assertEqual(s["state"], "course-approved")
        self.assertFalse(s["final"]["open"])     # but its final needs A and B passed
        self.assertEqual({m["id"] for m in s["final"]["missing"]}, {"A", "B"})
        self.rec("A", "final", "passed")
        self.assertFalse(self.subject("C")["final"]["open"])
        self.rec("B", "final", "passed")
        self.assertTrue(self.subject("C")["final"]["open"])

    def test_any_requirement(self):
        self.assertEqual(self.subject("D")["enroll"]["missing"][0]["type"], "any")
        self.rec("B", "course", "passed")
        self.assertEqual(self.subject("D")["state"], "locked")   # course is not enough: passed is required
        self.rec("A", "course", "promoted")
        self.assertEqual(self.subject("D")["state"], "available")

    def test_credits_and_condition_requirements(self):
        self.rec("A", "course", "promoted")
        self.rec("B", "course", "passed")
        self.rec("B", "final", "passed")
        s = self.subject("E")
        self.assertEqual(s["enroll"]["missing"], [{"type": "credits", "need": 18, "have": 12}])
        self.rec("D", "course", "promoted", exception="the plan does not say; the student did promote it")
        self.assertEqual(self.subject("E")["state"], "available")
        self.assertEqual(self.subject("F")["enroll"]["missing"], [{"type": "condition", "id": "lang"}])
        d.change({"action": "condition", "condition": "lang", "met": True, "date": "2025-03-01"}, self.root, yes=True)
        self.assertEqual(self.subject("F")["state"], "available")

    def test_passed_subject_with_locked_dependents(self):
        self.rec("A", "course", "promoted")
        status = self.state()
        self.assertEqual(status["subjects"]["A"]["state"], "passed")
        self.assertEqual(status["subjects"]["C"]["state"], "locked")
        self.assertEqual({u["id"] for u in status["subjects"]["A"]["unlocks"]}, {"C", "D"})

    def test_unmet_prerequisites_warn_but_do_not_hide_history(self):
        result = self.rec("C", "course", "in-progress")
        self.assertEqual(result["status"], "applied")
        self.assertTrue(any("enrollment requirements of C are not met" in w for w in result["warnings"]))
        self.assertEqual(self.subject("C")["state"], "in-progress")
        self.assertFalse(self.subject("C")["enroll"]["open"])

    def test_summary(self):
        self.rec("A", "course", "promoted")
        self.rec("B", "course", "passed")
        summary = self.state()["summary"]
        self.assertEqual((summary["mandatory_passed"], summary["mandatory"], summary["credits"]), (1, 6, 6))
        self.assertEqual(summary["final_open"], ["B"])
        self.assertIn("C", summary["enroll_open"])
        self.assertFalse(summary["complete"])

    def test_a_preview_says_what_it_means(self):
        event = {"action": "record", "subject": "A", "kind": "course", "outcome": "promoted", "free": False}
        planned = d.change(event, self.root)
        self.assertTrue(planned["effects"][0].startswith("A ") and planned["effects"][0].endswith(": available → passed"), planned["effects"])
        self.assertTrue(any(line.startswith("D ") and line.endswith("locked → available") for line in planned["effects"]), planned["effects"])
        self.assertIn("Preview: nothing written", d.render_change(planned))
        self.assertEqual(d.change_batch([event], self.root)["effects"], planned["effects"])

    def test_the_summary_of_a_term_has_only_what_begins_in_it(self):
        whole, plan = self.state()["summary"]["enroll_open"], {s["id"]: s["term"] for s in d.status(self.root)["plan"]["subjects"]}
        for term in (1, 2):
            result = d.status(self.root, term=term)
            self.assertEqual(result["term"], term)
            self.assertEqual(result["summary"]["enroll_open"], [sid for sid in whole if plan[sid] in (None, term) or (plan[sid] == "annual" and term == 1)])
            self.assertIn("Can enroll in term {}".format(term), d.render_status(result))


class CompletionTests(VaultCase):
    plan = plan_doc([subj("A"), subj("B", 2, enroll=[passed("A")]),
                     subj("X1", None, kind="elective", group="el", credits=3),
                     subj("X2", None, kind="elective", group="el", credits=3)],
                    pid="small", groups=[{"id": "el", "name": "Electives", "min_subjects": 1}],
                    conditions=[{"id": "thesis", "text": "Thesis defense"}])

    def test_degree_completion_needs_groups_and_conditions(self):
        for sid in ("A", "B"):
            self.rec(sid, "course", "passed")
            self.rec(sid, "final", "passed")
        summary = self.state()["summary"]
        self.assertEqual(summary["mandatory_passed"], 2)
        self.assertFalse(summary["complete"])
        self.rec("X2", "course", "promoted")
        self.assertTrue(self.state()["summary"]["groups"][0]["ok"])
        d.change({"action": "condition", "condition": "thesis", "met": True}, self.root, yes=True)
        self.assertTrue(self.state()["summary"]["complete"])

    def test_a_group_can_ask_for_credits(self):
        self.new = plan_doc([subj("X1", None, kind="elective", group="el", credits=3),
                             subj("X2", None, kind="elective", group="el", credits=4)],
                            pid="credits", groups=[{"id": "el", "name": "Electives", "min_credits": 7}])
        d.import_plan(self.write_plan(self.new), self.root, yes=True)
        d.confirm("credits", self.root, yes=True)
        d.use("credits", self.root, maps={}, yes=True)
        self.rec("X1", "course", "promoted")
        group = self.state()["summary"]["groups"][0]
        self.assertEqual((group["credits"], group["ok"]), (3, False))
        self.rec("X2", "course", "promoted")
        group = self.state()["summary"]["groups"][0]
        self.assertEqual((group["credits"], group["ok"]), (7, True))

    def test_only_an_extra_subject_that_counts_adds_credits(self):
        for sid, counts in (("EX1", True), ("EX2", False)):
            d.change({"action": "extra", "id": sid, "name": "Extra " + sid, "credits": 5, "counts": counts,
                      "institution": "Other University"}, self.root, yes=True)
            self.rec(sid, "final", "passed", grade=8)
        status = self.state()
        self.assertEqual(status["summary"]["credits"], 5)
        self.assertEqual({o["subject"] for o in status["outside"]}, {"EX1", "EX2"})

    def test_subjects_outside_the_plan(self):
        d.change({"action": "extra", "id": "EXCH1", "name": "Exchange course", "credits": 4, "counts": True,
                  "institution": "Other University"}, self.root, yes=True)
        self.rec("EXCH1", "final", "passed", grade=9)
        status = self.state()
        self.assertEqual(status["summary"]["credits"], 4)
        self.assertEqual(status["outside"][0]["subject"], "EXCH1")
        with self.assertRaises(ValidationError):
            d.change({"action": "extra", "id": "A", "name": "clash"}, self.root, yes=True)


# ---------------------------------------------------------------- personal roadmap

class NumberTests(unittest.TestCase):
    def test_grades_and_credits_are_real_numbers(self):
        for value in (float("nan"), float("inf"), -1, "-999", "1e999"):
            errors = []
            degree_plan.clean_grade(value, errors)
            self.assertTrue(errors, value)
        self.assertEqual((degree_plan.clean_grade("7,5", []), degree_plan.clean_grade("8", []), degree_plan.clean_grade("Passed", [])), (7.5, 8, "Passed"))
        for value in (float("nan"), float("inf"), -1):
            errors = []
            self.assertIsNone(degree_plan.clean_number(value, "credits", errors))
            self.assertTrue(errors, value)


class RoadmapTests(VaultCase):
    def test_planning_is_separate_from_the_official_plan(self):
        before = (self.folder / "Plans/test-plan.json").read_bytes()
        d.change({"action": "schedule", "subject": "E", "planning": "planned", "period": "2025-1"}, self.root, yes=True)
        self.assertEqual((self.folder / "Plans/test-plan.json").read_bytes(), before)
        s = self.subject("E")
        self.assertEqual((s["planning"], s["period"]), ("planned", "2025-1"))
        self.assertEqual(self.state()["plan"]["subjects"][4]["year"], 3)     # the official year never moves

    def test_early_subject_and_mixed_years(self):
        # A year-3 subject taken in the first period, together with year-1 subjects.
        d.change({"action": "condition", "condition": "lang", "met": True}, self.root, yes=True)
        for sid in ("A", "B", "F"):
            self.rec(sid, "course", "in-progress", period="2024-1")
        self.assertEqual(sorted(self.state()["summary"]["in_progress"]), ["A", "B", "F"])

    def test_delayed_and_deferred(self):
        d.change({"action": "schedule", "subject": "B", "planning": "deferred"}, self.root, yes=True)
        self.assertEqual(self.subject("B")["planning"], "deferred")
        self.assertEqual(self.subject("B")["state"], "available")      # availability is not planning
        d.change({"action": "schedule", "subject": "B", "planning": None}, self.root, yes=True)
        self.assertNotIn("B", json.loads(self.progress_bytes())["subjects"])

    def test_planning_conflicts(self):
        d.change({"action": "schedule", "subject": "C", "planning": "planned", "period": "2025-1"}, self.root, yes=True)
        d.change({"action": "schedule", "subject": "B", "planning": "planned", "period": "2025-2"}, self.root, yes=True)
        warnings = self.state()["warnings"]
        self.assertTrue(any(w.startswith("C is planned for 2025-1 but needs A") and "(not planned)" in w for w in warnings))
        self.assertTrue(any(w.startswith("C is planned for 2025-1 but needs B") and "2025-2" in w for w in warnings))
        d.change({"action": "schedule", "subject": "B", "planning": "planned", "period": "2024-10"}, self.root, yes=True)
        self.assertFalse(any("needs B" in w for w in self.state()["warnings"]))   # natural order: 2024-10 < 2025-1

    def test_cannot_plan_a_passed_subject(self):
        self.rec("A", "course", "promoted")
        with self.assertRaises(ValidationError):
            d.change({"action": "schedule", "subject": "A", "planning": "planned"}, self.root, yes=True)

    def test_natural_period_order(self):
        self.assertEqual(sorted(["2026-10", "2026-2", "2025-1"], key=degree_plan.natural_key), ["2025-1", "2026-2", "2026-10"])


# ---------------------------------------------------------------- curriculum versions

class VersionTests(VaultCase):
    def new_plan(self, subjects, pid="test-plan-2026"):
        doc = plan_doc(subjects, pid=pid, version="2026", supersedes="test-plan",
                       conditions=[{"id": "lang", "text": "Language test"}])
        d.import_plan(self.write_plan(doc, pid + ".json"), self.root, yes=True)
        d.confirm(pid, self.root, yes=True)

    def test_migration_maps_history_without_rewriting_it(self):
        self.rec("A", "course", "promoted", grade=8)
        self.rec("B", "course", "failed")
        self.rec("B", "course", "passed")
        d.change({"action": "schedule", "subject": "D", "planning": "planned", "period": "2026-1"}, self.root, yes=True)
        renamed = [subj("A2", 1), dict(subj("BX", 1), name="Subject B"), subj("C", 2, enroll=[course("A2")]),
                   subj("D2", 2), subj("N", 2, enroll=[passed("C")])]
        self.new_plan(renamed)
        self.assertEqual(self.state()["active_plan"], "test-plan")       # confirming does not switch plans
        before = json.loads(self.progress_bytes())["events"]
        preview = d.use("test-plan-2026", self.root, maps={"A": "A2", "D": "D2"})
        self.assertEqual(preview["status"], "planned")
        how = {row["from"]: (row["to"], row["how"]) for row in preview["mapping"]}
        self.assertEqual(how["A"], ("A2", "given"))
        self.assertEqual(how["B"], ("BX", "same name"))
        self.assertEqual(how["C"], ("C", "same id"))
        self.assertEqual(how["E"], (None, "no equivalent"))
        d.use("test-plan-2026", self.root, maps={"A": "A2", "D": "D2"}, yes=True)
        status = self.state()
        self.assertEqual(status["active_plan"], "test-plan-2026")
        self.assertEqual(status["subjects"]["A2"]["state"], "passed")
        self.assertEqual(status["subjects"]["BX"]["academic"]["attempts"]["course_failed"], 1)
        self.assertEqual(status["subjects"]["C"]["state"], "available")
        self.assertEqual(status["subjects"]["D2"]["planning"], "planned")
        after = json.loads(self.progress_bytes())
        self.assertEqual(after["events"], before)                          # history is never rewritten
        self.assertEqual(after["migrations"][0]["map"]["A"], "A2")
        self.assertTrue((self.folder / "Plans/test-plan.json").exists())  # the old plan stays

    def test_unmapped_history_stays_visible(self):
        self.rec("E", "equivalence", "passed", source="x")
        self.new_plan([subj("A"), subj("B")])
        preview = d.use("test-plan-2026", self.root)
        self.assertEqual(preview["unmapped_with_history"], ["E"])
        d.use("test-plan-2026", self.root, yes=True)
        status = self.state()
        self.assertEqual(status["outside"][0]["subject"], "E")
        self.assertTrue(any("no equivalent in plan test-plan-2026" in w for w in status["warnings"]))

    def test_joining_subjects_with_only_one_passed_is_a_question_for_the_user(self):
        self.rec("A", "course", "promoted", grade=8)
        self.new_plan([subj("AB")])
        preview = d.use("test-plan-2026", self.root, maps={"A": "AB", "B": "AB"})
        self.assertIn("AB joins A, B, and only A is passed", preview["merge_warnings"][0])
        self.rec("B", "course", "passed")
        self.rec("B", "final", "passed", grade=5)
        self.assertNotIn("merge_warnings", d.use("test-plan-2026", self.root, maps={"A": "AB", "B": "AB"}))

    def test_a_subject_cannot_be_mapped_twice(self):
        self.new_plan([subj("OS"), subj("NET")])
        done = subprocess.run([sys.executable, "-m", "nexo", "degree", "use", "test-plan-2026", "--map", "A=OS", "--map", "A=NET",
                               "--vault", str(self.root)], env=dict(os.environ, PYTHONPATH=SRC), capture_output=True, text=True)
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertIn("equivalence passed", done.stderr)

    def test_chained_migrations_and_events_recorded_later(self):
        self.rec("A", "course", "promoted")
        self.new_plan([subj("A2"), subj("B")], pid="v2")
        d.use("v2", self.root, maps={"A": "A2"}, yes=True)
        self.rec("B", "course", "promoted")
        self.new_plan([subj("A3"), subj("B3")], pid="v3")
        d.use("v3", self.root, maps={"A2": "A3", "B": "B3"}, yes=True)
        status = self.state()
        self.assertEqual(status["subjects"]["A3"]["state"], "passed")
        self.assertEqual(status["subjects"]["B3"]["state"], "passed")

    def test_use_requires_a_confirmed_plan_and_valid_maps(self):
        d.import_plan(self.write_plan(plan_doc([subj("A")], pid="draft-only")), self.root, yes=True)
        with self.assertRaises(ValidationError):
            d.use("draft-only", self.root)
        self.new_plan([subj("A")])
        with self.assertRaises(ValidationError):
            d.use("test-plan-2026", self.root, maps={"A": "NOPE"})
        with self.assertRaises(ValidationError):
            d.use("test-plan-2026", self.root, maps={"ZZZ": "A"})
        self.assertEqual(d.use("test-plan", self.root)["status"], "already_active")


# ---------------------------------------------------------------- generated report

class ReportTests(VaultCase):
    def test_report_is_generated_and_protected(self):
        self.rec("B", "course", "passed", grade=6)
        report = self.folder / d.REPORT
        text = report.read_text()
        self.assertIn("| B Subject B | course approved, final pending |  | — | open |  |", text)
        self.assertIn("## History", text)
        report.write_text(text + "\nmy own line\n")
        result = self.rec("B", "final", "passed", grade=7)
        self.assertIn("edited by hand", result["report"])
        self.assertIn("my own line", report.read_text())
        report.unlink()
        self.rec("A", "course", "promoted")
        self.assertIn("| A Subject A | passed |", report.read_text())

    def test_status_text(self):
        self.rec("B", "course", "passed")
        text = d.render_status(self.state())
        self.assertIn("Can take the final: B Subject B", text)


class EntryYearTests(VaultCase):
    """Year 0 holds the entry (admission) courses: they come before year 1; null is "without an official year"."""

    plan = plan_doc([subj("ING", 0), subj("A", 1, enroll=[passed("ING")]), subj("B", 2, enroll=[{"year": 0, "level": "passed"}]),
                     subj("LANG", None)])

    def test_entry_year_is_valid_and_ordered_first(self):
        _, errors, warnings = degree_plan.normalize_plan(self.plan)
        self.assertEqual(errors, [])
        self.assertFalse([w for w in warnings if "ING" in w and "year" in w])
        self.assertEqual(list(degree_plan.plan_summary(degree_plan.normalize_plan(self.plan)[0])["years"]), ["0", "1", "2", "none"])
        self.assertEqual(list(self.state()["summary"]["years"]), ["0", "1", "2", "none"])
        self.assertIn("year must be an integer from 0", degree_plan.normalize_plan(plan_doc([subj("X", -1)]))[1][0])

    def test_entry_courses_unlock_year_one_and_lead_the_report(self):
        self.assertEqual(self.subject("A")["state"], "locked")
        self.rec("ING", "course", "promoted", grade=8)
        self.assertEqual(self.subject("A")["state"], "available")
        self.assertEqual(self.subject("B")["state"], "available")
        text = (self.folder / d.REPORT).read_text()
        headings = [line for line in text.splitlines() if line.startswith("## ") and line != "## History"]
        self.assertEqual(headings[:4], ["## Entry courses", "## Year 1", "## Year 2", "## Without an official year"])

    def test_entry_subject_requiring_a_later_year_is_flagged(self):
        _, _, warnings = degree_plan.normalize_plan(plan_doc([subj("ING", 0, enroll=[passed("A")]), subj("A", 1)]))
        self.assertTrue(any("ING" in w and "later year" in w for w in warnings))


# ---------------------------------------------------------------- large plans

class PromotionAndBatchTests(VaultCase):
    def test_promoting_a_subject_the_plan_says_nothing_about_needs_no_confirmation(self):
        self.rec("A", "course", "promoted", grade=9)
        result = self.rec("D", "course", "promoted", grade=8)          # D has promotion null in the plan
        self.assertEqual((result["status"], result["warnings"]), ("applied", []))

    def test_every_sets_a_rule_on_all_subjects_of_a_draft(self):
        pid = degree_editor.edit_plan({"action": "revise"}, self.root, yes=True)["plan"]
        preview = degree_editor.edit_plan({"action": "every", "plan": pid, "promotion": True}, self.root)
        self.assertEqual((preview["status"], preview["changed"]), ("planned", 5))   # A already could be promoted
        degree_editor.edit_plan({"action": "every", "plan": pid, "promotion": True}, self.root, yes=True)
        draft = d.status(self.root, draft=True)["draft"]["plan"]
        self.assertTrue(all(x["promotion"] for x in draft["subjects"]))
        only = degree_editor.edit_plan({"action": "every", "plan": pid, "free_exam": False, "subjects": ["A", "B"]}, self.root, yes=True)
        self.assertEqual(only["changed"], 2)
        with self.assertRaises(d.ValidationError):
            degree_editor.edit_plan({"action": "every", "plan": pid}, self.root)
        with self.assertRaises(d.ValidationError):
            degree_editor.edit_plan({"action": "every", "plan": pid, "promotion": "yes"}, self.root)
        with self.assertRaises(d.ValidationError):
            degree_editor.edit_plan({"action": "every", "plan": pid, "promotion": True, "subjects": ["Z"]}, self.root)

    def transcript(self):
        return [
            {"action": "record", "subject": "A", "kind": "course", "outcome": "promoted", "grade": 9, "date": "2024-07-10",
             "source": "transcript"},
            {"action": "record", "subject": "B", "kind": "course", "outcome": "passed", "date": "2024-07-12"},
            {"action": "record", "subject": "B", "kind": "final", "outcome": "failed", "grade": 2, "date": "2024-08-01"},
            {"action": "record", "subject": "B", "kind": "final", "outcome": "passed", "grade": 6, "date": "2024-12-05"},
            {"action": "record", "subject": "C", "kind": "course", "outcome": "passed", "date": "2025-07-01"},
        ]

    def test_batch_previews_then_writes_everything_at_once(self):
        before = self.progress_bytes()
        preview = d.change_batch(self.transcript(), self.root)
        self.assertEqual((preview["status"], preview["count"], preview["refused"]), ("planned", 5, 0))
        self.assertEqual(self.progress_bytes(), before)
        done = d.change_batch(self.transcript(), self.root, yes=True)
        self.assertEqual(done["status"], "applied")
        self.assertEqual([c["event"]["id"] for c in done["changes"]], ["e0001", "e0002", "e0003", "e0004", "e0005"])
        self.assertEqual(self.subject("B")["academic"]["attempts"]["final_failed"], 1)
        self.assertEqual(self.subject("C")["state"], "course-approved")   # each change sees the ones before it

    def test_batch_is_all_or_nothing(self):
        ops = self.transcript()
        ops.insert(1, {"action": "record", "subject": "A", "kind": "final", "outcome": "passed"})   # promoted: no final
        ops.append({"action": "record", "subject": "NOPE", "kind": "course", "outcome": "passed"})
        before = self.progress_bytes()
        result = d.change_batch(ops, self.root, yes=True)
        self.assertEqual((result["ok"], result["status"], result["refused"]), (False, "refused", 2))
        self.assertEqual([c["index"] for c in result["changes"] if not c["ok"]], [1, 6])
        self.assertEqual(self.progress_bytes(), before)
        ops[1]["exception"] = "recorded twice by the faculty"
        ops.pop()
        self.assertEqual(d.change_batch(ops, self.root, yes=True)["status"], "applied")

    def test_batch_refuses_a_stale_revision_and_bad_input(self):
        with self.assertRaises(d.ValidationError):
            d.change_batch([], self.root)
        with self.assertRaises(d.ConflictError):
            d.change_batch(self.transcript(), self.root, expected="stale")


class LargePlanTests(Env):
    def test_large_plan_validates_and_evaluates_quickly(self):
        import time
        subjects = []
        for year in range(1, 7):
            for i in range(40):
                sid = "Y{}S{:02d}".format(year, i)
                enroll = [course("Y{}S{:02d}".format(year - 1, (i + k) % 40)) for k in range(3)] if year > 1 else None
                final = [passed("Y{}S{:02d}".format(year - 1, i))] if year > 1 else None
                subjects.append(subj(sid, year, enroll=enroll, final=final))
        start = time.process_time()
        plan, errors, _ = degree_plan.normalize_plan(plan_doc(subjects, pid="large"))
        self.assertEqual(errors, [])
        progress = degree_record.empty_progress()
        progress["events"] = [{"id": "e{}".format(i), "subject": s["id"], "plan": "large", "kind": "course",
                               "outcome": "promoted", "grade": 8, "period": None, "date": None, "free": False,
                               "source": "", "note": "", "exception": "", "revisions": []}
                              for i, s in enumerate(subjects[:80])]
        result = degree_record.evaluate(plan, progress)
        self.assertEqual(result["summary"]["mandatory_passed"], 80)
        self.assertLess(time.process_time() - start, 5)


# ---------------------------------------------------------------- local app

class AppTests(VaultCase):
    def setUp(self):
        super().setUp()
        self.server = degree_app.make_server(self.root, 0)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def call(self, path, body=None, token=None, headers=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request("http://127.0.0.1:{}{}".format(self.port, path), data=data)
        if token is not False:
            pair = self.server.pairing
            req.add_header("X-Nexo-Token", token or pair)
        if data:
            req.add_header("Content-Type", "application/json")
        for key, value in (headers or {}).items():
            req.add_header(key, value)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, resp.read(), resp.headers
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read(), exc.headers

    def test_static_files_and_security_headers(self):
        code, body, headers = self.call("/", token=False)
        self.assertEqual(code, 200)
        self.assertIn(b"/app.js", body)
        self.assertIn("default-src 'none'", headers["Content-Security-Policy"])
        for name in ("/app.js", "/app.css"):
            self.assertEqual(self.call(name, token=False)[0], 200)
        self.assertEqual(self.call("/../degree.py", token=False)[0], 404)
        self.assertIn("#token=", self.server.url)

    def test_api_needs_token_host_and_origin(self):
        self.assertEqual(self.call("/api/state", token=False)[0], 403)
        self.assertEqual(self.call("/api/state", token="wrong")[0], 403)
        self.assertEqual(self.call("/api/state", token="wr\u00f6ng")[0], 403)   # non-ASCII: refused, not a crash
        self.assertEqual(self.call("/api/state", headers={"Host": "evil.example:{}".format(self.port)})[0], 421)
        code, _, _ = self.call("/api/change", {"op": {"action": "record"}}, headers={"Origin": "http://evil.example"})
        self.assertEqual(code, 403)

    def test_state_and_change_round_trip(self):
        code, body, _ = self.call("/api/state")
        state = json.loads(body)
        self.assertEqual(code, 200)
        self.assertEqual(state["active_plan"], "test-plan")
        op = {"action": "record", "subject": "B", "kind": "course", "outcome": "passed", "grade": 6}
        preview = json.loads(self.call("/api/change", {"op": op, "expected": state["revision"]})[1])
        self.assertEqual(preview["status"], "planned")
        applied = json.loads(self.call("/api/change", {"op": op, "yes": True, "expected": state["revision"]})[1])
        self.assertEqual(applied["status"], "applied")
        stale = json.loads(self.call("/api/change", {"op": op, "yes": True, "expected": state["revision"]})[1])
        self.assertFalse(stale["ok"])
        self.assertIn("changed since it was read", stale["error"])
        refused = json.loads(self.call("/api/change", {"op": dict(op, kind="final", subject="A"), "yes": True})[1])
        self.assertEqual(refused["status"], "refused")
        self.assertEqual(json.loads(self.call("/api/state")[1])["subjects"]["B"]["state"], "course-approved")
        text_yes = json.loads(self.call("/api/change", {"op": dict(op, subject="A"), "yes": "false"})[1])
        self.assertEqual(text_yes["status"], "planned")                 # only a JSON true applies a change

    def test_bad_requests(self):
        pair = self.server.pairing
        req = urllib.request.Request("http://127.0.0.1:{}/api/change".format(self.port), data=b"{nope",
                                     headers={"X-Nexo-Token": pair, "Content-Type": "application/json"})
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(caught.exception.code, 400)
        req = urllib.request.Request("http://127.0.0.1:{}/api/change".format(self.port), data=b"x=1",
                                     headers={"X-Nexo-Token": pair, "Content-Type": "text/plain"})
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(caught.exception.code, 415)

    def test_server_needs_a_set_up_vault(self):
        other = self.tmp / "plain"
        initialize_vault(other)
        with self.assertRaises(ValidationError):
            degree_app.make_server(other, 0)

    def test_app_has_no_external_resources(self):
        from importlib import resources
        for name in ("index.html", "app.js", "app.css"):
            text = resources.files("nexo").joinpath("data", "degree-app", name).read_text()
            self.assertNotRegex(text, r"(?:src|href)=\"https?://")
            self.assertNotIn("@import", text)
            self.assertNotIn("fonts.googleapis", text)


# ---------------------------------------------------------------- regressions from the independent review

class CountRequirementTests(unittest.TestCase):
    def test_pool_is_non_empty_deduplicated_and_never_the_subject_itself(self):
        _, errors, _ = degree_plan.normalize_plan(plan_doc([subj("A"), subj("B", enroll={"count": 1, "from": []})]))
        self.assertTrue(any("count requirement" in e for e in errors))
        plan, errors, _ = degree_plan.normalize_plan(plan_doc([subj("A"), subj("B", enroll={"count": 1, "from": ["A", "A"]})]))
        self.assertEqual(plan["subjects"][1]["requires"]["enroll"]["from"], ["A"])
        # B's final needs one other course approved: B's own course does not count
        plan, errors, _ = degree_plan.normalize_plan(plan_doc([subj("A", enroll=[passed("B")]),
                                                     subj("B", final={"count": 1, "level": "course"})]))
        self.assertTrue(any(e.startswith("prerequisite cycle") and "B (pass)" in e for e in errors), errors)

    def test_satisfied_any_branch_is_not_reported_as_a_cycle(self):
        plan, errors, _ = degree_plan.normalize_plan(plan_doc([
            subj("D"), subj("A", enroll={"any": [course("D"), passed("B")]}, final=[{"credits": 100}]),
            subj("B", enroll=[passed("A")])]))
        self.assertFalse(any("cycle" in e for e in errors), errors)
        self.assertTrue(any("subject A: no trajectory can pass" in e for e in errors), errors)


class CountEvaluationTests(VaultCase):
    plan = plan_doc([subj("A"), subj("B", final={"count": 1, "level": "course"}), subj("C")])

    def test_own_course_does_not_count(self):
        self.rec("B", "course", "passed")
        self.assertFalse(self.subject("B")["final"]["open"])
        self.rec("C", "course", "passed")
        self.assertTrue(self.subject("B")["final"]["open"])

    def test_unlinking_a_subject_from_a_count_keeps_the_others(self):
        req = {"count": 2, "from": ["A", "C"], "level": "course"}
        self.assertEqual(degree_editor._strip_ref(req, "A", None), {"count": 1, "from": ["C"], "level": "course"})
        self.assertEqual(degree_editor._strip_ref(req, "A", "passed"), req, "another level is another requirement")
        self.assertEqual(degree_editor._strip_ref(req, "B", None), req)
        self.assertIsNone(degree_editor._strip_ref(dict(req, **{"from": ["A"]}), "A", None))


class NoFinalTests(VaultCase):
    plan = plan_doc([subj("A"), subj("W", final_exam=False, free_exam=True, final=[passed("A")])])

    def test_no_free_exam_without_a_final_and_final_requirements_still_apply(self):
        w = self.subject("W")
        self.assertFalse(w["final"]["free_open"])
        self.assertIn("meet the final-exam requirements", w["remaining"])
        result = self.rec("W", "course", "passed")
        self.assertTrue(any("final-exam requirements" in x for x in result["warnings"]))


class ReviewRegressionTests(VaultCase):
    def test_a_later_outcome_closes_an_attempt_in_progress(self):
        self.rec("B", "course", "in-progress", period="2025-1")
        self.rec("B", "course", "passed", period="2025-1")
        self.assertEqual(self.subject("B")["state"], "course-approved")
        self.rec("A", "course", "in-progress")
        self.rec("A", "course", "failed")
        a = self.subject("A")
        self.assertEqual(a["state"], "failed")
        self.assertTrue(a["enroll"]["open"])
        self.rec("A", "course", "in-progress")                 # the retake
        self.assertEqual(self.subject("A")["state"], "in-progress")

    def test_withdrawal_is_not_a_failure(self):
        self.rec("A", "course", "withdrawn")
        a = self.subject("A")
        self.assertEqual(a["state"], "available")
        self.assertEqual(a["academic"]["attempts"], {"course": 1, "course_failed": 0, "final": 0, "final_failed": 0})

    def test_latest_grade_wins_on_ties(self):
        self.rec("A", "course", "promoted", grade=7, exception="test")
        self.rec("A", "course", "promoted", grade=9, exception="test")
        self.assertEqual(self.subject("A")["academic"]["grade"], 9)

    def test_amending_an_old_record_is_judged_by_its_own_time(self):
        self.rec("B", "course", "passed", grade=6)
        self.rec("B", "final", "passed", grade=8)
        amended = d.change({"action": "amend", "event": "e0001", "grade": 7, "reason": "typo"}, self.root, yes=True)
        self.assertEqual(amended["status"], "applied")
        outcome = d.change({"action": "amend", "event": "e0001", "outcome": "failed", "reason": "check"}, self.root)
        self.assertTrue(any("e0002" in w for w in outcome["warnings"]))

    def test_an_exception_on_record_covers_amendments_and_is_kept_in_revisions(self):
        self.rec("B", "final", "passed", grade=6, exception="old regime #42")
        amended = d.change({"action": "amend", "event": "e0001", "grade": 7, "reason": "typo"}, self.root, yes=True)
        self.assertEqual(amended["status"], "applied")
        d.change({"action": "amend", "event": "e0001", "grade": 8, "reason": "again", "exception": "board"},
                 self.root, yes=True)
        event = json.loads(self.progress_bytes())["events"][0]
        self.assertEqual(event["exception"], "board")
        self.assertEqual(event["revisions"][-1]["previous"]["exception"], "old regime #42")

    def test_planning_counts_any_branch_planned_earlier(self):
        d.change({"action": "schedule", "subject": "A", "planning": "planned", "period": "2025-1"}, self.root, yes=True)
        d.change({"action": "schedule", "subject": "D", "planning": "planned", "period": "2025-2"}, self.root, yes=True)
        self.assertEqual(self.state()["warnings"], [])
        d.change({"action": "schedule", "subject": "D", "planning": "planned", "period": "2024-2"}, self.root, yes=True)
        self.assertTrue(any(w.startswith("D is planned for 2024-2 but needs") for w in self.state()["warnings"]))


class MigrationRegressionTests(VersionTests):
    def test_amending_a_migrated_event_checks_its_new_subject(self):
        self.rec("A", "course", "in-progress")
        self.new_plan([subj("A2"), subj("A")], pid="v2")
        d.use("v2", self.root, maps={"A": "A2", "B": "A"}, yes=True)
        amended = d.change({"action": "amend", "event": "e0001", "outcome": "promoted", "reason": "finished"},
                           self.root, yes=True)
        self.assertEqual(amended["status"], "applied")
        status = self.state()
        self.assertEqual(status["subjects"]["A2"]["state"], "passed")
        self.assertEqual(status["subjects"]["A"]["state"], "available")

    def test_history_from_older_plans_is_seen_by_the_next_migration(self):
        self.rec("A", "course", "promoted")
        self.new_plan([subj("A2"), subj("B")], pid="v2")
        d.use("v2", self.root, maps={"A": "A2"}, yes=True)
        self.new_plan([subj("B")], pid="v3")
        self.assertEqual(d.use("v3", self.root)["unmapped_with_history"], ["A2"])

    def test_planning_without_an_equivalent_is_kept_with_the_migration(self):
        d.change({"action": "schedule", "subject": "E", "planning": "planned"}, self.root, yes=True)
        d.change({"action": "schedule", "subject": "B", "planning": "deferred"}, self.root, yes=True)
        d.change({"action": "schedule", "subject": "A", "planning": "planned"}, self.root, yes=True)
        self.new_plan([subj("A"), subj("C")], pid="v2")
        result = d.use("v2", self.root, maps={"A": None, "B": "A"}, yes=True)
        self.assertEqual(result["planning_left"], ["A", "E"])
        progress = json.loads(self.progress_bytes())
        self.assertEqual(progress["subjects"], {"A": {"planning": "deferred"}})
        self.assertEqual(sorted(progress["migrations"][0]["planning"]), ["A", "E"])
        self.assertFalse(any("planning for" in w for w in self.state()["warnings"]))

    def test_returning_to_an_earlier_plan_follows_every_migration(self):
        self.rec("A", "course", "promoted")
        self.new_plan([subj("X"), subj("Y")], pid="v2")
        d.use("v2", self.root, maps={"A": "X"}, yes=True)
        d.use("test-plan", self.root, maps={"X": "B", "Y": None}, yes=True)
        status = self.state()
        self.assertEqual(status["subjects"]["B"]["state"], "passed")
        self.assertEqual(status["subjects"]["A"]["state"], "available")


# ---------------------------------------------------------------- the graph's plan editor

class EditorFromScratchTests(Env):
    def setUp(self):
        super().setUp()
        self.root = self.tmp / "vault"
        initialize_vault(self.root)
        d.init(self.root, yes=True)

    def edit(self, op, yes=True, expected=None):
        return degree_editor.edit_plan(op, self.root, yes=yes, expected=expected)

    def test_create_add_link_and_apply(self):
        created = self.edit({"action": "create", "degree": "Licenciatura en Pruebas", "institution": "Example U",
                             "version": "2024", "duration_years": 3})
        pid = created["plan"]
        self.assertEqual(pid, "licenciatura-en-pruebas-2024")
        self.assertTrue(any("non-empty" in i for i in created["issues"]))     # nothing to confirm yet
        draft = d.status(self.root, draft=True)["draft"]
        self.assertEqual((draft["id"], draft["editable"]), (pid, True))
        for sid, year in (("A", 1), ("B", 1), ("C", 2)):
            self.edit({"action": "subject", "plan": pid, "new": True, "subject": {"id": sid, "name": "Subject " + sid,
                                                                                   "year": year}})
        with self.assertRaises(ValidationError):                          # never replaces by accident
            self.edit({"action": "subject", "plan": pid, "new": True, "subject": {"id": "A", "name": "Other"}})
        self.edit({"action": "link", "plan": pid, "subject": "C", "requires": "A", "which": "enroll", "level": "course"})
        self.edit({"action": "link", "plan": pid, "subject": "C", "requires": "B", "which": "final", "level": "passed"})
        with self.assertRaises(ValidationError):
            self.edit({"action": "link", "plan": pid, "subject": "C", "requires": "A", "which": "enroll", "level": "course"})
        preview = d.status(self.root, draft=True)["draft"]
        self.assertEqual(preview["subjects"]["C"]["state"], "locked")
        applied = self.edit({"action": "apply", "plan": pid})
        self.assertEqual(applied["status"], "active")
        state = d.status(self.root, draft=True)
        self.assertEqual(state["active_plan"], pid)
        self.assertIsNone(state["draft"])
        self.assertEqual(state["plan"]["status"], "confirmed")
        self.assertEqual(state["plan"]["subjects"][2]["requires"],
                         {"enroll": {"subject": "A", "level": "course"}, "final": {"subject": "B", "level": "passed"}})
        with self.assertRaises(ValidationError):                          # a confirmed plan never changes
            self.edit({"action": "subject", "plan": pid, "subject": {"id": "A", "name": "Renamed"}})

    def test_invalid_subject_is_refused_and_stale_edits_conflict(self):
        pid = self.edit({"action": "create", "degree": "Degree"})["plan"]
        with self.assertRaises(ValidationError):
            self.edit({"action": "subject", "plan": pid, "subject": {"id": "A", "name": "A", "year": 40}})
        rev = d.status(self.root, draft=True)["draft"]["revision"]
        self.edit({"action": "subject", "plan": pid, "subject": {"id": "A", "name": "A", "year": 1}}, expected=rev)
        with self.assertRaises(ConflictError):
            self.edit({"action": "subject", "plan": pid, "subject": {"id": "B", "name": "B", "year": 1}}, expected=rev)
        self.assertEqual(self.edit({"action": "apply", "plan": pid}, yes=False)["status"], "planned")


class EditorRevisionTests(VaultCase):
    def edit(self, op, yes=True):
        return degree_editor.edit_plan(op, self.root, yes=yes)

    def test_revise_edit_and_apply_keeps_the_history(self):
        self.rec("A", "course", "promoted", grade=9)
        self.rec("D", "course", "in-progress")
        before = json.loads(self.progress_bytes())["events"]
        revised = self.edit({"action": "revise"})
        pid = revised["plan"]
        self.assertEqual(pid, "test-plan-r2")
        self.assertEqual(self.edit({"action": "revise"})["status"], "exists")
        self.edit({"action": "subject", "plan": pid, "subject": {"id": "A", "name": "Analysis I", "credits": 8}})
        removed = self.edit({"action": "remove", "plan": pid, "subject": "D"}, yes=False)
        self.assertTrue(any("D has 1 record" in w for w in removed["warnings"]))
        self.edit({"action": "remove", "plan": pid, "subject": "D"})
        removed_ref = self.edit({"action": "remove", "plan": pid, "subject": "B"})
        self.assertTrue(any("C no longer requires B" in w for w in removed_ref["warnings"]))
        preview = d.status(self.root, draft=True)["draft"]
        self.assertEqual(preview["subjects"]["A"]["state"], "passed")         # the history, seen under the draft
        self.assertEqual(self.state()["active_plan"], "test-plan")            # nothing changes until applied
        applied = self.edit({"action": "apply", "plan": pid})
        self.assertEqual(applied["unmapped_with_history"], ["D"])
        status = self.state()
        self.assertEqual(status["active_plan"], pid)
        self.assertEqual(status["subjects"]["A"]["academic"]["grade"], 9)
        self.assertEqual(status["plan"]["subjects"][0]["name"], "Analysis I")
        self.assertEqual(status["outside"][0]["subject"], "D")
        self.assertEqual(json.loads(self.progress_bytes())["events"], before)   # never rewritten
        self.assertEqual(status["resolved"], {"e0001": "A", "e0002": None})
        self.assertTrue((self.folder / "Plans" / "test-plan.json").exists())

    def test_unlink_and_reset(self):
        pid = self.edit({"action": "revise"})["plan"]
        self.edit({"action": "unlink", "plan": pid, "subject": "C", "requires": "A", "which": "enroll", "level": "course"})
        draft = d.status(self.root, draft=True)["draft"]
        self.assertEqual(draft["plan"]["subjects"][2]["requires"]["enroll"], {"subject": "B", "level": "course"})
        with self.assertRaises(ValidationError):
            self.edit({"action": "unlink", "plan": pid, "subject": "C", "requires": "A", "which": "enroll", "level": "course"})
        self.edit({"action": "reset", "plan": pid})
        draft = d.status(self.root, draft=True)["draft"]
        self.assertEqual(draft["plan"]["subjects"][2]["requires"]["enroll"]["all"][0], {"subject": "A", "level": "course"})
        self.assertEqual(draft["plan"]["status"], "draft")

    def test_new_group_and_bad_input(self):
        pid = self.edit({"action": "revise"})["plan"]
        added = self.edit({"action": "subject", "plan": pid, "new": True,
                           "subject": {"id": "X1", "name": "Elective", "year": 3, "kind": "elective", "group": "electives"}})
        self.assertTrue(any("new elective group" in w for w in added["warnings"]))
        for op in ({"action": "nope"}, {"action": "link", "plan": pid, "subject": ["C"], "requires": "A"},
                   {"action": "link", "plan": pid, "subject": "C", "requires": "C"},
                   {"action": "create", "degree": "Other"}):
            with self.assertRaises(ValidationError):
                self.edit(op)


# ---------------------------------------------------------------- command line

class CliTests(Env):
    def run_cli(self, *args):
        env = dict(os.environ, PYTHONPATH=SRC)
        proc = subprocess.run([sys.executable, "-m", "nexo", *args], capture_output=True, text=True, env=env)
        return proc.returncode, json.loads(proc.stdout) if proc.stdout.strip().startswith("{") else proc.stdout

    def test_batch_from_a_file(self):
        vault = self.tmp / "vault"
        initialize_vault(vault)
        self.run_cli("degree", "init", "--vault", str(vault), "--yes", "--json")
        self.run_cli("degree", "import", str(FIXTURE), "--vault", str(vault), "--yes", "--json")
        self.run_cli("degree", "confirm", "example-systems-2024", "--vault", str(vault), "--yes", "--json")
        plan = json.loads(FIXTURE.read_text(encoding="utf-8"))
        first = next(x["id"] for x in plan["subjects"] if not (x.get("requires") or {}).get("enroll"))
        ops = self.tmp / "ops.json"
        ops.write_text(json.dumps([{"action": "record", "subject": first, "kind": "course", "outcome": "passed"}]), encoding="utf-8")
        code, out = self.run_cli("degree", "batch", str(ops), "--vault", str(vault), "--json")
        self.assertEqual((code, out["status"]), (0, "planned"))
        code, out = self.run_cli("degree", "batch", str(ops), "--vault", str(vault), "--yes", "--json")
        self.assertEqual((code, out["status"], out["count"]), (0, "applied", 1))

    def test_cli_flow(self):
        vault = str(self.tmp / "vault")
        initialize_vault(Path(vault))
        self.assertEqual(self.run_cli("degree", "init", "--vault", vault, "--yes", "--json")[0], 0)
        code, out = self.run_cli("degree", "check", str(FIXTURE), "--json")
        self.assertEqual((code, out["ok"]), (0, True))
        self.run_cli("degree", "import", str(FIXTURE), "--vault", vault, "--yes", "--json")
        code, out = self.run_cli("degree", "confirm", "example-systems-2024", "--vault", vault, "--yes", "--json")
        self.assertEqual(out["status"], "confirmed")
        code, out = self.run_cli("degree", "record", "MAT101", "final", "passed", "--vault", vault, "--yes", "--json")
        self.assertEqual((code, out["status"]), (1, "refused"))           # refused: exit code 1, nothing written
        code, out = self.run_cli("degree", "record", "MAT101", "course", "passed", "--grade", "6", "--period", "2025-1",
                                 "--vault", vault, "--yes", "--json")
        self.assertEqual((code, out["event"]["grade"]), (0, 6))
        code, out = self.run_cli("degree", "amend", out["event"]["id"], "--grade", "7", "--reason", "typo",
                                 "--vault", vault, "--yes", "--json")
        self.assertEqual(out["event"]["revisions"][0]["previous"], {"grade": 6})
        code, out = self.run_cli("degree", "schedule", "MAT103", "planned", "--period", "2025-2", "--vault", vault, "--yes", "--json")
        self.assertEqual(code, 0)
        code, out = self.run_cli("degree", "show", "MAT103", "--vault", vault, "--json")
        self.assertIn("Calculus I course approved", out["requirements"]["enroll"])
        code, out = self.run_cli("degree", "use", "example-systems-2024", "--map", "bad", "--vault", vault, "--json")
        self.assertEqual(code, 2)
        code, text = self.run_cli("degree", "status", "--vault", vault)
        self.assertIn("Can take the final: MAT101 Calculus I", text)

    def test_api_answers_the_obsidian_plugin(self):
        vault = str(self.tmp / "vault")
        initialize_vault(Path(vault))
        self.run_cli("degree", "init", "--vault", vault, "--yes", "--json")
        self.run_cli("degree", "import", str(FIXTURE), "--vault", vault, "--yes", "--json")

        def api(request):
            env = dict(os.environ, PYTHONPATH=SRC)
            proc = subprocess.run([sys.executable, "-m", "nexo", "degree", "api", "--vault", vault, "--json"],
                                  input=json.dumps(request), capture_output=True, text=True, env=env)
            return proc.returncode, json.loads(proc.stdout)

        code, state = api({"path": "/api/state"})
        self.assertEqual((code, state["draft"]["id"], state["folder"]), (0, "example-systems-2024", d.DEFAULT_FOLDER))
        code, assets = api({"path": "/assets"})
        self.assertIn("<style>", assets["html"])
        self.assertNotIn("app.js", assets["html"])
        self.assertIn("NEXO_HOST", assets["js"])
        code, out = api({"path": "/api/plan", "op": {"action": "apply", "plan": "example-systems-2024"}, "yes": True})
        self.assertEqual(code, 0, out)
        code, out = api({"path": "/api/change", "op": {"action": "record", "subject": "MAT101", "kind": "course",
                                                       "outcome": "passed"}, "yes": True})
        self.assertEqual((code, out["ok"]), (0, True))
        self.assertEqual(api({"path": "/api/state"})[1]["subjects"]["MAT101"]["academic"]["course_approved"], True)
        self.assertEqual(api({"path": "/elsewhere"})[0], 2)
        self.assertEqual(api({"op": {}})[0], 2)

    def test_convert_from_cli(self):
        table = self.tmp / "plan.tsv"
        table.write_text("id\tname\tyear\tenroll_course\nA\tAlpha\t1\t\nB\tBeta\t2\tA\n")
        code, out = self.run_cli("degree", "convert", str(table), "--output", str(self.tmp / "p.json"), "--id", "tsv",
                                 "--degree", "TSV degree", "--version", "2020", "--json")
        self.assertEqual((code, out["ok"]), (0, True))
        self.assertEqual(json.loads((self.tmp / "p.json").read_text())["version"], "2020")


if __name__ == "__main__":
    unittest.main()
