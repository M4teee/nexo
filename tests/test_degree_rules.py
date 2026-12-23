"""The rules of the degree roadmap without a vault: plan format, requirements, evaluation and recording.

The evaluation is compared with a second, deliberately naive implementation written from docs/degree.md, on random
plans and histories: a mistake has to be made twice, in two different ways, to go unnoticed.
"""

import copy
import json
import random
import unittest
from datetime import date

from nexo import degree, degree_editor
from nexo.degree_plan import (clean_date, clean_grade, clean_number, describe_requirement, normalize_plan,
                              normalize_requirement, plan_from_table, plan_summary, starts_in)
from nexo.degree_record import (check_event, clean_event, describe_missing, empty_progress, evaluate, normalize_progress,
                                resolve_subject, unlock_map)
from nexo.errors import ValidationError


def subject(sid, year=1, enroll=None, final=None, **extra):
    return {"id": sid, "name": "Subject " + sid, "year": year, "credits": 6, "promotion": True, "final_exam": True,
            "free_exam": True, "requires": {"enroll": enroll, "final": final}, **extra}


def document(subjects, **extra):
    return {"schema": 1, "id": "p1", "degree": "Bachelor of Testing", "institution": "Example University", "version": "2024",
            "sources": [{"title": "synthetic"}], "subjects": subjects, **extra}


def good(doc):
    plan, errors, _ = normalize_plan(doc)
    assert not errors, errors
    return plan


def event(n, sid, kind, outcome, **extra):
    raw = {"id": "e{:04d}".format(n), "subject": sid, "plan": "p1", "kind": kind, "outcome": outcome, "revisions": [], **extra}
    errors = []
    clean = clean_event(raw, errors)
    assert not errors, errors
    return dict(clean, recorded="2026-01-01", revisions=[])


def record(*events, **extra):
    return dict(empty_progress(), active_plan="p1", events=list(events), **extra)


class PlanFormatTests(unittest.TestCase):
    FULL = document(
        [subject("A", 0, code="75.01", term=1, hours=96, source="page 3", notes="Two\nlines"),
         subject("B", 2, enroll={"all": [{"subject": "A", "level": "course", "note": "see page 4"}, {"credits": 6}]},
                 final={"any": [{"subject": "A", "level": "passed"}, {"count": 1, "level": "passed", "from": ["A"]}]}),
         subject("X", None, kind="elective", group="g", promotion=None, final_exam=False, free_exam=None,
                 enroll={"all": [{"year": 0, "level": "passed"}, {"condition": "lang"}]})],
        status="confirmed", duration_years=5, credit_unit="points", terms_per_year=2, course_valid_months=30, supersedes="p0",
        notes="Read\ntwice", confirmed="2026-01-02", imported="2026-01-01",
        sources=[{"title": "Plan", "url": "https://example.edu/plan", "path": "Sources/plan.pdf", "pages": "1-4", "note": "scan",
                  "retrieved": "2026-01-01"}],
        groups=[{"id": "g", "name": "Electives", "min_subjects": 1, "min_credits": 4.5, "source": "page 9"}],
        conditions=[{"id": "lang", "text": "Language test", "source": "page 10"}],
        rules=[{"text": "At most three finals", "source": "page 11"}],
        review=[{"kind": "ambiguity", "subject": "B", "text": "Is A enough?"}])

    def test_a_complete_plan_is_kept_field_by_field(self):
        """Reading and writing a plan again changes nothing, so no field is lost on the way."""
        plan = good(self.FULL)
        self.assertEqual(normalize_plan(json.loads(json.dumps(plan)))[0], plan)
        for key, value in self.FULL.items():
            if key != "subjects":
                self.assertEqual(plan[key], value, key)
        for given, kept in zip(self.FULL["subjects"], plan["subjects"]):
            for key, value in given.items():
                self.assertEqual(kept[key], value, given["id"] + "." + key)

    def test_the_defaults_of_a_short_plan(self):
        plan = good(document([{"id": "A", "name": "Algebra"}]))
        self.assertEqual((plan["status"], plan["credit_unit"], plan["subjects"][0]["kind"]), ("draft", "credits", "mandatory"))
        for key in ("duration_years", "terms_per_year", "course_valid_months", "confirmed", "imported"):
            self.assertIsNone(plan[key], key)
        self.assertEqual({k: v for k, v in plan["subjects"][0].items() if v}, {"id": "A", "name": "Algebra", "kind": "mandatory",
                                                                              "requires": {"enroll": None, "final": None}})

    def test_the_limits_of_every_number(self):
        def errors(**fields):
            return normalize_plan(document([subject("A")], **fields))[1]
        for field, low, high in (("duration_years", 1, 15), ("terms_per_year", 1, 6), ("course_valid_months", 1, 240)):
            for value, ok in ((low, True), (high, True), (low - 1, False), (high + 1, False), (1.5, False), (True, False), ("2", False)):
                self.assertEqual(errors(**{field: value}) == [], ok, (field, value))
        for field, low, high in (("year", 0, 15), ("term", 1, 6)):
            for value, ok in ((low, True), (high, True), (low - 1, False), (high + 1, False), ("1", False)):
                found = normalize_plan(document([dict(subject("A"), **{field: value})]))[1]
                self.assertEqual(found == [], ok, (field, value))
        for field in ("credits", "hours"):
            for value, ok in ((0, True), (4.5, True), (-1, False), (float("inf"), False), (True, False), ("6", False)):
                self.assertEqual(normalize_plan(document([dict(subject("A"), **{field: value})]))[1] == [], ok, (field, value))

    def test_what_is_wrong_is_said_and_where(self):
        cases = (
            ({"status": "final"}, "status must be draft or confirmed"),
            ({"id": "Not Valid"}, "id must be lowercase"),
            ({"schema": 2}, "unsupported plan schema 2"),
            ({"degree": ""}, "degree is required"),
            ({"version": 2024}, "version must be text"),
            ({"institution": "Two\nlines"}, "institution must be one line"),
            ({"confirmed": "2026-02-30"}, "confirmed is not a real date"),
            ({"confirmed": 20260101}, "confirmed must be a date"),
            ({"sources": ["a book"]}, "sources[0] must be an object"),
            ({"sources": [{"pages": "3"}]}, "sources[0] needs a title, url or path"),
            ({"groups": [{"name": "no id"}]}, "groups[0] needs an id"),
            ({"groups": [{"id": "g", "name": "G"}, {"id": "g", "name": "H"}]}, "duplicate group id g"),
            ({"groups": [{"id": "g", "name": "G", "min_subjects": -1}]}, "g.min_subjects must be a non-negative integer"),
            ({"groups": [{"id": "g"}]}, "g.name is required"),
            ({"conditions": [{"id": "c"}]}, "c.text is required"),
            ({"rules": [3]}, "rules[0] must be text or an object"),
            ({"review": [{"kind": "doubt", "text": "?"}]}, "review[0] needs kind"),
            ({"subjects": []}, "subjects must be a non-empty list"),
            ({"subjects": ["A"]}, "subjects[0] must be an object"),
            ({"subjects": [{"id": "not valid", "name": "A"}]}, "subjects[0]: id must be"),
            ({"subjects": [subject("A", kind="core")]}, "subject A: kind must be one of"),
            ({"subjects": [subject("A", group="g")]}, "subject A: unknown group g"),
            ({"subjects": [subject("A", promotion="yes")]}, "subject A.promotion must be true, false or null"),
            ({"subjects": [subject("A", requires=["B"])]}, "subject A: requires is"),
            ({"subjects": [subject("A", requires={"enrol": None})]}, "subject A: requires is"),
            ({"subjects": [subject("A", enroll={"condition": "lang"})]}, "unknown condition lang"),
            ({"subjects": [subject("A", 2, enroll={"year": 1})]}, "no mandatory subject in year 1"),
        )
        for change, expected in cases:
            errors = normalize_plan({**document([subject("A")]), **change})[1]
            self.assertTrue(any(expected in e for e in errors), (change, errors))

    def test_what_looks_odd_is_a_warning_only_when_it_is(self):
        def warnings(subjects, **extra):
            plan, errors, found = normalize_plan(document(subjects, **extra))
            self.assertEqual(errors, [])
            return found
        self.assertEqual(warnings([subject("A"), subject("B", 2, enroll={"subject": "A"})], duration_years=2), [])
        for subjects, extra, expected in (
                ([subject("A", colour="red")], {}, "subject A: unknown field 'colour'"),
                ([subject("A")], {"colour": "red"}, "unknown plan field 'colour'"),
                ([subject("A")], {"institution": ""}, "institution is missing"),
                ([subject("A")], {"version": ""}, "curriculum version"),
                ([subject("A")], {"sources": []}, "no source"),
                ([subject("A", None)], {}, "mandatory subject without an official year"),
                ([subject("A", 3)], {"duration_years": 2}, "year 3 is beyond the plan's 2 years"),
                ([subject("A", 2), subject("B", 1, enroll={"subject": "A"})], {}, "requires A from a later year (2)"),
                ([subject("A", final_exam=False, promotion=False), subject("B", final_exam=False, promotion=False, final={"subject": "A"})],
                 {}, "has no final exam but lists final requirements"),
                ([subject("A", final_exam=False)], {}, "promotion is meaningless"),
                ([subject("A"), subject("B", promotion=None)], {}, "promotion unknown for 1 subjects: B")):
            found = warnings(subjects, **extra)
            self.assertEqual(len(found), 1, found)
            self.assertIn(expected, found[0])
        self.assertEqual(warnings([subject("A", None, kind="elective")]), [])

    def test_the_summary_counts(self):
        summary = plan_summary(good(self.FULL))
        self.assertEqual({k: summary[k] for k in ("subjects", "mandatory", "years", "requirements", "credits", "open_review")},
                         {"subjects": 3, "mandatory": 2, "years": {"0": 1, "2": 1, "none": 1}, "requirements": 3, "credits": 12,
                          "open_review": 1})


