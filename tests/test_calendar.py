"""Study calendar and adaptive study scheduler (`nexo calendar`).

Deterministic tests with synthetic subjects, schedules and study records only (tests/fixtures/calendar and inputs built
here). Dates are fixed and "today" is passed explicitly, so nothing depends on the clock. How the calendar page looks
is checked visually (docs/calendar.md, "What is tested").
"""

import copy
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

from nexo import academic_calendar as cal
from nexo import calendar_app, scheduler
from nexo.config import validate_vault_config
from nexo.errors import ConflictError, ValidationError
from nexo.vault import adopt_vault, initialize_vault, validate_vault

REPO = Path(__file__).resolve().parents[1]
SRC = str(REPO / "src")
FIXTURE = REPO / "tests" / "fixtures" / "calendar" / "example-semester.json"
MON = date(2027, 3, 1)  # a Monday
EVENINGS = {d: [["18:00", "21:00"]] for d in scheduler.DAYS}


def inputs(subjects, items, exams=(), classes=(), events=(), availability=None, exceptions=(), **settings):
    raw = {"subjects": list(subjects), "items": list(items), "exams": list(exams), "classes": list(classes),
           "events": list(events), "availability": availability or EVENINGS, "exceptions": list(exceptions),
           "settings": settings}
    result, errors = cal.normalize_inputs(raw)
    assert not errors, errors
    return result


def subject(sid, **extra):
    return dict({"id": sid, "name": "Subject " + sid}, **extra)


def units(sid, count, kind="theory", minutes=60, chain=False, **extra):
    out = []
    for n in range(1, count + 1):
        item = dict({"id": "{}-{}{}".format(sid, kind[0], n), "subject": sid, "kind": kind, "title": "{} {}".format(kind, n),
                     "order": n, "minutes": minutes}, **extra)
        if chain and n > 1:
            item["after"] = ["{}-{}{}".format(sid, kind[0], n - 1)]
        out.append(item)
    return out


def build(data, start=MON, log=None, previous=None, mode="repair", history=()):
    return scheduler.build(data, log or {"records": []}, start, previous, list(history), mode)


def mins(text):
    return scheduler.to_minutes(text)


def study(sessions):
    return [s for s in sessions if s["type"] not in ("review", "exam-prep")]


# ---------------------------------------------------------------- the engine

