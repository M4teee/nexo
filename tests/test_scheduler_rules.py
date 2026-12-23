"""Each rule of the study scheduler alone, with the expected value worked out by hand from docs/calendar.md.

test_calendar.py and test_semesters.py check what every plan must keep; here is what each piece answers, limits included."""

import functools
import random
import unittest
from datetime import date, timedelta

from nexo import academic_calendar as cal
from nexo import calendar_model, study_load, study_time
from nexo import scheduler as sch

MON = date(2027, 3, 1)
OPEN = {d: [["08:00", "22:00"]] for d in study_time.DAYS}
NO_EXTRAS = {"review": "none", "exam_prep_ratio": 0}


def day(offset):
    return (MON + timedelta(days=offset)).isoformat()


def inputs(items=(), subjects=None, availability=None, exams=(), classes=(), events=(), exceptions=(), **settings):
    raw = {"subjects": subjects or [{"id": s, "name": s} for s in sorted({i["subject"] for i in items} | {"A"})],
           "items": list(items), "exams": list(exams), "classes": list(classes), "events": list(events),
           "exceptions": list(exceptions), "availability": availability or OPEN, "settings": {**NO_EXTRAS, **settings}}
    data, errors = calendar_model.normalize_inputs(raw)
    assert not errors, errors
    return data


def item(iid, minutes=60, subject="A", kind="theory", **extra):
    return dict({"id": iid, "subject": subject, "kind": kind, "title": iid, "minutes": minutes}, **extra)


def build(data, previous=None, records=(), start=MON, mode="repair", now=None):
    return sch.build(data, {"records": [dict({"minutes": None, "remaining": None}, **r) for r in records]}, start, previous,
                     [r["session"] for r in records if r.get("session")], mode, start, now)


def places(result, kinds=study_load.ITEM_KINDS):
    return [(s["item"], s["date"], s["start"], s["end"]) for s in result["sessions"] if s["type"] in kinds]


def session(iid, when, start, end, subject="A", **extra):
    minutes = study_time.to_minutes(end) - study_time.to_minutes(start)
    return dict({"id": iid + "@1", "item": iid, "subject": subject, "type": "theory", "title": iid, "date": when, "start": start, "end": end,
                 "minutes": minutes, "locked": False, "why": []}, **extra)


def planner(data, previous=None, records=()):
    p = sch._Planner(data, {"records": list(records)}, MON, previous, [], "repair", MON, None, set())
    p.collect_tasks()
    p.lay_out_days()
    return p


class TimeTests(unittest.TestCase):
    def test_taking_time_out_of_a_window(self):
        for start, end, left in ((0, 10, [(10, 20)]), (20, 30, [(10, 20)]), (12, 15, [(10, 12), (15, 20)]), (10, 15, [(15, 20)]),
                                 (15, 20, [(10, 15)]), (5, 25, []), (10, 20, []), (19, 30, [(10, 19)])):
            self.assertEqual(study_time.subtract([(10, 20)], start, end), left)
        self.assertEqual(study_time._merge([(5, 8), (1, 3), (3, 4), (6, 7), (9, 9)]), [(1, 4), (5, 8)])

    def test_when_a_class_happens(self):
        cls = {"id": "c", "subject": "A", "day": "mon", "start": "10:00", "end": "12:00", "from": day(7), "until": day(21), "cancelled": [day(14)],
               "title": "Lecture", "location": "Room 1"}
        data = inputs(classes=[cls])
        self.assertEqual([n for n in range(30) if study_time.class_occurs(data["classes"][0], MON + timedelta(days=n))], [7, 21])
        found = study_time.fixed_events(data, MON, MON + timedelta(days=29))
        self.assertEqual([(e["date"], e.get("status")) for e in found], [(day(7), None), (day(14), "cancelled"), (day(21), None)])
        self.assertEqual({k: found[0][k] for k in ("id", "type", "title", "start", "end", "location", "subject_name")},
                         {"id": "c@" + day(7), "type": "class", "title": "Lecture", "start": "10:00", "end": "12:00", "location": "Room 1",
                          "subject_name": "A"})

    def test_everything_with_a_date_is_an_entry_between_both_days_included(self):
        data = inputs([item("a", due=day(3)), item("b", due=day(3), archived=True), item("c")],
                      exams=[{"id": "x", "subject": "A", "date": day(1), "start": "09:00"}, {"id": "f", "subject": "A", "kind": "final", "date": day(4)},
                             {"id": "late", "subject": "A", "date": day(5)}],
                      events=[{"id": "e", "title": "Trip", "date": day(1)}, {"id": "old", "title": "Before", "date": day(0)}])
        found = study_time.fixed_events(data, MON + timedelta(days=1), MON + timedelta(days=4))
        self.assertEqual([(e["id"], e["type"], e["date"]) for e in found],
                         [("e", "personal", day(1)), ("x", "exam", day(1)), ("a@due", "deadline", day(3)), ("f", "final", day(4))])

    def test_the_hours_of_a_day(self):
        data = inputs(availability={"mon": [["10:00", "12:00"], ["12:00", "13:00"]]},
                      exceptions=[{"id": "1", "from": day(7), "to": day(8), "windows": [["09:00", "10:00"]]}, {"id": "2", "from": day(8), "to": day(9), "windows": []}])
        hours = lambda n: study_time.day_windows(data, MON + timedelta(days=n))  # noqa: E731
        self.assertEqual([hours(n) for n in (0, 1, 7, 8, 9, 14)], [[(600, 780)], [], [(540, 600)], [], [], [(600, 780)]])

    def test_what_takes_time(self):
        data = inputs(class_buffer_minutes=15,
                      classes=[{"id": "c", "subject": "A", "day": "mon", "start": "10:00", "end": "12:00"},
                               {"id": "d", "subject": "A", "day": "mon", "start": "14:00", "end": "15:00", "buffer_minutes": 0}],
                      exams=[{"id": "x", "subject": "A", "date": day(1), "start": "09:00"}, {"id": "y", "subject": "A", "date": day(1), "start": "18:00", "end": "19:00"},
                             {"id": "z", "subject": "A", "date": day(1)}],
                      events=[{"id": "e", "title": "Trip", "date": day(2), "start": "09:00"}, {"id": "f", "title": "Gym", "date": day(2), "start": "18:00", "end": "20:00"},
                              {"id": "g", "title": "Maybe", "date": day(2), "start": "12:00", "blocks": False}, {"id": "h", "title": "Birthday", "date": day(2)}])
        taken = [study_time.blocked_intervals(data, MON + timedelta(days=n)) for n in range(4)]
        self.assertEqual(taken, [[(585, 735), (840, 900)], [(525, 675), (1065, 1155)], [(540, 600), (1080, 1200)], []])

    def test_the_limit_of_a_day(self):
        self.assertEqual(study_time.daily_limit({"max_daily_minutes": 90}, MON), 90)
        self.assertEqual([study_time.daily_limit({"max_daily_minutes": {"mon": 30}}, MON + timedelta(days=n)) for n in (0, 1)], [30, 240])


class EstimateTests(unittest.TestCase):
    def record(self, **extra):
        return dict({"session": None, "item": "a", "subject": "A", "type": "theory", "status": "completed", "minutes": 90, "planned": 60, "date": day(-3)}, **extra)

    def progress(self, *records, sessions=None, **extra):
        data = inputs([item("a", 100, **extra), item("b", 60)])
        return study_load.item_progress(data, {"records": list(records)}, sessions or {})

    def test_the_measured_pace(self):
        factor = lambda *records, **sessions: study_load.pace_factors({"records": list(records)}, sessions, None)  # noqa: E731
        slow = self.record()
        self.assertEqual(factor(slow), {})
        self.assertEqual(factor(slow, slow), {("A", "theory"): (1.5, 2)})
        self.assertEqual(factor(slow, slow, self.record(minutes=6)), {("A", "theory"): (1.03, 3)})
        self.assertEqual(factor(*[self.record(minutes=600)] * 2), {("A", "theory"): (2.0, 2)})
        self.assertEqual(factor(*[self.record(minutes=5)] * 2), {("A", "theory"): (0.5, 2)})
        for ignored in (dict(voided=True), dict(status="partial"), dict(minutes=None), dict(planned=None)):
            self.assertEqual(factor(slow, self.record(**ignored)), {}, ignored)
        planned_then = self.record(planned=None, session="a@1")
        self.assertEqual(factor(slow, planned_then, **{"a@1": {"minutes": 30}}), {("A", "theory"): (2.0, 2)})

    def test_how_an_estimate_is_obtained(self):
        settings = dict(study_time.DEFAULT_SETTINGS)
        given, open_ = item("a", 62), item("a", None)
        factors = {("A", "theory"): (1.5, 4)}
        for it, sub, setting, expected in ((given, {}, True, (95, "given x1.5 (measured over 4 sessions)")), (given, {}, False, (65, "given")),
                                           (open_, {}, False, (90, "default")), (open_, {"difficulty": 1}, False, (75, "default")),
                                           (open_, {"difficulty": 5}, False, (130, "default")), (dict(open_, kind="project"), {}, True, (360, "default"))):
            self.assertEqual(study_load.item_estimate(it, sub, dict(settings, adapt_estimates=setting), factors)[:2], expected)
        self.assertEqual(study_load.item_estimate(given, {}, settings, factors, 2), (125, "given x2 (the pace when it was started)", 2))

    def test_what_a_record_credits(self):
        for change, credited in (({}, 60), (dict(minutes=20), 60), (dict(planned=None), 90), (dict(status="partial"), 90), (dict(minutes=None), 60), (dict(minutes=None, status="partial"), 30),
                                 (dict(minutes=0, status="partial"), 0), (dict(minutes=20, item_done=False), 20), (dict(status="missed"), 0), (dict(voided=True), 0)):
            state = self.progress(self.record(**change))["a"]
            self.assertEqual((state["credited"], state["remaining"], state["sessions"]),
                             (credited, 100 - credited, int(change.get("status") != "missed" and not change.get("voided"))), change)

    def test_a_review_is_not_new_content(self):
        review = self.record(type="review", planned=30, minutes=30)
        self.assertEqual(self.progress(review)["a"]["remaining"], 100)
        self.assertEqual(self.progress(self.record(), review, review)["a"]["remaining"], 40)
        self.assertTrue(self.progress(dict(review, item_done=True))["a"]["done"], "what the student says counts anyway")

    def test_when_the_estimate_is_used_up_and_there_is_more(self):
        full = self.record(planned=100, minutes=100)
        self.assertEqual(self.progress(full)["a"]["remaining"], 0)
        self.assertEqual(self.progress(dict(full, item_done=False))["a"]["remaining"], 30, "one more session")
        self.assertEqual(self.progress(dict(full, item_done=False), self.record(planned=30, minutes=30))["a"]["remaining"], 0)

    def test_what_the_student_says_is_left_wins(self):
        said = self.record(minutes=30, remaining=48)
        self.assertEqual(self.progress(said)["a"]["remaining"], 50)
        self.assertEqual(self.progress(said, self.record(minutes=20, planned=20))["a"]["remaining"], 30)
        self.assertEqual(self.progress(said, self.record(minutes=80))["a"]["remaining"], 0)
        self.assertEqual(self.progress(self.record(minutes=30, remaining=0))["a"]["remaining"], 0)

    def test_when_an_item_is_done(self):
        done = self.progress(self.record(minutes=10, item_done=True))["a"]
        self.assertEqual((done["done"], done["remaining"], done["done_date"], done["last"]), (True, 0, day(-3), day(-3)))
        again = self.progress(self.record(minutes=10, item_done=True), self.record(minutes=10, item_done=False, date=day(-1)))["a"]
        self.assertEqual((again["done"], again["remaining"], again["done_date"], again["last"]), (False, 30, None, day(-1)))
        studied = self.progress(self.record(planned=60, date=day(-1)), self.record(planned=40, date=day(-2)))["a"]
        self.assertEqual((studied["done"], studied["remaining"], studied["done_date"]), (False, 0, day(-1)))
        self.assertIsNone(self.progress(self.record(minutes=60))["a"]["done_date"])

    def test_the_pace_changes_only_what_is_not_started(self):
        got = self.progress(self.record(minutes=30, planned=20), self.record(minutes=30, planned=20))
        self.assertEqual((got["a"]["estimate"], got["a"]["remaining"], got["b"]["estimate"]), (100, 60, 90))


