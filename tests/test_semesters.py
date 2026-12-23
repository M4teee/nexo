"""Whole semesters of an untidy student, simulated with the pure scheduler: every plan must keep its promises.

Each seed builds a term (four subjects, classes, exams, chained content) and lives it day by day: sessions run long or
short, are missed, deferred or left unrecorded, exams move, days are lost, the student locks sessions or moves them
anywhere and sets targets that cannot be met, and the plan is revised at any hour."""

import random
import unittest
from collections import Counter, defaultdict
from datetime import date, timedelta

from nexo import academic_calendar as cal
from nexo import calendar_model, scheduler, study_load, study_time

MONDAY = date(2027, 3, 1)
STUDY = study_load.ITEM_KINDS
minutes = study_time.to_minutes


def a_term(rng):
    evenings = {d: [["12:00", "12:{}".format(rng.choice([30, 45]))], ["18:00", "21:30"]] for d in ("mon", "tue", "wed", "thu", "fri")}
    raw = {"availability": dict(evenings, sat=[["10:00", "13:00"], ["15:00", "18:00"]], sun=[["10:00", "12:00"]]),
           "subjects": [], "items": [], "exams": [], "classes": [], "exceptions": [], "events": [],
           "settings": {"max_daily_minutes": rng.choice([90, 120, 180, 240])}}
    for n in range(4):
        sid = "s{}".format(n)
        subject = {"id": sid, "name": sid.upper(), "priority": rng.randint(1, 5)}
        if rng.random() < .5:
            subject["weekly_minutes"] = rng.choice([180, 240, 300])
        if rng.random() < .3:
            subject["max_daily_minutes"] = rng.choice([60, 90, 120])
        if rng.random() < .3:
            subject["target"] = (MONDAY + timedelta(days=rng.randint(7, 70))).isoformat()
        raw["subjects"].append(subject)
        for u in range(rng.randint(4, 8)):
            item = {"id": "{}u{}".format(sid, u), "subject": sid, "kind": rng.choice(["theory", "practice", "reading", "exercises"]),
                    "title": "{} unit {}".format(sid, u), "order": u, "minutes": rng.choice([20, 45, 60, 90, 120, 150, 240, 300])}
            if u and rng.random() < .5:
                item["after"] = ["{}u{}".format(sid, u - 1)]
            if rng.random() < .15:
                item.update(due=(MONDAY + timedelta(days=rng.randint(10, 80))).isoformat(), due_time=rng.choice(["12:35", "19:00", "23:59"]))
            if rng.random() < .1:
                item["optional"] = True
            raw["items"].append(item)
        day = lambda low, high: (MONDAY + timedelta(days=rng.randint(low, high))).isoformat()  # noqa: E731
        raw["exams"] += [{"id": sid + "mid", "subject": sid, "date": day(35, 50), "start": "18:00", "end": "20:00",
                          "covers": [sid + "u0", sid + "u1", sid + "u2"]},
                         {"id": sid + "fin", "subject": sid, "kind": "final", "date": day(85, 110)}]
        raw["classes"].append({"id": sid + "c", "subject": sid, "day": rng.choice(study_time.DAYS[:5]), "start": "19:00", "end": "20:00"})
    return raw