class RequirementTests(unittest.TestCase):
    def test_every_requirement_in_words(self):
        names = {"A": "Algebra", "condition:lang": "Language test"}
        for req, text in (
                (None, "none"),
                ({"subject": "A", "level": "course"}, "Algebra course approved"),
                ({"subject": "B", "level": "passed"}, "B passed"),
                ({"credits": 40}, "40 credits"),
                ({"count": 2, "level": "course"}, "2 subjects with course approved"),
                ({"count": 1, "level": "passed", "from": ["A", "B"]}, "1 of Algebra, B passed"),
                ({"year": 1, "level": "passed"}, "every mandatory subject of year 1 passed"),
                ({"year": 1, "level": "course"}, "every mandatory subject of year 1 with course approved"),
                ({"condition": "lang"}, "condition: Language test"),
                ({"any": [{"credits": 4}, {"all": [{"subject": "A", "level": "passed"}, {"credits": 9}]}]},
                 "4 credits or (Algebra passed and 9 credits)")):
            self.assertEqual(describe_requirement(req, names), text)

    def test_malformed_requirements_are_refused_one_by_one(self):
        for raw in ("A", 3, {"subject": 3}, {"subject": "A", "level": "enrolled"}, {"subject": "A", "grade": 4},
                    {"credits": 0}, {"credits": "9"}, {"credits": 9, "level": "passed"}, {"count": 0}, {"count": 1.5},
                    {"count": 1, "level": "x"}, {"count": 1, "from": []}, {"count": 1, "from": "A"}, {"count": 1, "from": [1]},
                    {"count": 1, "of": ["A"]}, {"year": "1"}, {"year": -1}, {"year": 1, "level": "x"}, {"year": 1, "term": 1},
                    {"condition": 1}, {"condition": "c", "level": "passed"}, {"all": "A"}, {"any": [], "all": []}, {"other": 1}):
            errors = []
            self.assertIsNone(normalize_requirement(raw, "here", errors), raw)
            self.assertEqual(len(errors), 1, raw)
            self.assertTrue(errors[0].startswith("here: "), errors)

    def test_equivalent_forms_become_one(self):
        def normal(raw):
            errors = []
            out = normalize_requirement(raw, "here", errors)
            self.assertEqual(errors, [])
            return out
        a = {"subject": "A", "level": "passed"}
        self.assertEqual(normal([{"subject": " A "}]), a)
        self.assertEqual(normal({"any": [a, None, []]}), a)
        self.assertIsNone(normal([]))
        self.assertEqual(normal({"count": 1, "from": ["A", "A ", "B"]}), {"count": 1, "level": "passed", "from": ["A", "B"]})
        self.assertEqual(normal({"year": 0}), {"year": 0, "level": "passed"})
        deep = a
        for _ in range(12):
            deep = {"all": [deep, {"credits": 1}]}
        self.assertEqual(normal(deep), deep)
        errors = []
        normalize_requirement([deep, a], "here", errors)
        self.assertIn("nested more than 12 levels", errors[0])


class TableTests(unittest.TestCase):
    def test_the_separator_that_appears_most_wins(self):
        rows = [["id", "name", "year", "credits", "enroll_course", "notes"],
                ["A", "Algebra", "1", "6", "", "one, two; three"],
                ["B", "Analysis", "2", "4.5", "A", ""]]
        for sep in "\t;,":
            text = "\n".join(sep.join('"{}"'.format(cell) if sep in cell else cell for cell in row) for row in rows)
            plan = plan_from_table(text, {"id": "p1", "degree": "D"})
            self.assertEqual([s["id"] for s in plan["subjects"]], ["A", "B"], repr(sep))
            self.assertEqual(plan["subjects"][0], {"id": "A", "name": "Algebra", "year": 1, "credits": 6, "notes": "one, two; three"})
            self.assertEqual(plan["subjects"][1], {"id": "B", "name": "Analysis", "year": 2, "credits": 4.5,
                                                   "requires": {"enroll": [{"subject": "A", "level": "course"}]}})
            self.assertNotIn("review", plan)

    def test_yes_no_and_unknown(self):
        cells = {"yes": True, "SÍ": True, "x": True, "1": True, "no": False, "FALSE": False, "0": False, "?": None}
        text = "id,name,promotion\n" + "\n".join("S{},n,{}".format(i, value) for i, value in enumerate(cells))
        self.assertEqual([s["promotion"] for s in plan_from_table(text, {})["subjects"]], list(cells.values()))
        for text, message in (("", "empty"), ("name,year\nA,1", "'id' column"), ("id,name,credits\nA,a,six", "column 'credits': 'six' is not a number")):
            with self.assertRaisesRegex(ValidationError, message):
                plan_from_table(text, {})