class DeadlineTests(unittest.TestCase):
    def deadline(self, start=0, subject=None, exams=(), margin=1, **extra):
        data = inputs([item("a", **extra)], exams=[{"id": "x{}".format(n), "subject": "A", "date": day(n), "title": "Exam {}".format(n)} for n in exams])
        when, hard, why = study_load.deadline_of(data["items"][0], subject or {}, study_load.exam_deadlines(data), {"deadline_margin_days": margin}, MON + timedelta(days=start))
        return (when - MON).days if when else None, hard, why

    def test_the_nearest_limit_with_its_margin(self):
        for given, expected in (
                (dict(), (None, False, None)), (dict(due=day(10)), (9, True, "due " + day(10))), (dict(due=day(10), margin=3), (7, True, "due " + day(10))),
                (dict(due=day(1)), (0, True, "due " + day(1))), (dict(due=day(0)), (0, True, "due " + day(0))), (dict(due=day(0), start=1), (0, True, "due " + day(0))),
                (dict(exams=[12, 5]), (4, True, "before Exam 5 on " + day(5))), (dict(exams=[12, 5], start=5), (11, True, "before Exam 12 on " + day(12))),
                (dict(exams=[1], margin=3), (0, True, "before Exam 1 on " + day(1))), (dict(exams=[5], due=day(3)), (2, True, "due " + day(3))),
                (dict(subject={"target": day(8)}), (8, False, "subject target " + day(8))), (dict(subject={"target": day(2)}, start=3), (None, False, None)),
                (dict(subject={"target": day(3)}, start=3), (3, False, "subject target " + day(3))),
                (dict(subject={"target": day(3)}, due=day(10)), (3, True, "subject target {} (hard limit {})".format(day(3), day(9)))),
                (dict(subject={"target": day(9)}, due=day(10)), (9, True, "due " + day(10)))):
            self.assertEqual(self.deadline(**given), expected, given)

    def test_an_exam_covers_what_it_names_or_the_whole_subject(self):
        data = inputs([item("a"), item("b"), item("c", subject="B")], exams=[
            {"id": "all", "subject": "A", "date": day(9)}, {"id": "one", "subject": "A", "date": day(5), "covers": ["b"]}])
        self.assertEqual({k: [e["id"] for e in v] for k, v in study_load.exam_deadlines(data).items()}, {"a": ["all"], "b": ["one", "all"]})


class PieceTests(unittest.TestCase):
    """How long a session is, and where in the day it goes."""

    def test_no_length_leaves_a_crumb(self):
        p = planner(inputs([item("a")], min_session_minutes=30))
        for length, remaining, expected in ((60, 60, 60), (90, 60, 60), (60, 90, 60), (60, 80, 50), (60, 61, 31), (60, 55, 55), (30, 60, 30), (30, 59, 0),
                                            (25, 100, 0), (30, 100, 30)):
            self.assertEqual(p.trim(length, remaining), expected, (length, remaining))

    def test_the_length_of_the_next_session(self):
        for remaining, budget, room, extra, expected in (
                (200, 240, 999, {}, 60), (85, 240, 999, {}, 85), (90, 240, 999, {}, 60), (85, 55, 999, {}, 85), (85, 50, 999, {}, 50), (200, 40, 999, {}, 40),
                (200, 29, 999, {}, 0), (200, 30, 999, {}, 30), (200, 240, 45, {}, 45), (200, 240, 20, {}, 0), (85, 240, 45, {}, 45), (30, 0, 999, {}, 30), (30, 0, 25, {}, 0),
                (200, 240, 999, {"session_minutes": 90}, 90), (200, 240, 999, {"max_consecutive_minutes": 50}, 50), (120, 240, 999, {"session_minutes": 100}, 120),
                (125, 240, 999, {"session_minutes": 100}, 95), (120, 240, 999, {"session_minutes": 100, "max_session_minutes": 110}, 90)):
            p = planner(inputs([item("a", remaining)], **extra))
            self.assertEqual(p.length_for(p.tasks[0], budget, room), expected, (remaining, budget, room, extra))
        p = planner(inputs([item("a", 200)], subjects=[{"id": "A", "name": "A", "session_minutes": 45}]))
        self.assertEqual(p.length_for(p.tasks[0], 240), 45)

    def test_a_run_of_study_has_a_maximum(self):
        p = planner(inputs([item("a")], max_consecutive_minutes=120, long_break_minutes=30))
        d = p.day_list[0]
        d.placed = [(600, 660), (670, 700), (800, 860)]        # 10:00-11:00, 11:10-11:40, 13:20-14:20
        for begin, length, ok in ((710, 30, True), (710, 35, False), (730, 40, True), (730, 45, True), (729, 40, False), (770, 60, None),
                                  (870, 60, True), (870, 65, False), (890, 120, True), (890, 125, False), (560, 30, True), (560, 35, False), (450, 120, True)):
            if ok is not None:
                self.assertEqual(p.chain_ok(d, begin, length), ok, (begin, length))

    def test_the_best_place_of_a_day(self):
        def slot(free, length, windows=None, placed=(), not_before=0, **settings):
            p = planner(inputs([item("a")], subjects=[dict({"id": "A", "name": "A"}, **({"windows": windows} if windows else {}))], **settings))
            d = p.day_list[0]
            d.free, d.placed = list(free), list(placed)
            return p.slot_for(d, "A", length, not_before)
        morning, evening = (480, 600), (1080, 1200)            # 8:00-10:00, 18:00-20:00
        self.assertEqual(slot([morning, evening], 60), (480, 120))
        self.assertEqual(slot([(480, 520), evening], 60), (1080, 120), "a place for the whole session before a short one")
        self.assertEqual(slot([(480, 520)], 60), (480, 40))
        self.assertEqual(slot([(480, 509)], 60), (None, 0))
        self.assertEqual(slot([(480, 510)], 60), (480, 30))
        self.assertEqual(slot([(480, 500)], 20), (480, 20), "a session shorter than the minimum needs only its own time")
        self.assertEqual(slot([morning, evening], 60, [["18:00", "20:00"]]), (1080, 120))
        self.assertEqual(slot([morning, evening], 60, [["18:30", "20:00"]]), (1110, 90), "it starts where the window starts")
        self.assertEqual(slot([morning, evening], 60, [["19:30", "21:00"]]), (1140, 60), "earlier, to fit whole")
        self.assertEqual(slot([morning, evening], 60, [["10:00", "12:00"]]), (480, 120), "a window that only touches the free time does not count")
        self.assertEqual(slot([morning, evening], 60, [["06:00", "08:00"]]), (480, 120))
        self.assertEqual(slot([morning, evening], 60, not_before=530), (530, 70))
        self.assertEqual(slot([morning, evening], 60, not_before=580), (1080, 120))
        self.assertEqual(slot([(610, 800)], 60, placed=[(480, 600)]), (630, 170), "after two hours of study, a long break")

    def test_theory_and_practice_keep_their_balance(self):
        p = planner(inputs([item("t"), item("p", kind="practice"), item("c", kind="custom")], subjects=[{"id": "A", "name": "A", "balance": 0.5}]))
        by_id = {t.item: t for t in p.tasks}
        for mix, theory, practice in (((0, 0), 0, 1), ((60, 0), 1, 0), ((60, 60), 0, 1), ((60, 90), 0, 1), ((90, 60), 1, 0)):
            p.mix["A"] = dict(zip(("theory", "practice"), mix))
            self.assertEqual([p.balance_rank(by_id[i]) for i in ("t", "p", "c")], [theory, practice, 0], mix)
        p.subjects["A"]["balance"] = None
        self.assertEqual([p.balance_rank(by_id[i]) for i in "tpc"], [0, 0, 0])
        p.subjects["A"]["balance"], p.mix = 0, {}
        self.assertEqual([p.balance_rank(by_id[i]) for i in "tp"], [0, 1])

    def test_the_time_a_subject_may_still_use(self):
        p = planner(inputs([item("a")], subjects=[{"id": "A", "name": "A", "max_daily_minutes": 90, "weekly_minutes": 200}], max_subject_minutes_per_day=50))
        first, second, next_week = p.day_list[0], p.day_list[1], p.day_list[7]
        self.assertEqual(p.cap_room(first, "A"), 90)
        p.count(first.date, "A", 62)
        self.assertEqual([p.cap_room(d, "A") for d in (first, second, next_week)], [25, 90, 90])
        p.count(second.date, "A", 88)
        self.assertEqual([p.cap_room(d, "A") for d in (first, second, p.day_list[2], next_week)], [25, 0, 50, 90])
        self.assertEqual(p.cap_room(second, "A", at_risk=True), float("inf"))
        plain = planner(inputs([item("a")], max_subject_minutes_per_day=50))
        self.assertEqual(plain.cap_room(plain.day_list[0], "A"), 50)

    def test_the_share_of_time_that_the_deadlines_need(self):
        p = planner(inputs([item("a", 60, due=day(1)), item("b", 120, due=day(3)), item("o", 60, due=day(1), optional=True)],
                           availability={d: [["10:00", "12:00"]] for d in study_time.DAYS}))
        prefix, level, mandatory = p.pace(0)       # a and o are for day 0, b for day 2; 120 minutes a day
        self.assertEqual((prefix[:3], level, mandatory), ([120, 240, 360], 1.0, 0.5))
        self.assertEqual(p.pace(1)[1:], (0.5, 0.5))
        p.day_list[0].free = []
        self.assertEqual(p.pace(0)[2], float("inf"))
        p.tasks[0].remaining = p.tasks[2].remaining = 0
        self.assertEqual(p.pace(0)[1:], (0.5, 0.5))