class EngineTests(unittest.TestCase):
    def test_distributes_content_across_days_before_the_exam(self):
        data = inputs([subject("A")], units("A", 6, chain=True),
                      exams=[{"id": "A-mid", "subject": "A", "date": "2027-03-19"}])
        result = build(data)
        self.assertTrue(result["feasible"], result["conflicts"])
        work = study(result["sessions"])
        self.assertEqual(sum(s["minutes"] for s in work), 360)
        self.assertGreaterEqual(len({s["date"] for s in work}), 5, "the work is spread, not packed into a few days")
        self.assertTrue(all(s["date"] <= "2027-03-18" for s in work), "everything before the exam (1-day margin)")
        self.assertLess(max(s["date"] for s in work), "2027-03-18", "and not all of it on the last day")

    def test_is_deterministic(self):
        data = inputs([subject("A"), subject("B")], units("A", 5) + units("B", 5, "practice"),
                      exams=[{"id": "A-x", "subject": "A", "date": "2027-03-20"}])
        first, second = build(data), build(copy.deepcopy(data))
        self.assertEqual(json.dumps(first, sort_keys=True, default=str), json.dumps(second, sort_keys=True, default=str))

    def test_multiple_subjects_progress_in_parallel(self):
        data = inputs([subject("A"), subject("B")], units("A", 6) + units("B", 6),
                      exams=[{"id": "A-x", "subject": "A", "date": "2027-03-22"},
                             {"id": "B-x", "subject": "B", "date": "2027-03-29"}])
        work = study(build(data)["sessions"])
        first_week = [s for s in work if s["date"] <= "2027-03-07"]
        self.assertEqual({s["subject"] for s in first_week}, {"A", "B"}, "both subjects move in the first week")
        last_a = max(s["date"] for s in work if s["subject"] == "A")
        self.assertLessEqual(last_a, "2027-03-21")

    def test_items_covered_by_an_earlier_exam_come_first(self):
        items = units("A", 6)
        data = inputs([subject("A")], items, exams=[
            {"id": "A-mid", "subject": "A", "date": "2027-03-12", "covers": ["A-t1", "A-t2", "A-t3"]},
            {"id": "A-final", "subject": "A", "kind": "final", "date": "2027-04-09"}])
        work = study(build(data)["sessions"])
        for item in ("A-t1", "A-t2", "A-t3"):
            self.assertTrue(all(s["date"] <= "2027-03-11" for s in work if s["item"] == item), item)
        self.assertTrue(any(s["type"] == "exam-prep" and s["exam"] == "A-mid" for s in build(data)["sessions"]))

    def test_priority_wins_when_subjects_compete(self):
        data = inputs([subject("hi", priority=5), subject("lo", priority=1)], units("hi", 4) + units("lo", 4),
                      exams=[{"id": "hi-x", "subject": "hi", "date": "2027-03-15"},
                             {"id": "lo-x", "subject": "lo", "date": "2027-03-15"}])
        work = study(build(data)["sessions"])
        self.assertEqual(work[0]["subject"], "hi")
        early = lambda sid: sum(s["minutes"] for s in work if s["subject"] == sid and s["date"] <= "2027-03-05")  # noqa: E731
        self.assertGreater(early("hi"), early("lo"))

    def test_classes_availability_and_exceptions_are_respected(self):
        data = inputs([subject("A")], units("A", 8),
                      classes=[{"id": "lab", "subject": "A", "day": "tue", "start": "18:00", "end": "19:30"}],
                      availability={"mon": [["18:00", "21:00"]], "tue": [["18:00", "21:00"]], "wed": [["18:00", "21:00"]],
                                    "sat": [["10:00", "12:00"]]},
                      exceptions=[{"id": "off", "from": "2027-03-03", "to": "2027-03-03", "windows": []}],
                      class_buffer_minutes=15)
        result = build(data)
        for sess in result["sessions"]:
            day = date.fromisoformat(sess["date"])
            s, e = mins(sess["start"]), mins(sess["end"])
            windows = scheduler.day_windows(data, day)
            self.assertTrue(any(a <= s and e <= b for a, b in windows), sess)
            self.assertNotEqual(sess["date"], "2027-03-03", "unavailable day")
            if scheduler.weekday(day) == "tue":
                self.assertGreaterEqual(s, mins("19:45"), "class 18:00-19:30 plus a 15-minute buffer")
        self.assertFalse([s for s in result["sessions"] if scheduler.weekday(date.fromisoformat(s["date"])) in ("thu", "fri", "sun")])

    def test_daily_limits_breaks_and_session_lengths(self):
        data = inputs([subject("A"), subject("B")], units("A", 10, minutes=120) + units("B", 10, minutes=120),
                      exams=[{"id": "A-x", "subject": "A", "date": "2027-03-12"},
                             {"id": "B-x", "subject": "B", "date": "2027-03-12"}],
                      availability={d: [["08:00", "22:00"]] for d in scheduler.DAYS},
                      max_daily_minutes=200, break_minutes=15, max_consecutive_minutes=90, long_break_minutes=45)
        result = build(data)
        by_day = {}
        for sess in result["sessions"]:
            by_day.setdefault(sess["date"], []).append(sess)
            self.assertLessEqual(sess["minutes"], 120)
        for day, sessions in by_day.items():
            self.assertLessEqual(sum(s["minutes"] for s in sessions), 200, day)
            sessions.sort(key=lambda s: s["start"])
            chain = 0
            for prev, cur in zip(sessions, sessions[1:]):
                gap = mins(cur["start"]) - mins(prev["end"])
                self.assertGreaterEqual(gap, 15, (prev, cur))
                chain = chain + prev["minutes"] if gap < 45 else 0
                if chain + cur["minutes"] > 90 and gap < 45:
                    self.fail("more than 90 consecutive minutes without a long break on {}".format(day))
        self.assertFalse(result["feasible"], "this much work cannot fit: it is reported, not hidden")

    def test_no_crumbs_and_minimum_sessions(self):
        data = inputs([subject("A")], units("A", 5, minutes=95), min_session_minutes=30, session_minutes=60)
        for sess in build(data)["sessions"]:
            self.assertGreaterEqual(sess["minutes"], 30, sess)

    def test_theory_practice_balance(self):
        items = units("A", 4, "theory") + units("A", 4, "practice")
        data = inputs([subject("A", balance=0.5)], items, exams=[{"id": "A-x", "subject": "A", "date": "2027-03-26"}],
                      review="none", exam_prep_ratio=0)
        kinds = [s["type"] for s in build(data)["sessions"]][:6]
        self.assertIn("theory", kinds[:2])
        self.assertIn("practice", kinds[:3], kinds)

    def test_missing_estimates_use_marked_defaults(self):
        items = [{"id": "A-u1", "subject": "A", "kind": "theory", "title": "Unit 1"},
                 {"id": "A-tp", "subject": "A", "kind": "assignment", "title": "TP", "due": "2027-03-20"}]
        data = inputs([subject("A", difficulty=5)], items)
        result = build(data)
        self.assertEqual(result["progress"]["A-u1"]["estimate_source"], "default")
        self.assertEqual(result["progress"]["A-u1"]["estimate"], 130)  # 90 min x 1.4 (difficulty 5), rounded up to 5
        self.assertEqual(result["progress"]["A-tp"]["estimate"], 255)
        self.assertEqual(sum(s["minutes"] for s in study(result["sessions"]) if s["item"] == "A-tp"), 255)

    def test_overload_is_reported_with_alternatives(self):
        data = inputs([subject("A"), subject("B", priority=1)], units("A", 10, minutes=120) + units("B", 1),
                      exams=[{"id": "A-x", "subject": "A", "date": "2027-03-05"}])
        result = build(data)
        self.assertFalse(result["feasible"])
        missing = [c for c in result["conflicts"] if c["type"] == "deadline"]
        self.assertTrue(missing)
        suggestion = next(c for c in result["conflicts"] if c["type"] == "suggestion")
        self.assertEqual(suggestion["missing_minutes"], sum(c["missing_minutes"] for c in missing))
        self.assertTrue(any("Subject B" in o for o in suggestion["options"]), "suggests pausing other subjects")
        scheduled = sum(s["minutes"] for s in study(result["sessions"]) if s["subject"] == "A")
        self.assertEqual(scheduled + suggestion["missing_minutes"], 1200, "nothing is silently dropped")

    def test_past_deadline_and_impossible_release(self):
        data = inputs([subject("A")], [
            {"id": "late", "subject": "A", "kind": "assignment", "title": "Late", "minutes": 60, "due": "2027-02-20"},
            {"id": "never", "subject": "A", "kind": "assignment", "title": "Never", "minutes": 60, "due": "2027-03-10",
             "start": "2027-03-15"}])
        types = {c["type"] for c in build(data)["conflicts"]}
        self.assertIn("past-deadline", types)
        self.assertIn("release-after-deadline", types)

    def test_dependencies_order_sessions(self):
        data = inputs([subject("A")], units("A", 4, chain=True, minutes=120), review="none")
        work = build(data)["sessions"]
        last = {}
        for sess in work:
            last[sess["item"]] = max(last.get(sess["item"], ""), sess["date"] + sess["start"])
        for sess in work:
            n = int(sess["item"][-1])
            if n > 1:
                self.assertGreaterEqual(sess["date"] + sess["start"], last["A-t{}".format(n - 1)], sess)

    def test_preferred_days_and_windows(self):
        data = inputs([subject("A", days=["sat", "sun"]), subject("B", windows=[["20:00", "21:00"]])],
                      units("A", 3) + units("B", 3),
                      availability={d: [["10:00", "12:00"], ["18:00", "21:00"]] for d in scheduler.DAYS})
        starts = {}
        for sess in build(data)["sessions"]:
            if sess["subject"] == "A" and sess["type"] != "review":
                self.assertIn(scheduler.weekday(date.fromisoformat(sess["date"])), ("sat", "sun"))
            if sess["subject"] == "B":
                starts.setdefault(sess["date"], set()).add(sess["start"])
        # preferred windows are preferences: each day B studies, its window is used first; more may go elsewhere
        self.assertTrue(starts)
        for day, times in starts.items():
            self.assertIn("20:00", times, day)

    def test_paused_and_archived_content_is_not_planned(self):
        items = units("A", 2) + units("B", 2)
        items[0]["archived"] = True
        data = inputs([subject("A"), subject("B", auto=False)], items)
        planned = {s["item"] for s in build(data)["sessions"]}
        self.assertEqual(planned - {None}, {"A-t2"})

    def test_reviews_follow_finished_theory(self):
        data = inputs([subject("A")], units("A", 2), review="spaced", exam_prep_ratio=0)
        sessions = build(data)["sessions"]
        finish = max(s["date"] for s in sessions if s["item"] == "A-t1" and s["type"] == "theory")
        reviews = [s for s in sessions if s["id"].startswith("A-t1@r")]
        self.assertEqual(len(reviews), 2)
        self.assertTrue(all(r["date"] > finish and r["optional"] for r in reviews))

    def test_measured_pace_adjusts_estimates_of_content_not_started(self):
        data = inputs([subject("A")], units("A", 4))
        first = build(data)
        a1 = [s for s in first["sessions"] if s["item"] == "A-t1"]
        a2 = [s for s in first["sessions"] if s["item"] == "A-t2"]
        log = {"records": [
            {"id": "l1", "session": a1[0]["id"], "item": "A-t1", "subject": "A", "type": "theory", "status": "completed",
             "minutes": 120, "planned": 60, "date": a1[0]["date"]},
            {"id": "l2", "session": a2[0]["id"], "item": "A-t2", "subject": "A", "type": "theory", "status": "completed",
             "minutes": 120, "planned": 60, "date": a2[0]["date"]}]}
        later = build(data, start=date.fromisoformat(a2[0]["date"]) + timedelta(days=1), log=log, previous=first["sessions"])
        self.assertEqual(later["factors"], {"A/theory": 2.0})
        self.assertEqual(later["progress"]["A-t3"]["estimate"], 120)
        self.assertIn("measured", later["progress"]["A-t3"]["estimate_source"])
        self.assertEqual(later["progress"]["A-t1"]["remaining"], 0, "finished content is not reopened")

    def test_repair_without_changes_keeps_the_plan(self):
        data = inputs([subject("A"), subject("B", priority=4)], units("A", 8, chain=True) + units("B", 5, kind="practice"),
                      exams=[{"id": "A-fin", "subject": "A", "date": "2027-04-16"},
                             {"id": "B-fin", "subject": "B", "date": "2027-04-09"}])
        first = build(data)
        again = build(data, previous=first["sessions"], history=[s["id"] for s in first["sessions"]])
        key = lambda s: (s["id"], s["date"], s["start"], s["minutes"])
        self.assertEqual(sorted(map(key, again["sessions"])), sorted(map(key, first["sessions"])),
                         "a revision with nothing new keeps every session (kept minutes count against the day budget)")
        # more work arrives: what a revision adds to a day plus what it keeps there stays within that day's budget
        more = inputs([subject("A"), subject("B", priority=4)],
                      units("A", 8, chain=True) + units("B", 5, kind="practice")
                      + [{"id": "A-extra", "subject": "A", "kind": "exercises", "title": "Extra", "minutes": 240}],
                      exams=[{"id": "A-fin", "subject": "A", "date": "2027-04-16"},
                             {"id": "B-fin", "subject": "B", "date": "2027-04-09"}])
        revised = build(more, previous=first["sessions"], history=[s["id"] for s in first["sessions"]])
        for day in sorted({s["date"] for s in revised["sessions"]}):
            here = [s for s in revised["sessions"] if s["date"] == day]
            budgets = [int(w.split()[2]) for s in here for w in s["why"] if w.startswith("Day budget")]
            if not budgets or not any(any(w.startswith("Kept") for w in s["why"]) for s in here):
                continue
            paced = [s for s in here if any(w.startswith(("Day budget", "Kept")) for w in s["why"])]
            self.assertLessEqual(sum(s["minutes"] for s in paced), max(budgets) + 30, day)

    def test_large_schedule_is_fast(self):
        subjects = [subject("S{}".format(n)) for n in range(6)]
        items, exams = [], []
        for n in range(6):
            items += units("S{}".format(n), 40, minutes=75, chain=True)
            exams.append({"id": "S{}-final".format(n), "subject": "S{}".format(n), "kind": "final",
                          "date": (MON + timedelta(days=100 + 7 * n)).isoformat()})
        data = inputs(subjects, items, exams=exams, availability={d: [["08:00", "12:00"], ["15:00", "21:00"]]
                                                                  for d in scheduler.DAYS})
        started = time.perf_counter()
        result = build(data)
        self.assertLess(time.perf_counter() - started, 10)
        self.assertTrue(result["feasible"], result["conflicts"][:2])
        self.assertGreater(len(result["sessions"]), 240)