# ---------------------------------------------------------------- a second implementation of the evaluation

def model(plan, progress):
    """What docs/degree.md says, as directly as possible. Events have no period or date: the list is the order."""
    result = {}
    by_id = {s["id"]: s for s in plan["subjects"]}
    for sid, sub in by_id.items():
        approved = done = attending = final_failed = False
        failed = None          # the last course outcome that closed an attempt without approving it
        grade = None
        rank = 0
        for ev in progress["events"]:
            if ev["subject"] != sid or ev.get("void"):
                continue
            what = (ev["kind"], ev["outcome"])
            if what == ("course", "in-progress"):
                attending = True
            elif ev["kind"] == "course":
                attending = False
            if what == ("course", "expired"):
                approved, failed, final_failed = False, "expired", False
                rank, grade = (0, None) if rank <= 1 else (rank, grade)
            if what == ("final", "failed"):
                final_failed = True
            if what == ("course", "failed"):
                failed = "failed"
            if what in (("course", "passed"), ("course", "promoted"), ("equivalence", "course"), ("equivalence", "passed")):
                approved = True
            for value, how in ((4, ("final", "passed")), (3, ("course", "promoted")), (2, ("equivalence", "passed"))):
                if what == how:
                    done = True
                    if value >= rank:
                        rank, grade = value, ev["grade"]
            if what == ("course", "passed") and sub["final_exam"] is False and rank <= 1:
                rank, grade = 1, ev["grade"]
            if what == ("equivalence", "course") and sub["final_exam"] is False and rank < 1:
                rank, grade = .5, ev["grade"]
        if sub["final_exam"] is False and approved_by_course(progress, sid):
            done = True
        elif rank in (.5, 1):
            grade = None
        result[sid] = {"passed": done, "approved": approved or done, "attending": attending and not (approved or done),
                       "failed": failed, "grade": grade if done else None, "final_failed": final_failed}

    def holds(req, owner):
        if req is None:
            return True
        if "all" in req:
            return all(holds(r, owner) for r in req["all"])
        if "any" in req:
            return any(holds(r, owner) for r in req["any"])
        key = "approved" if req.get("level") == "course" else "passed"
        if "subject" in req:
            return result[req["subject"]][key]
        if "count" in req:
            return sum(result[s][key] for s in req.get("from", [x for x in by_id if x != owner])) >= req["count"]
        if "year" in req:
            return all(result[s][key] for s in by_id if by_id[s]["year"] == req["year"] and by_id[s]["kind"] == "mandatory")
        if "credits" in req:
            return sum(by_id[s]["credits"] for s in by_id if result[s]["passed"]) >= req["credits"]
        return progress["conditions"].get(req["condition"], {}).get("met", False)

    for sid, sub in by_id.items():
        item = result[sid]
        item["enroll"], item["final"] = (holds(sub["requires"][k], sid) for k in ("enroll", "final"))
        item["state"] = ("passed" if item["passed"] else "in-progress" if item["attending"] else
                         "course-approved" if item["approved"] else "failed" if item["failed"] else
                         "available" if item["enroll"] else "locked")
    return result


def approved_by_course(progress, sid):
    valid = False
    for ev in progress["events"]:
        if ev["subject"] == sid and not ev.get("void") and (ev["kind"] == "course" or ev["outcome"] == "course"):
            valid = True if ev["outcome"] in ("passed", "course") else False if ev["outcome"] == "expired" else valid
    return valid


