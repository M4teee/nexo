"""The study timer (`nexo calendar focus`): what pomodoros record, how the plan counts them and what adds up."""

import contextlib
import io
import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from nexo import academic_calendar as cal
from nexo import calendar_app, calendar_model, calendar_views, focus_time, study_time, work
from nexo.cli import main
from nexo.errors import ValidationError
from nexo.vault import initialize_vault

MON = date(2027, 3, 1)
TUE, WED = MON + timedelta(days=1), MON + timedelta(days=2)


class FocusCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.vault = Path(tmp.name).resolve() / "vault"
        initialize_vault(self.vault)
        cal.init(self.vault, yes=True)
        self.write([{"action": "availability", "week": {d: [["18:00", "21:00"]] for d in study_time.DAYS}},
                    {"action": "settings", "review": "none", "exam_prep_ratio": 0},
                    {"action": "subject", "id": "calc", "name": "Calculus"}, {"action": "subject", "id": "phys", "name": "Physics"},
                    {"action": "item", "id": "c1", "subject": "calc", "title": "Limits", "minutes": 60, "due": "2027-03-04"},
                    {"action": "item", "id": "c2", "subject": "calc", "title": "Derivatives", "minutes": 120, "due": "2027-03-12"},
                    {"action": "item", "id": "p1", "subject": "phys", "title": "Kinematics", "minutes": 120, "due": "2027-03-12"},
                    {"action": "exam", "id": "mid", "subject": "calc", "date": "2027-03-15"}])
        self.assertTrue(cal.plan(self.vault, yes=True, today=MON)["applied"])

    def write(self, ops, today=MON):
        result = cal.change_batch(ops, self.vault, True, today=today)
        self.assertTrue(result["applied"], result)
        return result

    def pomodoro(self, today=MON, **op):
        return cal.change(dict(op, action="pomodoro"), self.vault, True, today=today)

    def log(self):
        return calendar_model.Workspace(self.vault).load().log

    def left(self, item):
        ws = calendar_model.Workspace(self.vault).load()
        sessions = {sid: s for sid, (_, s) in calendar_model.all_sessions(ws.plan).items()}
        return focus_time.study_load.item_progress(ws.inputs, ws.log, sessions)[item]["remaining"]

    def session(self, item="c1"):
        return next(s for s in calendar_model.active_version(calendar_model.Workspace(self.vault).load().plan)["sessions"] if s["item"] == item)

    def focus(self, today=MON):
        return calendar_views.focus(self.vault, today=today)

    def subject(self, sid, today=MON):
        return next(s for s in self.focus(today)["subjects"] if s["id"] == sid)