# ---------------------------------------------------------------- vault, history and replanning

class VaultCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "vault"
        initialize_vault(self.root)
        cal.init(self.root, yes=True)
        self.folder = self.root / cal.DEFAULT_FOLDER

    def tearDown(self):
        self.tmp.cleanup()

    def load_fixture(self):
        ops = json.loads(FIXTURE.read_text(encoding="utf-8"))
        result = cal.change_batch(ops, self.root, yes=True, today=MON)
        self.assertTrue(result["ok"], result["errors"])
        return result

    def files(self):
        return {name: (self.folder / name).read_bytes() for name in (cal.INPUTS, cal.PLAN, cal.LOG)}


class SetupTests(VaultCase):
    def test_init_previews_writes_and_keeps_config_on_updates(self):
        other = Path(self.tmp.name) / "other"
        initialize_vault(other)
        preview = cal.init(other)
        self.assertEqual(preview["status"], "planned")
        self.assertFalse((other / cal.DEFAULT_FOLDER).exists())
        self.assertEqual(cal.init(other, yes=True)["status"], "set_up")
        self.assertEqual(cal.init(other, yes=True)["status"], "already_set_up")
        self.assertIn('calendar = "25-Courses/Calendar"', (other / ".nexo/config.toml").read_text())
        from nexo.vault import config_bytes
        self.assertIn(b"calendar = ", config_bytes(validate_vault(other)["config"]))
        with self.assertRaises(ValidationError):
            validate_vault_config({"schema_version": 1, "product_version": "0", "calendar": "../out"})

    def test_custom_vault_needs_a_folder(self):
        other = Path(self.tmp.name) / "adopted"
        other.mkdir()
        adopt_vault(other)
        with self.assertRaises(ValidationError):
            cal.init(other, yes=True)
        self.assertEqual(cal.init(other, "study/calendar", yes=True)["folder"], "study/calendar")

    def test_commands_need_setup(self):
        other = Path(self.tmp.name) / "plain"
        initialize_vault(other)
        self.assertFalse(cal.status(other)["set_up"])
        with self.assertRaises(ValidationError):
            cal.plan(other)

    def test_fixture_imports_and_plans(self):
        self.load_fixture()
        status = cal.status(self.root, today=MON)
        self.assertEqual(status["counts"]["subjects"], 4)
        self.assertTrue(status["replan"]["suggested"])
        preview = cal.plan(self.root, today=MON)
        self.assertEqual(preview["status"], "planned")
        self.assertTrue(preview["feasible"], preview["conflicts"])
        self.assertFalse(any(s["subject"] == "hist" for s in preview["sessions"]), "History is not auto-planned")
        self.assertNotIn("2027-03-13", {s["date"] for s in preview["sessions"] if s["start"] < "18:00"},
                         "the family trip blocks the day")
        self.assertFalse([s for s in preview["sessions"] if s["date"] in ("2027-04-01", "2027-04-02")], "holidays")