class PlanTests(unittest.TestCase):
    """Whole plans small enough to work out on paper."""

    def test_the_order_and_the_hours_of_two_days(self):
        data = inputs([item("a", 60, order=1, due=day(2)), item("b", 60, order=2, due=day(2), after=["a"])],
                      availability={d: [["18:00", "20:00"]] for d in study_time.DAYS})
        self.assertEqual(places(build(data)), [("a", day(0), "18:00", "19:00"), ("b", day(1), "18:00", "19:00")])
        one_day = inputs([item("a", 60, due=day(1)), item("b", 50, due=day(1), after=["a"])], availability={"mon": [["18:00", "20:00"]]})
        self.assertEqual(places(build(one_day)), [("a", day(0), "18:00", "19:00"), ("b", day(0), "19:10", "20:00")])
        self.assertTrue(build(one_day)["feasible"])

    def test_nothing_before_its_release_or_without_its_prerequisite(self):
        data = inputs([item("a", start=day(2)), item("b", after=["a"], due=day(1)), item("c", start=day(3), due=day(2))])
        result = build(data)
        self.assertEqual(places(result), [("a", day(2), "08:00", "09:00")])
        self.assertEqual([(c["type"], c.get("item"), c["missing_minutes"]) for c in result["conflicts"]],
                         [("release-after-deadline", "c", 60), ("blocked", "b", 60), ("suggestion", None, 120)], "each one is said once")
        self.assertIn("waits for a, which is not finished before " + day(0), result["conflicts"][1]["message"])
        self.assertFalse(result["feasible"])

    def test_what_does_not_fit_and_what_to_do(self):
        data = inputs([item("a", 200, due=day(2)), item("o", 60, subject="B", optional=True, due=day(2)), item("z", 60, subject="C")],
                      availability={"mon": [["18:00", "19:00"]], "tue": [["18:00", "19:00"]]}, horizon_days=7)
        result = build(data)
        self.assertEqual(places(result), [("a", day(0), "18:00", "19:00"), ("a", day(1), "18:00", "19:00")])
        deadline, suggestion = result["conflicts"]
        self.assertEqual((deadline["type"], deadline["missing_minutes"], deadline["deadline"]), ("deadline", 80, day(1)))
        self.assertEqual((suggestion["missing_minutes"], suggestion["until"]), (80, day(1)))
        self.assertIn("Add about 40 min of study time per available day until " + day(1), suggestion["options"][0])
        self.assertIn("Pause or lower the priority of B, C", suggestion["options"][1])
        self.assertEqual(result["warnings"], ["B: 60 min of optional work (o) did not fit before {} and were left out.".format(day(1)),
                                              "z (C): 60 min are not planned within the next 7 days (no deadline)."])

    def test_reviews_one_and_seven_days_after(self):
        data = inputs([item("a", 200, due=day(4)), item("p", 60, kind="practice")], review="spaced", session_minutes=120, max_session_minutes=120,
                      exams=[{"id": "x", "subject": "A", "date": day(12), "covers": ["a"]}])
        result = build(data)
        end = max(p[1] for p in places(result) if p[0] == "a")
        finished = (date.fromisoformat(end) - MON).days
        reviews = [s for s in result["sessions"] if s["type"] == "review"]
        self.assertEqual([(s["id"], s["minutes"], s["optional"], s["hard"]) for s in reviews], [("a@r1", 50, True, False), ("a@r2", 50, True, False)])
        for sess, offset in zip(reviews, (1, 7)):
            self.assertGreaterEqual(sess["date"], day(finished + offset))
            self.assertEqual(sess["deadline"], day(min(finished + offset + 3, 11)))
        self.assertEqual(places(build(inputs([item("a", 60)], review="light")), ("review",))[0][1], day(2))

    def test_reviews_of_what_was_finished_before(self):
        data = inputs([item("a", 60)], review="spaced")
        def left(days_ago):
            record = {"session": None, "item": "a", "subject": "A", "type": "theory", "status": "completed", "minutes": 60, "date": day(-days_ago)}
            return [s["id"] for s in build(data, records=[record])["sessions"]]
        self.assertEqual([left(n) for n in (0, 4, 5, 10, 11)], [["a@r1", "a@r2"], ["a@r1", "a@r2"], ["a@r2"], ["a@r2"], []])

    def test_no_review_comes_after_the_final(self):
        reviews = lambda kind, **more: [s["id"] for s in build(inputs([item("a", 60)], review="spaced", exams=[  # noqa: E731
            dict({"id": "x", "subject": "A", "kind": kind, "date": day(4)}, **more)]))["sessions"] if s["type"] == "review"]
        self.assertEqual(reviews("final"), ["a@r1"])
        self.assertEqual(reviews("midterm"), ["a@r1", "a@r2"], "the term goes on")
        exam = {"id": "x", "subject": "A", "kind": "final", "date": day(20)}
        data = inputs([item("a", 60)], review="spaced", exams=[exam])
        first = build(data)["sessions"]
        data["exams"][0]["date"] = day(4)
        self.assertEqual([s["id"] for s in build(data, first)["sessions"]], ["a@1", "a@r1"], "the final was moved before it")
        self.assertEqual(reviews("final", date=day(-4)), ["a@r1", "a@r2"], "studied after it: for another attempt")

    def test_preparing_an_exam(self):
        def prep(**extra):
            result = build(inputs([item("a", 400, kind="practice"), item("b", 200, kind="practice", subject="B")], exam_prep_ratio=0.2, exam_prep_days=3,
                                  exams=[dict({"id": "x", "subject": "A", "title": "Midterm", "date": day(10)}, **extra)]))
            return [s for s in result["sessions"] if s["type"] == "exam-prep"], result["warnings"]
        found, warnings = prep()
        self.assertEqual((sum(s["minutes"] for s in found), warnings), (80, []))
        self.assertTrue(all(day(7) <= s["date"] <= day(9) for s in found), found)
        self.assertEqual({(s["exam"], s["title"], s["item"]) for s in found}, {("x", "Prepare · Midterm", None)})
        self.assertEqual([s["id"] for s in found], ["x@p{}".format(n + 1) for n in range(len(found))])

    def test_past_exams_and_targets_are_mentioned(self):
        subjects = [{"id": "A", "name": "Algebra", "target": day(-1)}]
        result = build(inputs([item("a"), item("b")], subjects, exams=[{"id": "x", "subject": "A", "date": day(-3)}, {"id": "y", "subject": "A", "date": day(-2)}]))
        self.assertEqual(result["warnings"], [
            "Algebra: its target {} has passed, so it no longer limits the plan; set a new one or remove it.".format(day(-1)),
            "Algebra: its last exam was on {} and 2 items of content are still planned; archive the subject or what you no longer need.".format(day(-2))])
        one = build(inputs([item("a")], [{"id": "A", "name": "Algebra", "target": day(0)}], exams=[{"id": "x", "subject": "A", "date": day(-3)}]))
        self.assertEqual(len(one["warnings"]), 1)
        self.assertIn("1 item of content is still planned", one["warnings"][0])
        today = build(inputs([item("a")], exams=[{"id": "x", "subject": "A", "date": day(0)}]))["warnings"]
        self.assertEqual(today, ["A: its last exam is today and 1 item of content is not finished; what is left is planned without a deadline."])
        self.assertEqual(build(inputs([item("a")], exams=[{"id": "x", "subject": "A", "date": day(1)}]))["warnings"], [])

    def test_the_last_day_of_the_plan(self):
        self.assertEqual(build(inputs([item("a")], horizon_days=7))["to"], day(6))
        self.assertEqual(build(inputs([item("a", due=day(30))], horizon_days=7))["to"], day(29))
        far = build(inputs([item("a", due=day(400)), item("b", due=day(500))], horizon_days=7))
        self.assertEqual(far["to"], day(399))
        self.assertEqual(len(far["warnings"]), 1)
        self.assertIn("Planning stops at", far["warnings"][0])
        self.assertEqual({s["item"]: s["hard"] for s in far["sessions"]}, {"a": True, "b": False})


class DueTests(unittest.TestCase):
    def test_work_due_at_an_hour_is_finished_by_then(self):
        def plan(due_time, start=0, now=None, windows=(["09:00", "11:00"], ["18:00", "20:00"])):
            result = build(inputs([item("a", 120, due=day(1), due_time=due_time)], availability={d: list(windows) for d in ("mon", "tue")},
                                  max_daily_minutes=240), start=date.fromisoformat(day(start)), now=now)
            return places(result), [c["type"] for c in result["conflicts"]], result
        for due_time, now, allowed in (("12:00", 20 * 60, "12:00"), ("10:00", 20 * 60, "10:00"), (None, 20 * 60, "24:00")):
            sessions, conflicts, result = plan(due_time, now=now)
            self.assertTrue(all((s["date"], s["end"]) <= (day(1), allowed) for s in result["sessions"]), sessions)
            self.assertEqual(bool(conflicts), due_time == "10:00", "one hour is not enough for two")
        sessions, conflicts, result = plan("12:00", windows=[["18:00", "19:00"]], now=0)
        self.assertEqual([s["date"] for s in result["sessions"]], [day(0)], "the evening after noon is too late")
        self.assertIn("deadline", conflicts)
        result = plan("12:00", start=1, now=13 * 60)[2]
        self.assertEqual(result["sessions"], [])
        self.assertIn("no study time before it is due today at 12:00", result["conflicts"][0]["message"])

    def test_a_kept_session_after_the_hour_it_is_due_moves(self):
        data = inputs([item("a", 60, due=day(2), due_time="12:00")], availability={d: [["09:00", "11:00"], ["18:00", "20:00"]] for d in ("tue", "wed")})
        late = [session("a@1", day(2), "18:00", "19:00", item="a", type="theory")]
        moved = build(data, late)["sessions"]
        self.assertTrue(moved and all((s["date"], s["end"]) <= (day(2), "12:00") for s in moved), moved)

    def test_what_a_deadline_waits_for(self):
        chain = planner(inputs([item("a"), item("b", after=["a"]), item("c", after=["b"], due=day(9))]))
        self.assertEqual({t.item: t.deadline.isoformat() for t in chain.tasks}, dict.fromkeys("abc", day(8)), "the whole chain")
        own = planner(inputs([item("a", optional=True, due=day(3)), item("b", after=["a"], due=day(9))]))
        task = own.by_item["a"]
        self.assertEqual((task.deadline.isoformat(), task.hard, task.optional), (day(2), True, False), "a nearer deadline of its own stays")

    def test_what_becomes_available_too_late_keeps_its_own_deadline(self):
        data = inputs([item("a", start=day(9), due=day(4)), item("b", after=["a"], due=day(3))])
        self.assertIn(("release-after-deadline", "a"), [(c["type"], c.get("item")) for c in build(data)["conflicts"]])

    def test_a_review_is_one_session(self):
        data = inputs([item("a", 240, order=1), item("b", 300, order=2)], availability={d: [["18:00", "18:45"], ["20:00", "20:40"]] for d in study_time.DAYS}, review="spaced")
        result = build(data, mode="full")
        ids = [s["id"] for s in result["sessions"]]
        self.assertTrue(any("@r" in i for i in ids))
        self.assertEqual(len(ids), len(set(ids)), ids)


