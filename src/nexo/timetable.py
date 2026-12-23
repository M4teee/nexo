"""Pure: the days of a plan being made, and the rules for placing one session in them."""

import math
from datetime import date, timedelta

from .study_load import PRACTICE, THEORY, Task, exam_deadlines, item_progress, pace_factors
from .study_time import DAY_END, ceil_step, floor_step, subtract, to_hhmm, to_minutes

REVIEWED = THEORY  # kinds that get spaced reviews
REVIEW_POLICIES = {"none": (), "light": (2,), "spaced": (1, 7)}


class Day:
    __slots__ = ("date", "free", "cap", "used", "placed", "items", "kept")

    def __init__(self, day, free, cap):
        self.date, self.free, self.cap, self.used = day, free, cap, 0
        self.placed, self.items = [], set()
        self.kept = 0  # minutes of sessions that stay where they are (kept, locked or logged)


def ids_in_use(history_sessions):
    used = {}
    for sid in history_sessions:
        base, sep, suffix = sid.rpartition("@")
        if not sep:
            continue
        letters = "".join(ch for ch in suffix if not ch.isdigit())
        digits = "".join(ch for ch in suffix if ch.isdigit())
        if digits:
            key = (base, letters)
            used[key] = max(used.get(key, 0), int(digits))
    return used