class ModelTests(unittest.TestCase):
    OUTCOMES = [("course", o) for o in ("in-progress", "passed", "passed", "promoted", "failed", "withdrawn", "expired")] + [
        ("final", o) for o in ("passed", "failed", "absent")] + [("equivalence", o) for o in ("passed", "course")]

    def requirement(self, rng, ids, depth=0):
        level = rng.choice(("course", "passed"))
        kind = rng.choice(["none", "subject", "subject", "credits", "count", "pool", "year", "condition"] + ["all", "any"] * (depth < 2))
        if kind in ("all", "any"):
            items = [r for r in (self.requirement(rng, ids, depth + 1) for _ in range(rng.randint(2, 3))) if r]
            return {kind: items} if len(items) > 1 else None
        if kind == "none" or (not ids and kind in ("subject", "count", "pool", "year")):
            return None
        return {"subject": lambda: {"subject": rng.choice(ids), "level": level},
                "credits": lambda: {"credits": rng.randint(1, 3) * 3},
                "count": lambda: {"count": 1, "level": level},
                "pool": lambda: {"count": rng.randint(1, len(ids)), "level": level, "from": rng.sample(ids, len(ids))},
                "year": lambda: {"year": 1, "level": level},
                "condition": lambda: {"condition": "lang"}}[kind]()

    def case(self, rng):
        ids, subjects = [], []
        for n in range(rng.randint(2, 6)):
            sid = "S{}".format(n)
            subjects.append(subject(sid, 1 if n < 2 else 2, credits=rng.choice((3, 6)), final_exam=rng.choice((True, True, None, False)),
                                    free_exam=rng.choice((True, False, None)), kind="mandatory" if n < 2 else rng.choice(("mandatory", "elective")),
                                    enroll=self.requirement(rng, ids) if n >= 2 else None, final=self.requirement(rng, ids) if n >= 2 else None))
            ids.append(sid)
        plan, errors, _ = normalize_plan(document(subjects, conditions=[{"id": "lang", "text": "Language"}]))
        events = []
        for n in range(rng.randint(0, 14)):
            kind, outcome = rng.choice(self.OUTCOMES)
            events.append(event(n + 1, rng.choice(ids), kind, outcome, grade=rng.choice((None, 2, 4, 7, 9.5))))
            if rng.random() < .1:
                events[-1]["void"] = {"reason": "typed twice", "date": None}
        return plan, errors, record(*events, conditions={"lang": {"met": rng.random() < .5, "date": None, "note": ""}})

    def test_the_evaluation_agrees_with_a_naive_one(self):
        rng, seen, used = random.Random(11), set(), 0
        while used < 1500:
            plan, errors, progress = self.case(rng)
            if errors:                 # a random requirement nobody could ever meet
                continue
            used += 1
            expected, got = model(plan, progress), evaluate(plan, progress)
            for sid, want in expected.items():
                item, sub = got["subjects"][sid], next(s for s in plan["subjects"] if s["id"] == sid)
                have = {"passed": item["academic"]["passed"], "approved": item["academic"]["course_approved"], "state": item["state"],
                        "enroll": item["enroll"]["ok"], "final": item["final"]["ok"], "grade": item["academic"]["grade"]}
                self.assertEqual(have, {k: want[k] for k in have}, (sid, plan["subjects"], progress["events"]))
                self.assertEqual(bool(item["enroll"]["missing"]), not want["enroll"])
                self.assertEqual(item["failed_retry"], want["state"] == "failed" or (
                    want["approved"] and not want["passed"] and sub["final_exam"] is not False and want["final_failed"]))
                self.assertEqual(item["enroll"]["open"], want["enroll"] and not want["approved"] and not want["attending"])
                needs_final = want["approved"] and not want["passed"] and sub["final_exam"] is not False
                self.assertEqual((item["final"]["needed"], item["final"]["open"]), (needs_final, needs_final and want["final"]))
                self.assertEqual(item["final"]["free_open"], sub["free_exam"] is True and sub["final_exam"] is not False
                                 and not want["approved"] and want["enroll"] and want["final"])
                self.assertEqual("pass the final exam" in item["remaining"], not want["passed"] and sub["final_exam"] is not False)
                self.assertEqual(any(step.startswith("pass the course") for step in item["remaining"]), not want["approved"])
                self.assertEqual("meet the final-exam requirements" in item["remaining"], not want["passed"] and not want["final"])
                seen.add(want["state"])
            summary, passed = got["summary"], {s for s in expected if expected[s]["passed"]}
            credits = {s["id"]: s["credits"] for s in plan["subjects"]}
            self.assertEqual(summary["credits"], sum(credits[s] for s in passed))
            self.assertEqual(summary["enroll_open"], sorted(s for s in expected if got["subjects"][s]["enroll"]["open"]))
            self.assertEqual(sum(summary["states"].values()), len(expected))
            mandatory = {s["id"] for s in plan["subjects"] if s["kind"] == "mandatory"}
            self.assertEqual(summary["mandatory_passed"], len(mandatory & passed))
            self.assertEqual(summary["complete"], mandatory <= passed and progress["conditions"]["lang"]["met"])
            grades = [expected[s]["grade"] for s in passed if expected[s]["grade"] is not None]
            self.assertEqual(summary["average"]["passed"], round(sum(grades) / len(grades), 2) if grades else None)
            grades += [e["grade"] for e in progress["events"]
                       if (e["kind"], e["outcome"]) == ("final", "failed") and e["grade"] is not None and not e.get("void")]
            self.assertEqual(summary["average"]["with_failed_finals"], round(sum(grades) / len(grades), 2) if grades else None)
            for year, box in summary["years"].items():
                members = {s["id"] for s in plan["subjects"] if str(s["year"]) == year}
                self.assertEqual(box, {"total": len(members), "passed": len(members & passed)})
            self.assertEqual(got["resolved"], {e["id"]: e["subject"] for e in progress["events"]})
        self.assertEqual(len(seen), 6)

    def test_the_order_of_dates_or_periods_counts_and_not_the_order_of_loading(self):
        rng, used = random.Random(23), 0
        while used < 400:
            plan, errors, progress = self.case(rng)
            if errors:
                continue
            used += 1
            in_order = progress["events"]
            for n, ev in enumerate(in_order):
                if used % 2:
                    ev["date"] = date(2024, 1 + n % 12, 1 + n).isoformat() if n < 12 else date(2025, 1, 1 + n).isoformat()
                else:
                    ev["period"] = "2024-{}".format(n + 1)      # 2024-10 comes after 2024-9
            loaded = [dict(ev, id="e{:04d}".format(i + 1)) for i, ev in enumerate(rng.sample(in_order, len(in_order)))]
            want = model(plan, progress)
            got = evaluate(plan, dict(progress, events=loaded))["subjects"]
            for sid in want:
                self.assertEqual((got[sid]["state"], got[sid]["academic"]["grade"]), (want[sid]["state"], want[sid]["grade"]), (sid, loaded))

    def test_a_date_decides_only_when_the_periods_do_not(self):
        plan = good(document([subject("A")]))
        failed, passed = ("course", "failed"), ("course", "passed")
        for first, second, state in (
                (dict(period="2025-1", date="2025-12-01"), dict(period="2025-2", date="2025-07-01"), "failed"),
                (dict(period="2025-1", date="2025-07-01"), dict(period="2025-1", date="2025-03-01"), "course-approved"),
                # one with only a period and the other only with a date: their years decide, then the order of recording
                (dict(period="2025-1"), dict(date="2024-01-01"), "course-approved"), (dict(date="2025-01-01"), dict(period="2024-1"), "course-approved"),
                (dict(period="2025-1"), dict(date="2025-01-01"), "failed"), (dict(date="2025-01-01"), dict(period="2026-1"), "failed"),
                (dict(period="2025-1"), dict(period="2025-1"), "failed"), (dict(date="2025-01-01"), dict(date="2025-01-01"), "failed")):
            history = record(event(1, "A", *passed, **first), event(2, "A", "course", "expired", **second), event(3, "B", *failed))
            self.assertEqual(evaluate(plan, history)["subjects"]["A"]["state"], state, (first, second))

    def test_unlocks_are_the_requirements_read_backwards(self):
        rng = random.Random(5)
        for _ in range(100):
            plan, _, _ = self.case(rng)
            text = {s["id"]: {k: json.dumps(s["requires"][k]) for k in ("enroll", "final")} for s in plan["subjects"]}
            for sid, items in unlock_map(plan).items():
                self.assertEqual({(i["id"], i["for"]) for i in items},
                                 {(o, k) for o in text for k in text[o] if '"{}"'.format(sid) in text[o][k]})