class KeepTests(unittest.TestCase):
    """What a revision does with the sessions of the plan before it."""

    HOURS = {d: [["18:00", "21:00"]] for d in study_time.DAYS}

    def test_missed_content_is_not_left_behind_what_follows_it(self):
        items = [item("u{}".format(n), 60, order=n, due=day(40)) for n in range(1, 5)]
        old = [session("u{}".format(n), day(2 * n - 9), "19:00", "20:00") for n in range(1, 3)] + [
            session("u{}".format(n), day(2 * n), "19:00", "20:00") for n in range(3, 5)]
        result = build(inputs(items, availability=self.HOURS), old)      # u1 and u2 were missed
        self.assertEqual([p[0] for p in places(result)], ["u1", "u2", "u3", "u4"])

    def test_a_valid_session_stays_and_an_invalid_one_moves(self):
        old = [session("a", day(3), "19:00", "20:00")]
        base = dict(availability=self.HOURS)
        for name, extra, stays in (
                ("nothing changed", {}, True), ("a class before it", {"classes": [{"id": "c", "subject": "A", "day": "thu", "start": "18:00", "end": "19:00"}]}, True),
                ("a class over it", {"classes": [{"id": "c", "subject": "A", "day": "thu", "start": "19:30", "end": "20:30"}]}, False),
                ("a day without time", {"exceptions": [{"id": "e", "from": day(3), "to": day(3), "windows": []}]}, False),
                ("a lower daily limit", {"max_daily_minutes": 45}, False), ("the same daily limit", {"max_daily_minutes": 60}, True),
                ("a lower limit of the subject", {"max_subject_minutes_per_day": 45}, False)):
            result = build(inputs([item("a")], **{**base, **extra}), old)
            self.assertEqual(places(result) == [("a", day(3), "19:00", "20:00")], stays, name)
            self.assertEqual(sum(s["minutes"] for s in result["sessions"]), 60, name)
        for name, change, stays in (("due the day after", dict(due=day(4)), True), ("due that day", dict(due=day(3)), False), ("released that day", dict(start=day(3)), True),
                                    ("released later", dict(start=day(4)), False), ("done", dict(archived=True), False)):
            kept = [s for s in build(inputs([item("a", **change)], **base), old)["sessions"] if s["date"] == day(3)]
            self.assertEqual(bool(kept), stays, name)

    def test_a_locked_session_stays_even_where_it_should_not(self):
        data = inputs([item("a", 90)], availability=self.HOURS, classes=[{"id": "c", "subject": "A", "day": "thu", "start": "19:00", "end": "20:00"}])
        for start, end, message in (("18:00", "19:00", None), ("20:00", "21:00", None), ("18:30", "19:30", "overlaps a class"), ("19:30", "20:30", "overlaps a class"),
                                    ("17:30", "18:30", "outside your availability"), ("20:30", "21:30", "outside your availability")):
            result = build(data, [session("a", day(3), start, end, locked=True)])
            self.assertIn(("a", day(3), start, end), places(result))
            self.assertEqual(sum(s["minutes"] for s in result["sessions"]), 90)
            self.assertEqual(len(result["warnings"]), int(bool(message)), (start, result["warnings"]))
            if message:
                self.assertIn(message, result["warnings"][0])

    def test_the_last_session_grows_only_when_there_is_room(self):
        """Ten minutes are left over after the session that stays: it takes them if everything around it allows it."""
        def grown(old_end="19:00", **extra):
            data = {**dict(availability=self.HOURS), **extra}
            others = data.pop("others", [])
            minutes = study_time.to_minutes(old_end) - 1080 + 10
            result = build(inputs([item("a", minutes)] + [item("b", 30, kind="practice")] * bool(others), **data), [session("a", day(1), "18:00", old_end)] + others)
            return ("a", day(1), "18:00", study_time.to_hhmm(1080 + minutes)) in places(result)
        after = lambda start, end: [session("b", day(1), start, end, locked=True, type="practice")]  # noqa: E731
        cls = lambda start: [{"id": "c", "subject": "A", "day": "tue", "start": start, "end": "20:30"}]  # noqa: E731
        for name, extra, expected in (
                ("free", {}, True), ("a class right after", {"classes": cls("19:10")}, True), ("a class too soon", {"classes": cls("19:05")}, False),
                ("a session with its break", {"others": after("19:20", "19:50")}, True), ("a session too close", {"others": after("19:15", "19:45")}, False),
                ("the day's limit exactly", {"max_daily_minutes": 70}, True), ("over the day's limit", {"max_daily_minutes": 65}, False),
                ("the subject's limit", {"max_subject_minutes_per_day": 70}, True), ("over the subject's limit", {"max_subject_minutes_per_day": 65}, False),
                ("the longest session", {"max_session_minutes": 70}, True), ("over the longest session", {"max_session_minutes": 65}, False),
                ("the end of the window", {"availability": {"tue": [["18:00", "19:10"]]}}, True), ("past the window", {"availability": {"tue": [["18:00", "19:05"]]}}, False),
                ("the longest run", {"max_consecutive_minutes": 70}, True), ("over the longest run", {"max_consecutive_minutes": 65}, False)):
            self.assertEqual(grown(**extra), expected, name)

    def test_what_changed_between_two_versions(self):
        old = [session("a", day(1), "18:00", "19:00"), session("b", day(1), "20:00", "21:00"), session("c", day(2), "18:00", "19:00"),
               session("d", day(-1), "18:00", "19:00"), session("e", day(1), "08:00", "09:00"), session("f", day(3), "08:00", "09:00")]
        new = [old[0], dict(old[1], start="20:10", end="21:10"), dict(old[4], end="08:30", minutes=30), dict(old[5], date=day(4)), session("n", day(2), "18:00", "19:00")]
        self.assertEqual(sch.diff(old, new, MON, {"c@1"}), {"kept": 1, "added": ["n@1"], "removed": [], "moved": [
            {"id": "b@1", "from": day(1) + " 20:00", "to": day(1) + " 20:10", "minutes": [60, 60]},
            {"id": "e@1", "from": day(1) + " 08:00", "to": day(1) + " 08:00", "minutes": [60, 30]},
            {"id": "f@1", "from": day(3) + " 08:00", "to": day(4) + " 08:00", "minutes": [60, 60]}]})
        self.assertEqual(sch.diff(old, new, MON)["removed"], ["c@1"])
        summary = sch.summarize(new, {})
        self.assertEqual((summary["sessions"], summary["minutes"], summary["busiest_day"], summary["weeks"]), (5, 270, day(1), {"2027-W09": 270}))
        self.assertIsNone(sch.summarize([], {})["busiest_day"])

    def test_the_hours_already_gone_are_rounded_up(self):
        data = inputs([item("a", due=day(1))], availability=self.HOURS)
        self.assertEqual(places(build(data, now=1117)), [("a", day(0), "18:40", "19:40")])
        self.assertEqual(places(build(data, now=1080)), [("a", day(0), "18:00", "19:00")])

    def test_a_missed_session_is_caught_up_and_says_so(self):
        data = inputs([item("a", 60)], availability=self.HOURS)
        old = [session("a", day(-1), "18:00", "19:00")]
        for records, expected in (([], "a@1"), ([{"session": "a@1", "item": "a", "status": "missed", "date": day(-1)}], "a@1"),
                                  ([{"session": "a@1", "item": "a", "status": "partial", "minutes": 20, "date": day(-1)}], None)):
            result = build(data, old, records=records)["sessions"]
            self.assertEqual([(s.get("catch_up"), s["minutes"]) for s in result], [(expected, 60 if expected else 40)])
            self.assertNotEqual(result[0]["id"], "a@1", "an id is never used twice")


class LockedTests(unittest.TestCase):
    """What the user fixed stays where it is, and the plan does not count on it for what it cannot do."""

    def plan(self, items, locked, **rest):
        return build(inputs(items, **rest), [dict(s, locked=True) for s in locked])

    def test_after_the_exam_it_is_not_work_done_in_time(self):
        exam = [{"id": "x", "subject": "A", "date": day(5), "start": "10:00"}]
        for when, start, end, counts in ((day(6), "09:00", "10:00", False), (day(5), "10:00", "11:00", False),
                                         (day(5), "09:00", "10:00", True), (day(4), "09:00", "10:00", True)):
            result = self.plan([item("a")], [session("a", when, start, end)], exams=exam)
            others = [s for s in result["sessions"] if not s["locked"]]
            self.assertEqual([sum(s["minutes"] for s in others), any("too late: Exam is on" in w for w in result["warnings"])],
                             [0, False] if counts else [60, True], (when, start))
            self.assertTrue(all(s["date"] < day(5) for s in others))
            self.assertIn((when, start), [(s["date"], s["start"]) for s in result["sessions"] if s["locked"]], "it is not moved")

    def test_after_the_exam_and_without_other_time_it_is_a_conflict(self):
        result = self.plan([item("a")], [session("a", day(6), "09:00", "10:00")], exams=[{"id": "x", "subject": "A", "date": day(5)}],
                           availability={"sun": [["09:00", "10:00"]]})
        self.assertEqual([(c["type"], c["missing_minutes"]) for c in result["conflicts"]], [("deadline", 60), ("suggestion", 60)])
        self.assertFalse(result["feasible"])

    def test_it_counts_for_the_week_also_after_the_last_day_of_the_plan(self):
        for cap, kept in ((180, ["a", "b"]), (120, ["a"])):
            data = inputs([item("a"), item("b", optional=True)], subjects=[{"id": "A", "name": "A", "weekly_minutes": cap}],
                          exams=[{"id": "x", "subject": "A", "date": day(11)}], horizon_days=7)
            old = [session("a", day(8), "09:00", "10:00"), session("b", day(9), "09:00", "10:00"),
                   session("a", day(13), "09:00", "10:00", id="a@9", locked=True)]  # after the exam, the same week
            result = build(data, old)
            self.assertLess(result["to"], day(13))
            stay = [s["item"] for s in result["sessions"] if s["date"] >= day(7) and not s["locked"]]
            self.assertEqual(stay, kept)

    def test_the_hour_it_is_due_and_what_waits_for_it(self):
        due = self.plan([item("a", due=day(3), due_time="12:00")], [session("a", day(3), "12:00", "13:00")])
        self.assertIn("it is due on {} 12:00".format(day(3)), " ".join(due["warnings"]))
        chain = self.plan([item("a"), item("b", after=["a"], due=day(3))], [session("a", day(4), "09:00", "10:00")])
        self.assertIn("b waits for it and it is due on " + day(3), " ".join(chain["warnings"]))
        self.assertEqual([p[0] for p in places(chain)][:2], ["a", "b"], "both are planned in time")
        self.assertTrue(chain["feasible"])

    def test_before_what_it_needs_it_is_said(self):
        early = self.plan([item("a", 240, start=day(2)), item("b", after=["a"])], [session("b", day(1), "09:00", "10:00")])
        self.assertIn("Locked session b on {} 09:00 comes before a is finished".format(day(1)), " ".join(early["warnings"]))
        review = session("a", day(0), "08:00", "08:30", type="review", id="a@r1")
        self.assertIn("comes before a is finished", " ".join(self.plan([item("a", start=day(2))], [review], review="spaced")["warnings"]))

    def test_two_at_the_same_time_are_not_twice_the_work(self):
        result = self.plan([item("a", 120)], [session("a", day(2), "09:00", "10:00"), session("a", day(2), "09:30", "10:30", id="a@2")])
        self.assertIn("a on {} 09:30 does not count: another session is at the same time".format(day(2)), " ".join(result["warnings"]))
        self.assertEqual(sum(s["minutes"] for s in result["sessions"] if not s["locked"]), 60)

    def test_before_its_content_is_available_it_is_said(self):
        result = self.plan([item("a", start=day(4))], [session("a", day(2), "09:00", "10:00")])
        self.assertIn("is before its content is available ({})".format(day(4)), " ".join(result["warnings"]))

    def test_a_review_after_the_exam_and_the_preparation_of_none(self):
        exam = [{"id": "x", "subject": "A", "date": day(5)}]
        review = session("a", day(6), "08:00", "08:30", type="review", id="a@r1", title="Review")
        self.assertIn("Review on {} 08:00 is too late".format(day(6)), " ".join(self.plan([item("a")], [review], exams=exam)["warnings"]))
        gone = session("a", day(3), "08:00", "09:00", item=None, type="exam-prep", exam="old", id="old@p1", title="Prepare")
        self.assertIn("its exam is no longer in the calendar", " ".join(self.plan([item("a")], [gone], exams=exam)["warnings"]))

    def test_exam_preparation(self):
        exam = [{"id": "x", "subject": "A", "date": day(5)}]
        prepare = lambda when: session("a", when, "09:00", "10:00", item=None, type="exam-prep", exam="x", id="x@p1", title="Prepare")  # noqa: E731
        for when, new, late in ((day(4), 0, False), (day(6), 60, True)):
            result = self.plan([item("a", 300)], [prepare(when)], exams=exam, exam_prep_ratio=.2)
            self.assertEqual(sum(s["minutes"] for s in result["sessions"] if s["type"] == "exam-prep" and not s["locked"]), new)
            self.assertEqual("too late" in " ".join(result["warnings"]), late)

    def test_of_finished_work_it_holds_nothing_back(self):
        done = [{"id": "r", "session": "a@7", "item": "a", "subject": "A", "type": "theory", "status": "completed", "minutes": 60, "date": day(-1)}]
        result = build(inputs([item("a"), item("b", after=["a"])]), [session("a", day(9), "09:00", "10:00", locked=True)], done)
        self.assertIn("already finished", " ".join(result["warnings"]))
        self.assertLess(next(s["date"] for s in result["sessions"] if s["item"] == "b"), day(9))