class Timetable:
    """The days of a plan with their free time, the work still to do, and the rules for placing one session of it.

    ``scheduler.py`` decides what to place and when; this class keeps the limits (free time, breaks, daily and weekly
    caps, prerequisites) and writes the session down."""

    def __init__(self, inputs, log, start, previous, history_ids, mode, today, now, excluded, tight=None):
        self.inputs, self.log, self.start, self.mode, self.today, self.excluded = inputs, log, start, mode, today, excluded
        self.now, self.tight = now, tight
        self.previous = list(previous or [])
        self.settings = self.inputs["settings"]
        self.subjects = {s["id"]: s for s in self.inputs["subjects"]}
        self.auto = {sid for sid, s in self.subjects.items() if s.get("auto") and not s.get("archived")}
        self.items = {i["id"]: i for i in self.inputs["items"] if not i.get("archived")}
        self.prev_by_id = {s["id"]: s for s in self.previous}
        self.factors = pace_factors(self.log, self.prev_by_id, self.inputs)
        self.progress = item_progress(self.inputs, self.log, self.prev_by_id, self.factors)
        self.logged = {}
        for rec in self.log["records"]:
            if rec.get("session") and not rec.get("voided"):
                self.logged[rec["session"]] = rec
        self.warnings, self.conflicts = [], []
        self.exams_of = exam_deadlines(self.inputs)
        self.iso_start = self.start.isoformat()
        # what the phases build
        self.tasks, self.by_item, self.sessions, self.end = [], {}, [], start
        self.days, self.day_list, self.day_index = {}, [], {}
        self.stay, self.prep_kept, self.reusable, self.planned_ids = {}, {}, {}, set()
        self.idle = set()  # locked sessions that are too late to help, or of finished work: nothing waits for them
        self.item_ends = {}  # item: [(date, minute its session ends)], from the start date on
        self.subject_minutes, self.mix = {}, {}  # minutes per (subject, day) and per (subject, ISO week)
        # items whose work is done: None when done before the start (or outside automatic planning), else a date
        self.finished = {iid: None for iid, st in self.progress.items() if st["remaining"] <= 0}
        for item in self.items.values():
            if item["subject"] not in self.auto and item["id"] not in self.finished:
                self.finished[item["id"]] = None  # prerequisites nobody plans do not block
        self.used_ids = ids_in_use(list(history_ids) + list(self.prev_by_id))
        self.weight = {sid: 1 + ((s.get("priority") or 3) - 3) * 0.15 for sid, s in self.subjects.items()}

    def finish_day(self, item_id):
        return max(self.item_ends[item_id])[0]

    def spawn_reviews(self, item_id, finish_day):
        """Add the spaced reviews of an item that is finished on ``finish_day``."""
        item, policy = self.items[item_id], REVIEW_POLICIES.get(self.settings["review"], ())
        if item["kind"] not in REVIEWED or not policy:
            return
        minutes = max(self.settings["min_session_minutes"], min(60, ceil_step(self.progress[item_id]["estimate"] * 0.25)))
        for n, offset in enumerate(policy, 1):
            rid = "{}@r{}".format(item_id, n)
            if rid in self.logged or rid in self.planned_ids:
                continue
            release = max(self.start, finish_day + timedelta(days=offset))
            if finish_day + timedelta(days=offset) < self.start - timedelta(days=3):
                continue  # long overdue: a review that late is not a spaced review any more
            deadline = release + timedelta(days=3)
            exam = next((x for x in self.exams_of.get(item_id, ()) if date.fromisoformat(x["date"]) > release), None)
            if exam is not None:
                deadline = min(deadline, date.fromisoformat(exam["date"]) - timedelta(days=1))
            elif self.after_the_final(item_id, finish_day, release):
                continue
            if deadline < release or release > self.end:
                continue
            self.planned_ids.add(rid)
            self.tasks.append(Task(key=rid, item=item_id, subject=item["subject"], type="review",
                                   title="Review · " + item["title"], remaining=minutes, deadline=min(deadline, self.end),
                                   hard=False, optional=True, release=release, order=-1,
                                   deadline_why="spaced review {} day{} after finishing it".format(offset, "s" if offset > 1 else ""),
                                   seq=len(self.tasks)))

    def after_the_final(self, item_id, finish_day, day):
        """Whether what was finished on ``finish_day`` has had its final by ``day`` and no other exam is left."""
        exams = [(date.fromisoformat(x["date"]), x["kind"]) for x in self.exams_of.get(item_id, ())]
        finish_day = date.fromisoformat(str(finish_day))
        return any(kind == "final" and finish_day <= when <= day for when, kind in exams) and all(when <= day for when, _ in exams)

    def new_id(self, base, letters=""):
        self.used_ids[(base, letters)] = self.used_ids.get((base, letters), 0) + 1
        return "{}@{}{}".format(base, letters, self.used_ids[(base, letters)])

    def occupy(self, day, s, e, subject, minutes, kept=False):
        """Take [s, e) of a day, with a break on both sides."""
        brk = self.settings["break_minutes"]
        day.free = subtract(day.free, s - brk, e + brk)
        day.used += minutes
        if kept:
            day.kept += minutes
        self.count(day.date, subject, minutes)
        day.placed.append((s, e))
        day.placed.sort()

    def count(self, when, subject, minutes):
        for key in ((subject, when), (subject, when.isocalendar()[:2])):
            self.subject_minutes[key] = self.subject_minutes.get(key, 0) + minutes

    def cap_room(self, day, sid, at_risk=False):
        """Minutes that the daily and weekly caps of a subject still allow; a deadline at risk goes over them."""
        if at_risk:
            return math.inf
        subject = self.subjects.get(sid, {})
        room = ((subject.get("max_daily_minutes") or self.settings["max_subject_minutes_per_day"])
                - self.subject_minutes.get((sid, day.date), 0))
        if subject.get("weekly_minutes"):
            room = min(room, subject["weekly_minutes"] - self.subject_minutes.get((sid, day.date.isocalendar()[:2]), 0))
        return max(0, floor_step(room))

    def chain_ok(self, day, begin, length):
        """Whether [begin, begin + length) keeps every run of study (breaks shorter than the long break do not end a
        run) within the maximum consecutive minutes."""
        rest, total = self.settings["long_break_minutes"], length
        edge = begin
        for ps, pe in reversed([p for p in day.placed if p[1] <= begin]):
            if edge - pe >= rest:
                break
            total, edge = total + pe - ps, ps
        edge = begin + length
        for ps, pe in [p for p in day.placed if p[0] >= begin + length]:
            if ps - edge >= rest:
                break
            total, edge = total + pe - ps, pe
        return total <= self.settings["max_consecutive_minutes"]

    def fits(self, day, sess):
        s, e = to_minutes(sess["start"]), to_minutes(sess["end"])
        return any(fs <= s and e <= fe for fs, fe in day.free) and day.used + sess["minutes"] <= day.cap

    def free_minutes(self, day):
        return max(0, min(sum(e - s for s, e in day.free), day.cap - day.used))

    def pace(self, n):
        """Capacity ahead from day n and the share of it that meets every deadline (all work; mandatory only)."""
        prefix, total = [], 0
        for d in self.day_list[n:]:
            total += self.free_minutes(d)
            prefix.append(total)
        levels = []
        for mandatory in (False, True):
            levels.append(self._level([t for t in self.tasks if not (mandatory and t.optional)], n, prefix))
        return prefix, levels[0], levels[1]

    def _level(self, group, n, prefix):
        demand = {}
        for task in group:
            if task.remaining <= 0:
                continue
            key = self.day_index.get(task.deadline)
            if key is not None and key >= n:
                demand[key] = demand.get(key, 0) + task.remaining
        worst, acc = 0.0, 0
        for key in sorted(demand):
            acc += demand[key]
            available = prefix[key - n]
            worst = max(worst, math.inf if available <= 0 else acc / available)
        return worst

    def ready(self, task, day):
        if task.remaining <= 0 or task.release > day.date or task.deadline < day.date:
            return False
        for prerequisite in task.after:
            if prerequisite not in self.finished:
                return False
            when = self.finished[prerequisite]
            if when is not None and when > day.date:
                return False
        if task.type == "review" and task.item in self.by_item and self.by_item[task.item].remaining > 0:
            return False
        return True

    def not_before(self, task, day):
        """The minute of ``day`` when what this task waits for ends there: its prerequisites."""
        return max((end for item_id in task.after for when, end in self.item_ends.get(item_id, ()) if when == day.date), default=0)

    def not_after(self, task, day):
        """The minute of ``day`` by which the task has to be finished: the hour it is due, on its last day."""
        return task.cutoff if day.date == task.deadline else DAY_END

    def slot_for(self, day, subject, length, not_before=0, not_after=DAY_END):
        """(start, room) of the best free interval: the subject's preferred windows first, then the earliest; never
        extending a run of study beyond the maximum consecutive minutes."""
        prefs = [(to_minutes(a), to_minutes(b)) for a, b in (self.subjects[subject].get("windows") or [])]
        least = min(length, self.settings["min_session_minutes"])
        best = None
        for s, e in subtract(subtract(day.free, 0, not_before), not_after, DAY_END):
            if e - s < least:
                continue
            overlap = [ps for ps, pe in prefs if not (e <= ps or s >= pe)]
            first = max(s, min(max(overlap), e - min(length, e - s))) if overlap else s
            starts = [first] + sorted({pe + self.settings["long_break_minutes"] for _, pe in day.placed
                                       if first < pe + self.settings["long_break_minutes"] < e})
            for begin in starts:
                room = e - begin
                if room < least or not self.chain_ok(day, begin, min(length, room)):
                    continue
                rank = (0 if overlap and begin < max(pe for _, pe in prefs) else 1, 0 if room >= length else 1, begin)
                if best is None or rank < best[0]:
                    best = (rank, begin, room)
                break
        return (best[1], best[2]) if best else (None, 0)

    def place(self, task, day, length, why, rescue=False):
        begin, room = self.slot_for(day, task.subject, length, self.not_before(task, day), self.not_after(task, day))
        if begin is None:
            return False
        length = self.trim(min(length, floor_step(room), floor_step(max(0, day.cap - day.used))), task.remaining)
        if length <= 0 or (task.type == "review" and length < task.remaining and day.date < task.deadline):
            return False  # a review is one session: a short one only when there is no other day for it
        self.put(task, day, begin, length, why, rescue)
        return True

    def put(self, task, day, begin, length, why, rescue=False):
        """Write down a session of the task that starts at ``begin``."""
        if task.type == "review":
            sid = task.key
        elif self.reusable.get(task.key):
            sid = self.reusable[task.key].pop(0)
        elif task.type == "exam-prep":
            sid = self.new_id(task.exam, "p")
        else:
            sid = self.new_id(task.item)
        entry = {"id": sid, "item": task.item, "subject": task.subject, "type": task.type, "title": task.title,
                 "date": day.date.isoformat(), "start": to_hhmm(begin), "end": to_hhmm(begin + length),
                 "minutes": length, "deadline": task.deadline.isoformat(), "hard": bool(task.hard),
                 "optional": bool(task.optional), "locked": False, "exam": task.exam, "why": why}
        if task.catch_up:
            entry["catch_up"] = task.catch_up
        if rescue:
            entry["rescue"] = True
        if length > self.cap_room(day, task.subject):
            entry["over_cap"] = True
            why.append("Goes over the time limit of this subject because the deadline is at risk.")
        self.occupy(day, begin, begin + length, task.subject, length)
        day.items.add(task.key)
        self.sessions.append(entry)
        task.remaining = 0 if task.type == "review" else task.remaining - length
        task.placed += 1
        side = "theory" if task.type in THEORY else "practice" if task.type in PRACTICE else None
        if side:
            self.mix.setdefault(task.subject, {"theory": 0, "practice": 0})[side] += length
        if task.type not in ("review", "exam-prep"):
            self.item_ends.setdefault(task.item, []).append((day.date, begin + length))
            if task.remaining <= 0:
                self.finished[task.item] = self.finish_day(task.item)
                self.spawn_reviews(task.item, self.finished[task.item])

    def trim(self, length, remaining):
        """A length that never leaves less than a minimum session of the item behind (0 when impossible)."""
        least = self.settings["min_session_minutes"]
        if length >= remaining:
            return remaining
        if remaining - length >= least:
            return length if length >= least else 0
        shorter = remaining - least
        return shorter if shorter >= least and shorter <= length else 0

    def sitting(self, sid):
        """The preferred length of a session of the subject."""
        return min(self.subjects[sid].get("session_minutes") or self.settings["session_minutes"],
                   self.settings["max_session_minutes"], self.settings["max_consecutive_minutes"])

    def length_for(self, task, budget_left, room=math.inf):
        target = self.sitting(task.subject)
        least = self.settings["min_session_minutes"]
        if task.remaining <= min(self.settings["max_session_minutes"], self.settings["max_consecutive_minutes"]) \
                and task.remaining - target < least \
                and task.remaining <= min(budget_left + least, room):
            return task.remaining  # finish it in one sitting rather than leave a crumb
        length = min(task.remaining, target, room, floor_step(budget_left) if budget_left >= least else 0)
        return self.trim(length, task.remaining) if length > 0 else 0

    def balance_rank(self, task):
        balance = self.subjects[task.subject].get("balance")
        if balance is None or task.type not in THEORY + PRACTICE:
            return 0
        done = self.mix.get(task.subject, {"theory": 0, "practice": 0})
        total = done["theory"] + done["practice"]
        wants_theory = (done["theory"] / total if total else balance) <= balance
        return 0 if (task.type in THEORY) == wants_theory else 1