class RecordingTests(unittest.TestCase):
    """What a new record is refused for, from every previous situation of the subject."""

    BEFORE = {
        "nothing": [], "attending": [("course", "in-progress")], "approved": [("course", "passed")],
        "failed": [("course", "failed")], "promoted": [("course", "promoted")],
        "passed": [("course", "passed"), ("final", "passed")], "expired": [("course", "passed"), ("course", "expired")],
        "equivalent": [("equivalence", "passed")]}
    REFUSED = {
        ("course", "in-progress"): {"attending", "approved", "promoted", "passed", "equivalent"},
        ("course", "passed"): {"approved", "promoted", "passed", "equivalent"},
        ("course", "promoted"): {"approved", "promoted", "passed", "equivalent"},
        ("course", "failed"): {"approved", "promoted", "passed", "equivalent"},
        ("course", "expired"): {"nothing", "attending", "failed", "expired", "promoted", "passed", "equivalent"},
        ("final", "passed"): {"nothing", "attending", "failed", "expired", "promoted", "passed", "equivalent"},
        ("final", "failed"): {"nothing", "attending", "failed", "expired", "promoted"},
        ("equivalence", "passed"): {"promoted", "passed", "equivalent"}}

    def check(self, before, kind, outcome, sub=None, **extra):
        plan = good(document([sub or subject("A")]))
        history = [event(n + 1, "A", *what, grade=7) for n, what in enumerate(before)]
        return check_event(plan, record(*history), event(90, "A", kind, outcome, **extra))

    def test_every_situation(self):
        for (kind, outcome), refused in self.REFUSED.items():
            for name, before in self.BEFORE.items():
                errors, _ = self.check(before, kind, outcome, grade=7, source="record")
                self.assertEqual(bool(errors), name in refused, (name, kind, outcome, errors))

    def test_what_the_plan_forbids_or_does_not_say(self):
        no, unknown = "refused", "warned"
        for field, value, kind, outcome, extra, expected in (
                ("promotion", False, "course", "promoted", {}, no), ("promotion", None, "course", "promoted", {}, None),
                ("promotion", False, "course", "passed", {}, None),
                ("free_exam", False, "final", "passed", {"free": True}, no), ("free_exam", None, "final", "passed", {"free": True}, unknown),
                ("free_exam", True, "final", "passed", {"free": True}, None)):
            errors, warnings = self.check([], kind, outcome, subject("A", **{field: value}), grade=7, **extra)
            self.assertEqual(no if errors else unknown if warnings else None, expected, (field, value, errors, warnings))
        errors, _ = self.check([("course", "passed")], "final", "failed", subject("A", final_exam=False, promotion=False))
        self.assertIn("the plan says A has no final exam", errors)

    def test_small_slips_are_only_warnings(self):
        for extra, kind, outcome, expected in (
                ({}, "course", "passed", "no grade recorded"), ({"grade": 0}, "course", "passed", "passed with grade 0"),
                ({"grade": 7, "date": "2999-01-01"}, "course", "passed", "is in the future"),
                ({}, "equivalence", "passed", "where it comes from")):
            errors, warnings = self.check([], kind, outcome, **extra)
            self.assertEqual(errors, [])
            self.assertEqual(len(warnings), 1, warnings)
            self.assertIn(expected, warnings[0])
        for extra, kind, outcome in (({"grade": 1}, "course", "passed"), ({"grade": 0}, "course", "failed"),
                                     ({"date": "2999-01-01"}, "course", "in-progress"), ({}, "course", "failed"),
                                     ({"date": date.today().isoformat(), "grade": 7}, "course", "passed")):
            self.assertEqual(self.check([], kind, outcome, **extra), ([], []), (extra, kind, outcome))

    def test_a_grade_far_from_the_others(self):
        plan = good(document([subject("A")]))
        history = [event(1, "X", "final", "passed", grade=9), event(2, "Y", "final", "passed", grade="A")]
        def found(history, grade, n=90):
            return [w for w in check_event(plan, record(*history), event(n, "A", "course", "passed", grade=grade))[1] if "far from" in w]
        self.assertEqual(found(history, 75), ["grade 75 is far from the others on record (at most 9): check it"])
        self.assertEqual((found(history, 10), found([], 75), found(history, 75, n=1), found(history + [event(3, "Z", "final", "passed", grade=80)], 75)),
                         ([], [], [], []))
        self.assertEqual(len(found(history + [dict(event(3, "Z", "final", "passed", grade=80), void={"reason": "typo", "date": None})], 75)), 1)

    def test_a_final_passed_with_less_than_a_failed_one(self):
        plan = good(document([subject("A")]))
        history = [event(1, "X", "final", "failed", grade=3), event(2, "Y", "final", "passed", grade=6)]
        for outcome, grade, odd in (("passed", 2, True), ("passed", 3, True), ("passed", 4, False), ("failed", 5, False), ("failed", 6, True)):
            found = check_event(plan, record(*history), event(9, "A", "final", outcome, grade=grade))[1]
            self.assertEqual(any("another final was" in w for w in found), odd, (outcome, grade, found))

    def test_a_year_counts_only_its_mandatory_subjects(self):
        plan = good(document([subject("A"), subject("E", 1, kind="elective", group="g"), subject("B", 2, enroll={"year": 1})],
                             groups=[{"id": "g", "name": "Electives", "credits": 6}]))
        found = evaluate(plan, record(event(1, "A", "final", "passed", grade=8)))
        self.assertTrue(found["subjects"]["B"]["enroll"]["ok"])

    def test_unmet_requirements_are_named(self):
        plan = good(document([subject("A"), subject("B", 2, enroll={"subject": "A", "level": "course"}, final={"subject": "A"})]))
        for kind, outcome, words in (("course", "in-progress", ["enrollment requirements of B", "Subject A course approved"]),
                                     ("course", "promoted", ["passing B while its final-exam", "enrollment requirements of B"])):
            warnings = " ".join(check_event(plan, record(), event(1, "B", kind, outcome, grade=7))[1])
            for word in words:
                self.assertIn(word, warnings)
        direct = good(document([subject("A"), subject("B", final_exam=False, promotion=False, final={"subject": "A"})]))
        for outcome, count in (("passed", 1), ("failed", 0)):
            self.assertEqual(len(check_event(direct, record(), event(1, "B", "course", outcome, grade=7))[1]), count, outcome)
        self.assertEqual(check_event(plan, record(event(1, "A", "course", "passed")), event(2, "B", "course", "passed", grade=7)), ([], []))

    def test_what_is_missing_in_words(self):
        plan = good(document([subject("A"), subject("B")], conditions=[{"id": "lang", "text": "Language test"}]))
        for item, text in (({"type": "subject", "id": "A", "level": "course"}, "Subject A course approved"),
                           ({"type": "subject", "id": "A", "level": "passed"}, "Subject A passed"),
                           ({"type": "credits", "need": 9, "have": 3}, "9 credits (has 3)"),
                           ({"type": "count", "need": 2, "have": 1, "level": "passed", "from": None}, "2 subjects passed (has 1)"),
                           ({"type": "year", "year": 1, "level": "passed", "left": ["A", "B"]}, "year 1 complete (2 left)"),
                           ({"type": "condition", "id": "lang"}, "condition: Language test"),
                           ({"type": "any", "options": [[{"type": "credits", "need": 9, "have": 3}], [{"type": "condition", "id": "x"}]]},
                            "one of: 9 credits (has 3) | condition: x")):
            self.assertEqual(describe_missing([item], plan), text)

    def test_grades_dates_and_numbers(self):
        for value, kept in ((7, 7), ("7,5", 7.5), ("7.0", 7), (" A+ ", "A+"), ("", None), (None, None), (0, 0), (1000, 1000), ("x" * 12, "x" * 12)):
            errors = []
            self.assertEqual((clean_grade(value, errors), errors), (kept, []), value)
        for value in (-1, 1001, "1001", True, "x" * 13, [7], "a\nb"):
            errors = []
            self.assertIsNone(clean_grade(value, errors))
            self.assertEqual(len(errors), 1, value)
        for value in ("2026-13-01", "2026-1-1", "01/02/2026", 5, ["2026-01-01"], "20260101", "2026-W01-1"):
            errors = []
            self.assertIsNone(clean_date(value, "date", errors))
            self.assertEqual(len(errors), 1, value)
        self.assertEqual(clean_number(0, "n", []), 0)


