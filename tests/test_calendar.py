"""Study calendar and adaptive study scheduler (`nexo calendar`).

Deterministic tests with synthetic subjects, schedules and study records only (src/nexo/data/demo and inputs built
here). Dates are fixed and "today" is passed explicitly, so nothing depends on the clock. How the calendar page looks
is checked visually (docs/calendar.md, "What is tested").
"""

import contextlib
import copy
import http.client
import io
import json
import os
import random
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
from unittest import mock

from nexo import academic_calendar as cal
from nexo import calendar_app, calendar_model, calendar_views, scheduler, study_load, study_time
from nexo.config import validate_vault_config
from nexo.errors import ConflictError, ValidationError
from nexo.vault import adopt_vault, initialize_vault, validate_vault

REPO = Path(__file__).resolve().parents[1]
SRC = str(REPO / "src")
FIXTURE = REPO / "src" / "nexo" / "data" / "demo" / "semester.json"
MON = date(2027, 3, 1)  # a Monday
EVENINGS = {d: [["18:00", "21:00"]] for d in study_time.DAYS}


def inputs(subjects, items, exams=(), classes=(), events=(), availability=None, exceptions=(), **settings):
    raw = {"subjects": list(subjects), "items": list(items), "exams": list(exams), "classes": list(classes),
           "events": list(events), "availability": availability or EVENINGS, "exceptions": list(exceptions),
           "settings": settings}
    result, errors = calendar_model.normalize_inputs(raw)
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
    return study_time.to_minutes(text)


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

    def test_never_exceeds_the_daily_limit(self):
        data = inputs([subject("A")], units("A", 1, minutes=60) + units("A", 1, "practice", minutes=80),
                      exams=[{"id": "x", "subject": "A", "date": "2027-03-05"}], max_daily_minutes=120)
        days = {}
        for s in build(data)["sessions"]:
            days[s["date"]] = days.get(s["date"], 0) + s["minutes"]
        self.assertLessEqual(max(days.values()), 120)
        self.assertEqual(sum(s["minutes"] for s in study(build(data)["sessions"])), 140)

    def test_random_plans_keep_every_hard_rule(self):
        """Property test: whatever the inputs, sessions fit the availability and the limits, never overlap, respect
        prerequisites and deadlines, and the work is either planned or reported."""
        for seed in range(150):
            rng = random.Random(seed)
            cap = rng.choice([60, 90, 120, 180, 240])
            hours = {d: [["17:00", "{}:00".format(rng.randint(18, 23))]] for d in study_time.DAYS if rng.random() < 0.8}
            hours.setdefault("mon", [["17:00", "20:00"]])
            subjects = [subject(s) for s in "ABC"[:rng.randint(1, 3)]]
            items, exams = [], []
            for s in subjects:
                items += units(s["id"], rng.randint(1, 6), rng.choice(["theory", "practice"]),
                               rng.choice([20, 45, 60, 80, 130]), rng.random() < 0.5)
                if rng.random() < 0.7:
                    exams.append({"id": s["id"] + "-x", "subject": s["id"],
                                  "date": (MON + timedelta(days=rng.randint(4, 30))).isoformat()})
            data = inputs(subjects, items, exams, availability=hours, max_daily_minutes=cap,
                          session_minutes=rng.choice([30, 50, 60]))
            result, days, ends = build(data), {}, {}
            for s in result["sessions"]:
                day = date.fromisoformat(s["date"])
                spans = hours.get(study_time.DAYS[day.weekday()], [])
                self.assertTrue(any(mins(a) <= mins(s["start"]) and mins(s["end"]) <= mins(b) for a, b in spans), (seed, s))
                self.assertEqual(mins(s["end"]) - mins(s["start"]), s["minutes"], (seed, s))
                days.setdefault(s["date"], []).append((mins(s["start"]), mins(s["end"])))
            for day, spans in days.items():
                spans.sort()
                self.assertLessEqual(sum(e - b for b, e in spans), cap, (seed, day))
                self.assertTrue(all(x[1] <= y[0] for x, y in zip(spans, spans[1:])), (seed, day))
            planned = {}
            for s in study(result["sessions"]):
                planned[s["item"]] = planned.get(s["item"], 0) + s["minutes"]
                ends[s["item"]] = max(ends.get(s["item"], ""), s["date"] + s["start"])
            missing = {c["item"]: c["missing_minutes"] for c in result["conflicts"] if c.get("item")}
            for item in data["items"]:
                total = planned.get(item["id"], 0)
                self.assertLessEqual(total, max(item["minutes"], 25), (seed, item["id"]))
                if total < item["minutes"] and item["id"] not in missing:
                    self.assertTrue(any(item["title"] in w for w in result["warnings"]), (seed, item["id"]))
                starts = [s["date"] + s["start"] for s in study(result["sessions"]) if s["item"] == item["id"]]
                for other in item["after"]:
                    self.assertTrue(not starts or ends.get(other, "~") < min(starts), (seed, item["id"]))
            for exam in exams:
                self.assertTrue(all(s["date"] < exam["date"] for s in study(result["sessions"])
                                    if s["subject"] == exam["subject"]), (seed, exam))

    def test_subject_caps_hold_in_fresh_and_revised_plans(self):
        """Property test: the daily and weekly caps of a subject count what was studied, kept and planned, and only
        work with a deadline at risk goes over them, marked as such."""
        kept = over = 0
        for seed in range(60):
            rng = random.Random(seed)
            subjects = [subject(s, weekly_minutes=rng.choice([None, 90, 150]), max_daily_minutes=rng.choice([None, 60, 90]))
                        for s in "AB"]
            items, exams = [], []
            for s in subjects:
                items += units(s["id"], rng.randint(3, 8), minutes=rng.choice([45, 60, 90]))
                if rng.random() < 0.5:
                    exams.append({"id": s["id"] + "-x", "subject": s["id"],
                                  "date": (MON + timedelta(days=rng.randint(6, 40))).isoformat()})
            data = inputs(subjects, items, exams, horizon_days=28, max_subject_minutes_per_day=120)
            first = build(data)["sessions"]
            self.check_caps(data, first, [], seed)
            thursday, records = MON + timedelta(days=3), []
            for s in first:
                if s["date"] <= thursday.isoformat() and rng.random() < 0.7:
                    records.append({"id": "r-" + s["id"], "session": s["id"], "item": s["item"], "subject": s["subject"],
                                    "date": s["date"], "status": "completed", "planned": s["minutes"], "type": s["type"]})
            records.append({"id": "extra", "subject": "A", "date": MON.isoformat(), "status": "completed", "minutes": 30})
            revised = build(data, start=thursday, log={"records": records}, previous=first,
                            history=[s["id"] for s in first])["sessions"]
            self.check_caps(data, revised, records, seed)
            kept += sum(any(w.startswith("Kept") for w in s["why"]) for s in revised)
            over += sum(bool(s.get("over_cap")) for s in revised)
        self.assertGreater(kept, 100, "the revisions keep sessions")
        self.assertGreater(over, 0, "some deadlines need more than the caps")

    def check_caps(self, data, sessions, records, seed):
        for s in sessions:
            if s.get("over_cap"):
                self.assertTrue(s["hard"], (seed, s))
        used = [(s["subject"], s["date"], s["minutes"]) for s in sessions if not s.get("over_cap")]
        used += [(r["subject"], r["date"], r.get("minutes") or r["planned"]) for r in records]
        for sub in data["subjects"]:
            days, weeks = {}, {}
            for sid, day, minutes in used:
                if sid == sub["id"]:
                    week = date.fromisoformat(day).isocalendar()[:2]
                    days[day], weeks[week] = days.get(day, 0) + minutes, weeks.get(week, 0) + minutes
            planned = {s["date"] for s in sessions if s["subject"] == sub["id"] and not s.get("over_cap")}
            for day in planned:
                self.assertLessEqual(days[day], sub.get("max_daily_minutes") or 120, (seed, sub["id"], day))
                week = date.fromisoformat(day).isocalendar()[:2]
                if sub.get("weekly_minutes"):
                    self.assertLessEqual(weeks[week], sub["weekly_minutes"], (seed, sub["id"], week))

    def test_a_class_happens_from_its_first_to_its_last_day_included(self):
        day = {"day": "mon", "from": "2027-03-01", "until": "2027-03-15", "cancelled": ["2027-03-08"]}
        happens = [d for d in range(-7, 22) if study_time.class_occurs(day, MON + timedelta(days=d))]
        self.assertEqual(happens, [0, 14])

    def test_a_partial_session_without_minutes_credits_half(self):
        data = inputs([subject("A")], units("A", 1, minutes=120))
        rec = {"id": "r", "session": "x", "item": "A-t1", "subject": "A", "date": "2027-03-01", "planned": 60}
        for extra, credited in (({"status": "completed"}, 60), ({"status": "partial"}, 30), ({"status": "partial", "minutes": 45}, 45),
                                ({"status": "missed"}, 0), ({"status": "completed", "voided": True}, 0)):
            state = study_load.item_progress(data, {"records": [dict(rec, **extra)]}, {})["A-t1"]
            self.assertEqual((state["credited"], state["remaining"]), (credited, 120 - credited), extra)

    def test_a_deferred_item_waits_until_its_date(self):
        data = inputs([subject("A")], units("A", 1))
        rec = {"id": "r", "session": "x", "item": "A-t1", "subject": "A", "date": "2027-03-01", "status": "deferred",
               "until": "2027-03-10"}
        sessions = study(build(data, log={"records": [rec]})["sessions"])
        self.assertGreaterEqual(min(s["date"] for s in sessions), "2027-03-10")

    def test_an_exam_that_names_what_it_covers_leaves_the_rest_alone(self):
        exam = {"id": "A-x", "subject": "A", "date": "2027-03-12", "covers": ["A-t1"]}
        result = build(inputs([subject("A")], units("A", 2), exams=[exam]))
        deadline = {s["item"]: s["deadline"] for s in study(result["sessions"])}
        self.assertLess(deadline["A-t1"], "2027-03-12")
        self.assertGreater(deadline["A-t2"], "2027-03-12")

    def test_an_exam_too_small_to_prepare_is_mentioned(self):
        exam = {"id": "A-x", "subject": "A", "date": "2027-03-12"}
        for minutes, silent in ((30, False), (600, True)):
            result = build(inputs([subject("A")], units("A", 1, minutes=minutes), exams=[exam]))
            self.assertEqual("No preparation time" not in " ".join(result["warnings"]), silent)
            self.assertEqual(any(s["type"] == "exam-prep" for s in result["sessions"]), silent)

    def test_a_lower_cap_releases_the_sessions_that_no_longer_fit(self):
        plan = lambda cap: inputs([subject("A", weekly_minutes=cap)], units("A", 6), horizon_days=14)
        first = build(plan(None))["sessions"]
        weeks = lambda sessions: [sum(s["minutes"] for s in study(sessions) if low <= s["date"] <= high)
                                  for low, high in (("2027-03-01", "2027-03-07"), ("2027-03-08", "2027-03-14"))]
        self.assertGreater(max(weeks(first)), 90)
        self.assertLessEqual(max(weeks(build(plan(90), previous=first)["sessions"])), 90)

    def test_a_target_that_passed_no_longer_empties_the_plan(self):
        for exams in ([], [{"id": "x", "subject": "A", "date": "2027-03-19"}]):
            result = build(inputs([subject("A", target="2027-02-01")], units("A", 2), exams=exams))
            self.assertEqual(sum(s["minutes"] for s in study(result["sessions"])), 120)
            self.assertIn("target 2027-02-01 has passed", " ".join(result["warnings"]))

    def test_a_long_chain_of_prerequisites_is_valid(self):
        self.assertEqual(len(inputs([subject("A")], units("A", 1500, chain=True))["items"]), 1500)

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
        for first, second in (("a", "b"), ("b", "a")):  # whatever the alphabetical order says
            data = inputs([subject(first, priority=5), subject(second, priority=1)], units(first, 4) + units(second, 4),
                          exams=[{"id": s + "-x", "subject": s, "date": "2027-03-15"} for s in "ab"])
            work = study(build(data)["sessions"])
            self.assertEqual(work[0]["subject"], first)
            early = lambda sid: sum(s["minutes"] for s in work if s["subject"] == sid and s["date"] <= "2027-03-05")  # noqa: E731
            self.assertGreater(early(first), early(second))

    def test_work_that_is_due_today_or_inside_the_margin_is_planned(self):
        data = inputs([subject("A")], [{"id": "tp", "subject": "A", "kind": "assignment", "title": "TP", "minutes": 60, "due": "2027-03-01"}])
        result = build(data)
        self.assertEqual(([s["date"] for s in study(result["sessions"])], result["conflicts"]), (["2027-03-01"], []))
        data = inputs([subject("A")], units("A", 2), exams=[{"id": "x", "subject": "A", "date": "2027-03-03"}], deadline_margin_days=3)
        result = build(data)
        self.assertTrue(study(result["sessions"]))
        self.assertTrue(all(s["date"] < "2027-03-03" for s in study(result["sessions"])))
        self.assertNotIn("past-deadline", [c["type"] for c in result["conflicts"]])
        overdue = inputs([subject("A")], [{"id": "tp", "subject": "A", "kind": "assignment", "title": "TP", "minutes": 60, "due": "2027-02-28"}])
        self.assertIn("past-deadline", [c["type"] for c in build(overdue)["conflicts"]])

    def test_the_hours_already_gone_are_not_planned(self):
        data = inputs([subject("A")], units("A", 4), exams=[{"id": "x", "subject": "A", "date": "2027-03-06"}])
        now = scheduler.build(data, {"records": []}, MON, None, [], "full", MON, mins("19:07"))["sessions"]
        today = [s for s in now if s["date"] == MON.isoformat()]
        self.assertTrue(today)
        self.assertTrue(all(s["start"] >= "19:10" for s in today), today)
        first = build(data)["sessions"]
        self.assertEqual(first[0]["start"], "18:00")
        again = scheduler.build(data, {"records": []}, MON, first, [], "repair", MON, mins("19:07"))["sessions"]
        self.assertIn(("A-t1@1", "18:00"), [(s["id"], s["start"]) for s in again], "it may be under way: only the user knows")

    def test_a_session_under_way_is_not_planned_again(self):
        data = inputs([subject("A")], units("A", 1, minutes=60))
        first = build(data)["sessions"]
        record = {"session": first[0]["id"], "item": "A-t1", "subject": "A", "type": "theory", "status": "in-progress",
                  "planned": 60, "date": first[0]["date"]}
        self.assertEqual(study(build(data, log={"records": [record]}, previous=first)["sessions"]), [])

    def test_leftovers_lengthen_the_session_that_stays_or_become_a_whole_one(self):
        def after(minutes, **options):
            data = inputs([subject("A", **options)], units("A", 1, minutes=120), exams=[{"id": "x", "subject": "A", "date": "2027-03-20"}])
            first = build(data)["sessions"]
            done = study(first)[0]
            record = {"session": done["id"], "item": "A-t1", "subject": "A", "type": "theory", "status": "partial",
                      "planned": 60, "minutes": minutes, "date": done["date"]}
            start = date.fromisoformat(done["date"]) + timedelta(days=1)
            return [s["minutes"] for s in study(build(data, start, {"records": [record]}, first)["sessions"])]
        self.assertEqual(after(50), [70])
        self.assertEqual(after(60), [60])
        capped = after(50, max_daily_minutes=60)  # the limit of the subject still counts
        self.assertEqual((sum(capped), len(capped), min(capped) >= 30), (70, 2, True))

    def test_a_short_session_waits_for_its_prerequisite_the_same_day(self):
        days = {"mon": [["12:00", "12:30"], ["18:00", "21:00"]]}
        data = inputs([subject("A")], [{"id": "a", "subject": "A", "kind": "theory", "title": "a", "minutes": 60, "order": 1, "due": "2027-03-01"},
                                       {"id": "b", "subject": "A", "kind": "theory", "title": "b", "minutes": 30, "order": 2, "after": ["a"],
                                        "due": "2027-03-01"}], availability=days)
        a, b = sorted(study(build(data)["sessions"]), key=lambda s: s["item"])
        self.assertEqual((a["date"], b["date"]), ("2027-03-01", "2027-03-01"))
        self.assertGreaterEqual(b["start"], a["end"])

    def test_content_left_after_the_last_exam_is_mentioned(self):
        data = inputs([subject("A")], units("A", 2), exams=[{"id": "x", "subject": "A", "date": "2027-02-20"}])
        self.assertTrue(any("last exam was on 2027-02-20" in w for w in build(data)["warnings"]))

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
            windows = study_time.day_windows(data, day)
            self.assertTrue(any(a <= s and e <= b for a, b in windows), sess)
            self.assertNotEqual(sess["date"], "2027-03-03", "unavailable day")
            if study_time.weekday(day) == "tue":
                self.assertGreaterEqual(s, mins("19:45"), "class 18:00-19:30 plus a 15-minute buffer")
        self.assertFalse([s for s in result["sessions"] if study_time.weekday(date.fromisoformat(s["date"])) in ("thu", "fri", "sun")])

    def test_daily_limits_breaks_and_session_lengths(self):
        data = inputs([subject("A"), subject("B")], units("A", 10, minutes=120) + units("B", 10, minutes=120),
                      exams=[{"id": "A-x", "subject": "A", "date": "2027-03-12"},
                             {"id": "B-x", "subject": "B", "date": "2027-03-12"}],
                      availability={d: [["08:00", "22:00"]] for d in study_time.DAYS},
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
                      availability={d: [["10:00", "12:00"], ["18:00", "21:00"]] for d in study_time.DAYS})
        starts = {}
        for sess in build(data)["sessions"]:
            if sess["subject"] == "A" and sess["type"] != "review":
                self.assertIn(study_time.weekday(date.fromisoformat(sess["date"])), ("sat", "sun"))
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
                                                                  for d in study_time.DAYS})
        started = time.process_time()
        result = build(data)
        self.assertLess(time.process_time() - started, 10)
        self.assertTrue(result["feasible"], result["conflicts"][:2])
        self.assertGreater(len(result["sessions"]), 240)