class TargetTests(unittest.TestCase):
    """A target is a wish: it never leaves out work that has time before its real deadline."""
    HOUR = {d: [["18:00", "19:00"]] for d in study_time.DAYS}

    def plan(self, target, minutes=600, **rest):
        return build(inputs([item("a", minutes)], [{"id": "A", "name": "Algebra", "target": target}], self.HOUR, **rest))

    def test_a_target_that_can_be_met_is_met(self):
        result = self.plan(day(12))
        self.assertLessEqual(max(s["date"] for s in result["sessions"]), day(12))
        self.assertEqual((result["warnings"], result["feasible"], "unplanned" in result), ([], True, False))

    def test_one_that_cannot_be_met_gives_way(self):
        for exams in ((), [{"id": "x", "subject": "A", "date": day(30)}]):
            result = self.plan(day(3), exams=exams)
            self.assertEqual((sum(s["minutes"] for s in result["sessions"]), result["feasible"]), (600, True))
            late = sum(s["minutes"] for s in result["sessions"] if s["date"] > day(3))
            self.assertEqual(result["warnings"], ["Algebra: its target {} cannot be met: {} min are planned after it.".format(day(3), late)])
            self.assertLess(max(s["date"] for s in result["sessions"]), day(17), "soon after it, not at the last moment")
            why = " ".join(w for s in result["sessions"] for w in s["why"])
            self.assertIn("soon after the subject target {}, which cannot be met".format(day(3)), why)

    def test_the_real_deadline_never_gives_way(self):
        result = self.plan(day(3), exams=[{"id": "x", "subject": "A", "date": day(6)}])
        self.assertEqual([(c["type"], c["missing_minutes"]) for c in result["conflicts"]], [("deadline", 240), ("suggestion", 240)])
        self.assertLess(max(s["date"] for s in result["sessions"]), day(6))

    def test_the_wish_of_one_subject_does_not_take_the_time_of_an_exam(self):
        subjects = [{"id": "A", "name": "Algebra", "target": day(4)}, {"id": "B", "name": "Biology"}]
        result = build(inputs([item("a", 300), item("b", 300, "B")], subjects, self.HOUR, exams=[{"id": "x", "subject": "B", "date": day(5)}]))
        self.assertTrue(result["feasible"])
        self.assertEqual({s["item"] for s in result["sessions"] if s["date"] < day(5)}, {"b"})


class HistoryTests(unittest.TestCase):
    def test_a_session_studied_on_another_day_counts_on_that_day(self):
        done = [{"id": "r", "session": "a@1", "item": "a", "subject": "A", "type": "theory", "status": "completed", "minutes": 60, "date": day(0)}]
        data = inputs([item("a"), item("b", 180, "B", due=day(3))], max_daily_minutes=60)
        result = build(data, [session("a", day(2), "08:00", "09:00")], done)
        self.assertEqual([s["date"] for s in result["sessions"]], [day(1), day(2), day(3)], "today is full and the freed day is used")

    def test_overdue_content_is_still_studied_for_a_later_exam(self):
        exam = [{"id": "x", "subject": "A", "date": day(10)}]
        for kind, planned in (("theory", 60), ("exercises", 60), ("assignment", 0), ("project", 0)):
            result = build(inputs([item("a", kind=kind, due=day(-2))], exams=exam))
            self.assertEqual([c["type"] for c in result["conflicts"]], ["past-deadline", "suggestion"], "it is still said")
            self.assertEqual(sum(s["minutes"] for s in result["sessions"] if s["date"] < day(10)), planned, kind)

    def test_the_margin_is_not_a_reason_to_give_up(self):
        result = build(inputs([item("a", start=day(4))], exams=[{"id": "x", "subject": "A", "date": day(5)}], deadline_margin_days=3))
        self.assertEqual(([s["date"] for s in result["sessions"]], result["conflicts"]), ([day(4)], []))

    """What the study log does to the rest of the plan."""

    HOURS = {"mon": [["18:00", "20:00"]], "tue": [["18:00", "20:00"]], "wed": [["18:00", "20:00"]]}

    def after(self, status, item_minutes=120, kind="practice", **extra):
        """The plan made on Monday at 19:00, when the session of 18:00 to 19:00 has this status."""
        data = inputs([item("a", item_minutes, kind=kind, due=day(3))], availability=self.HOURS, horizon_days=7)
        record = dict({"session": "a@1", "item": "a", "subject": "A", "type": kind, "status": status, "planned": 60, "date": day(0)}, **extra)
        return build(data, [session("a", day(0), "18:00", "19:00", type=kind)], [record], now=19 * 60)

    def test_a_review_that_says_the_content_is_not_finished(self):
        self.assertEqual(self.left([{"date": day(-3)}, {"date": day(-1), "type": "review", "item_done": False}], minutes=60), 30)

    def test_a_record_corrected_to_missed_closes_nothing(self):
        for said in ({"item_done": True}, {"remaining": 0}, {"item_done": False, "remaining": 500}):
            for status in ("missed", "cancelled", "deferred"):
                with self.subTest(said=said, status=status):
                    self.assertEqual(self.left([dict(said, status=status, date=day(-1))]), 240)

    def left(self, records, sessions=(), minutes=240, **settings):
        data = inputs([item("a", minutes)], **settings)
        log = {"records": [dict({"id": str(n), "item": "a", "subject": "A", "type": "theory", "status": "completed", "minutes": None, "planned": 60},
                                **r) for n, r in enumerate(records)]}
        return study_load.item_progress(data, log, {s["id"]: s for s in sessions})["a"]["remaining"]

    def test_content_in_progress_keeps_the_pace_it_was_planned_with(self):
        measured = [{"id": "m%d" % n, "session": "z@%d" % n, "item": "z", "subject": "A", "type": "theory", "status": "completed",
                     "planned": 60, "date": day(-n)} for n in (1, 2)]
        for actual, whole, after in ((120, 480, 420), (30, 120, 60)):
            log = [dict(r, minutes=actual) for r in measured]
            data = inputs([item("a", 240, due=day(20)), item("z", 120)])
            first = build(data, records=log)
            mine = [s for s in first["sessions"] if s["item"] == "a" and s["type"] == "theory"]
            self.assertEqual((sum(s["minutes"] for s in mine), {s["pace"] for s in mine}), (whole, {whole / 240}))
            self.assertEqual(mine[0]["minutes"], 60)
            log.append({"id": "a", "session": mine[0]["id"], "item": "a", "subject": "A", "type": "theory", "status": "completed",
                        "planned": 60, "pace": mine[0]["pace"], "date": mine[0]["date"]})
            again = build(data, first["sessions"], log)
            self.assertEqual(sum(s["minutes"] for s in again["sessions"] if s["item"] == "a" and s["type"] == "theory"), after)
            self.assertIn("the pace when it was started", again["progress"]["a"]["estimate_source"])

    def test_the_last_word_on_what_is_left(self):
        for records, left in (
                ([{"status": "partial", "minutes": 30, "remaining": 60, "date": day(0)}, {"item_done": False, "date": day(1)}], 30),
                ([{"status": "partial", "minutes": 30, "remaining": 60, "date": day(0)}, {"date": day(1)}], 0),
                ([{"item_done": True, "date": day(0)}, {"type": "review", "status": "partial", "minutes": 15, "remaining": 15, "date": day(1)}], 0),
                ([{"status": "partial", "minutes": 30, "remaining": 90, "date": day(1)}, {"date": day(0)}], 90)):  # Monday was recorded later
            self.assertEqual(self.left(records), left, records)

    def test_overdue_work_that_does_not_fit_before_the_exam_either_counts_once(self):
        result = build(inputs([item("a", 300, due=day(-1))], exams=[{"id": "x", "subject": "A", "date": day(1)}],
                              availability={"mon": [["08:00", "08:30"]]}))
        self.assertEqual({c["type"]: c["missing_minutes"] for c in result["conflicts"]}, {"past-deadline": 300, "deadline": 270, "suggestion": 300})

    def test_exam_preparation_goes_before_work_without_a_deadline(self):
        hours = {d: [["18:00", "20:00"]] for d in study_time.DAYS}
        items = [item("a", 300), item("b", 900, "B")]
        done = [{"id": "r", "item": "a", "subject": "A", "type": "theory", "status": "completed", "item_done": True, "date": day(-1)}]
        data = inputs(items, exams=[{"id": "x", "subject": "A", "date": day(8)}], availability=hours, exam_prep_ratio=.6, exam_prep_days=2)
        prepared = lambda result: sum(s["minutes"] for s in result["sessions"] if s["type"] == "exam-prep")  # noqa: E731
        first = build(data, records=done)
        self.assertEqual((prepared(first), first["warnings"]), (180, []))
        data["exams"][0]["date"] = day(3)
        self.assertEqual(prepared(build(data, first["sessions"], done)), 180, "what was there already gives way too")

    def test_what_happened_today_counts_once(self):
        for status, extra, planned in (("completed", {}, 60), ("completed", {"minutes": 90}, 60), ("partial", {"minutes": 90}, 30), ("partial", {}, 90), ("in-progress", {}, 60),
                                       ("missed", {}, 120), ("cancelled", {}, 120), ("deferred", {}, 120)):
            result = self.after(status, **extra)
            self.assertEqual(sum(s["minutes"] for s in result["sessions"]), planned, (status, extra))
            self.assertNotIn("a@1", [s["id"] for s in result["sessions"]], "a session that was recorded belongs to the version it was in")
            for s in result["sessions"]:
                if s["date"] == day(0):       # nothing over the hour already used, and a break after study
                    self.assertGreaterEqual(s["start"], "19:10" if status in ("completed", "partial", "in-progress") else "19:00", status)

    def test_an_item_deferred_to_a_date_waits_for_it(self):
        self.assertEqual({s["date"] for s in self.after("deferred", until=day(2))["sessions"]}, {day(2)})
        self.assertLess(min(s["date"] for s in self.after("missed", until=day(2))["sessions"]), day(2))
        other = build(inputs([item("a", kind="practice"), item("b", kind="practice", subject="B")]), records=[
            {"session": "b@1", "item": "b", "status": "deferred", "until": day(9), "date": day(-1)}])["sessions"]
        self.assertLess(next(s["date"] for s in other if s["item"] == "a"), day(9))
        self.assertGreaterEqual(next(s["date"] for s in other if s["item"] == "b"), day(9))

    def test_what_follows_a_finished_item_can_be_planned(self):
        data = inputs([item("a", 60), item("b", 60, after=["a"], due=day(4))])
        for record in (dict(status="completed", minutes=60), dict(status="partial", minutes=5, item_done=True)):
            result = build(data, records=[dict({"session": None, "item": "a", "subject": "A", "type": "theory", "date": day(-1)}, **record)])
            self.assertEqual(([p[0] for p in places(result)], result["conflicts"]), (["b"], []))

    def test_study_counts_once_for_the_limits_of_its_day(self):
        data = inputs([item("a", 300)], [{"id": "A", "name": "A", "weekly_minutes": 120}])
        record = {"session": "a@1", "item": "a", "subject": "A", "type": "theory", "status": "completed", "minutes": 60, "date": day(0)}
        result = build(data, [session("a", day(0), "10:00", "11:00")], [record])
        self.assertEqual(sum(s["minutes"] for s in result["sessions"] if s["date"] < day(7)), 60, "60 studied and 60 to go, not 120 studied")

    def test_only_the_content_left_of_that_subject_is_counted(self):
        data = inputs([item("a"), item("done"), item("b", subject="B")], [{"id": "A", "name": "Algebra"}, {"id": "B", "name": "B"}],
                      exams=[{"id": "x", "subject": "A", "date": day(-2)}])
        record = {"session": None, "item": "done", "subject": "A", "type": "theory", "status": "completed", "minutes": 60, "date": day(-3)}
        self.assertIn("and 1 item of content is still planned", build(data, records=[record])["warnings"][0])

    def test_an_item_already_started_is_finished_first(self):
        data = inputs([item("a", 60, order=1), item("b", 60, order=2)])
        started = {"session": None, "item": "b", "subject": "A", "type": "theory", "status": "completed", "minutes": 20, "date": day(-1)}
        self.assertEqual([places(build(data, records=r))[0][0] for r in ([], [started])], ["a", "b"])

    def test_study_of_this_week_counts_for_the_weekly_limit(self):
        data = inputs([item("a", 300)], [{"id": "A", "name": "A", "weekly_minutes": 120}])
        studied = {"session": None, "item": "a", "subject": "A", "type": "theory", "status": "completed", "minutes": 60, "date": day(0)}
        result = build(data, records=[studied], start=MON + timedelta(days=1))
        self.assertEqual(sum(s["minutes"] for s in result["sessions"] if s["date"] < day(7)), 60)
        self.assertEqual(result["summary"]["weeks"]["2027-W10"], 120)

    def test_an_identifier_is_kept_by_what_replaces_a_session(self):
        data = inputs([item("a", 60)], exceptions=[{"id": "e", "from": day(3), "to": day(3), "windows": []}])
        old = [session("a", day(3), "19:00", "20:00")]
        moved = build(data, old)["sessions"]
        self.assertEqual([(s["id"], s["moves"], s["moved_from"]) for s in moved], [("a@1", 1, day(3) + " 19:00")])
        again = sch.build(data, {"records": []}, MON, moved, ["a@1", "a@4", "x"], "repair", MON)["sessions"]
        self.assertEqual([(s["id"], s["moves"], s.get("moved_from"), s["why"].count(sch.KEPT)) for s in again], [("a@1", 1, None, 1)])
        new = sch.build(data, {"records": []}, MON, [], ["a@1", "a@4", "x"], "repair", MON)["sessions"]
        self.assertEqual([(s["id"], s.get("moves")) for s in new], [("a@5", None)])

    def test_a_full_plan_moves_everything_but_what_is_locked(self):
        data = inputs([item("a", 60), item("b", 60, subject="B")])
        old = [session("a", day(20), "19:00", "20:00"), session("b", day(20), "20:10", "21:10", subject="B", locked=True)]
        self.assertEqual({s[1] for s in places(build(data, old))}, {day(20)})
        full = places(build(data, old, mode="full"))
        self.assertIn(("b", day(20), "20:10", "21:10"), full)
        self.assertLess(full[0][1], day(20))