class SessionTests(FocusCase):
    def test_the_pomodoros_of_a_session_complete_it(self):
        sess = self.session()
        self.assertEqual((sess["date"], sess["minutes"]), ("2027-03-01", 60))
        first = self.pomodoro(session=sess["id"])
        self.assertEqual((first["record"]["status"], first["record"]["minutes"]), ("in-progress", 30))
        self.assertEqual(self.left("c1"), 30)
        self.assertEqual(self.focus()["sessions"][0], {"session": sess["id"], "subject": "calc", "title": "Limits", "date": sess["date"],
                                                       "start": sess["start"], "done": 1, "needed": 2})
        second = self.pomodoro(session=sess["id"])
        self.assertEqual((second["record"]["id"], second["record"]["status"], second["record"]["minutes"]), (first["record"]["id"], "completed", 60))
        self.assertEqual((self.left("c1"), len(self.log()["records"]), len(self.log()["pomodoros"])), (0, 1, 2))
        self.pomodoro(session=sess["id"])  # it took longer than planned: that measures the pace and is no new content
        self.assertEqual((self.log()["records"][0]["minutes"], self.left("c1")), (90, 0))

    def test_studying_now_does_not_ask_for_a_new_plan(self):
        self.pomodoro(session=self.session()["id"])
        self.assertEqual(cal.plan(self.vault, today=MON)["status"], "unchanged")
        cal.plan(self.vault, yes=True, full=True, today=MON)
        self.pomodoro(session=self.session("c1")["id"] if any(s["item"] == "c1" for s in self.sessions()) else "c1@1")
        self.assertFalse(calendar_views.status(self.vault, MON)["replan"]["suggested"], calendar_views.status(self.vault, MON)["replan"])

    def sessions(self):
        return calendar_model.active_version(calendar_model.Workspace(self.vault).load().plan)["sessions"]

    def test_a_half_done_session_is_partial_the_day_after_and_its_rest_is_spread_again(self):
        sess = self.session()
        self.pomodoro(session=sess["id"])
        status = calendar_views.status(self.vault, TUE)
        self.assertEqual([u["id"] for u in status["unrecorded"] if u["id"] == sess["id"]], [])
        self.assertTrue(status["replan"]["suggested"])
        entry = next(e for e in calendar_views.agenda(self.vault, MON.isoformat(), MON.isoformat(), today=TUE)["entries"] if e["id"] == sess["id"])
        self.assertEqual(entry["status"], "partial")
        plan = cal.plan(self.vault, yes=True, today=TUE)
        again = [s for s in plan["sessions"] if s["item"] == "c1"]
        self.assertEqual(sum(s["minutes"] for s in again), 30)
        self.assertLess(max(s["date"] for s in again), "2027-03-04")

    def test_what_the_user_recorded_is_not_touched(self):
        sess = self.session()
        cal.change({"action": "log", "session": sess["id"], "status": "partial", "minutes": 20}, self.vault, True, today=MON)
        result = self.pomodoro(session=sess["id"])
        self.assertIsNone(result["record"])
        self.assertTrue(result["warnings"])
        self.assertEqual((self.left("c1"), len(self.log()["records"])), (40, 1))
        self.assertEqual(self.subject("calc")["today"]["minutes"], 25)

    def test_what_the_user_says_later_wins_over_the_timer(self):
        sess = self.session()
        self.pomodoro(session=sess["id"])
        cal.change({"action": "log", "session": sess["id"], "status": "partial"}, self.vault, True, today=MON)
        self.assertEqual((self.log()["records"][-1]["minutes"], self.left("c1")), (30, 30))  # counted once

    def test_a_pomodoro_can_be_taken_back(self):
        sess = self.session()
        one, two = self.pomodoro(session=sess["id"])["pomodoros"][0], self.pomodoro(session=sess["id"])["pomodoros"][0]
        void = lambda p: cal.change({"action": "void", "record": p["id"], "reason": "not mine"}, self.vault, True, today=MON)  # noqa: E731
        void(two)
        self.assertEqual((self.log()["records"][0]["status"], self.left("c1")), ("in-progress", 30))
        void(one)
        self.assertEqual((bool(self.log()["records"][0].get("voided")), self.left("c1")), (True, 60))
        with self.assertRaisesRegex(ValidationError, "already voided"):
            void(one)
        self.assertEqual(self.pomodoro(session=sess["id"])["record"]["minutes"], 30)

    def test_a_missed_session_can_be_studied_another_day(self):
        sess = self.session()
        self.pomodoro(session=sess["id"], today=TUE, count=2)
        self.assertEqual((self.log()["records"][0]["date"], self.left("c1")), ("2027-03-02", 0))


class TargetTests(FocusCase):
    def test_content_without_a_session_asks_for_a_new_plan(self):
        self.assertEqual(self.left("p1"), 120)
        result = self.pomodoro(item="p1", count=2)
        self.assertEqual((result["record"]["status"], result["record"]["minutes"], self.left("p1")), ("completed", 60, 60))
        self.assertTrue(calendar_views.status(self.vault, MON)["replan"]["suggested"])
        plan = cal.plan(self.vault, yes=True, today=MON)
        self.assertEqual(sum(s["minutes"] for s in plan["sessions"] if s["item"] == "p1"), 60)
        cal.change({"action": "void", "record": result["pomodoros"][0]["id"], "reason": "one less"}, self.vault, True, today=MON)
        self.assertEqual(self.left("p1"), 90)

    def test_a_subject_alone_only_adds_time(self):
        self.pomodoro(subject="phys", count=3)
        row = self.subject("phys")
        self.assertEqual((row["today"], row["left"], self.left("p1"), self.log()["records"]), ({"minutes": 75, "pomodoros": 3}, 4, 120, []))

    def test_a_project_needs_to_exist(self):
        with self.assertRaisesRegex(ValidationError, "No project"):
            self.pomodoro(project="app")
        work.init(self.vault, yes=True)
        work.change({"action": "project.create", "id": "app", "name": "My app"}, vault=self.vault, yes=True)
        self.pomodoro(project="app")
        self.assertEqual([(p["name"], p["total"]["minutes"]) for p in self.focus()["projects"]], [("My app", 25)])

    def test_what_makes_no_sense_is_refused(self):
        for op in ({"item": "nope"}, {"subject": "nope"}, {"session": "nope"}, {"item": "c1", "subject": "calc"}, {"minutes": 0},
                   {"minutes": 9.5}, {"count": 99}, {"date": "2027-03-02"}, {"start": "25:00"}, {"other": 1}, {"complete": "yes"}):
            with self.subTest(op), self.assertRaises(ValidationError):
                self.pomodoro(**op)
        self.assertNotIn("pomodoros", self.log())

    def test_the_same_pomodoro_sent_twice_counts_once(self):
        self.pomodoro(subject="calc", key="k1")
        self.assertTrue(self.pomodoro(subject="calc", key="k1")["already"])
        self.assertEqual(self.focus()["total"]["pomodoros"], 1)