class ProgressTests(unittest.TestCase):
    def test_a_complete_record_is_kept_field_by_field(self):
        full = record(dict(event(1, "A", "final", "passed", grade=8, period="2026-1", date="2026-07-01", free=True, source="transcript",
                                 note="Two\nlines", exception="allowed by the dean"), void={"reason": "typed twice", "date": "2026-07-02"},
                           revisions=[{"date": "2026-07-02", "reason": "typo", "previous": {"grade": 7}}]),
                      subjects={"B": {"planning": "planned", "period": "2027-1", "note": "with Ana"}},
                      conditions={"lang": {"met": True, "date": "2026-03-01", "note": "B2"}},
                      extra=[{"id": "X", "name": "Extra", "credits": 3, "counts": True, "institution": "Other", "note": "n"}])
        self.assertEqual(normalize_progress(json.loads(json.dumps(full))), full)

    def test_a_damaged_file_is_refused_and_says_where(self):
        ok = event(1, "A", "course", "passed")
        step = {"from": "p0", "to": "p1", "map": {}}
        for change, expected in (
                ({"schema": 2}, "not a schema 1"), ({"active_plan": 3}, "active_plan must be"), ({"active_plan": "Not Valid"}, "active_plan must be"),
                ({"subjects": {"A": 3}}, "subjects.A must be"), ({"subjects": {"A": {"planning": "maybe"}}}, "subjects.A.planning"),
                ({"conditions": {"c": True}}, "conditions.c needs met"), ({"conditions": {"c": {"met": "yes"}}}, "conditions.c needs met"),
                ({"extra": ["X"]}, "extra[0] needs an id"), ({"extra": [{"id": 3}]}, "extra[0] needs an id"),
                ({"extra": [{"id": "not valid"}]}, "extra[0] needs an id"),
                ({"migrations": ["p0"]}, "migrations[0]"), ({"migrations": [dict(step, map=None)]}, "migrations[0]"),
                ({"migrations": [dict(step, to=3)]}, "migrations[0]"), ({"migrations": [{"to": "p1", "map": {}}]}, "migrations[0]"),
                ({"migrations": [dict(step, events=-1)]}, "migrations[0]"), ({"migrations": [dict(step, events="2")]}, "migrations[0]"),
                ({"events": ["passed"]}, "events[0] needs a unique id"), ({"events": [dict(ok, id=None)]}, "events[0] needs a unique id"),
                ({"events": [ok, ok]}, "events[1] needs a unique id"), ({"events": [dict(ok, subject="not valid")]}, "subject must be"),
                ({"events": [dict(ok, subject=None)]}, "subject must be"), ({"events": [dict(ok, void=True)]}, "void needs a reason"),
                ({"events": [dict(ok, void={"date": None})]}, "void needs a reason"), ({"events": [dict(ok, revisions={"date": None})]}, "revisions must be"),
                ({"events": [dict(ok, kind="exam")]}, "kind must be"), ({"events": [dict(ok, outcome="absent")]}, "a course outcome")):
            with self.assertRaises(ValidationError, msg=change) as caught:
                normalize_progress({**record(), **change})
            self.assertIn(expected, str(caught.exception))
        for raw in (None, [], "text"):
            with self.assertRaises(ValidationError):
                normalize_progress(raw)
        self.assertEqual(normalize_progress(dict(record(ok), active_plan=None))["active_plan"], None)

    def test_a_record_belongs_to_the_plan_of_its_moment(self):
        progress = dict(record(*(event(n, "A", "course", "failed") for n in (1, 2, 3))),
                        migrations=[{"from": "p0", "to": "p1", "date": "2026-01-01", "map": {"A": "B", "Z": None}, "note": "new plan", "events": 2}])
        for e in progress["events"][:2]:
            e["plan"] = "p0"
        self.assertEqual(normalize_progress(json.loads(json.dumps(progress)))["migrations"], progress["migrations"])
        self.assertEqual([resolve_subject(progress, e, "p1") for e in progress["events"]], ["B", "B", "A"])
        new = dict(event(4, "A", "course", "passed"))
        self.assertEqual(resolve_subject(progress, new, "p1"), "A")

    def test_history_of_older_files_follows_the_migrations(self):
        """Files written before migrations recorded how many events existed: the plan of each event says where to start."""
        steps = [{"from": "p0", "to": "p1", "map": {"A": "B", "Z": None}}, {"from": "p1", "to": "p2", "map": {"B": "C", "A": "D"}}]
        progress = dict(record(), migrations=steps, active_plan="p2")
        for sid, plan, expected in (("A", "p0", "C"), ("A", "p1", "D"), ("A", "p2", "A"), ("Z", "p0", None), ("A", None, "A")):
            self.assertEqual(resolve_subject(progress, dict(event(1, sid, "course", "passed"), plan=plan), "p2"), expected, (sid, plan))
        back = steps + [{"from": "p2", "to": "p1", "map": {"C": "B", "D": "A"}}]
        progress = dict(progress, migrations=back, active_plan="p1")
        self.assertEqual(resolve_subject(progress, dict(event(1, "C", "course", "passed"), plan="p2"), "p1"), "B")

    def test_subjects_outside_the_plan_carry_their_details(self):
        extra = [{"id": x, "name": x, "credits": 3, "counts": x == "X", "institution": "", "note": ""} for x in "XY"]
        plan = good(document([subject("A")]))
        for what, passed in (((("final", "passed")), True), ((("course", "promoted")), True), ((("equivalence", "passed")), True),
                             ((("course", "passed")), False), ((("equivalence", "course")), False), ((("final", "failed")), False)):
            got = evaluate(plan, record(event(1, "X", *what), event(2, "Y", *what), extra=extra))
            self.assertEqual(got["summary"]["credits"], 3 if passed else 0, what)
            self.assertEqual([(o["subject"], o["extra"]["id"]) for o in got["outside"]], [("X", "X"), ("Y", "Y")])

    def test_when_an_approval_ends(self):
        plan = good(document([subject("A")], course_valid_months=30))
        for when, ends in ((dict(date="2024-07-15"), "2027-01-31"), (dict(date="2024-06-30"), "2026-12-31"), (dict(date="2023-08-01"), "2026-02-28"),
                           (dict(period="2024-1"), "2027-06-30"), (dict(period="first term"), None), ({}, None)):
            got = evaluate(plan, record(event(1, "A", "course", "passed", **when)), today=date(2027, 1, 31))
            self.assertEqual(got["subjects"]["A"]["academic"]["approval_ends"], ends, when)
            self.assertEqual(len(got["warnings"]), int(bool(ends) and ends < "2027-01-31"), when)


    def test_how_the_course_and_the_final_stand(self):
        plan = good(document([subject("A"), subject("N", final_exam=False, promotion=False)]))
        for sid, events, course, final in (
                ("A", [], "none", "pending"), ("A", [("final", "passed")], "not-taken", "passed"),
                ("A", [("equivalence", "passed")], "equivalence", "not-required"), ("A", [("equivalence", "course")], "equivalence", "pending"),
                ("A", [("course", "promoted")], "promoted", "not-required"), ("A", [("course", "in-progress")], "in-progress", "pending"),
                ("A", [("course", "failed")], "failed", "pending"), ("A", [("course", "passed"), ("final", "failed")], "passed", "failed"),
                ("A", [("course", "passed"), ("final", "absent")], "passed", "pending"),
                ("A", [("course", "passed"), ("final", "failed"), ("course", "expired")], "expired", "pending"),
                ("A", [("course", "withdrawn")], "none", "pending"),
                ("N", [], "none", "not-required"), ("N", [("course", "passed")], "passed", "not-required")):
            got = evaluate(plan, record(*(event(n + 1, sid, *what) for n, what in enumerate(events))))["subjects"][sid]["academic"]
            self.assertEqual((got["course"], got["final"]), (course, final), (sid, events))

    def test_a_group_is_complete_with_both_minimums(self):
        for subjects, credits, ok in ((None, None, True), (2, None, True), (3, None, False), (None, 9, True), (None, 9.5, False),
                                      (2, 9, True), (3, 9, False), (2, 10, False)):
            plan = good(document([subject("A", group="g", credits=3), subject("B", group="g"), subject("C", group="g")],
                                 groups=[{"id": "g", "name": "G", "min_subjects": subjects, "min_credits": credits}]))
            group = evaluate(plan, record(event(1, "A", "final", "passed"), event(2, "B", "final", "passed")))["summary"]["groups"][0]
            self.assertEqual((group["passed"], group["credits"], group["ok"]), (2, 9, ok), (subjects, credits))