class OptionalWorkTests(unittest.TestCase):
    def test_reviews_and_preparation_that_stay(self):
        base = dict(review="spaced", exam_prep_ratio=0.2, exam_prep_days=5)
        exams = [{"id": "x", "subject": "A", "date": day(20), "covers": ["a"]}]
        first = build(inputs([item("a", 300, due=day(5))], exams=exams, **base))
        extra = [s for s in first["sessions"] if s["type"] in ("review", "exam-prep")]
        self.assertEqual(sum(s["minutes"] for s in extra if s["type"] == "exam-prep"), 60)
        same = build(inputs([item("a", 300, due=day(5))], exams=exams, **base), first["sessions"])
        self.assertEqual({(s["id"], s["date"], s["start"]) for s in same["sessions"]}, {(s["id"], s["date"], s["start"]) for s in first["sessions"]})
        # the exam moves before the preparation, or disappears: its sessions go
        prep = [s["date"] for s in extra if s["type"] == "exam-prep"]
        earlier = [dict(exams[0], date=prep[-1])]
        moved = [s["date"] for s in build(inputs([item("a", 300, due=day(5))], exams=earlier, **base), first["sessions"])["sessions"] if s["type"] == "exam-prep"]
        self.assertTrue(moved and all(d < prep[-1] for d in moved), moved)
        self.assertEqual([s for s in build(inputs([item("a", 300, due=day(5))], **base), first["sessions"])["sessions"] if s["type"] == "exam-prep"], [])

    def test_preparation_already_done_is_not_planned_again(self):
        data = inputs([item("a", 600, kind="practice")], exams=[{"id": "x", "subject": "A", "date": day(4)}], exam_prep_ratio=0.2)
        def left(*records):
            result = build(data, records=[dict({"item": None, "subject": "A", "type": "exam-prep", "date": day(-1)}, **r) for r in records])
            return sum(s["minutes"] for s in result["sessions"] if s["type"] == "exam-prep")
        done = {"session": "x@p1", "status": "completed", "minutes": 40}
        self.assertEqual([left(), left(done), left(done, dict(done, session="x@p2", minutes=None, planned=50)), left(dict(done, status="missed")),
                          left(dict(done, session="xx@p1")), left(dict(done, minutes=95))], [120, 80, 30, 120, 120, 0])

    def test_when_there_is_something_to_prepare(self):
        def prep(when, minutes=300, **extra):
            result = build(inputs([item("a", minutes, kind="practice")], exams=[{"id": "x", "subject": "A", "date": day(when)}], **{
                "exam_prep_ratio": 0.2, "horizon_days": 7, **extra}))
            return sum(s["minutes"] for s in result["sessions"] if s["type"] == "exam-prep"), len(result["warnings"])
        self.assertEqual([prep(0), prep(1), prep(1, 150), prep(7), prep(9)], [(0, 1), (0, 1), (30, 0), (60, 0), (60, 0)],
                         "the day before the exam, what it covers comes first; on the day itself, the warning is about the content")
        self.assertEqual([prep(5, 150), prep(5, 145), prep(5, 0 or 100), prep(5, exam_prep_ratio=0)], [(30, 0), (30, 0), (0, 1), (0, 0)])

    def test_optional_content_gives_way_and_never_hides_the_rest(self):
        data = inputs([item("o", 60, optional=True, due=day(1)), item("m", 60, due=day(1))], availability={"mon": [["18:00", "19:00"]]})
        result = build(data)
        self.assertEqual(([p[0] for p in places(result)], result["feasible"], len(result["warnings"])), (["m"], True, 1))

    def test_paused_or_archived_subjects_are_not_planned_and_do_not_block(self):
        items = [item("p", subject="P"), item("a", after=["p"]), item("z", subject="Z", archived=True)]
        result = build(inputs(items, [{"id": "A", "name": "A"}, {"id": "P", "name": "P", "auto": False}, {"id": "Z", "name": "Z", "archived": True}]))
        self.assertEqual([p[0] for p in places(result)], ["a"])
        old = [session("p", day(2), "10:00", "11:00", subject="P")]
        self.assertEqual([p[0] for p in places(build(inputs(items, [{"id": "A", "name": "A"}, {"id": "P", "name": "P", "auto": False}, {"id": "Z", "name": "Z"}]), old))], ["a"])


class EdgeTests(unittest.TestCase):
    """Limits of the rules above, where one more or one less changes the answer."""

    HOUR = {d: [["18:00", "19:00"]] for d in study_time.DAYS}

    def test_what_has_no_title_shows_its_kind(self):
        data = inputs([item("a", 300, kind="practice")], exams=[{"id": "x", "subject": "A", "kind": "final", "date": day(5)}],
                      classes=[{"id": "c", "subject": "A", "day": "mon", "start": "10:00", "end": "11:00", "cancelled": [day(0)]}], exam_prep_ratio=0.2)
        self.assertEqual([e["title"] for e in study_time.fixed_events(data, MON, MON + timedelta(days=5))], ["Class", "Final"])
        prep = next(s for s in build(data)["sessions"] if s["type"] == "exam-prep")
        self.assertEqual((prep["title"], prep["why"][0].split("(")[1]), ("Prepare · Final", "preparation for Final on {}).".format(day(5))))
        small = build(inputs([item("a", 60, kind="practice")], exams=[{"id": "x", "subject": "A", "kind": "final", "date": day(5)}], exam_prep_ratio=0.2))
        self.assertIn("No preparation time for Final (" + day(5), small["warnings"][0])

    def test_minutes_planned_in_the_session_when_the_record_has_none(self):
        record = {"session": "a@1", "item": "a", "subject": "A", "type": "theory", "date": day(-1), "planned": None, "minutes": None}
        for status, credited in (("completed", 60), ("partial", 30), ("missed", 0)):
            for sessions, expected in (({"a@1": session("a", day(-1), "18:00", "19:00")}, credited), ({}, 0)):
                state = study_load.item_progress(inputs([item("a", 100)]), {"records": [dict(record, status=status)]}, sessions)["a"]
                self.assertEqual(state["credited"], expected, (status, bool(sessions)))
        voided = dict(record, status="completed", minutes=60, voided=True)
        self.assertEqual(build(inputs([item("a", 100, due=day(3))], availability=self.HOUR, max_daily_minutes=60), records=[dict(voided, date=day(0))])["sessions"][0]["date"], day(0))

    def test_the_last_day_of_the_horizon_counts(self):
        for due, hard, why in ((day(7), True, "due " + day(7)), (None, False, "no deadline: planned within 7 days")):
            p = planner(inputs([item("a", **({"due": due} if due else {}))], horizon_days=7))
            self.assertEqual((p.tasks[0].deadline, p.tasks[0].hard, p.tasks[0].deadline_why, p.end), (MON + timedelta(days=6), hard, why, MON + timedelta(days=6)))
        far = planner(inputs([item("a", due=day(400)), item("b", due=day(399))]))
        self.assertEqual([(t.item, t.hard, (t.deadline - MON).days) for t in far.tasks], [("a", True, 399), ("b", True, 398)])
        self.assertEqual(far.warnings, [], "400 days are still planned whole")

    def test_a_session_locked_after_the_last_day_is_still_work_done(self):
        data = inputs([item("a", 120)], horizon_days=7, availability=self.HOUR)
        result = build(data, [session("a", day(20), "18:00", "19:00", locked=True)])
        self.assertEqual(sum(s["minutes"] for s in result["sessions"] if s["date"] < day(7)), 60)
        self.assertEqual(result["warnings"], [])
        added = build(data, [session("a", day(3), "10:00", "11:00", manual=True, locked=True)])
        self.assertIn(("a", day(3), "10:00", "11:00"), places(added))
        free = build(data, [session("a", day(3), "10:00", "11:00", manual=True)])
        self.assertNotIn(("a", day(3), "10:00", "11:00"), places(free), "unlocked, it is one more session of the plan")
        other = build(data, [session("a", day(3), "10:00", "11:00", manual=True, item=None, type="custom")])
        self.assertIn((None, day(3), "10:00", "11:00"), places(other), "nothing else would plan it")

    def test_a_session_of_today_that_moves_keeps_its_identifier(self):
        data = inputs([item("a", 60)], exceptions=[{"id": "e", "from": day(0), "to": day(0), "windows": []}])
        self.assertEqual([s["id"] for s in build(data, [session("a", day(0), "18:00", "19:00")])["sessions"]], ["a@1"])
        exam = [{"id": "x", "subject": "A", "date": day(5)}]
        prep = session("x", day(4), "18:00", "18:30", type="exam-prep", item=None, exam="x", id="x@p3")
        moved = build(inputs([item("a", 150, kind="practice")], exams=exam, exam_prep_ratio=0.2,
                             exceptions=[{"id": "e", "from": day(4), "to": day(4), "windows": []}]), [prep])["sessions"]
        self.assertEqual([s["id"] for s in moved if s["type"] == "exam-prep"], ["x@p3"])

    def test_a_shorter_estimate_shortens_the_session_that_stays(self):
        old = [session("a", day(3), "18:00", "19:00")]
        for minutes, end in ((60, "19:00"), (45, "18:45"), (30, "18:30"), (20, "18:30")):
            self.assertEqual(places(build(inputs([item("a", minutes)], availability=self.HOUR), old)), [("a", day(3), "18:00", end)], minutes)

    def test_reviews_wait_for_the_whole_item(self):
        data = inputs([item("a", 120)], review="light", availability=self.HOUR)
        old = [session("a", day(2), "18:00", "19:00"), session("a", day(6), "18:00", "19:00", id="a@2")]
        self.assertEqual([(s["id"], s["date"] >= day(8)) for s in build(data, old)["sessions"] if s["type"] == "review"], [("a@r1", True)])
        self.assertEqual([s for s in build(data, old[:1], records=[{"session": "z", "item": "a", "status": "partial", "minutes": 20, "date": day(-1)}])["sessions"]
                          if s["type"] == "review" and s["date"] <= day(3)], [])
        practice = build(inputs([item("a", 60, kind="practice")], review="light"), records=[
            {"session": "z", "item": "a", "status": "completed", "minutes": 60, "date": day(-1)}])["sessions"]
        self.assertEqual(practice, [], "practice is not reviewed")

    def test_a_review_goes_before_the_exam_that_follows(self):
        def reviews(exam, **extra):
            record = {"session": "z", "item": "a", "status": "completed", "minutes": 60, "date": day(-1)}
            result = build(inputs([item("a", 60)], review="light", exams=[{"id": "x", "subject": "A", "date": day(exam)}], **extra), records=[record])
            return [s["deadline"] for s in result["sessions"]]
        self.assertEqual([reviews(n) for n in (1, 2, 3, 4, 9)], [[day(4)], [day(1)], [day(2)], [day(3)], [day(4)]])
        self.assertEqual(reviews(9, horizon_days=2 + 5), [day(4)])

    def test_mandatory_work_close_to_its_date_comes_before_a_review(self):
        record = {"session": "z", "item": "r", "subject": "R", "status": "completed", "minutes": 60, "date": day(-1)}
        recent = {"session": None, "item": None, "subject": "A", "status": "completed", "minutes": 30, "date": day(-1)}
        for due, first in ((3, "practice"), (30, "review")):
            result = build(inputs([item("r", 60, subject="R"), item("a", 60, kind="practice", due=day(due))], review="spaced", availability=self.HOUR,
                                  max_daily_minutes=60, session_minutes=60), records=[record, recent])
            self.assertEqual(result["sessions"][0]["type"], first, due)

    def test_spare_time_is_used_late_or_early_when_something_waits(self):
        subjects = [{"id": "A", "name": "A", "max_daily_minutes": 30}, {"id": "B", "name": "B"}]
        p = planner(inputs([item("a", 60, due=day(5)), item("b", 60, subject="B", due=day(5))], subjects, availability=self.HOUR))
        p.rescue()
        self.assertEqual({s["item"]: s["date"] for s in p.sessions}, {"a": day(4), "b": day(3)})
        p = planner(inputs([item("a", 60, due=day(5)), item("b", 60, due=day(5), after=["a"])], availability=self.HOUR))
        p.rescue()
        self.assertEqual({s["item"]: s["date"] for s in p.sessions}, {"a": day(0), "b": day(4)})
        self.assertTrue(all(s["rescue"] for s in p.sessions))
        p = planner(inputs([item("a", 30, due=day(1))], availability={"mon": [["18:00", "18:30"]]}))
        p.rescue()
        self.assertEqual(sum(s["minutes"] for s in p.sessions), 30, "the last half hour is enough for a session of half an hour")

    def test_optional_leftovers_are_mentioned_from_one_session_on(self):
        for remaining, placed, said in ((30, 1, 1), (25, 1, 0), (25, 0, 1)):
            p = planner(inputs([item("o", 60, optional=True, due=day(2))]))
            p.tasks[0].remaining, p.tasks[0].placed = remaining, placed
            p.report_missing()
            self.assertEqual(len(p.warnings), said, (remaining, placed))

    def test_custom_content_is_neither_theory_nor_practice(self):
        p = planner(inputs([item("t", 30), item("p", 30, kind="project"), item("c", 30, kind="custom")]))
        for task in p.tasks:
            p.place(task, p.day_list[0], 30, [])
        self.assertEqual(p.mix, {"A": {"theory": 30, "practice": 30}})

    def test_days_without_time_do_not_count_in_the_advice(self):
        data = inputs([item("a", 200, due=day(4))], availability={"mon": [["18:00", "19:00"]], "wed": [["18:00", "19:00"]], "sat": [["10:00", "20:00"]]})
        advice = build(data)["conflicts"][-1]["options"][0]
        self.assertIn("about 40 min of study time per available day until " + day(3), advice)
        subjects = [{"id": s, "name": s, **({"priority": n} if n else {})} for s, n in (("A", 5), ("B", 5), ("C", None), ("D", 1))]
        crowded = build(inputs([item("a", 200, due=day(5))] + [item(s.lower(), subject=s) for s in "BCD"], subjects, availability={"mon": [["18:00", "19:00"]]}))
        self.assertIn("priority of D, C, B so", crowded["conflicts"][-1]["options"][1])