class IntegrityTests(VaultCase):
    def test_preview_writes_nothing(self):
        before = self.files()
        cal.change({"action": "subject", "id": "x", "name": "X"}, self.root, today=MON)
        cal.change_batch(json.loads(FIXTURE.read_text()), self.root, today=MON)
        self.assertEqual(self.files(), before)

    def test_invalid_changes_are_refused_without_writing(self):
        before = self.files()
        bad = [
            [{"action": "item", "id": "i", "subject": "nope", "title": "T"}],
            [{"action": "availability", "day": "mon", "windows": [["18:00", "17:00"]]}],
            [{"action": "availability", "day": "mon", "windows": [["18:00", "20:00"], ["19:00", "21:00"]]}],
            [{"action": "class", "id": "c", "subject": "s", "day": "monday", "start": "8", "end": "9"}],
            [{"action": "subject", "id": "a@b", "name": "x"}],
            [{"action": "settings", "session_minutes": 10}],
            [{"action": "settings", "made_up": 1}],
            [{"action": "subject", "id": "s", "name": "S"}, {"action": "item", "id": "a", "subject": "s", "title": "A", "after": ["b"]},
             {"action": "item", "id": "b", "subject": "s", "title": "B", "after": ["a"]}],
            [{"action": "subject", "id": "s", "name": "S"}, {"action": "exam", "id": "s", "subject": "s", "date": "2027-01-01"}],
            [{"action": "exam", "id": "e", "subject": "s", "date": "2027-02-30"}],
            [{"action": "nonsense"}],
        ]
        for ops in bad:
            result = cal.change_batch(ops, self.root, yes=True, today=MON)
            self.assertFalse(result["ok"], ops)
            self.assertEqual(result["status"], "refused")
        self.assertEqual(self.files(), before)

    def test_history_cannot_be_removed_only_archived(self):
        self.load_fixture()
        accepted = cal.plan(self.root, yes=True, today=MON)
        first = accepted["sessions"][0]
        cal.change({"action": "log", "session": first["id"], "status": "completed"}, self.root, yes=True, today=MON)
        with self.assertRaises(ValidationError):
            cal.change({"action": "remove", "what": "item", "id": first["item"]}, self.root, yes=True, today=MON)
        with self.assertRaises(ValidationError):
            cal.change({"action": "remove", "what": "subject", "id": first["subject"]}, self.root, yes=True, today=MON)
        cal.change({"action": "archive", "what": "item", "id": first["item"]}, self.root, yes=True, today=MON)
        ws = cal.Workspace(self.root).load()
        self.assertTrue(next(i for i in ws.inputs["items"] if i["id"] == first["item"])["archived"])
        self.assertEqual(len(ws.log["records"]), 1)
        cal.change({"action": "remove", "what": "event", "id": "trip"}, self.root, yes=True, today=MON)

    def test_log_rules_amend_and_void_keep_everything(self):
        self.load_fixture()
        sessions = cal.plan(self.root, yes=True, today=MON)["sessions"]
        first, future = sessions[0], sessions[-1]
        rec = cal.change({"action": "log", "session": first["id"], "status": "completed", "minutes": 50}, self.root,
                         yes=True, today=MON)["record"]
        with self.assertRaises(ValidationError):  # recorded once; corrections are amendments
            cal.change({"action": "log", "session": first["id"], "status": "missed"}, self.root, yes=True, today=MON)
        with self.assertRaises(ValidationError):  # the future has not happened
            cal.change({"action": "log", "session": future["id"], "status": "completed"}, self.root, yes=True, today=MON)
        cal.change({"action": "log", "session": future["id"], "status": "deferred", "until": "2027-05-01"}, self.root,
                   yes=True, today=MON)
        with self.assertRaises(ValidationError):
            cal.change({"action": "log", "session": sessions[1]["id"], "status": "partial"}, self.root, yes=True, today=MON)
        cal.change({"action": "amend", "record": rec["id"], "reason": "it was longer", "minutes": 70}, self.root,
                   yes=True, today=MON)
        cal.change({"action": "void", "record": rec["id"], "reason": "wrong session"}, self.root, yes=True, today=MON)
        log = cal.Workspace(self.root).load().log
        kept = next(r for r in log["records"] if r["id"] == rec["id"])
        self.assertEqual(kept["minutes"], 70)
        self.assertEqual(kept["amended"][0]["previous"], {"minutes": 50})
        self.assertEqual(kept["voided"]["reason"], "wrong session")
        self.assertEqual(len(log["records"]), 2)

    def test_stale_revision_is_a_conflict(self):
        self.load_fixture()
        revision = cal.status(self.root, today=MON)["revision"]
        cal.change({"action": "subject", "id": "calc", "priority": 5}, self.root, yes=True, today=MON)
        with self.assertRaises(ConflictError):
            cal.change({"action": "subject", "id": "calc", "priority": 1}, self.root, yes=True, expected=revision, today=MON)

    def test_corrupt_files_are_never_rewritten(self):
        (self.folder / cal.INPUTS).write_text('{"schema": 1, "subjects": [{"id": "x"}]}', encoding="utf-8")
        before = (self.folder / cal.INPUTS).read_bytes()
        with self.assertRaises(ValidationError):
            cal.change({"action": "subject", "id": "y", "name": "Y"}, self.root, yes=True, today=MON)
        (self.folder / cal.LOG).write_text("not json", encoding="utf-8")
        with self.assertRaises(ValidationError):
            cal.status(self.root, today=MON)
        self.assertEqual((self.folder / cal.INPUTS).read_bytes(), before)

    def test_agenda_note_is_generated_and_protected(self):
        self.load_fixture()
        cal.plan(self.root, yes=True, today=MON)
        note = self.folder / cal.AGENDA
        self.assertIn("## Mon 2027-03-01", note.read_text(encoding="utf-8"))
        note.write_text(note.read_text(encoding="utf-8") + "\nmy own line\n", encoding="utf-8")
        result = cal.change({"action": "subject", "id": "calc", "priority": 5}, self.root, yes=True, today=MON)
        self.assertIn("edited by hand", result["agenda"])
        self.assertTrue(note.read_text(encoding="utf-8").endswith("my own line\n"))

    def test_interrupted_write_rolls_back(self):
        self.load_fixture()
        before = self.files()
        from nexo import transaction
        calls = {"n": 0}

        def fail_validator():
            calls["n"] += 1
            raise RuntimeError("simulated crash during validation")

        import warnings
        ws = cal.Workspace(self.root)
        with warnings.catch_warnings(), transaction.vault_lock(ws.root):
            warnings.simplefilter("ignore", RuntimeWarning)  # rollback keeps the displaced output for inspection
            ws.load()
            inputs = json.loads(json.dumps(ws.inputs))
            inputs["subjects"][0]["priority"] = 1
            with self.assertRaises(RuntimeError):
                transaction.apply_transaction(ws.root, {ws.rel(cal.INPUTS): cal._dump(inputs)}, "calendar",
                                              validator=fail_validator, expected={ws.rel(cal.INPUTS): ws.states[cal.INPUTS]})
        self.assertEqual(calls["n"], 1)
        self.assertEqual(self.files(), before)
        self.assertTrue(cal.status(self.root, today=MON)["ok"])