class PlanningTests(unittest.TestCase):
    def warnings(self, planning, *events, enroll=None):
        plan = good(document([subject("A"), subject("B"), subject("C", 2, enroll=enroll or {"subject": "A", "level": "passed"})]))
        entries = {sid: dict({"planning": "planned"}, **({"period": period} if period else {})) for sid, period in planning.items()}
        return evaluate(plan, record(*events, subjects=entries))["warnings"]

    def test_what_a_planned_subject_may_count_on(self):
        attending, approved, passed = (event(1, "A", *what) for what in (("course", "in-progress"), ("course", "passed"), ("final", "passed")))
        needs_course = {"subject": "A", "level": "course"}
        for planning, events, enroll, conflicts in (
                ({"C": "2027-1"}, [], None, "C is planned for 2027-1 but needs A passed first (not planned)"),
                ({"C": None}, [], None, "C is planned but needs A passed first (not planned)"),
                ({"C": None, "A": "2026-1"}, [], None, "C is planned but needs A passed first (planned for 2026-1)"),
                ({"C": "2027-1", "A": "2027-1"}, [], None, "C is planned for 2027-1 but needs A passed first (planned for 2027-1)"),
                ({"C": "2026-2", "A": "2026-10"}, [], needs_course, "C is planned for 2026-2 but needs A course approved first (planned for 2026-10)"),
                ({"C": "2027-1", "A": "2026-2"}, [], None, None), ({"C": "2027-1"}, [attending], None, None), ({"C": "2027-1"}, [passed], None, None),
                ({"C": None}, [attending], None, "C is planned but needs A passed first (not planned)"),
                ({"C": None}, [approved], needs_course, None), ({"C": None}, [approved], None, "C is planned but needs A passed first (not planned)"),
                ({"C": "2027-1"}, [], {"credits": 12}, "C is planned for 2027-1 but its enrollment requirements are not met: 12 credits (has 0)"),
                ({"C": "2027-1", "A": "2026-1"}, [], {"credits": 12}, "C is planned for 2027-1 but its enrollment requirements are not met: 12 credits (has 0)"),
                ({"C": "2027-1", "A": "2026-1", "B": "2026-1"}, [], {"credits": 12}, None),
                ({"C": None, "A": None}, [approved], [needs_course, {"subject": "B", "level": "course"}], "C is planned but needs B course approved first (not planned)")):
            self.assertEqual(self.warnings(planning, *events, enroll=enroll), [conflicts] if conflicts else [], (planning, events, enroll))

    def test_an_annual_subject_is_not_finished_for_the_second_term_of_its_year(self):
        plan = good(document([dict(subject("A"), term="annual"), subject("C", 2, enroll={"subject": "A", "level": "passed"})]))
        for period, warned in (("2027-2", True), ("2028-1", False)):
            entries = {"A": {"planning": "planned", "period": "2027-1"}, "C": {"planning": "planned", "period": period}}
            self.assertEqual(bool(evaluate(plan, record(subjects=entries))["warnings"]), warned, period)

    def test_an_annual_subject_in_progress_is_not_finished_either(self):
        plan = good(document([dict(subject("A"), term="annual"), subject("B"), subject("C", 2, enroll={"subject": "A", "level": "passed"}),
                              subject("D", 2, enroll={"subject": "B", "level": "passed"})]))
        for period, warned in (("2027-2", ["C"]), ("2028-1", [])):
            entries = {sid: {"planning": "planned", "period": period} for sid in "CD"}
            got = evaluate(plan, record(event(1, "A", "course", "in-progress", date="2027-03-10"), event(2, "B", "course", "in-progress", date="2027-03-10"),
                                        subjects=entries))
            self.assertEqual([w.split()[0] for w in got["warnings"]], warned, period)

    def test_credits_from_outside_and_conditions_count_when_they_are_there(self):
        plan = good(document([subject("A"), subject("C", 2, enroll={"all": [{"credits": 3}, {"condition": "lang"}]})],
                             conditions=[{"id": "lang", "text": "Language test"}]))
        planned = {"C": {"planning": "planned", "period": "2027-1"}}
        extra = [{"id": "X", "name": "Extra", "credits": 3, "counts": True, "institution": "", "note": ""}]
        for passed, met, warned in ((True, True, 0), (False, True, 1), (True, False, 1)):
            events = [event(1, "X", "final", "passed", free=True)] if passed else []
            got = evaluate(plan, record(*events, subjects=planned, extra=extra, conditions={"lang": {"met": met}}))
            self.assertEqual(len([w for w in got["warnings"] if w.startswith("C is planned")]), warned, (passed, met, got["warnings"]))

    def test_only_what_is_planned_and_pending_is_judged(self):
        plan = good(document([subject("A"), subject("C", 2, enroll={"subject": "A", "level": "passed"})]))
        for planning, events in (("deferred", []), (None, []), ("planned", [event(1, "C", "course", "in-progress")]), ("planned", [event(1, "C", "final", "passed")])):
            got = evaluate(plan, record(*events, subjects={"C": {"planning": planning, "period": "2027-1"}}))
            self.assertEqual(got["warnings"], [], (planning, events))