class Student:
    """Lives the term: the plan in force, the record of what happened, and what went wrong with any plan."""

    def __init__(self, seed):
        self.rng = random.Random(seed)
        self.raw, self.log = a_term(self.rng), {"records": []}
        self.active, self.every, self.broken = [], {}, Counter()

    def inputs(self):
        inputs, errors = calendar_model.normalize_inputs(self.raw)
        assert not errors, errors
        return inputs

    def records(self):
        return [r for r in self.log["records"] if not r.get("voided")]

    def correct_one(self):
        """The student says that something recorded did not happen, or takes the record back."""
        record = self.rng.choice(self.records() or [{}])
        if record.get("status") in ("completed", "partial"):
            record.update({"voided": {"reason": "x"}} if self.rng.random() < .4 else {"status": "missed"})

    def replan(self, day, now, mode="repair"):
        inputs, iso = self.inputs(), day.isoformat()
        logged = {r["session"]: r for r in self.records()}
        previous = self.active + [s for sid, s in self.every.items() if sid in logged and s["date"] >= iso
                                  and sid not in {a["id"] for a in self.active}]
        build = lambda old, how: scheduler.build(inputs, self.log, day, old, list(self.every), how, day, now)  # noqa: E731
        result = build(previous, mode)
        self.check(inputs, result, previous, logged, day, now)
        if result["conflicts"] and any(s.get("target") for s in inputs["subjects"]):
            free = scheduler.build(dict(inputs, subjects=[dict(s, target=None) for s in inputs["subjects"]]), self.log, day, previous,
                                   list(self.every), mode, day, now)
            missing = lambda r: sum(c["missing_minutes"] for c in r["conflicts"] if c["type"] != "suggestion")  # noqa: E731
            self.count("a target leaves nothing out", missing(result) <= missing(free))
        self.active = result["sessions"]
        self.every.update((s["id"], s) for s in self.active)
        again = build(self.active + [s for s in previous if s["id"] in logged], "repair")
        difference = scheduler.diff(self.active, again["sessions"], day, set(logged))
        self.count("settled", not (difference["moved"] or difference["added"] or difference["removed"]))

    def count(self, promise, kept):
        if not kept:
            self.broken[promise] += 1

    def check(self, inputs, result, previous, logged, day, now):
        iso, least = day.isoformat(), inputs["settings"]["min_session_minutes"]
        before = {s["id"]: s for s in previous}
        studied = [s for s in previous if s["date"] >= iso and s["id"] in logged and logged[s["id"]]["status"] in ("completed", "partial", "in-progress")]
        by_day, by_week, over = defaultdict(list), Counter(), set()
        # what the student locked stays where it is, whatever it breaks: the plan has to say it
        locked = {s["id"] for s in result["sessions"] if s["locked"]}
        told = lambda s, text: any(text in w and "{} on {} {} ".format(s["title"], s["date"], s["start"]) in w for w in result["warnings"])  # noqa: E731
        late = {s["id"] for s in result["sessions"] if s["id"] in locked and (told(s, "is too late") or told(s, "already finished"))}
        limits = self.limits(inputs, iso, {c["item"] for c in result["conflicts"] if c["type"] == "past-deadline"})
        for s in result["sessions"]:
            if s["id"] in locked and s["type"] in STUDY and (s["date"], s["end"]) > limits[s["item"]]:
                self.count("a locked session that is too late is said", s["id"] in late)
        for sess in result["sessions"] + studied:
            by_day[sess["date"]].append(sess)
        for sess in result["sessions"]:
            week = (sess["subject"], date.fromisoformat(sess["date"]).isocalendar()[:2])
            by_week[week] += sess["minutes"]
            if sess.get("over_cap"):
                over.add(week)
        estimates = {i["id"]: study_load.item_progress(inputs, self.log, self.every)[i["id"]]["estimate"] for i in inputs["items"]}
        for when, sessions in by_day.items():
            sessions.sort(key=lambda s: s["start"])
            done = sum(s["minutes"] for s in sessions if s["id"] in logged or s["id"] in locked)  # before the limit was lowered, maybe
            self.count("daily limit", sum(s["minutes"] for s in sessions) <= max(done, inputs["settings"]["max_daily_minutes"]))
            self.count("no overlaps", all(minutes(b["start"]) >= minutes(a["end"]) for a, b in zip(sessions, sessions[1:])))
            self.count("breaks", all(minutes(b["start"]) - minutes(a["end"]) >= inputs["settings"]["break_minutes"]
                                     for a, b in zip(sessions, sessions[1:])))
            blocked = study_time.blocked_intervals(inputs, date.fromisoformat(when))
            windows = study_time.day_windows(inputs, date.fromisoformat(when))
            for s in result["sessions"]:
                if s["date"] == when and s["id"] not in locked:
                    start, end = minutes(s["start"]), minutes(s["end"])
                    self.count("free time only", not any(start < e and end > b for b, e in blocked) and any(b <= start and end <= e for b, e in windows))
                    self.count("not in the past", when > iso or start >= now or s["id"] in before)
                    self.count("whole minutes", s["minutes"] % 5 == 0)
                    self.count("no crumbs", s["minutes"] >= min(least, estimates.get(s["item"], least)))
        for (sid, week), total in by_week.items():
            cap = next(s for s in inputs["subjects"] if s["id"] == sid).get("weekly_minutes")
            self.count("weekly limit", not cap or total <= cap or (sid, week) in over)
        ends, planned = {}, Counter()
        for s in result["sessions"]:
            if s["type"] in STUDY and s["id"] not in late:
                ends[s["item"]] = max(ends.get(s["item"], ("", "")), (s["date"], s["end"]))
                planned[s["item"]] += s["minutes"]
        waits = {i["id"]: i["after"] for i in inputs["items"]}
        for s in result["sessions"]:
            needed = [s["item"]] if s["type"] == "review" else waits[s["item"]] if s["type"] in STUDY else []
            self.count("order", all(ends.get(other, ("", "")) <= (s["date"], s["start"]) for other in needed)
                       or s["id"] in locked and told(s, "comes before"))
        due = {i["id"]: (i["due"], i["due_time"] or "24:00") for i in inputs["items"] if i["due"]}
        for s in result["sessions"]:
            if s["type"] in STUDY and s["item"] in due and s["id"] not in locked:
                self.count("on time", (s["date"], s["end"]) <= due[s["item"]] or due[s["item"]] < (iso, study_time.to_hhmm(now))
                           or any(c["type"] == "past-deadline" and c["item"] == s["item"] for c in result["conflicts"]))
        finals = {x["subject"]: x["date"] for x in inputs["exams"] if x["kind"] == "final"}
        for s in result["sessions"]:
            if s["type"] == "review" and s["id"] not in locked and s["date"] > finals[s["subject"]]:
                studied_last = max([ends.get(s["item"], ("", ""))[0]] + [r["date"] for r in self.records() if r["item"] == s["item"] and r["type"] in STUDY])
                self.count("no reviews after the final", studied_last > finals[s["subject"]])
        self.count("one id each", len({s["id"] for s in result["sessions"]}) == len(result["sessions"]))
        for item in inputs["items"]:
            started, owed = self.owed(item, inputs)
            left = result["progress"][item["id"]]["remaining"]
            self.count("what is left is what was not studied", left == owed if started else .5 * owed <= left <= 2 * owed + 5)
        said = " ".join(w for w in result["warnings"] if not w.startswith("Locked session")) + " ".join(str(c.get("item")) for c in result["conflicts"])
        for item in inputs["items"]:
            left = result["progress"][item["id"]]["remaining"]
            busy = sum(s["minutes"] for s in studied if s["item"] == item["id"] and logged[s["id"]]["status"] == "in-progress")
            self.count("nothing dropped in silence", planned[item["id"]] + busy >= left or item["id"] in said or item["title"] in said)

    def owed(self, item, inputs):
        """The minutes an item still needs, worked out again from the records as docs/calendar.md says."""
        done, pace, told, more, closed = 0, None, None, False, False
        for rec in sorted((r for r in self.records() if r["item"] == item["id"] and r["status"] in ("completed", "partial")), key=lambda r: r["date"]):
            if rec["type"] in STUDY:
                pace = pace or rec.get("pace") or 1
                more = rec.get("item_done") is False
                minutes = rec["minutes"] if rec["status"] == "partial" else min(rec["minutes"], rec["planned"]) if more else rec["planned"]
                done += minutes
                told = rec["remaining"] if "remaining" in rec else None if told is None else max(0, told - minutes)
            elif rec.get("item_done") is False:
                more = True
            closed = rec.get("item_done", closed)
        if closed:
            return pace is not None, 0
        fives = lambda minutes: int(-(-minutes // 5) * 5)  # noqa: E731 - rounded up
        left = fives(round(item["minutes"] * (pace or 1), 6)) - done if told is None else told
        return pace is not None, max(0, fives(left)) or (inputs["settings"]["min_session_minutes"] if more else 0)

    @staticmethod
    def limits(inputs, iso, given_up):
        """When each item stops being useful: the hour it is due (unless the plan says that it can no longer be met: then it is
        studied for the exam) or its next exam."""
        out = {}
        for item in inputs["items"]:
            exams = [(x["date"], x["start"] or "00:00") for x in inputs["exams"] if x["date"] > iso and x["subject"] == item["subject"]
                     and (not x["covers"] or item["id"] in x["covers"])]
            due = [(item["due"], item["due_time"] or "24:00")] if item["due"] and item["due"] >= iso and item["id"] not in given_up else []
            out[item["id"]] = min(exams + due, default=("9999", ""))
        return out

    def lock_one(self, day):
        """The student fixes a session where it is, or moves it to any free time of the next two months."""
        rng, inputs = self.rng, self.inputs()
        later = [s for s in self.active if s["date"] > day.isoformat()]
        if not later:
            return
        sess = rng.choice(later)
        if rng.random() < .6:
            when = day + timedelta(days=rng.randint(1, 60))
            begin = rng.randrange(10 * 60, 20 * 60, 5)
            end = begin + sess["minutes"]
            others = [(minutes(s["start"]) - 10, minutes(s["end"]) + 10) for s in self.active if s["date"] == when.isoformat() and s is not sess]
            if any(begin < e and end > b for b, e in others + study_time.blocked_intervals(inputs, when)):
                return
            sess.update(date=when.isoformat(), start=study_time.to_hhmm(begin), end=study_time.to_hhmm(end))
        sess["locked"] = True

    def live(self, days=100):
        self.replan(MONDAY, 0, "full")
        for n in range(days):
            day, rng = MONDAY + timedelta(days=n), self.rng
            iso, logged = day.isoformat(), {r["session"] for r in self.records()}
            for s in [s for s in self.active if s["date"] == iso and s["id"] not in logged]:
                record = {"session": s["id"], "item": s["item"], "subject": s["subject"], "type": s["type"], "planned": s["minutes"], "date": iso}
                if "pace" in s:
                    record["pace"] = s["pace"]
                chance = rng.random()
                if chance < .6:
                    record.update(status="completed", minutes=max(5, int(s["minutes"] * rng.uniform(.6, 1.6))))
                    if rng.random() < .1:
                        record["item_done"] = rng.random() < .3
                elif chance < .75:
                    record.update(status="partial", minutes=15)
                    if rng.random() < .3:
                        record["remaining"] = rng.choice([15, 30, 60, 100])
                elif chance < .85:
                    record.update(status="missed")
                elif chance < .9:
                    record.update(status="deferred", until=(day + timedelta(days=3)).isoformat())
                elif chance < .95:
                    record.update(status="in-progress")
                else:
                    continue
                self.log["records"].append(record)
            if rng.random() < .1:
                exam = rng.choice(self.raw["exams"])
                if exam["date"] > iso:
                    exam["date"] = max(day + timedelta(days=1), date.fromisoformat(exam["date"]) + timedelta(days=rng.randint(-4, 7))).isoformat()
            if rng.random() < .05:
                self.raw["exceptions"].append({"id": "x{}".format(n), "from": (day + timedelta(days=1)).isoformat(),
                                               "to": (day + timedelta(days=3)).isoformat(), "windows": []})
            if rng.random() < .04:
                self.raw["settings"]["max_daily_minutes"] = rng.choice([60, 90, 150, 240])
            if rng.random() < .1:
                self.lock_one(day)
            if rng.random() < .06:
                self.correct_one()
            if rng.random() < .5:
                tomorrow = rng.random() < .5
                self.replan(day + timedelta(days=1) if tomorrow else day, 0 if tomorrow else rng.randint(0, 1439))
        return self.broken


class SemesterTests(unittest.TestCase):
    def test_every_plan_of_a_term_keeps_its_promises(self):
        for seed in range(4):
            with self.subTest(seed=seed):
                self.assertEqual(Student(seed).live(), Counter())


if __name__ == "__main__":
    unittest.main()