class ReplanTests(VaultCase):
    def setUp(self):
        super().setUp()
        self.load_fixture()
        self.v1 = cal.plan(self.root, yes=True, today=MON)

    def sessions(self, version=None):
        plan = cal.Workspace(self.root).load().plan
        return plan["versions"][(version or plan["active"]) - 1]["sessions"]

    def test_versions_preserve_the_original_plan(self):
        day3 = MON + timedelta(days=2)
        cal.change({"action": "log", "session": self.v1["sessions"][0]["id"], "status": "completed"}, self.root,
                   yes=True, today=day3)
        cal.change({"action": "exam", "id": "calc-mid", "date": "2027-04-02"}, self.root, yes=True, today=day3)
        original = copy.deepcopy(self.sessions(1))
        v2 = cal.plan(self.root, yes=True, today=day3, reason="midterm postponed")
        self.assertEqual(v2["version"], 2)
        self.assertEqual(self.sessions(1), original, "version 1 is never rewritten")
        history = cal.history(self.root)
        self.assertEqual([v["id"] for v in history["versions"]], [1, 2])
        self.assertIn("exam calc-mid moved from 2027-03-26 to 2027-04-02", history["versions"][1]["because"])
        shown = cal.agenda(self.root, "2027-03-01", "2027-03-07", today=day3)["entries"]
        self.assertEqual(next(e for e in shown if e["id"] == self.v1["sessions"][0]["id"])["status"], "completed")
        as_planned = cal.agenda(self.root, "2027-03-01", "2027-03-31", today=day3, version=1)["entries"]
        self.assertEqual(len([e for e in as_planned if not e["fixed"]]),
                         len([s for s in original if s["date"] <= "2027-03-31"]))

    def test_missed_session_is_caught_up_with_minimal_disruption(self):
        missed = self.v1["sessions"][0]
        day2 = MON + timedelta(days=1)
        cal.change({"action": "log", "session": missed["id"], "status": "missed"}, self.root, yes=True, today=day2)
        self.assertTrue(cal.status(self.root, today=day2)["replan"]["suggested"])
        preview = cal.plan(self.root, today=day2)
        catch_up = [s for s in preview["sessions"] if s.get("catch_up") == missed["id"]]
        self.assertTrue(catch_up, "the missed work is planned again")
        self.assertEqual(sum(s["minutes"] for s in preview["sessions"] if s["item"] == missed["item"]
                             and s["type"] not in ("review",)),
                         sum(s["minutes"] for s in self.v1["sessions"] if s["item"] == missed["item"]
                             and s["type"] not in ("review",)))
        diff = preview["diff"]
        self.assertGreater(diff["kept"], 3 * (len(diff["moved"]) + len(diff["added"])),
                           "most of the plan stays where it was: {}".format(diff))
        cal.plan(self.root, yes=True, today=day2)
        shown = cal.agenda(self.root, "2027-03-01", "2027-03-01", today=day2)["entries"]
        self.assertEqual(next(e for e in shown if e["id"] == missed["id"])["status"], "rescheduled")

    def test_catch_up_keeps_one_sitting_per_item_and_day(self):
        missed = self.v1["sessions"][0]
        day2 = MON + timedelta(days=1)
        cal.change({"action": "log", "session": missed["id"], "status": "missed"}, self.root, yes=True, today=day2)
        preview = cal.plan(self.root, today=day2)
        seen = set()
        for sess in study(preview["sessions"]):
            key = (sess["date"], sess["item"])
            self.assertNotIn(key, seen, "{} twice on {} (a kept session and its catch-up)".format(*key[::-1]))
            seen.add(key)

    def test_completed_and_locked_sessions_stay(self):
        day3 = MON + timedelta(days=2)
        done = self.v1["sessions"][0]
        cal.change({"action": "log", "session": done["id"], "status": "completed"}, self.root, yes=True, today=day3)
        later = [s for s in self.v1["sessions"] if s["date"] >= "2027-03-08" and s["type"] not in ("review", "exam-prep")]
        target = later[0]
        moved = cal.change({"action": "move", "session": target["id"], "date": "2027-03-14", "start": "10:00"}, self.root,
                           yes=True, today=day3)["session"]
        self.assertTrue(moved["locked"])
        cal.change({"action": "availability", "day": "sun", "windows": []}, self.root, yes=True, today=day3)
        v2 = cal.plan(self.root, yes=True, today=day3, full=True)
        kept = next(s for s in v2["sessions"] if s["id"] == target["id"])
        self.assertEqual((kept["date"], kept["start"]), ("2027-03-14", "10:00"), "locked survives a full rebuild")
        self.assertTrue(any("outside your availability" in w for w in v2["warnings"]))
        self.assertNotIn(done["id"], {s["id"] for s in v2["sessions"]}, "logged sessions stay in their version")
        plan = cal.Workspace(self.root).load().plan
        self.assertEqual(plan["versions"][0]["edits"][0]["previous"]["date"], target["date"])

    def test_unrelated_subjects_do_not_move(self):
        cal.change({"action": "item", "id": "prog-a3", "subject": "prog", "kind": "assignment", "title": "A3",
                    "minutes": 120, "due": "2027-04-30"}, self.root, yes=True, today=MON)
        preview = cal.plan(self.root, today=MON)
        moved = {m["id"].split("@")[0].split("-")[0] for m in preview["diff"]["moved"]}
        self.assertNotIn("calc", moved)
        before = {s["id"]: (s["date"], s["start"]) for s in self.v1["sessions"] if s["subject"] == "calc"}
        after = {s["id"]: (s["date"], s["start"]) for s in preview["sessions"] if s["subject"] == "calc"}
        same = sum(1 for k, v in before.items() if after.get(k) == v)
        self.assertGreaterEqual(same, len(before) * 0.9)

    def test_partial_completion_reduces_the_work(self):
        first = self.v1["sessions"][0]
        day2 = MON + timedelta(days=1)
        cal.change({"action": "log", "session": first["id"], "status": "partial", "minutes": 20, "remaining": 100},
                   self.root, yes=True, today=day2)
        preview = cal.plan(self.root, today=day2)
        left = sum(s["minutes"] for s in preview["sessions"] if s["item"] == first["item"] and s["type"] != "review")
        self.assertEqual(left, 100)

    def test_item_done_finishes_the_item(self):
        first = self.v1["sessions"][0]
        cal.change({"action": "log", "session": first["id"], "status": "completed", "item_done": True}, self.root,
                   yes=True, today=MON)
        preview = cal.plan(self.root, today=MON + timedelta(days=1))
        self.assertFalse([s for s in preview["sessions"] if s["item"] == first["item"] and s["type"] != "review"])

    def test_availability_change_and_unchanged_plan(self):
        day2 = MON + timedelta(days=1)
        again = cal.plan(self.root, today=MON)
        self.assertEqual(again["status"], "unchanged")
        cal.change({"action": "availability", "day": "wed", "windows": []}, self.root, yes=True, today=day2)
        v2 = cal.plan(self.root, yes=True, today=day2)
        self.assertFalse([s for s in v2["sessions"] if scheduler.weekday(date.fromisoformat(s["date"])) == "wed"
                          and not s.get("locked")])

    def test_conflicting_plan_needs_explicit_acceptance(self):
        cal.change({"action": "exam", "id": "calc-mid", "date": "2027-03-04"}, self.root, yes=True, today=MON)
        refused = cal.plan(self.root, yes=True, today=MON)
        self.assertFalse(refused["ok"])
        self.assertEqual(refused["status"], "conflicts")
        accepted = cal.plan(self.root, yes=True, today=MON, allow_conflicts=True)
        self.assertEqual(accepted["status"], "accepted")
        info = cal.status(self.root, today=MON)["plan"]
        self.assertTrue(info["accepted_conflicts"])
        self.assertTrue(info["conflicts"])

    def test_auto_replan_applies_conflict_free_revisions(self):
        cal.change({"action": "settings", "auto_replan": True}, self.root, yes=True, today=MON)
        day2 = MON + timedelta(days=1)
        result = cal.change({"action": "log", "session": self.v1["sessions"][0]["id"], "status": "missed"}, self.root,
                            yes=True, today=day2)
        self.assertIn("replanned", result)
        self.assertEqual(cal.history(self.root)["active"], result["replanned"]["version"])

    def test_manual_session_and_explain(self):
        added = cal.change({"action": "add", "item": "calc-u1", "date": "2027-03-06", "start": "16:00", "minutes": 45},
                           self.root, yes=True, today=MON)["session"]
        self.assertTrue(added["manual"] and added["locked"])
        self.assertTrue(added["id"].startswith("calc-u1@m"))
        info = cal.explain(self.v1["sessions"][0]["id"], self.root, today=MON)
        self.assertTrue(info["why"])
        self.assertEqual(info["listed_in"], [1])
        self.assertIn("remaining", info["progress"])

    def test_filters_select_without_changing_data(self):
        before = self.files()
        result = cal.agenda(self.root, "2027-03-01", "2027-03-31", today=MON, types=["exams"])
        self.assertEqual({e["type"] for e in result["entries"]}, {"exam"})
        finals = cal.agenda(self.root, "2027-03-01", "2027-05-31", today=MON, types=["finals"])["entries"]
        self.assertEqual({e["type"] for e in finals}, {"final"})
        classes = cal.agenda(self.root, "2027-03-01", "2027-03-07", today=MON, types=["classes"], subjects=["calc"])
        self.assertTrue(all(e["type"] == "class" and e["subject"] == "calc" for e in classes["entries"]))
        pending = cal.agenda(self.root, "2027-03-01", "2027-03-07", today=MON, statuses=["pending"])["entries"]
        self.assertTrue(pending and all(not e["fixed"] for e in pending))
        auto = cal.agenda(self.root, "2027-03-01", "2027-03-07", today=MON, auto_only=True)["entries"]
        self.assertFalse([e for e in auto if e.get("subject") == "hist"])
        cancelled = cal.agenda(self.root, "2027-03-31", "2027-03-31", today=MON, types=["classes"])["entries"]
        self.assertEqual(next(e for e in cancelled if e["source"] == "calc-tut")["status"], "cancelled")
        with self.assertRaises(ValidationError):
            cal.agenda(self.root, today=MON, types=["nope"])
        self.assertEqual(self.files(), before)