class ReportTextTests(unittest.TestCase):
    def test_the_whole_summary_note(self):
        plan = good(document(
            [subject("A"), subject("B", enroll={"subject": "A", "level": "course"}), subject("C", 2, enroll={"subject": "B"}),
             subject("D", None, kind="elective", group="g", final_exam=False, promotion=False)],
            groups=[{"id": "g", "name": "Electives", "min_subjects": 1}], conditions=[{"id": "lang", "text": "Language test"}]))
        progress = record(event(1, "A", "course", "passed", date="2026-07-01"), event(2, "A", "final", "failed", grade=2, period="2026-2"),
                          event(3, "X", "final", "passed", grade=9, free=True), dict(event(4, "D", "course", "passed", grade=8, date="2026-07-02"), plan="p0"),
                          dict(event(5, "B", "course", "failed"), void={"reason": "typed twice", "date": None}),
                          event(6, "B", "course", "in-progress", exception="late enrollment"),
                          subjects={"C": {"planning": "planned", "period": "2027-1"}},
                          migrations=[{"from": "p0", "to": "p1", "map": {"D": "D"}, "events": 4}],
                          extra=[{"id": "X", "name": "Extra | one", "credits": 3, "counts": True, "institution": "", "note": ""}])
        text = degree.render_report(plan, progress, evaluate(plan, progress))
        self.assertEqual(text[text.index("# Degree"):], """\
# Degree roadmap

**Bachelor of Testing** — Example University, plan 2024

- Mandatory subjects passed: 0 of 3
- Credits: 9 of 18
- Available to enroll: none
- Final exams available: A
- In progress: B
- Electives: 1 passed (requirement met)
- Condition — Language test: pending

## Year 1

| Subject | Status | Grade | Enroll | Final | Plan |
|---|---|---|---|---|---|
| A Subject A | course approved, final pending |  | — | open |  |
| B Subject B | in progress |  | — | — |  |

## Year 2

| Subject | Status | Grade | Enroll | Final | Plan |
|---|---|---|---|---|---|
| C Subject C | locked |  | locked | — | planned 2027-1 |

## Without an official year

| Subject | Status | Grade | Enroll | Final | Plan |
|---|---|---|---|---|---|
| D Subject D | passed | 8 | — | — |  |

## History

- `e0003` undated · X · Extra \\| one · final · passed · grade 9 · free exam
- `e0005` ~~undated · B · Subject B · course · failed~~ (voided: typed twice)
- `e0006` undated · B · Subject B · course · in-progress — exception: late enrollment
- `e0001` 2026-07-01 · A · Subject A · course · passed
- `e0004` 2026-07-02 · D · Subject D · course · passed · grade 8 · plan p0
- `e0002` 2026-2 · A · Subject A · final · failed · grade 2
""")


class RequirementEditTests(unittest.TestCase):
    def test_adding_and_removing_one_requirement(self):
        a, b, a_course = ({"subject": s, "level": level} for s, level in (("A", "passed"), ("B", "passed"), ("A", "course")))
        add, strip = degree_editor._add_ref, degree_editor._strip_ref
        self.assertEqual(add(None, a), a)
        self.assertEqual(add(a, b), {"all": [a, b]})
        self.assertEqual(add({"any": [a, b]}, a_course), {"all": [{"any": [a, b]}, a_course]})
        for req in (a, {"all": [b, a]}):
            with self.assertRaisesRegex(ValidationError, "already there"):
                add(req, a)
        self.assertIsNone(strip(a, "A"))
        self.assertEqual(strip(a, "B"), a)
        self.assertEqual(strip({"all": [a, b]}, "A"), b)
        self.assertEqual(strip({"all": [a, a_course, b]}, "A", "course"), {"all": [a, b]})
        self.assertEqual(strip({"count": 1, "level": "passed", "from": ["A", "B"]}, "A")["from"], ["B"])

    def test_editing_never_changes_the_original(self):
        req = {"all": [{"any": [{"subject": "A", "level": "passed"}, {"credits": 9}]}, {"subject": "B", "level": "passed"}]}
        before = copy.deepcopy(req)
        degree_editor._strip_ref(req, "A")
        degree_editor._add_ref(req, {"credits": 3})
        self.assertEqual(req, before)


class TermTests(unittest.TestCase):
    PLAN = [subject("A", term=1), subject("B", term=2), subject("Y", term="annual"), subject("N")]

    def test_an_annual_subject_starts_with_the_year(self):
        plan = good(document(self.PLAN))
        self.assertEqual([s["term"] for s in plan["subjects"]], [1, 2, "annual", None])
        starts = {n: [s["id"] for s in plan["subjects"] if starts_in(s, n)] for n in (1, 2)}
        self.assertEqual(starts, {1: ["A", "Y", "N"], 2: ["B", "N"]}, "a subject without a term could be in any")
        self.assertIn('"annual"', normalize_plan(document([subject("A", term="yearly")]))[1][0])

    def test_a_table_says_which_cell_is_wrong(self):
        table = "id,name,year,term\nA,Analysis,1,{}\n"
        for written in ("Annual", "anual"):
            self.assertEqual(plan_from_table(table.format(written), {})["subjects"][0]["term"], "annual")
        with self.assertRaisesRegex(ValidationError, "Row of A, column 'term': 'first' is not a number"):
            plan_from_table(table.format("first"), {})


class OrderAndTotalsTests(unittest.TestCase):
    def test_a_period_and_a_date_are_ordered_by_their_year(self):
        """An old failure loaded later, with only its period, does not undo what is being studied now."""
        plan = good(document([subject("A")]))
        now = event(1, "A", "course", "in-progress", date="2026-12-01")
        old = event(2, "A", "course", "failed", period="2025-1")
        for events in ((now, old), (old, now)):
            self.assertEqual(evaluate(plan, record(*events))["subjects"]["A"]["state"], "in-progress")

    def test_a_subject_does_not_wait_for_itself(self):
        plan = good(document([subject("A", 5), subject("T", 5, enroll={"year": 5, "level": "passed"})]))
        self.assertFalse(evaluate(plan, record())["subjects"]["T"]["enroll"]["open"])
        done = record(event(1, "A", "equivalence", "passed"))
        self.assertTrue(evaluate(plan, done)["subjects"]["T"]["enroll"]["open"])

    def test_the_total_of_credits_includes_the_electives_that_are_needed(self):
        plan = good(document([subject("A"), subject("X", kind="elective", group="g")], groups=[{"id": "g", "name": "G", "min_credits": 4}]))
        self.assertEqual(evaluate(plan, record())["summary"]["credits_total"], 10)


if __name__ == "__main__":
    unittest.main()