# ---------------------------------------------------------------- vault, history and replanning

class VaultCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "vault"
        initialize_vault(self.root)
        cal.init(self.root, yes=True)
        self.folder = self.root / calendar_model.DEFAULT_FOLDER

    def tearDown(self):
        self.tmp.cleanup()

    def load_fixture(self):
        ops = json.loads(FIXTURE.read_text(encoding="utf-8"))
        result = cal.change_batch(ops, self.root, yes=True, today=MON)
        self.assertTrue(result["ok"], result["errors"])
        return result

    def files(self):
        return {name: (self.folder / name).read_bytes() for name in (calendar_model.INPUTS, calendar_model.PLAN, calendar_model.LOG)}


class SetupTests(VaultCase):
    def test_init_previews_writes_and_keeps_config_on_updates(self):
        other = Path(self.tmp.name) / "other"
        initialize_vault(other)
        preview = cal.init(other)
        self.assertEqual(preview["status"], "planned")
        self.assertFalse((other / calendar_model.DEFAULT_FOLDER).exists())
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
        self.assertFalse(calendar_views.status(other)["set_up"])
        with self.assertRaises(ValidationError):
            cal.plan(other)

    def test_fixture_imports_and_plans(self):
        self.load_fixture()
        status = calendar_views.status(self.root, today=MON)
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
        ws = calendar_model.Workspace(self.root).load()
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
        log = calendar_model.Workspace(self.root).load().log
        kept = next(r for r in log["records"] if r["id"] == rec["id"])
        self.assertEqual(kept["minutes"], 70)
        self.assertEqual(kept["amended"][0]["previous"], {"minutes": 50})
        self.assertEqual(kept["voided"]["reason"], "wrong session")
        self.assertEqual(len(log["records"]), 2)

    def test_stale_revision_is_a_conflict(self):
        self.load_fixture()
        revision = calendar_views.status(self.root, today=MON)["revision"]
        cal.change({"action": "subject", "id": "calc", "priority": 5}, self.root, yes=True, today=MON)
        with self.assertRaises(ConflictError):
            cal.change({"action": "subject", "id": "calc", "priority": 1}, self.root, yes=True, expected=revision, today=MON)

    def test_corrupt_files_are_never_rewritten(self):
        (self.folder / calendar_model.INPUTS).write_text('{"schema": 1, "subjects": [{"id": "x"}]}', encoding="utf-8")
        before = (self.folder / calendar_model.INPUTS).read_bytes()
        with self.assertRaises(ValidationError):
            cal.change({"action": "subject", "id": "y", "name": "Y"}, self.root, yes=True, today=MON)
        (self.folder / calendar_model.LOG).write_text("not json", encoding="utf-8")
        with self.assertRaises(ValidationError):
            calendar_views.status(self.root, today=MON)
        self.assertEqual((self.folder / calendar_model.INPUTS).read_bytes(), before)

    def test_agenda_note_is_generated_and_protected(self):
        self.load_fixture()
        cal.plan(self.root, yes=True, today=MON)
        note = self.folder / calendar_model.AGENDA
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
        ws = calendar_model.Workspace(self.root)
        with warnings.catch_warnings(), transaction.vault_lock(ws.root):
            warnings.simplefilter("ignore", RuntimeWarning)  # rollback keeps the displaced output for inspection
            ws.load()
            inputs = json.loads(json.dumps(ws.inputs))
            inputs["subjects"][0]["priority"] = 1
            with self.assertRaises(RuntimeError):
                transaction.apply_transaction(ws.root, {ws.rel(calendar_model.INPUTS): cal.dump_json(inputs)}, "calendar",
                                              validator=fail_validator, expected={ws.rel(calendar_model.INPUTS): ws.states[calendar_model.INPUTS]})
        self.assertEqual(calls["n"], 1)
        self.assertEqual(self.files(), before)
        self.assertTrue(calendar_views.status(self.root, today=MON)["ok"])