class ChoiceTests(unittest.TestCase):
    """Which subject comes first, and when the usual limits give way."""

    ONE_HOUR = {d: [["18:00", "19:00"]] for d in study_time.DAYS}

    def first(self, *items, subjects=None, n=1, **extra):
        return [p[0] for p in places(build(inputs(items, subjects, **{"availability": self.ONE_HOUR, **extra})))][:n]

    def test_the_nearest_deadline_and_then_the_priority(self):
        far, near = item("far", 60, subject="A", due=day(20)), item("near", 60, subject="B", due=day(2))
        self.assertEqual(self.first(far, near), ["near"])
        for a, b, expected in ((5, 1, "a"), (1, 5, "b"), (None, 5, "b"), (5, None, "a")):
            subjects = [{"id": s, "name": s, **({"priority": n} if n else {})} for s, n in (("A", a), ("B", b))]
            self.assertEqual(self.first(item("a", 60, due=day(10)), item("b", 60, subject="B", due=day(10)), subjects=subjects), [expected], (a, b))
        self.assertEqual(self.first(item("z", order=1), item("y", order=2), item("x"), n=3), ["z", "y", "x"], "what has no order goes last")

    def test_without_an_order_theory_goes_first_and_then_as_listed(self):
        items = [item("exercises", kind="practice"), item("zeta"), item("alpha"), item("last", order=None, kind="practice"), item("first", order=1, kind="practice")]
        self.assertEqual(self.first(*items, n=5), ["first", "zeta", "alpha", "exercises", "last"])

    def test_no_subject_waits_weeks_for_its_turn(self):
        subjects = [{"id": s, "name": s, "priority": n} for s, n in (("A", 5), ("B", 4), ("C", 2), ("D", 1))]
        items = [item("{}{}".format(s["id"], n), 90, subject=s["id"], order=n, due=day(when)) for s, when in zip(subjects, (40, 45, 70, 80)) for n in range(6)]
        result = build(inputs(items, subjects, availability={d: [["18:00", "21:00"]] for d in study_time.DAYS}))
        self.assertTrue(result["feasible"])
        for s in subjects:
            days = sorted({(date.fromisoformat(x["date"]) - MON).days for x in result["sessions"] if x["subject"] == s["id"]})
            self.assertLess(days[0], sch.MAX_IDLE_DAYS, s["id"])
            self.assertLessEqual(max(b - a for a, b in zip(days, days[1:])), sch.MAX_IDLE_DAYS + 3, (s["id"], days))

    def test_a_subject_leaves_its_days_only_when_it_is_critical(self):
        subjects = [{"id": "A", "name": "A", "days": ["thu"]}]
        self.assertEqual(places(build(inputs([item("a", 60, due=day(9))], subjects, availability=self.ONE_HOUR)))[0][1], day(3))
        self.assertEqual({p[1] for p in places(build(inputs([item("a", 180, due=day(3))], subjects, availability=self.ONE_HOUR)))}, {day(0), day(1), day(2)})

    def test_a_subject_waits_for_its_days_while_there_is_time(self):
        """Three hours until Friday and it is Monday: tight, but Thursday is not needed yet as an exception."""
        subjects = [{"id": "A", "name": "A", "days": ["thu"]}]
        found = places(build(inputs([item("a", 180, due=day(5))], subjects, availability=self.ONE_HOUR)))
        self.assertEqual([p[1] for p in found], [day(2), day(3), day(4)], "Wednesday is the first day it cannot do without")

    def test_the_balance_between_theory_and_practice(self):
        items = [item("{}{}".format(kind[0], n), kind=kind) for kind in ("theory", "practice") for n in range(6)]
        for balance, expected in ((None, "tttttt"), (0.5, "tptptp"), (0.75, "tptttp"), (0, "tppppp"), (1, "tttttt")):
            subjects = [{"id": "A", "name": "A", **({} if balance is None else {"balance": balance})}]
            self.assertEqual("".join(i[0] for i in self.first(*items, subjects=subjects, n=6)), expected, balance)

    def test_what_is_urgent_goes_before_a_subject_that_waited(self):
        """B was studied yesterday and A never, but B is due in two days, or needs half of the time until its date."""
        studied = [{"id": "l1", "session": None, "item": "b0", "subject": "B", "type": "theory", "status": "completed", "date": day(-1), "minutes": 60}]
        subjects = [{"id": s, "name": s} for s in "AB"]
        for minutes, when, expected in ((30, 2, "b"), (180, 6, "b"), (60, 12, "a")):
            data = inputs([item("a", 60), item("b", minutes, subject="B", due=day(when)), item("b0", 60, subject="B")], subjects, availability=self.ONE_HOUR)
            self.assertEqual(places(build(data, records=studied))[0][0], expected, (minutes, when))

    def test_one_sitting_a_day_unless_there_is_no_time(self):
        hours = {d: [["08:00", "20:00"]] for d in study_time.DAYS}
        calm = places(build(inputs([item("a", 180, due=day(10))], availability=hours)))
        self.assertEqual(len({p[1] for p in calm}), 3)
        urgent = places(build(inputs([item("a", 220, due=day(1))], availability=hours)))
        self.assertEqual([p[1:] for p in urgent], [(day(0), "08:00", "09:00"), (day(0), "09:10", "10:10"), (day(0), "10:40", "11:40"), (day(0), "11:50", "12:30")],
                         "a long break after two hours")

    def test_work_due_later_never_takes_the_time_of_work_due_sooner(self):
        hours = {d: [["08:00", "20:00"]] for d in study_time.DAYS}
        for minutes in range(150, 245, 10):             # due tomorrow, with 240 minutes today
            for others in range(1, 4):
                later = [item("b{}".format(n), 60, subject="B{}".format(n), due=day(10)) for n in range(others)]
                result = build(inputs([item("a", minutes, due=day(1))] + later, availability=hours))
                self.assertEqual((sum(s["minutes"] for s in result["sessions"] if s["item"] == "a"), result["conflicts"]), (minutes, []), (minutes, others))
                self.assertEqual({s["item"] for s in result["sessions"]}, {"a"} | {i["id"] for i in later})

    def test_adding_later_work_does_not_break_a_plan_that_worked(self):
        for seed in range(400, 480):
            rng = random.Random(seed)
            hours = {d: [["17:00", "{}:{}".format(rng.randint(19, 22), rng.choice(["00", "30"]))]] for d in study_time.DAYS if rng.random() < .85}
            work = lambda name, subjects, n, **extra: [item("{}{}".format(name, k), rng.choice([30, 45, 60, 90, 120, 150]),  # noqa: E731
                                                            subject=rng.choice(subjects), **{x: y() for x, y in extra.items()}) for k in range(n)]
            last = rng.randint(2, 9)
            near = work("a", "AB", rng.randint(1, 5), due=lambda: day(rng.randint(2, last)))
            far = work("f", "ABCD", rng.randint(1, 8), due=lambda: day(last + rng.randint(1, 20)))
            settings = dict(availability=hours or OPEN, horizon_days=28, max_daily_minutes=rng.choice([120, 180, 240]))
            missing = [sum(c.get("missing_minutes", 0) for c in build(inputs(items, **settings))["conflicts"] if (c.get("item") or "").startswith("a"))
                       for items in (near, near + far)]
            self.assertLessEqual(missing[1], missing[0], seed)

    def test_a_subject_goes_over_its_limit_only_for_a_deadline(self):
        subjects = [{"id": "A", "name": "A", "weekly_minutes": 60}]
        for due, total in ((day(2), 120), (None, 60)):
            result = build(inputs([item("a", 120, **({"due": due} if due else {}))], subjects, availability=self.ONE_HOUR, horizon_days=7))
            self.assertEqual(sum(s["minutes"] for s in result["sessions"]), total)
            self.assertEqual([bool(s.get("over_cap")) for s in result["sessions"]], [False, True][:total // 60])
        self.assertIn("Goes over the time limit", " ".join(build(inputs([item("a", 120, due=day(2))], subjects, availability=self.ONE_HOUR))["sessions"][1]["why"]))

    def test_the_reasons_of_a_session(self):
        data = inputs([item("a", 60, due=day(4))], [{"id": "A", "name": "Algebra"}], availability={d: [["18:00", "20:00"]] for d in study_time.DAYS}, buffer=0.15)
        why = build(data)["sessions"][0]["why"]       # 60 of the 480 minutes until day 3
        self.assertEqual(why, ["Algebra needs 12% of your free time until {} (due {}).".format(day(3), day(4)),
                               "Day budget 60 of 120 free min (pace 12% + 15% buffer)."])
        full = build(inputs([item("a", 200, due=day(1))], [{"id": "A", "name": "Algebra"}], availability=self.ONE_HOUR))["sessions"][0]["why"]
        self.assertEqual(full, ["The time until {} is tight: this uses all the free time there is (due {}).".format(day(1), day(1))])
        self.assertEqual(build(inputs([item("a", 60)], availability=self.ONE_HOUR, horizon_days=14))["sessions"][0]["deadline"], day(13))


class FeasibilityTests(unittest.TestCase):
    """"It does not fit" has to be true: an exhaustive search, written apart from the scheduler, looks for a legal plan."""

    EVENINGS = staticmethod(lambda start, end: {d: [[start, end]] for d in study_time.DAYS})

    @staticmethod
    def legal_plan_exists(work, days, longest=120, least=30, pause=10, rest=30):
        """work: [(minutes, last day, items that go first)]; days: a list of free (start, end) per day."""
        slots, tried = [(d, s, e) for d, free in enumerate(days) for s, e in free], [0]

        @functools.lru_cache(None)
        def search(k, clock, run, last, left, ended):
            if not any(left):
                return True
            tried[0] += 1
            if tried[0] > 20000 or k == len(slots):
                return False
            day_n, s, e = slots[k]
            if any(minutes and work[i][1] < day_n for i, minutes in enumerate(left)):
                return False
            clock = max(clock, s)
            for begin in {clock} | ({max(clock, last + rest)} if last is not None else set()):
                base = 0 if last is None or begin - last >= rest else run
                for i, minutes in enumerate(left):
                    if not minutes or any(left[p] or ended[p] > (day_n, begin) for p in work[i][2]):
                        continue
                    top = min(minutes, longest - base, e - begin)
                    for length in sorted({top, *range(least, top + 1, 15)}, reverse=True):
                        if least <= length <= top and not 0 < minutes - length < least:
                            after = left[:i] + (minutes - length,) + left[i + 1:]
                            ends = ended[:i] + ((day_n, begin + length),) + ended[i + 1:]
                            if search(k, begin + length + pause, base + length, begin + length, after, ends):
                                return True
            same_day = k + 1 < len(slots) and slots[k + 1][0] == day_n
            return search(k + 1, 0, run if same_day else 0, last if same_day else None, left, ended)
        return search(0, 0, 0, None, tuple(w[0] for w in work), tuple((-1, 0) for _ in work))

    def random_week(self, seed):
        rng = random.Random(seed)
        length, last = rng.choice((60, 75, 90, 105, 120, 150)), rng.randint(2, 5)
        hours, days, items, work = {}, [], [], []
        for n in range(7):
            free = [] if rng.random() < 0.15 else [(1080, 1080 + length + rng.choice((0, 0, 15, 30)))]
            if free and rng.random() < 0.2:
                free.insert(0, (540, rng.choice((600, 630))))
            days.append(free)
            hours[study_time.weekday(MON + timedelta(days=n))] = [[study_time.to_hhmm(s), study_time.to_hhmm(e)] for s, e in free]
        for k in range(rng.randint(1, 3)):
            minutes, due = rng.choice((30, 45, 60, 90, 120, 150, 180, 240)), rng.randint(1, last)
            first = (k - 1,) if k and rng.random() < 0.3 else ()
            items.append(item("i{}".format(k), minutes, due=day(due), subject=rng.choice("AB"), after=["i{}".format(p) for p in first]))
            work.append((minutes, due, first))
        return inputs(items, availability=hours, horizon_days=14), work, days

    def test_a_reported_conflict_is_almost_always_real(self):
        conflicts, false = 0, []
        for seed in range(400):
            data, work, days = self.random_week(seed)
            if not build(data)["feasible"]:
                conflicts += 1
                if self.legal_plan_exists(work, days):
                    false.append(seed)
        self.assertGreater(conflicts, 100)
        # what is left are puzzles in which nearly every free minute has to be used; one item alone is never one
        self.assertLessEqual(len(false), conflicts * 0.04, false)
        self.assertEqual([s for s in false if len(self.random_week(s)[1]) == 1], [])

    def test_ninety_minutes_fit_in_ninety_minutes(self):
        for minutes in (75, 90, 105, 120):
            with self.subTest(minutes):
                result = build(inputs([item("a", minutes, due=day(1))], availability=self.EVENINGS("18:00", study_time.to_hhmm(1080 + minutes))))
                self.assertEqual((result["conflicts"], places(result)), ([], [("a", day(0), "18:00", study_time.to_hhmm(1080 + minutes))]))

    def test_an_assignment_that_fills_every_evening(self):
        result = build(inputs([item("a", 180, due=day(2))], availability=self.EVENINGS("18:00", "19:30")))
        self.assertEqual((result["conflicts"], sum(s["minutes"] for s in result["sessions"])), ([], 180))

    def test_the_margin_gives_way_before_the_work(self):
        hour = self.EVENINGS("18:00", "19:00")
        result = build(inputs([item("a", 180, due=day(2)), item("b", 60, subject="B", due=day(9))], availability=hour))
        self.assertEqual(result["conflicts"], [])
        self.assertEqual([p[1] for p in places(result) if p[0] == "a"], [day(0), day(1), day(2)])
        self.assertLessEqual(places(result)[-1][1], day(8), "what fits keeps its margin")
        exam = build(inputs([item("a", 240)], availability=hour, exams=[{"id": "x", "subject": "A", "date": day(3)}]))
        self.assertEqual({p[1] for p in places(exam)}, {day(0), day(1), day(2)}, "nothing on the day of the exam")
        self.assertEqual(exam["conflicts"][0]["missing_minutes"], 60)

    def test_new_urgent_work_moves_what_can_wait(self):
        hour = self.EVENINGS("18:00", "19:00")
        old = build(inputs([item("later", 240, subject="B", due=day(12))], availability=hour))["sessions"]
        data = inputs([item("later", 240, subject="B", due=day(12)), item("now", 120, due=day(2))], availability=hour)
        result = build(data, previous=old)
        self.assertEqual(result["conflicts"], [])
        self.assertEqual([p[1] for p in places(result) if p[0] == "now"], [day(0), day(1)])
        self.assertEqual(places(build(data, previous=result["sessions"])), places(result), "and the plan is settled")
        for s in old:
            s["locked"] = True
        self.assertFalse(build(data, previous=old)["feasible"], "what the user locked does not move")

    def test_a_deadline_reaches_what_it_waits_for(self):
        data = inputs([item("a"), item("b", 300, after=["a"]), item("c", 60, after=["b"], due=day(4)), item("free", 60, subject="B")],
                      availability=self.EVENINGS("08:00", "22:00"))
        result = build(data)
        self.assertEqual(result["conflicts"], [])
        ends = {name: max(p[1:] for p in places(result) if p[0] == name) for name in "abc"}
        self.assertTrue(ends["a"] < ends["b"] < ends["c"], ends)
        self.assertLessEqual(ends["c"][0], day(3), "with its margin")
        self.assertIn("c waits for it", " ".join(s["deadline_why"] if "deadline_why" in s else " ".join(s["why"])
                                                 for s in result["sessions"] if s["item"] == "b"))
        optional = build(inputs([item("a", optional=True), item("b", after=["a"], due=day(3))]))
        self.assertEqual([(s["item"], s["optional"]) for s in optional["sessions"]], [("a", False), ("b", False)])

    def test_a_large_piece_of_work_is_not_left_for_the_end(self):
        for minutes, due in ((900, 10), (480, 6), (600, 14)):
            with self.subTest(minutes):
                per_day = {}
                for _, when, start, end in places(build(inputs([item("p", minutes, kind="project", due=day(due))],
                                                               availability=self.EVENINGS("16:00", "21:00")))):
                    per_day[when] = per_day.get(when, 0) + study_time.to_minutes(end) - study_time.to_minutes(start)
                self.assertEqual(sum(per_day.values()), minutes)
                self.assertLessEqual(max(per_day.values()), 1.6 * max(60, minutes / due), per_day)

    def test_study_outside_the_plan_counts_for_the_day(self):
        data = inputs([item("a", 600, due=day(9))], max_daily_minutes=120, availability=self.EVENINGS("08:00", "22:00"))
        for studied, today in ((0, True), (60, True), (120, False)):
            records = [{"id": "r", "subject": "B", "date": day(0), "status": "completed", "minutes": studied, "type": "theory"}] if studied else []
            result = build(data, records=records)
            minutes = sum(s["minutes"] for s in result["sessions"] if s["date"] == day(0))
            self.assertLessEqual(minutes + studied, 120)
            self.assertEqual(minutes > 0, today)

    def test_what_is_cancelled_today_is_not_offered_again_today(self):
        for due, expected in ((None, day(1)), (day(5), day(1)), (day(1), day(1)), (day(0), day(0))):
            with self.subTest(due):
                data = inputs([item("a", 60, **({"due": due} if due else {}))])
                old = build(data)["sessions"]
                self.assertEqual(old[0]["date"], day(0))
                record = {"id": "r", "session": old[0]["id"], "item": "a", "subject": "A", "date": day(0), "status": "cancelled"}
                again = build(data, records=[record], previous=old)
                self.assertEqual((again["sessions"][0]["date"], again["conflicts"]), (expected, []), "only what is due today stays today")



class OrderTests(unittest.TestCase):
    def test_a_repair_that_leaves_work_against_its_order_says_it(self):
        closed = [{"id": "x", "from": day(0), "to": day(0), "windows": []}]  # p1 was for today, and today cannot be
        def plan(one=(), two=()):
            return inputs([item("p1", kind="practice", order=1, **dict(one)), item("p2", kind="practice", order=2, **dict(two))], exceptions=closed)
        previous = [session("p1", day(0), "08:00", "09:00", type="practice"), session("p2", day(1), "08:00", "09:00", type="practice")]
        result = build(plan(), previous)
        self.assertEqual([p[0] for p in places(result)], ["p2", "p1"], "what can stay stays")
        self.assertEqual(len(result["warnings"]), 1)
        self.assertIn("p1 starts on 2027-03-03, after p2 (2027-03-02), against their order", result["warnings"][0])
        self.assertEqual(build(plan(), result["sessions"])["warnings"], [], "it was already so, and it was said")
        self.assertEqual(build(plan(), previous, mode="full")["warnings"], [])
        for one, two in (({"start": day(5)}, {}), ({}, {"due": day(3)})):  # p1 cannot be earlier, or p2 is due before it
            told = build(plan(one, two), previous)
            self.assertEqual([p[0] for p in places(told)], ["p2", "p1"], (one, two))
            self.assertEqual(told["warnings"], [], (one, two))


if __name__ == "__main__":
    unittest.main()