class SummaryTests(FocusCase):
    def test_what_was_cut_short_is_time_but_no_pomodoro(self):
        self.pomodoro(minutes=10, complete=False)
        focus = self.focus()
        self.assertEqual((focus["today"], focus["streak"]), ({"minutes": 10, "pomodoros": 0}, 0))
        self.assertEqual(focus["days"][-1]["by"], {"": 10})

    def test_the_week_is_compared_with_what_was_planned(self):
        planned = self.subject("calc")["planned_week"]
        self.assertGreaterEqual(planned, 2)
        self.assertEqual(self.subject("calc")["behind"], 0)
        self.assertGreater(self.subject("calc", WED)["behind"], 0)
        self.pomodoro(session=self.session()["id"], count=2)
        self.assertEqual(self.subject("calc", TUE)["behind"], 0)
        cal.plan(self.vault, yes=True, today=TUE)
        self.assertEqual(self.subject("calc", TUE)["planned_week"], planned)  # a revision does not forget Monday
        self.assertEqual(self.subject("calc")["next_date"], {"title": "Limits", "date": "2027-03-04", "days": 3})

    def test_the_streak_waits_for_today(self):
        self.pomodoro()
        self.pomodoro(today=TUE)
        self.assertEqual([self.focus(d)["streak"] for d in (MON, TUE, WED, WED + timedelta(days=1))], [1, 2, 2, 0])

    def test_the_timer_is_set_without_touching_the_plan(self):
        self.write([{"action": "settings", "pomodoro": {"focus": 50, "short_break": 10}}])
        self.write([{"action": "settings", "pomodoro": {"auto": True}}])
        timer = self.focus()["timer"]
        self.assertEqual((timer["focus"], timer["short_break"], timer["rounds"], timer["auto"]), (50, 10, 4, True))
        self.assertEqual(self.pomodoro(session=self.session()["id"])["record"]["status"], "completed")  # 50 and its break fill the hour
        self.assertFalse(calendar_views.status(self.vault, MON)["replan"]["suggested"])
        for bad in ({"focus": 0}, {"rounds": 1.5}, {"other": 1}, 25):
            with self.subTest(bad), self.assertRaises(ValidationError):
                self.write_one(bad)

    def write_one(self, value):
        return cal.change({"action": "settings", "pomodoro": value}, self.vault, True, today=MON)

    def test_a_vault_without_a_calendar_says_how_to_have_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp).resolve() / "vault"
            initialize_vault(vault)
            answer = calendar_app.api({"path": "/api/focus"}, vault)
            self.assertFalse(answer["set_up"])
            self.assertIn("not set up", focus_time.render(answer))

    def test_a_log_from_before_the_timer_still_opens(self):
        self.assertNotIn("pomodoros", self.log())
        self.assertEqual(self.focus()["total"], {"minutes": 0, "pomodoros": 0})
        self.pomodoro(session=self.session()["id"])
        text = focus_time.render(self.focus())
        self.assertIn("Calculus", text)
        json.dumps(self.focus())

    def test_the_command_answers_a_person_and_an_agent(self):
        self.pomodoro(subject="calc")
        said = []
        for extra in ([], ["--json"]):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(main(["calendar", "focus", "--vault", str(self.vault), *extra]), 0)
            said.append(out.getvalue())
        self.assertIn("Calculus", said[0])
        self.assertEqual(json.loads(said[1])["total"]["pomodoros"], 1)


if __name__ == "__main__":
    unittest.main()