class ReplanTests(VaultCase):
    def setUp(self):
        super().setUp()
        self.load_fixture()
        self.v1 = cal.plan(self.root, yes=True, today=MON)

    def sessions(self, version=None):
        plan = calendar_model.Workspace(self.root).load().plan
        return plan["versions"][(version or plan["active"]) - 1]["sessions"]

    def test_the_agenda_has_no_checkboxes_and_says_when_it_stops_following_the_plan(self):
        path = self.root / calendar_model.DEFAULT_FOLDER / calendar_model.AGENDA
        self.assertNotIn("[ ]", path.read_text(encoding="utf-8"))
        self.assertIsNone(calendar_views.status(self.root, MON)["agenda_note"])
        path.write_text(path.read_text(encoding="utf-8") + "mine\n", encoding="utf-8")
        self.assertIn("edited by hand", calendar_views.status(self.root, MON)["agenda_note"])
        self.assertIn("edited by hand", calendar_views.render_status(calendar_views.status(self.root, MON)))

    def test_revisions_do_not_repeat_the_reasons_of_every_session(self):
        for n in range(4):
            day = MON + timedelta(days=n + 1)
            cal.change({"action": "exception", "id": "x{}".format(n), "from": (day + timedelta(days=2)).isoformat(),
                         "to": (day + timedelta(days=2)).isoformat(), "windows": []}, self.root, yes=True, today=day)
            cal.plan(self.root, yes=True, today=day, allow_conflicts=True)
        versions = json.loads((self.root / calendar_model.DEFAULT_FOLDER / calendar_model.PLAN).read_text(encoding="utf-8"))["versions"]
        self.assertEqual(len(versions), 5)
        self.assertTrue(all("why" in s for v in (versions[0], versions[-1]) for s in v["sessions"]))
        listed = {s["id"] for s in versions[-1]["sessions"]}
        self.assertTrue(all("why" not in s for v in versions[1:-1] for s in v["sessions"] if s["id"] in listed))
        self.assertTrue(calendar_views.explain(versions[-1]["sessions"][0]["id"], self.root, MON)["why"])

    def test_export_for_a_phone(self):
        out = self.root.parent / "calendar.ics"
        result = calendar_views.export(self.root, out, today=MON)
        raw = out.read_bytes()
        self.assertTrue(raw.startswith(b"BEGIN:VCALENDAR\r\n") and raw.endswith(b"END:VCALENDAR\r\n"))
        self.assertTrue(all(len(line) <= 75 for line in raw.split(b"\r\n")))
        events = raw.decode("utf-8").replace("\r\n ", "").split("BEGIN:VEVENT")[1:]
        self.assertEqual(len(events), result["events"])
        ids = [line for e in events for line in e.split("\r\n") if line.startswith("UID:")]
        self.assertEqual(len(ids), len(set(ids)))
        session = next(s for s in self.sessions() if s["type"] == "theory")
        self.assertIn("DTSTART:{}T{}00".format(session["date"].replace("-", ""), session["start"].replace(":", "")), raw.decode("utf-8"))
        calendar_views.export(self.root, out, today=MON)  # an earlier export may be replaced
        out.write_text("my notes", encoding="utf-8")
        with self.assertRaises(ConflictError):
            calendar_views.export(self.root, out, today=MON)
        self.assertEqual(out.read_text(encoding="utf-8"), "my notes")

    def test_text_of_an_exported_event_is_escaped(self):
        from nexo import ics
        text = ics.render([{"id": "x@1", "date": "2027-03-01", "start": "23:00", "end": "24:00", "type": "exam", "subject_name": "A, B",
                            "title": "Ñandú; \\ " + "é" * 60 + "\nEND:VCALENDAR"}], "2027-03-01")
        self.assertIn("DTEND:20270302T000000\r\n", text)
        self.assertEqual(text.count("\r\nEND:VCALENDAR"), 1)
        self.assertIn("SUMMARY:A\\, B · Ñandú\\; \\\\ ", text)
        self.assertTrue(all(len(line.encode("utf-8")) <= 75 for line in text.split("\r\n")))

    def test_versions_preserve_the_original_plan(self):
        day3 = MON + timedelta(days=2)
        cal.change({"action": "log", "session": self.v1["sessions"][0]["id"], "status": "completed"}, self.root,
                   yes=True, today=day3)
        cal.change({"action": "exam", "id": "calc-mid", "date": "2027-04-02"}, self.root, yes=True, today=day3)
        original = copy.deepcopy(self.sessions(1))
        v2 = cal.plan(self.root, yes=True, today=day3, reason="midterm postponed")
        self.assertEqual(v2["version"], 2)
        self.assertEqual(self.sessions(1), original, "version 1 is never rewritten")
        history = calendar_views.history(self.root)
        self.assertEqual([v["id"] for v in history["versions"]], [1, 2])
        self.assertIn("exam calc-mid moved from 2027-03-26 to 2027-04-02", history["versions"][1]["because"])
        shown = calendar_views.agenda(self.root, "2027-03-01", "2027-03-07", today=day3)["entries"]
        self.assertEqual(next(e for e in shown if e["id"] == self.v1["sessions"][0]["id"])["status"], "completed")
        as_planned = calendar_views.agenda(self.root, "2027-03-01", "2027-03-31", today=day3, version=1)["entries"]
        self.assertEqual(len([e for e in as_planned if not e["fixed"]]),
                         len([s for s in original if s["date"] <= "2027-03-31"]))

    def test_missed_session_is_caught_up_with_minimal_disruption(self):
        missed = self.v1["sessions"][0]
        day2 = MON + timedelta(days=1)
        cal.change({"action": "log", "session": missed["id"], "status": "missed"}, self.root, yes=True, today=day2)
        self.assertTrue(calendar_views.status(self.root, today=day2)["replan"]["suggested"])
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
        shown = calendar_views.agenda(self.root, "2027-03-01", "2027-03-01", today=day2)["entries"]
        self.assertEqual(next(e for e in shown if e["id"] == missed["id"])["status"], "rescheduled")

    def test_a_session_missed_today_suggests_a_revision_today(self):
        session = next(s for s in self.sessions() if s["date"] >= "2027-03-01")
        today = date.fromisoformat(session["date"])
        self.assertFalse(calendar_views.status(self.root, today=today)["replan"]["suggested"])
        cal.change({"action": "log", "session": session["id"], "status": "missed"}, self.root, yes=True, today=today)
        self.assertTrue(calendar_views.status(self.root, today=today)["replan"]["suggested"])
        revision = cal.plan(self.root, today=today)
        self.assertFalse([s for s in revision["sessions"] if s["date"] == session["date"] and s["start"] < session["end"]
                          and s["end"] > session["start"]], "the time the user could not use is not offered again")
        text = calendar_views.render_plan(revision)
        added = next(s for s in revision["sessions"] if s["id"] in revision["diff"]["added"])
        self.assertIn("  new      ", text[text.index("Changes:"):text.index("The whole plan:")])
        self.assertIn("{}: {} {}".format(added["title"], added["date"], added["start"]), text)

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
        plan = calendar_model.Workspace(self.root).load().plan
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

    def test_nothing_is_placed_where_the_plan_does_not_show_it(self):
        day3, later = MON + timedelta(days=2), next(s for s in self.v1["sessions"] if s["date"] > "2027-03-08")
        item = later["item"] or "calc-t1"
        for change in ({"action": "move", "session": later["id"], "date": "2027-03-02", "start": "10:00"},
                       {"action": "add", "item": item, "date": "2026-03-10", "start": "10:00", "minutes": 30}):
            with self.assertRaisesRegex(ValidationError, "is already past"):
                cal.change(change, self.root, today=day3)
        self.assertTrue(cal.change({"action": "move", "session": later["id"], "date": day3.isoformat(), "start": "10:00"}, self.root, today=day3)["ok"])

    def test_a_plan_from_later_on_does_not_repeat_the_work_until_then(self):
        with self.assertRaisesRegex(ValidationError, "would repeat that work"):
            cal.plan(self.root, today=MON, start="2027-03-15")
        self.assertEqual(cal.plan(self.root, today=MON, start=MON)["status"], "unchanged")

    def test_a_plan_made_before_the_term_can_be_revised(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "v"
            initialize_vault(root)
            cal.init(root, yes=True)
            for op in ({"action": "subject", "id": "A", "name": "A"}, {"action": "item", "id": "a", "subject": "A", "kind": "theory", "title": "a", "minutes": 120},
                       {"action": "availability", "day": "mon", "windows": [["18:00", "20:00"]]}):
                cal.change(op, root, yes=True, today=MON - timedelta(days=30))
            cal.plan(root, yes=True, today=MON - timedelta(days=30), start=MON)
            cal.change({"action": "item", "id": "a", "minutes": 240}, root, yes=True, today=MON - timedelta(days=20))
            again = cal.plan(root, yes=True, today=MON - timedelta(days=20))
            self.assertEqual((again["from"], again["status"]), (MON.isoformat(), "accepted"))
            self.assertEqual(sum(s["minutes"] for s in again["sessions"] if s["item"] == "a" and s["type"] == "theory"), 240)
            with self.assertRaisesRegex(ValidationError, "active plan starts on"):
                cal.change({"action": "add", "item": "a", "date": "2027-02-20", "start": "10:00", "minutes": 30}, root, today=MON - timedelta(days=20))

    def test_sessions_nobody_recorded_are_listed(self):
        first, second = self.v1["sessions"][:2]
        when = date.fromisoformat(second["date"]) + timedelta(days=1)
        cal.change({"action": "log", "session": first["id"], "status": "in-progress"}, self.root, yes=True, today=date.fromisoformat(first["date"]))
        listed = {s["id"]: s["status"] for s in calendar_views.status(self.root, today=when)["unrecorded"]}
        self.assertEqual((listed[first["id"]], listed[second["id"]]), ("in-progress", "overdue"))
        text = calendar_views.render_status(calendar_views.status(self.root, today=when))
        self.assertIn("min, still open)", text)
        self.assertIn("min, no record)", text)
        self.assertTrue(calendar_views.status(self.root, today=when)["replan"]["suggested"], "one left open is not work done")
        cal.plan(self.root, yes=True, today=when, allow_conflicts=True)
        self.assertEqual(calendar_views.status(self.root, today=when)["replan"]["reasons"], [])

        self.assertEqual([s["id"] for s in calendar_views.status(self.root, today=when)["unrecorded"]], [first["id"]], "the other one moved to another day")

    def test_a_session_corrected_to_missed_is_planned_again(self):
        first = self.v1["sessions"][0]
        when = date.fromisoformat(first["date"])
        self.assertIsNotNone(first["item"])
        subject = lambda: next(s for s in calendar_views.status(self.root, today=when)["subjects"] if s["id"] == first["subject"])  # noqa: E731
        left = lambda: subject()["remaining"]  # noqa: E731
        whole = left()
        record = cal.change({"action": "log", "session": first["id"], "status": "completed", "item_done": True}, self.root, yes=True, today=when)["record"]
        self.assertLess(left(), whole)
        cal.change({"action": "amend", "record": record["id"], "status": "missed", "reason": "it was another day"}, self.root, yes=True, today=when)
        self.assertEqual(left(), whole)

    def test_what_the_log_says_of_the_past_suggests_a_revision(self):
        first = self.v1["sessions"][0]
        when = date.fromisoformat(first["date"])
        later = when + timedelta(days=1)
        do = lambda op, day=later: cal.change(op, self.root, yes=True, today=day)["record"]["id"]  # noqa: E731
        reasons = lambda: " ".join(calendar_views.status(self.root, today=later)["replan"]["reasons"])  # noqa: E731
        revise = lambda: cal.plan(self.root, yes=True, today=later, allow_conflicts=True)  # noqa: E731
        done = do({"action": "log", "session": first["id"], "status": "completed"}, when)
        cal.change({"action": "settings", "break_minutes": 15}, self.root, yes=True, today=later)
        revise()
        self.assertEqual(reasons(), "")
        do({"action": "amend", "record": done, "status": "missed", "reason": "x"})
        self.assertIn("before this plan was corrected", reasons())
        revise()
        study = do({"action": "study", "item": first["item"], "minutes": 30})
        self.assertIn("1 record that this plan does not count yet", reasons())
        revise()
        self.assertEqual(reasons(), "")
        do({"action": "void", "record": study, "reason": "x"})
        self.assertIn("before this plan was corrected", reasons())
        revise()
        do({"action": "study", "item": first["item"], "item_done": True})
        self.assertIn("1 record", reasons())
        revise()
        self.assertEqual(reasons(), "")

    def test_study_has_to_say_how_much(self):
        study = {"action": "study", "item": self.v1["sessions"][0]["item"]}
        with self.assertRaisesRegex(ValidationError, "how long you studied"):
            cal.change(study, self.root, today=MON)
        for more in ({"minutes": 30}, {"remaining": 0}, {"item_done": True}):
            cal.change(dict(study, **more), self.root, today=MON)

    def test_a_revision_always_ends_the_suggestion_to_make_one(self):
        review = next(s for s in self.v1["sessions"] if s["type"] == "review")
        day_ = date.fromisoformat(review["date"])
        batch = [{"action": "log", "session": s["id"], "status": "completed"} for s in self.v1["sessions"] if s["date"] <= review["date"] and s is not review]
        cal.change_batch(batch + [{"action": "log", "session": review["id"], "status": "missed"}], self.root, yes=True, today=day_)
        self.assertTrue(calendar_views.status(self.root, today=day_)["replan"]["suggested"])
        cal.plan(self.root, yes=True, today=day_, allow_conflicts=True)
        self.assertEqual(calendar_views.status(self.root, today=day_)["replan"]["reasons"], [])

    def test_a_session_of_the_user_without_content_is_not_unlocked(self):
        own = cal.change({"action": "add", "subject": "calc", "date": "2027-03-14", "start": "10:00", "minutes": 30}, self.root, yes=True, today=MON)["session"]
        with self.assertRaisesRegex(ValidationError, "no plan would place it"):
            cal.change({"action": "unlock", "session": own["id"]}, self.root, today=MON)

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
        self.assertFalse([s for s in v2["sessions"] if study_time.weekday(date.fromisoformat(s["date"])) == "wed"
                          and not s.get("locked")])

    def test_conflicting_plan_needs_explicit_acceptance(self):
        cal.change({"action": "exam", "id": "calc-mid", "date": "2027-03-04"}, self.root, yes=True, today=MON)
        refused = cal.plan(self.root, yes=True, today=MON)
        self.assertFalse(refused["ok"])
        self.assertEqual(refused["status"], "conflicts")
        accepted = cal.plan(self.root, yes=True, today=MON, allow_conflicts=True)
        self.assertEqual(accepted["status"], "accepted")
        info = calendar_views.status(self.root, today=MON)["plan"]
        self.assertTrue(info["accepted_conflicts"])
        self.assertTrue(info["conflicts"])

    def test_auto_replan_applies_conflict_free_revisions(self):
        cal.change({"action": "settings", "auto_replan": True}, self.root, yes=True, today=MON)
        day2 = MON + timedelta(days=1)
        result = cal.change({"action": "log", "session": self.v1["sessions"][0]["id"], "status": "missed"}, self.root,
                            yes=True, today=day2)
        self.assertIn("replanned", result)
        self.assertEqual(calendar_views.history(self.root)["active"], result["replanned"]["version"])

    def test_manual_session_and_explain(self):
        added = cal.change({"action": "add", "item": "calc-u1", "date": "2027-03-06", "start": "16:00", "minutes": 45},
                           self.root, yes=True, today=MON)["session"]
        self.assertTrue(added["manual"] and added["locked"])
        self.assertTrue(added["id"].startswith("calc-u1@m"))
        info = calendar_views.explain(self.v1["sessions"][0]["id"], self.root, today=MON)
        self.assertTrue(info["why"])
        self.assertEqual(info["listed_in"], [1])
        self.assertIn("remaining", info["progress"])

    def test_filters_select_without_changing_data(self):
        before = self.files()
        for days in (0, -3):
            with self.assertRaisesRegex(ValidationError, "--days must be 1 or more"):
                calendar_views.agenda(self.root, days=days, today=MON)
        result = calendar_views.agenda(self.root, "2027-03-01", "2027-03-31", today=MON, types=["exams"])
        self.assertEqual({e["type"] for e in result["entries"]}, {"exam"})
        finals = calendar_views.agenda(self.root, "2027-03-01", "2027-05-31", today=MON, types=["finals"])["entries"]
        self.assertEqual({e["type"] for e in finals}, {"final"})
        classes = calendar_views.agenda(self.root, "2027-03-01", "2027-03-07", today=MON, types=["classes"], subjects=["calc"])
        self.assertTrue(all(e["type"] == "class" and e["subject"] == "calc" for e in classes["entries"]))
        pending = calendar_views.agenda(self.root, "2027-03-01", "2027-03-07", today=MON, statuses=["pending"])["entries"]
        self.assertTrue(pending and all(not e["fixed"] for e in pending))
        auto = calendar_views.agenda(self.root, "2027-03-01", "2027-03-07", today=MON, auto_only=True)["entries"]
        self.assertFalse([e for e in auto if e.get("subject") == "hist"])
        cancelled = calendar_views.agenda(self.root, "2027-03-31", "2027-03-31", today=MON, types=["classes"])["entries"]
        self.assertEqual(next(e for e in cancelled if e["source"] == "calc-tut")["status"], "cancelled")
        with self.assertRaises(ValidationError):
            calendar_views.agenda(self.root, today=MON, types=["nope"])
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
        found = calendar_views.sources(self.root)
        self.assertEqual([s["id"] for s in found["degree"]["subjects"]], ["M1"])
        degree.change({"action": "schedule", "subject": "M2", "planning": "planned", "period": "2027-1"}, self.root, yes=True)
        self.assertEqual([(s["id"], s["period"]) for s in calendar_views.sources(self.root)["degree"]["subjects"]],
                         [("M1", None), ("M2", "2027-1")])
        self.assertIn("25-Courses/Algebra", found["courses"])
        self.assertNotIn("25-Courses/Calendar", found["courses"])

    def test_calendar_works_without_degree_or_city(self):
        for name in ("academic_calendar", "scheduler", "calendar_app", "localapp"):
            source = (REPO / "src" / "nexo" / (name + ".py")).read_text(encoding="utf-8")
            imports = [line for line in source.splitlines() if line.startswith(("import ", "from "))]
            self.assertFalse([line for line in imports if "degree" in line or "city" in line or "obsidian" in line], name)
            self.assertNotIn("nexo-city", source)
        self.assertEqual(calendar_views.sources(self.root)["degree"], None)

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
        self.assertEqual(self.call("/api/view", {}, headers={"Host": "evil.example"})[0], 421)
        self.assertEqual(self.call("/api/view", {"nope": 1})[0], 400)

    def test_a_request_that_is_too_large_is_refused_unread(self):
        from nexo import localapp
        for size, expected in ((localapp.MAX_BODY + 1, 413), (0, 413), (-5, 413)):  # only announced: nothing is sent
            connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            self.addCleanup(connection.close)
            connection.putrequest("POST", "/api/view")
            for key, value in (("X-Nexo-Token", self.server.pairing), ("Content-Type", "application/json"), ("Content-Length", str(size))):
                connection.putheader(key, value)
            connection.endheaders()
            self.assertEqual(connection.getresponse().status, expected, size)

    def test_json_nested_without_end_is_an_answer_not_a_dropped_connection(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        self.addCleanup(connection.close)
        connection.request("POST", "/api/view", "[" * 200_000, {"X-Nexo-Token": self.server.pairing, "Content-Type": "application/json"})
        self.assertEqual(connection.getresponse().status, 400)

    def test_changes_are_made_one_at_a_time(self):
        from nexo import localapp
        running, most = [], []

        def dispatch(vault, path, body):
            running.append(path)
            most.append(len(running))
            time.sleep(0.05)
            running.pop()
            return {"ok": True}
        self.server.app = localapp.App("calendar", "calendar-app", "", dispatch, self.server.app.get_paths, self.server.app.post_paths)
        callers = [threading.Thread(target=self.call, args=("/api/view", {"op": {}})) for _ in range(6)]
        for each in callers:
            each.start()
        for each in callers:
            each.join()
        self.assertEqual((len(most), max(most)), (6, 1))

    def test_an_internal_error_is_reported_and_traced_only_on_request(self):
        import contextlib
        import io
        from nexo import localapp

        def dispatch(vault, path, body):
            raise KeyError("boom")
        self.server.app = localapp.App("calendar", "calendar-app", "", dispatch, self.server.app.get_paths, self.server.app.post_paths)
        for value, traced in (("", False), ("1", True)):
            with mock.patch.dict(os.environ, NEXO_DEBUG=value), contextlib.redirect_stderr(io.StringIO()) as log:
                status, body, _ = self.call("/api/view", {"op": {}})
            self.assertEqual((status, "KeyError" in json.loads(body)["error"]), (500, True))
            self.assertEqual("Traceback" in log.getvalue(), traced)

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
        script = calendar_app.APP.static("app.js").decode("utf-8")
        self.assertIn("NEXO_HOST", script)
        self.assertIn("X-Nexo-Token", script)
        page = calendar_app.page()
        self.assertNotIn("/app.js", page["html"])


class StatusTests(VaultCase):
    def status(self, today=MON):
        result = calendar_views.status(self.root, today)
        return result, calendar_views.render_status(result)

    def do(self, *ops, today=MON):
        return cal.change_batch(list(ops), self.root, yes=True, today=today)

    def test_what_is_overdue_and_what_does_not_fit_is_said(self):
        self.do({"action": "subject", "id": "A", "name": "Algebra"}, {"action": "availability", "day": "mon", "windows": [["18:00", "19:00"]]},
                {"action": "item", "id": "late", "subject": "A", "title": "Old sheet", "minutes": 60, "due": "2027-02-20"},
                {"action": "item", "id": "big", "subject": "A", "title": "Report", "minutes": 300, "due": "2027-03-05"})
        cal.plan(self.root, yes=True, allow_conflicts=True, today=MON)
        result, text = self.status()
        self.assertEqual([i["id"] for i in result["overdue"]], ["late"])
        self.assertIn("Overdue:\n  2027-02-20  Algebra · Old sheet (60 min left)", text)
        self.assertIn("Does not fit in this plan (you accepted it):", text)
        self.assertIn("Report (Algebra): 240 min do not fit", text)

    def test_a_mistyped_id_is_not_a_new_entry(self):
        self.do({"action": "subject", "id": "physics", "name": "Physics"})
        for op, message in (({"action": "subject", "id": "phys", "auto": False}, r"No subject 'phys' \(known: physics\).*name"),
                            ({"action": "exam", "id": "final", "date": "2027-04-01"}, r"No exam 'final' \(known: none yet\).*subject")):
            with self.assertRaisesRegex(ValidationError, message):
                cal.change(op, self.root, yes=True, today=MON)

    def test_it_suggests_what_the_degree_and_the_projects_already_know(self):
        from nexo import degree, work
        degree.init(self.root, yes=True)
        draft = Path(self.tmp.name) / "plan.json"
        draft.write_text(json.dumps({"schema": 1, "id": "p", "degree": "Bachelor of Testing", "institution": "Example University", "version": "1",
                                     "sources": [{"title": "synthetic"}], "subjects": [
                                         {"id": s, "name": n, "year": 1, "requires": {"enroll": None, "final": None}}
                                         for s, n in (("M1", "Mathematics I"), ("M2", "Mathematics II"), ("M3", "Mathematics III"))]}), encoding="utf-8")
        degree.import_plan(draft, self.root, yes=True)
        degree.confirm("p", self.root, yes=True)
        for sid, outcome in (("M1", "in-progress"), ("M2", "passed")):
            degree.change({"action": "record", "subject": sid, "kind": "course" if sid == "M1" else "equivalence", "outcome": outcome}, self.root, yes=True)
        work.init(self.root, yes=True)
        work.change({"action": "project.create", "id": "app", "name": "Course app", "target": "2027-04-20"}, None, self.root, True)
        self.do({"action": "subject", "id": "two", "name": "Maths 2", "degree_subject": "M2"})
        result, text = self.status()
        self.assertEqual([s["change"]["action"] for s in result["suggestions"]], ["subject", "archive", "event"])
        self.assertIn("Suggestion: Mathematics I is in progress in your degree and is not in the calendar.", text)
        self.assertIn("Course app is due on 2027-04-20", text)
        self.do(*[s["change"] for s in result["suggestions"]])
        self.assertEqual(self.status()[0]["suggestions"], [], "each suggestion is a change that can be applied as it is")


class UndoTests(VaultCase):
    def test_an_edited_agenda_stays_and_the_change_is_undone(self):
        from nexo.cli import main
        from nexo.updates import rollback_change
        cal.change({"action": "subject", "id": "A", "name": "Algebra"}, self.root, yes=True, today=MON)
        agenda = self.folder / "Agenda.md"
        before = agenda.read_bytes()
        soon = cal.change({"action": "exam", "id": "s", "subject": "A", "date": "2027-03-03"}, self.root, yes=True, today=MON)
        self.assertNotEqual(agenda.read_bytes(), before)
        self.assertEqual(rollback_change(self.root, soon["transaction"])["left_as_edited"], [])
        self.assertEqual(agenda.read_bytes(), before, "nobody edited it: it goes back too")
        exam = cal.change({"action": "exam", "id": "x", "subject": "A", "date": "2027-04-01"}, self.root, yes=True, today=MON)
        agenda.write_text(agenda.read_text(encoding="utf-8") + "\nmine\n", encoding="utf-8")
        self.assertTrue(rollback_change(self.root)["changes"][0]["can_undo"])
        out = rollback_change(self.root, exam["transaction"])
        self.assertEqual(out["left_as_edited"], [agenda.relative_to(self.root).as_posix()])
        self.assertEqual(calendar_model.Workspace(self.root).load().inputs["exams"], [])
        self.assertIn("mine", agenda.read_text(encoding="utf-8"))
        inputs = self.folder / "Inputs.json"
        cal.change({"action": "exam", "id": "y", "subject": "A", "date": "2027-04-01"}, self.root, yes=True, today=MON)
        inputs.write_text(inputs.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()) as shown:
            main(["vault", "rollback", str(self.root)])
        self.assertIn("(changed since: {}; undo".format(inputs.relative_to(self.root).as_posix()), shown.getvalue())

    def test_a_change_can_be_undone_until_something_newer_touches_its_files(self):
        from nexo.updates import rollback_change
        files = lambda: {p.name: p.read_bytes() for p in self.folder.glob("*") if p.is_file()}  # noqa: E731
        cal.change({"action": "subject", "id": "A", "name": "Algebra"}, self.root, yes=True, today=MON)
        before = files()
        exam = cal.change({"action": "exam", "id": "x", "subject": "A", "date": "2027-04-01"}, self.root, yes=True, today=MON)
        gone = cal.change({"action": "remove", "what": "exam", "id": "x"}, self.root, yes=True, today=MON)
        listed = rollback_change(self.root)["changes"]
        self.assertEqual([(c["id"], c["can_undo"]) for c in listed[:2]], [(gone["transaction"], True), (exam["transaction"], False)])
        with self.assertRaisesRegex(ConflictError, "changed after"):
            rollback_change(self.root, exam["transaction"])
        rollback_change(self.root, gone["transaction"])
        self.assertEqual([e["id"] for e in calendar_model.Workspace(self.root).load().inputs["exams"]], ["x"])
        rollback_change(self.root, exam["transaction"])
        self.assertEqual(files(), before)
        with self.assertRaisesRegex(ConflictError, "not undone already"):
            rollback_change(self.root, exam["transaction"])


    def test_a_preview_and_the_undo_list_say_what_changes(self):
        from nexo.updates import rollback_change
        change = lambda yes, *ops: cal.change_batch(list(ops), self.root, yes=yes, today=MON)  # noqa: E731
        change(True, {"action": "subject", "id": "A", "name": "Algebra"}, {"action": "exam", "id": "mid", "subject": "A", "date": "2027-04-02"},
               {"action": "availability", "day": "mon", "windows": [["18:00", "20:00"]]}, {"action": "item", "id": "u1", "subject": "A", "title": "Unit 1"})
        moved = change(False, {"action": "exam", "id": "mid", "date": "2027-04-09"})
        self.assertEqual(moved["difference"], ["exams mid date: 2027-04-02 → 2027-04-09"])
        change(True, {"action": "exam", "id": "mid", "date": "2027-04-09"})
        cal.plan(self.root, yes=True, today=MON)
        newest, before = [c["summary"] for c in rollback_change(self.root)["changes"][:2]]
        self.assertRegex(newest, r"^plan version 1: 0 kept, 0 moved, [1-9][0-9]* new, 0 removed$")
        self.assertEqual(before, moved["difference"][0])

    def test_a_date_already_past_is_doubted(self):
        self.change = lambda op: cal.change(op, self.root, today=MON)
        cal.change({"action": "subject", "id": "A", "name": "Algebra"}, self.root, yes=True, today=MON)
        for op, said in (({"action": "exam", "id": "x", "subject": "A", "date": "2027-02-28"}, 1), ({"action": "exam", "id": "x", "subject": "A", "date": "2027-03-01"}, 0),
                         ({"action": "item", "id": "i", "subject": "A", "title": "Sheet", "due": "2026-03-10"}, 1)):
            self.assertEqual(sum("already past" in w for w in self.change(op)["warnings"]), said, op)

    def test_an_unknown_field_answers_with_the_known_ones(self):
        with self.assertRaisesRegex(ValidationError, "unknown field title; it accepts .*name"):
            cal.change({"action": "subject", "id": "A", "name": "Algebra", "title": "x"}, self.root, today=MON)

    def test_a_repair_that_misses_more_than_a_rebuild_is_not_proposed(self):
        self.addCleanup(mock.patch.stopall)
        for op in ({"action": "subject", "id": "A", "name": "Algebra"}, {"action": "availability", "day": "mon", "windows": [["18:00", "20:00"]]},
                   {"action": "item", "id": "u1", "subject": "A", "title": "Unit 1", "minutes": 60}):
            cal.change(op, self.root, yes=True, today=MON)
        cal.plan(self.root, yes=True, today=MON)
        real = cal.scheduler.build
        for missing, mode in ({"repair": 60, "full": 30}, "full"), ({"repair": 30, "full": 30}, "repair"):
            def build(inputs, log, start, previous, history, how, *rest):
                conflict = {"type": "deadline", "item": "u1", "subject": "A", "deadline": "2027-03-08", "missing_minutes": missing[how], "message": how}
                return dict(real(inputs, log, start, previous, history, how, *rest), feasible=False, conflicts=[conflict])
            mock.patch.object(cal.scheduler, "build", build).start()
            self.assertEqual(cal.plan(self.root, today=MON)["mode"], mode)
            mock.patch.stopall()

    def test_nothing_that_cannot_be_read_back_is_written(self):
        """A repeated id used to be accepted, and then no command could open the calendar."""
        for op in ({"action": "subject", "id": "A", "name": "Algebra"}, {"action": "availability", "day": "mon", "windows": [["18:00", "20:00"]]},
                   {"action": "item", "id": "u1", "subject": "A", "title": "Unit 1", "minutes": 240}):
            cal.change(op, self.root, yes=True, today=MON)
        real = cal.scheduler.build

        def repeated(*args, **kwargs):
            result = real(*args, **kwargs)
            result["sessions"].append(dict(result["sessions"][0]))
            return result
        plan = self.folder / calendar_model.PLAN
        before = plan.read_bytes()
        with mock.patch.object(cal.scheduler, "build", repeated), self.assertRaisesRegex(ValidationError, "nothing was written"):
            cal.plan(self.root, yes=True, today=MON)
        self.assertEqual(plan.read_bytes(), before)
        cal.plan(self.root, yes=True, today=MON)
        broken = json.loads(plan.read_text(encoding="utf-8"))
        broken["versions"][0]["sessions"].append(broken["versions"][0]["sessions"][0])
        plan.write_text(json.dumps(broken), encoding="utf-8")
        with self.assertRaisesRegex(ValidationError, "twice.*nexo vault rollback"):
            calendar_views.status(self.root, MON)


if __name__ == "__main__":
    unittest.main()