# ---------------------------------------------------------------- integration

class IntegrationTests(VaultCase):
    def test_sources_offer_degree_subjects_and_course_folders(self):
        from nexo import degree
        degree.init(self.root, yes=True)
        plan = {"schema": 1, "id": "p", "degree": "Bachelor of Testing", "institution": "Example University",
                "version": "1", "sources": [{"title": "synthetic"}],
                "subjects": [{"id": "M1", "name": "Mathematics I", "year": 1, "requires": {"enroll": None, "final": None}},
                             {"id": "M2", "name": "Mathematics II", "year": 1, "requires": {"enroll": None, "final": None}}]}
        draft = Path(self.tmp.name) / "plan.json"
        draft.write_text(json.dumps(plan), encoding="utf-8")
        degree.import_plan(draft, self.root, yes=True)
        degree.confirm("p", self.root, yes=True)
        degree.change({"action": "record", "subject": "M1", "kind": "course", "outcome": "in-progress"}, self.root, yes=True)
        (self.root / "25-Courses" / "Algebra").mkdir(parents=True)
        found = cal.sources(self.root)
        self.assertEqual([s["id"] for s in found["degree"]["subjects"]], ["M1"])
        self.assertIn("25-Courses/Algebra", found["courses"])
        self.assertNotIn("25-Courses/Calendar", found["courses"])

    def test_calendar_works_without_degree_or_city(self):
        for name in ("academic_calendar", "scheduler", "calendar_app", "localapp"):
            source = (REPO / "src" / "nexo" / (name + ".py")).read_text(encoding="utf-8")
            imports = [line for line in source.splitlines() if line.startswith(("import ", "from "))]
            self.assertFalse([line for line in imports if "degree" in line or "city" in line or "obsidian" in line], name)
            self.assertNotIn("nexo-city", source)
        self.assertEqual(cal.sources(self.root)["degree"], None)

    def test_cli_round_trip(self):
        env = dict(os.environ, PYTHONPATH=SRC)

        def run(*args, stdin=None):
            proc = subprocess.run([sys.executable, "-m", "nexo", "calendar", *args, "--vault", str(self.root), "--json"],
                                  capture_output=True, text=True, env=env, input=stdin)
            return proc.returncode, json.loads(proc.stdout)

        code, result = run("batch", "-", "--yes", stdin=FIXTURE.read_text(encoding="utf-8"))
        self.assertEqual(code, 0, result)
        code, preview = run("plan", "--from", "2027-03-01")
        self.assertEqual(code, 0, preview)
        code, accepted = run("plan", "--from", "2027-03-01", "--yes")
        self.assertEqual(accepted["status"], "accepted", accepted)
        code, status = run("status")
        self.assertTrue(status["set_up"])
        code, agenda = run("agenda", "--from", "2027-03-01", "--days", "3", "--type", "classes")
        self.assertTrue(all(e["type"] == "class" for e in agenda["entries"]))
        code, error = run("change", "{not json")
        self.assertEqual(code, 2)
        self.assertFalse(error["ok"])
        code, page = run("api", stdin=json.dumps({"path": "/assets"}))
        self.assertIn("<style>", page["html"])
        self.assertNotIn('<script src="/app.js"></script>', page["html"])
        code, state = run("api", stdin=json.dumps({"path": "/api/state"}))
        self.assertTrue(state["set_up"])
        code, bad = run("api", stdin=json.dumps({"path": "/api/elsewhere"}))
        self.assertFalse(bad["ok"])


class AppTests(VaultCase):
    def setUp(self):
        super().setUp()
        self.load_fixture()
        self.server = calendar_app.make_server(self.root, 0)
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
            req.add_header("X-Nexo-Token", token or self.server.pairing)
        if data:
            req.add_header("Content-Type", "application/json")
        for key, value in (headers or {}).items():
            req.add_header(key, value)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, resp.read(), resp.headers
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read(), exc.headers

    def test_static_files_and_security_headers(self):
        for name in ("/", "/app.js", "/app.css"):
            status, body, headers = self.call(name, token=False)
            self.assertEqual(status, 200, name)
            self.assertIn("default-src 'none'", headers["Content-Security-Policy"])
            self.assertEqual(headers["X-Content-Type-Options"], "nosniff")

    def test_api_needs_token_host_and_origin(self):
        self.assertEqual(self.call("/api/state", token=False)[0], 403)
        self.assertEqual(self.call("/api/state", token="wrong")[0], 403)
        self.assertEqual(self.call("/api/state", headers={"Origin": "http://evil.example"})[0], 403)
        self.assertEqual(self.call("/api/state", headers={"Host": "evil.example"})[0], 421)
        self.assertEqual(self.call("/api/view", {"nope": 1})[0], 400)

    def test_state_view_plan_change_explain_round_trip(self):
        status, body, _ = self.call("/api/state")
        state = json.loads(body)
        self.assertTrue(state["set_up"])
        calc = next(s for s in state["subjects"] if s["id"] == "calc")
        self.assertIn("remaining", calc)
        self.assertIn("color", calc)
        _, body, _ = self.call("/api/plan", {"op": {"from": "2027-03-01"}, "yes": True, "expected": state["revision"]})
        accepted = json.loads(body)
        self.assertEqual(accepted["status"], "accepted", accepted)
        _, body, _ = self.call("/api/view", {"op": {"from": "2027-03-01", "to": "2027-03-07"}})
        view = json.loads(body)
        session = next(e for e in view["entries"] if not e["fixed"])
        _, body, _ = self.call("/api/change", {"op": {"action": "lock", "session": session["id"]}, "yes": True,
                                               "expected": view["revision"]})
        self.assertTrue(json.loads(body)["session"]["locked"])
        _, body, _ = self.call("/api/change", {"op": {"action": "lock", "session": session["id"]}, "yes": True,
                                               "expected": view["revision"]})
        self.assertIn("changed since it was read", json.loads(body)["error"])
        _, body, _ = self.call("/api/explain", {"op": {"session": session["id"]}})
        self.assertTrue(json.loads(body)["why"])
        _, body, _ = self.call("/api/plan", {"op": {"bogus": 1}})
        self.assertFalse(json.loads(body)["ok"])

    def test_server_needs_a_set_up_vault(self):
        other = Path(self.tmp.name) / "plain"
        initialize_vault(other)
        with self.assertRaises(ValidationError):
            calendar_app.make_server(other, 0)

    def test_page_has_no_external_resources_and_keeps_host_hooks(self):
        base = REPO / "src" / "nexo" / "data" / "calendar-app"
        html = (base / "index.html").read_text(encoding="utf-8")
        self.assertIn('<link rel="stylesheet" href="/app.css">', html)
        self.assertIn('<script src="/app.js"></script>', html)
        self.assertIn('id="app"', html)
        for name in ("index.html", "app.js", "app.css"):
            text = (base / name).read_text(encoding="utf-8")
            self.assertNotRegex(text, r"https?://", name)
            self.assertNotIn("style=\"", text if name == "index.html" else "", name)
        script = (base / "app.js").read_text(encoding="utf-8")
        self.assertIn("NEXO_HOST", script)
        self.assertIn("X-Nexo-Token", script)
        page = calendar_app.page()
        self.assertNotIn("/app.js", page["html"])


if __name__ == "__main__":
    unittest.main()
