"""Deterministic study scheduler: academic content, constraints and history in, dated study sessions out.

This module is pure: no files, no clock, no network. ``calendar_model.py`` validates the inputs and
``academic_calendar.py`` writes the result; this module only computes, on ``study_time`` (free time), ``study_load``
(work left) and ``timetable`` (placing a session). The same inputs and the same start date always give the same plan.

The algorithm, in the order it runs (``build``):

1. **Time.** For every day from the start date to the horizon, the free intervals are the availability windows of
   that weekday (or of an exception covering the day), minus classes (with their buffer), timed exams and blocking
   events, minus sessions that stay where they are (locked, already logged, or kept by a repair). A day's capacity is
   its free time, capped by the daily maximum.
2. **Work.** Every pending content item of a subject that takes part in automatic planning becomes a task with the
   minutes it still needs (estimate, adjusted by measured pace, minus what the log credits), a deadline (its due
   date or the first exam that covers it, minus a margin; or a soft target), a release date and prerequisites.
   A prerequisite inherits the deadline of what waits for it (``pass_deadlines_back``). Reviews follow finished theory,
   and exam preparation precedes each exam; both are optional work.
3. **Pace.** Each day gets a budget: the smallest share of capacity that still meets every deadline ahead
   (the maximum, over each deadline D, of the work due by D over the capacity until D), plus a buffer. Work is
   therefore spread progressively instead of being packed into the first days or the last ones.
4. **Choice.** Within the budget, the next session goes to the group (subject and deadline) that is furthest behind
   the pace its own deadline requires, weighted by priority; inside a group, syllabus order, prerequisites and the
   subject's theory/practice balance decide. Time that a nearer deadline still needs is not given to other work, and
   a subject with content left gets a turn at least every ``MAX_IDLE_DAYS`` when nothing is urgent. Sessions are cut to
   the preferred length (one a day per item, unless that would not finish it in time), placed in the subject's
   preferred windows when possible, with breaks and a limit on consecutive study.
5. **Rescue and report.** Mandatory work that is still unplaced is placed earliest-deadline-first in any spare
   capacity before its deadline. What still does not fit is reported as a conflict with its shortfall and
   alternatives; it is never silently dropped, and optional work is dropped first and said so. Before reporting it,
   tighter plans are tried (``Tight``), each giving up more comfort: nearest deadline first, sessions as long as the free
   time allows, moving unlocked sessions of the previous plan, and the safety margin. The first that misses least is used.
"""

import math
from datetime import date, timedelta
from typing import NamedTuple

from .study_load import ITEM_KINDS, THEORY, Task, counted, deadline_of, exam_limit, limit_of, studied_minutes
from .study_time import (
    DAY_END, STEP, blocked_intervals, ceil_step, daily_limit, day_windows, floor_step, subtract, to_hhmm, to_minutes,
    weekday)
from .timetable import Day, Timetable

MAX_HORIZON_DAYS = 400
MAX_IDLE_DAYS = 7  # a subject with content left does not go longer than this without study, if nothing is urgent
MAX_SETTLING = 12  # rounds of repair after which a plan that still moves is accepted as it is
KEPT = "Kept where it was: still valid in this revision."


def build(inputs, log, start, previous=None, history_ids=(), mode="repair", today=None, now=None):
    """Plan every session from `start`. Pure and deterministic.

    inputs       normalized inputs (academic_calendar.normalize_inputs)
    log          normalized study log ({"records": [...]})
    start        first date to plan
    previous     sessions of the active version (and logged ones of older versions), or None for a first plan
    history_ids  every session id of every version, so a new session never reuses an old id
    mode         "repair" keeps the sessions of `previous` that are still valid and places only the rest;
                 "full" re-places everything that is not locked or logged
    now          minutes since midnight, when `start` is today: nothing new is placed in the hours already gone

    The plan is settled: planning again with the same inputs changes nothing. Placing the missing work changes how much
    each day needs, so a repair of the new plan could still move something; it is repaired until nothing moves.
    """
    previous = list(previous or [])
    logged = {rec["session"] for rec in log["records"] if rec.get("session") and not rec.get("voided")}
    history = [s for s in previous if s["date"] < start.isoformat() or s["id"] in logged]
    original = {s["id"]: s for s in previous}
    result = _build_with_targets(inputs, log, start, previous, history_ids, mode, today, now)
    for _ in range(MAX_SETTLING):
        before = result
        result = _build_with_targets(inputs, log, start, history + before["sessions"], history_ids, "repair", today, now)
        if {_place_of(s) for s in result["sessions"]} == {_place_of(s) for s in before["sessions"]}:
            break
    for sess in result["sessions"]:
        _compare(sess, original.get(sess["id"]))
    if mode == "repair":
        result["warnings"] += _against_their_order(inputs, previous, result)
    del result["unplanned"], result["due"]
    return result


def _against_their_order(inputs, previous, result):
    """`order` is a preference: a repair keeps what was planned, so Practical 1 can end after Practical 2. Said once, in the
    repair that does it, and not when a date or a prerequisite is what asks for it."""
    def begins(sessions):
        first = {}
        for sess in sessions:
            if sess.get("item") and sess.get("type") not in ("review", "exam-prep"):
                first[sess["item"]] = min(first.get(sess["item"], "9"), sess["date"] + " " + sess["start"])
        return first
    now, was, due, groups, found = begins(result["sessions"]), begins(previous), result["due"], {}, []
    for item in inputs["items"]:
        if item.get("order") is not None and item["id"] in now and item["id"] in due:
            groups.setdefault((item["subject"], item["kind"]), []).append(item)
    names = {s["id"]: s["name"] for s in inputs["subjects"]}
    for (sid, _), group in sorted(groups.items()):
        group.sort(key=lambda i: i["order"])
        for before, after in zip(group, group[1:]):
            one, two = before["id"], after["id"]
            if before["order"] == after["order"] or now[one] < now[two] or (one in was and two in was and was[two] < was[one]):
                continue
            if not before.get("start") and not before.get("after") and due[one] <= due[two]:
                found.append("{}: {} starts on {}, after {} ({}), against their order. If the second needs the first, say it with "
                             "`after`; a full plan (`--full`) places everything again.".format(
                                 names[sid], before["title"], now[one][:10], after["title"], now[two][:10]))
                break  # one for each kind of a subject is enough to look at it
    return found


def _place_of(sess):
    return sess["id"], sess["date"], sess["start"], sess["minutes"], bool(sess.get("over_cap"))


def _compare(sess, old):
    """What to say of a session next to the version the user has: that it stays, or how many times it has moved."""
    sess.pop("moved_from", None)
    sess["why"] = [w for w in sess["why"] if w != KEPT]
    if old is None:
        return
    moved = (old["date"], old["start"]) != (sess["date"], sess["start"])
    sess["moves"] = (old.get("moves") or 0) + (1 if moved else 0)
    if moved:
        sess["moved_from"] = "{} {}".format(old["date"], old["start"])
    elif not sess.get("locked"):
        sess["why"].append(KEPT)


def _build_with_targets(inputs, log, start, *rest):
    """A target is a wish: when required work does not fit before it, the target gives way (twice as far, four times, none)
    and the plan says so, instead of leaving out work that has time before its real deadline."""
    def missing(result):
        return sum(c["missing_minutes"] for c in result["conflicts"] if c["type"] != "suggestion"), sum(m for _, m in result["unplanned"])
    asked = {s["id"]: date.fromisoformat(s["target"]) for s in inputs["subjects"]
             if s.get("target") and s.get("auto") and s["target"] >= start.isoformat()}
    best, moved = _build_in_order(inputs, log, start, *rest), {}
    for times in (2, 4, None, None):
        late = {sid for sid, _ in best["unplanned"]}
        if not late or not asked:
            break
        if late.isdisjoint(asked) or None in moved.values():  # the target of one subject can take the time of another
            late = set(asked)
        for sid in late & set(asked):
            moved[sid] = (start + ((asked[sid] - start).days + 1) * times * timedelta(days=1)).isoformat() if times else None
        subjects = [dict(s, target=moved[s["id"]], asked_target=s["target"]) if s["id"] in moved else s for s in inputs["subjects"]]
        result = _build_in_order(dict(inputs, subjects=subjects), log, start, *rest)
        if missing(result) < missing(best):
            best = result
    for subject in inputs["subjects"]:
        after = sum(s["minutes"] for s in best["sessions"] if s["subject"] == subject["id"] and s["type"] not in ("review", "exam-prep")
                    and not s.get("locked") and subject["id"] in moved and s["date"] > subject["target"])
        if after:
            best["warnings"].append("{}: its target {} cannot be met: {} min are planned after it.".format(
                subject["name"], subject["target"], after))
    return best


def _build_in_order(inputs, log, start, previous, history_ids, mode, today, now):
    """A repair can keep a session whose prerequisite then ends up later (the prerequisite's missed work is placed
    again); such sessions are released and the plan is built again. When work with a deadline does not fit, tighter plans
    are tried, each one giving up more comfort than the one before; the first one that misses the least is used."""
    def attempt(tight=None):
        excluded = set()
        while True:
            result, violations = _Planner(inputs, log, start, previous, history_ids, mode, today or start, now, excluded,
                                          tight).build()
            if not violations - excluded:  # each round releases at least one session more, so this ends
                return result
            excluded |= violations

    def short(result):
        return {c["item"]: c["missing_minutes"] for c in result["conflicts"] if c["type"] in ("deadline", "blocked")}
    def trouble(result):
        """The last deadline of the work that does not fit."""
        return max((date.fromisoformat(c["deadline"]) for c in result["conflicts"] if c.get("item") in short(result)), default=start)
    best = attempt()
    if not short(best):
        return best
    until, no_margin, margin = trouble(best), frozenset(), timedelta(days=inputs["settings"]["deadline_margin_days"])
    for step in ("even", "fill", "release", "margin", "every margin"):
        if step == "every margin":
            no_margin = frozenset(i["id"] for i in inputs["items"])
        for best_fit in (False, True) if step != "even" else (False,):
            while True:
                result = attempt(Tight(until, step != "even", step not in ("even", "fill"), no_margin, best_fit))
                if sum(short(result).values()) < sum(short(best).values()):
                    best = result
                if not short(best):
                    return best
                # what gave way can leave other work, due later, in trouble; and only that work gives up its margin
                seen = until, no_margin
                until = max(until, trouble(result))
                if step == "margin":
                    no_margin |= set(short(result))
                    until = max(until, trouble(best) + margin)
                if seen == (until, no_margin):
                    break
    return best


class Tight(NamedTuple):
    """How a plan makes room for work that does not fit in a comfortable one."""
    until: date                       # the last deadline in trouble: work due by then goes first
    fill: bool = False                # its sessions are as long as the free time allows, not the preferred length
    release: bool = False             # unlocked sessions of the previous plan in those days can move
    no_margin: frozenset = frozenset()  # items planned up to their own deadline, without the safety margin
    best_fit: bool = False            # among work due the same day, first what uses the free time best


class _Planner(Timetable):
    """One attempt at a plan. ``build`` runs the phases in order; each one reads what the earlier ones left:
    tasks for the work still needed, days with their free time, sessions that stay, optional work (reviews and exam
    preparation), the daily loop, a rescue for mandatory work without a place, and the report of what does not fit."""

    def build(self):
        """The plan, and the ids of kept sessions that turned out to be out of order."""
        self.warn_past_targets()
        self.warn_past_exams()
        self.collect_tasks()
        self.lay_out_days()
        self.count_studied()
        self.keep_sessions()
        self.remember_ids()
        self.add_reviews()
        self.add_exam_preparation()
        for n, day in enumerate(self.day_list):
            if self.tight and self.tight.fill and day.date <= self.tight.until:
                self.fill_whole(day)
            if any(t.remaining > 0 for t in self.tasks):
                self.fill(n, day)
        self.rescue()
        self.order_ids()
        self.report_missing()
        self.warn_locked_out_of_order()
        self.sessions.sort(key=lambda x: (x["date"], x["start"], x["id"]))
        for sess in self.sessions:
            sess.setdefault("why", [])
            sess.pop("pace", None)
            pace = self.progress[sess["item"]]["pace"] if sess.get("item") in self.items and sess.get("type") != "review" else 1
            if pace != 1:
                sess["pace"] = pace  # what its minutes are worth when it is recorded
        return {
            "from": self.iso_start, "to": self.end.isoformat(), "sessions": self.sessions, "conflicts": self.conflicts,
            "warnings": self.warnings, "feasible": not any(c["type"] != "suggestion" for c in self.conflicts),
            "progress": self.progress, "factors": {"{}/{}".format(*k): v[0] for k, v in sorted(self.factors.items(), key=str)},
            "summary": summarize(self.sessions, self.subjects),
            "due": {iid: task.due for iid, task in self.by_item.items()},
            "unplanned": [(t.subject, t.remaining) for t in self.tasks if t.remaining > 0 and not t.optional],
        }, self.violations()

    # ---------------------------------------------------------------- phases

    def warn_past_targets(self):
        """A target date that already passed does not limit the plan: say it."""
        for sid in sorted(self.auto):
            target = self.subjects[sid].get("target")
            if target and date.fromisoformat(target) < self.start:
                self.warnings.append("{}: its target {} has passed, so it no longer limits the plan; set a new one or remove "
                                     "it.".format(self.subjects[sid]["name"], target))

    def warn_past_exams(self):
        """Work left over from exams that are all over is still planned, without a deadline: the user may not want it."""
        for sid in sorted(self.auto):
            exams = [x["date"] for x in self.inputs["exams"] if x["subject"] == sid]
            left = [i for i in self.items.values() if i["subject"] == sid and self.progress[i["id"]]["remaining"] > 0]
            if exams and left and max(exams) == self.iso_start:
                self.warnings.append("{}: its last exam is today and {} item{} of content {} not finished; what is left is "
                                     "planned without a deadline.".format(
                                         self.subjects[sid]["name"], len(left), *(("", "is") if len(left) == 1 else ("s", "are"))))
            if exams and left and max(exams) < self.iso_start:
                self.warnings.append("{}: its last exam was on {} and {} item{} of content {} still planned; archive the subject "
                                     "or what you no longer need.".format(self.subjects[sid]["name"], max(exams), len(left),
                                                                          "" if len(left) == 1 else "s", "is" if len(left) == 1 else "are"))

    def collect_tasks(self):
        """A task for each item with work left, and the last day of the plan."""
        given = {iid: n for n, iid in enumerate(self.items)}  # without `order`: theory first, then as the user listed it
        for item in sorted(self.items.values(), key=lambda i: (i["subject"], i.get("order") if i.get("order") is not None else 10**6,
                                                               i["kind"] not in THEORY, given[i["id"]])):
            task = self.task_for(item) if item["subject"] in self.auto else None
            if task is not None:
                self.tasks.append(task)
                self.by_item[item["id"]] = task
        self.pass_deadlines_back()
        soft_end = self.start + timedelta(days=self.settings["horizon_days"] - 1)
        self.end = max([soft_end] + [task.deadline for task in self.tasks if task.hard])
        if (self.end - self.start).days >= MAX_HORIZON_DAYS:
            self.end = self.start + timedelta(days=MAX_HORIZON_DAYS - 1)
            self.warnings.append("Planning stops at {} ({} days ahead); later deadlines are planned in a later revision."
                                 .format(self.end.isoformat(), MAX_HORIZON_DAYS))
        for task in self.tasks:
            if task.deadline is None or task.deadline > self.end:
                task.hard = bool(task.hard and task.deadline is not None and task.deadline <= self.end)
                task.deadline = task.deadline if task.deadline and task.deadline <= self.end else self.end
                task.deadline_why = task.deadline_why or "no deadline: planned within {} days".format(self.settings["horizon_days"])

    def pass_deadlines_back(self):
        """What a deadline waits for is due by then too, however far back the chain of prerequisites goes."""
        pending = [t for t in self.tasks if t.hard and not t.optional]
        while pending:
            task = pending.pop()
            for before in (self.by_item[a] for a in task.after if a in self.by_item):
                in_time = before.release <= task.deadline  # otherwise it cannot help, and a deadline of its own stays
                later = not before.hard or (in_time and before.due > task.due)
                if later or before.optional:
                    if later:
                        before.deadline, before.cutoff = task.due if in_time else (before.release, DAY_END)
                        before.deadline_why = "{} waits for it: {}".format(task.title, task.deadline_why)
                    before.hard, before.optional = True, False
                    if before.release <= task.deadline:
                        pending.append(before)
        pending = [t for t in self.tasks if t.limit and not t.optional]
        while pending:
            task = pending.pop()
            for before in (self.by_item[a] for a in task.after if a in self.by_item):
                if before.release <= task.limit[0] and (before.limit is None or before.limit[:2] > task.limit[:2]):
                    before.limit = (*task.limit[:2], "{} waits for it and {}".format(task.title, task.limit[2]))
                    pending.append(before)

    def last_day(self, item):
        """The last day with time to study an item before it is due, when it is due at an hour: work for noon is not
        planned that evening."""
        if not item.get("due") or not item.get("due_time"):
            return None
        due = date.fromisoformat(item["due"])
        free = subtract(day_windows(self.inputs, due), to_minutes(item["due_time"]), DAY_END)
        if self.now is not None and due == self.start == self.today:
            free = subtract(free, 0, ceil_step(self.now))
        for blocked in blocked_intervals(self.inputs, due):
            free = subtract(free, *blocked)
        return due if any(e - s >= self.settings["min_session_minutes"] for s, e in free) else due - timedelta(days=1)

    def task_for(self, item):
        """The task that plans what is left of an item, or None when nothing can be planned."""
        state = self.progress[item["id"]]
        if state["remaining"] <= 0:
            return None
        given_up = any(rec.get("item") == item["id"] and rec["status"] == "cancelled" and rec["date"] == self.iso_start
                       for rec in self.logged.values())
        first = self.start + timedelta(days=1 if given_up else 0)  # "I can't tonight" is not an invitation to try later tonight
        possible = max(first, date.fromisoformat(item["start"])) if item.get("start") else first
        deadline, hard, why = deadline_of(item, self.subjects[item["subject"]], self.exams_of, self.settings, self.start, possible,
                                        margin=not (self.tight and item["id"] in self.tight.no_margin), last=self.last_day(item))
        if deadline is not None and deadline < self.start:
            if hard:
                self.conflicts.append({"type": "past-deadline", "item": item["id"], "subject": item["subject"],
                                       "deadline": deadline.isoformat(), "missing_minutes": state["remaining"],
                                       "message": "{}: {} with {} min of work left. Record it as done, give it a new due date, "
                                                  "or archive it.".format(item["title"], "there is no study time before it is due today at "
                                                  + item["due_time"] if item.get("due") == self.iso_start and item.get("due_time")
                                                  else "its deadline ({}) has passed".format(deadline.isoformat()), state["remaining"])})
                item = dict(item, due=None, due_time=None)
                if item["kind"] in ("assignment", "project") or not limit_of(item, self.exams_of, self.start):
                    return None  # to hand in late or not is the user's decision; what a later exam asks is still studied
                deadline, hard, why = deadline_of(item, self.subjects[item["subject"]], self.exams_of, self.settings, self.start, possible)
            else:
                deadline, hard, why = None, False, None
        missed = [s for s in self.previous if s.get("item") == item["id"] and s["date"] < self.iso_start
                  and s.get("type") not in ("review", "exam-prep")
                  and (s["id"] not in self.logged or self.logged[s["id"]]["status"] in ("missed", "cancelled", "deferred"))]
        release = first if deadline is None else min(first, deadline)  # unless it is due today
        if item.get("start") and date.fromisoformat(item["start"]) > release:
            release = date.fromisoformat(item["start"])
        for rec in self.logged.values():
            if rec.get("item") == item["id"] and rec["status"] == "deferred" and rec.get("until"):
                release = max(release, date.fromisoformat(rec["until"]))
        # what is left is planned as at least one minimum-length session: no five-minute crumbs
        remaining = max(ceil_step(state["remaining"]), min(self.settings["min_session_minutes"], state["estimate"]))
        task = Task(key=item["id"], item=item["id"], subject=item["subject"], type=item["kind"], title=item["title"],
                    remaining=remaining, deadline=deadline, hard=hard, optional=bool(item.get("optional")),
                    release=release, after=tuple(a for a in item.get("after") or () if a in self.items),
                    order=item.get("order") if item.get("order") is not None else 10**6, deadline_why=why,
                    limit=limit_of(item, self.exams_of, self.start),
                    catch_up=missed[-1]["id"] if missed else None, seq=len(self.tasks),
                    cutoff=to_minutes(item["due_time"]) if item.get("due_time") and deadline is not None
                    and item.get("due") == deadline.isoformat() else None)
        task.spawned = state["credited"] > 0  # already started: finish it before opening the next one
        return task

    def lay_out_days(self):
        """Each day's free time: availability without classes, exams and events, up to the daily limit."""
        self.days, self.day_list = {}, []
        cursor = self.start
        while cursor <= self.end:
            free = day_windows(self.inputs, cursor)
            for s, e in blocked_intervals(self.inputs, cursor):
                free = subtract(free, s, e)
            cap = min(sum(e - s for s, e in free), daily_limit(self.settings, cursor))
            day = Day(cursor, free, cap)
            self.days[cursor] = day
            self.day_list.append(day)
            cursor += timedelta(days=1)
        self.day_index = {d.date: n for n, d in enumerate(self.day_list)}

    def count_studied(self):
        """Study already recorded counts for the subject's caps (keep_sessions adds the planned sessions from today on)."""
        for rec in counted(self.log):
            planned = self.prev_by_id.get(rec.get("session"))
            minutes = studied_minutes(rec, self.prev_by_id)
            if minutes and not (planned and planned["date"] >= self.iso_start and not self.studied_another_day(rec, planned)):
                when = date.fromisoformat(rec["date"])
                self.count(when, rec.get("subject"), minutes)
                if when in self.days:  # studied today outside the plan: it is part of the day's maximum
                    self.days[when].used += minutes

    @staticmethod
    def studied_another_day(rec, planned):
        """A session planned for one day and studied on another: its time counts on the day it was studied."""
        studied = rec["status"] in ("completed", "partial") or rec["status"] == "in-progress" and rec.get("timer")
        return studied and rec["date"] != planned["date"]

    def keep_sessions(self):
        """Sessions that stay: logged ones occupy their time, locked ones stay, and a repair keeps the valid ones."""
        # what already happened takes its time first, then what the user locked, then the rest
        own = lambda x: x.get("locked") or (x.get("manual") and not x.get("item"))  # noqa: E731 - nothing else would plan it
        first = lambda x: 0 if x["id"] in self.logged else 1 if own(x) else 2  # noqa: E731
        for sess in sorted(self.previous, key=lambda x: (first(x), x["date"], x["start"], x["id"])):
            if sess["date"] < self.iso_start:
                continue
            day = self.days.get(date.fromisoformat(sess["date"]))
            rec = self.logged.get(sess["id"])
            s, e = to_minutes(sess["start"]), to_minutes(sess["end"])
            if rec is not None:
                if self.studied_another_day(rec, sess):
                    continue
                if day is not None and rec["status"] in ("completed", "partial", "in-progress"):
                    self.occupy(day, s, e, sess["subject"], sess["minutes"], kept=True)
                    task = self.by_item.get(sess.get("item")) if sess.get("type") not in ("review", "exam-prep") else None
                    if rec["status"] == "in-progress" and task is not None:
                        # being studied now: it is not planned twice, and what the timer counted is already off its item
                        self.credit(task, day, e, max(0, sess["minutes"] - studied_minutes(rec, self.prev_by_id)))
                elif day is not None:
                    day.free = subtract(day.free, s, e)  # the user could not study at that time: not offered again
                continue  # logged sessions are history: they stay in their version and are not copied
            task = self.by_item.get(sess.get("item")) if sess.get("type") not in ("review", "exam-prep") else None
            if own(sess):
                self.keep_locked(sess, task, day, s, e)
            elif self.tight and self.tight.release and sess["date"] <= self.tight.until.isoformat():
                pass  # it is placed again, after what is due first
            elif self.mode == "repair" and day is not None and sess["id"] not in self.excluded and sess["subject"] in self.auto:
                self.keep_valid(sess, task, day, s)
        for task in self.tasks:
            if 0 < task.remaining < self.settings["min_session_minutes"] and task.placed:
                self.absorb_leftover(task)
            if task.remaining <= 0:
                self.finished[task.item] = self.finish_day(task.item)
        if self.now is not None and self.start == self.today:
            first = self.day_list[0]
            first.free = subtract(first.free, 0, ceil_step(self.now))

    def credit(self, task, day, end, minutes):
        """A session of the task that stays on ``day`` until ``end``."""
        task.remaining = max(0, task.remaining - minutes)
        task.placed += 1
        day.items.add(task.key)
        self.item_ends.setdefault(task.item, []).append((day.date, end))

    def absorb_leftover(self, task):
        """Less than a session is left after the ones that stay (it took a bit longer than planned): the last one is
        extended if there is room; otherwise a session of the minimum length is planned, never a crumb."""
        last = max((s for s in self.sessions if s.get("item") == task.item and self.stay.get(s["id"]) == "kept"
                    and s.get("type") not in ("review", "exam-prep")), key=lambda s: (s["date"], s["start"]), default=None)
        extra, settings = task.remaining, self.settings
        if last is not None:
            day = self.days[date.fromisoformat(last["date"])]
            s, e = to_minutes(last["start"]), to_minutes(last["end"])
            free = day_windows(self.inputs, day.date)
            for blocked in blocked_intervals(self.inputs, day.date):
                free = subtract(free, *blocked)
            others = [p for p in day.placed if p != (s, e)]
            placed, day.placed = day.placed, others
            fits = (e + extra <= self.not_after(task, day) and any(fs <= s and e + extra <= fe for fs, fe in free)
                    and all(pe <= s or ps >= e + extra + settings["break_minutes"] for ps, pe in others)
                    and last["minutes"] + extra <= settings["max_session_minutes"] and day.used + extra <= day.cap
                    and extra <= self.cap_room(day, task.subject, task.hard) and self.chain_ok(day, s, e + extra - s))
            day.placed = placed
            if fits:
                day.placed = others
                day.used, day.kept = day.used - last["minutes"], day.kept - last["minutes"]
                self.count(day.date, task.subject, -last["minutes"])
                last.update(minutes=last["minutes"] + extra, end=to_hhmm(e + extra))
                last["why"].append("{} min longer: the content is taking more time than planned.".format(extra))
                self.occupy(day, s, e + extra, task.subject, last["minutes"], kept=True)
                self.item_ends[task.item].append((day.date, e + extra))
                task.remaining = 0
                return
        task.remaining = settings["min_session_minutes"]

    def keep_locked(self, sess, task, day, s, e):
        """The user put it there: it stays, even over a class (with a warning). After the moment it was for, it does not
        count as work done in time."""
        exam = next((x for x in self.inputs["exams"] if x["id"] == sess.get("exam")), None) if sess.get("type") == "exam-prep" else None
        limit = task.limit if task is not None else exam_limit(exam) if exam else None
        if sess.get("type") == "review" and sess.get("item") in self.items:
            limit = limit_of(self.items[sess["item"]], self.exams_of, self.start)
            limit = limit if limit and limit[0] >= self.start else None
        if day is not None and any(not (e <= ps or s >= pe) for ps, pe in day.placed):
            limit = (day.date, -1, "another session is at the same time")
        elif sess.get("exam") and exam is None:
            limit = (date.min, 0, "its exam is no longer in the calendar")
        if limit and (date.fromisoformat(sess["date"]), e) > limit[:2]:
            what = "does not count" if limit[1] < 0 or limit[0] == date.min else "is too late"
            self.warnings.append("Locked session {} on {} {} {}: {}. It stays where you put it, but the work is planned "
                                 "as if it were not there.".format(sess["title"], sess["date"], sess["start"], what, limit[2]))
            self.idle.add(sess["id"])
            task = exam = None
        elif sess.get("item") in self.items and sess.get("type") != "review" and self.progress[sess["item"]]["remaining"] <= 0:
            self.warnings.append("Locked session {} on {} {} is for work that is already finished; it stays where you put it. "
                                 "Record it as cancelled if you do not need it.".format(sess["title"], sess["date"], sess["start"]))
            self.idle.add(sess["id"])
        if exam:
            self.prep_kept[exam["id"]] = self.prep_kept.get(exam["id"], 0) + sess["minutes"]
        if day is not None:
            inside = any(fs <= s and e <= fe for fs, fe in day_windows(self.inputs, day.date))
            clash = any(not (e <= bs or s >= be) for bs, be in blocked_intervals(self.inputs, day.date))
            if clash or not inside:
                self.warnings.append("Locked session {} on {} {} {}; it stays where you put it.".format(
                         sess["title"], sess["date"], sess["start"],
                         "overlaps a class, exam or event" if clash else "is outside your availability"))
            self.occupy(day, s, e, sess["subject"], sess["minutes"], kept=True)
            if task is not None:
                self.credit(task, day, e, sess["minutes"])
        else:  # after the last day of the plan
            self.count(date.fromisoformat(sess["date"]), sess["subject"], sess["minutes"])
            if task is not None:
                task.remaining = max(0, task.remaining - sess["minutes"])
                self.item_ends.setdefault(task.item, []).append((date.fromisoformat(sess["date"]), e))
        self.sessions.append(dict(sess))
        self.stay[sess["id"]] = "locked"

    def keep_valid(self, sess, task, day, s):
        """Keep a session of the previous version where it was, unless it no longer makes sense there."""
        kind = sess.get("type")
        if kind == "review":
            if sess.get("item") not in self.items or not self.fits(day, sess):
                return
        elif kind == "exam-prep":
            exam = next((x for x in self.inputs["exams"] if x["id"] == sess.get("exam")), None)
            if exam is None or exam["date"] <= sess["date"] or not self.fits(day, sess):
                return
            self.prep_kept[exam["id"]] = self.prep_kept.get(exam["id"], 0) + sess["minutes"]
        else:
            if task is None or task.remaining <= 0:
                return
            if day.date > task.deadline or day.date < task.release or not self.fits(day, sess) \
                    or to_minutes(sess["end"]) > self.not_after(task, day):
                return
        # a session with little left to do stays, shorter but never under the minimum
        minutes = sess["minutes"] if task is None else min(sess["minutes"], max(task.remaining, self.settings["min_session_minutes"]))
        if minutes < self.settings["min_session_minutes"] and task is not None and task.remaining > minutes:
            return
        if minutes > self.cap_room(day, sess["subject"]) and not sess.get("over_cap"):
            return  # the cap is new, or other study took its place
        kept = dict(sess, why=list(sess.get("why") or []))
        if minutes < sess["minutes"]:
            kept.update(minutes=minutes, end=to_hhmm(s + minutes))
        self.occupy(day, s, s + minutes, sess["subject"], minutes, kept=True)
        if task is not None:
            self.credit(task, day, s + minutes, minutes)
        self.sessions.append(kept)
        self.stay[sess["id"]] = "kept"

    def remember_ids(self):
        """Ids of dropped sessions, to give them to the ones that replace them."""
        self.reusable = {}
        for sess in sorted(self.previous, key=lambda x: (x["date"], x["start"], x["id"])):
            if sess["date"] >= self.iso_start and sess["id"] not in self.logged and sess["id"] not in self.stay:
                if sess.get("type") == "exam-prep":
                    self.reusable.setdefault((sess.get("exam") or "") + "@p", []).append(sess["id"])
                elif sess.get("type") != "review":
                    self.reusable.setdefault(sess.get("item"), []).append(sess["id"])

    def order_ids(self):
        """The new sessions of the same work take their ids in the order they happen, so that planning again does not
        exchange them."""
        groups = {}
        for sess in self.sessions:
            if sess["id"] not in self.stay and sess["type"] != "review":
                groups.setdefault((sess["type"] == "exam-prep", sess["exam"] or sess["item"]), []).append(sess)
        before = {s["id"]: (0, s["date"], s["start"]) for s in self.previous}
        for group in groups.values():
            ids = sorted((s["id"] for s in group), key=lambda i: before.get(i, (1, int(i.rpartition("@")[2].lstrip("p")))))
            for sess, sid in zip(sorted(group, key=lambda s: (s["date"], s["start"])), ids):
                sess["id"] = sid

    def add_reviews(self):
        """Spaced reviews of what is finished already or by a session that stays."""
        self.planned_ids = {s["id"] for s in self.sessions}
        for item_id, state in sorted(self.progress.items()):
            item = self.items.get(item_id)
            if item and item["subject"] in self.auto and state["remaining"] <= 0 and state.get("done_date"):
                self.spawn_reviews(item_id, date.fromisoformat(state["done_date"]))
        for task in list(self.tasks):
            if task.type not in ("review", "exam-prep") and task.remaining <= 0 and self.finished.get(task.item):
                self.spawn_reviews(task.item, self.finished[task.item])

    def add_exam_preparation(self):
        """Time to prepare each exam, in proportion to what it covers and in the days before it."""
        if self.settings["exam_prep_ratio"] > 0:
            for exam in sorted(self.inputs["exams"], key=lambda x: (x["date"], x["id"])):
                day = date.fromisoformat(exam["date"])
                if exam["subject"] not in self.auto or day <= self.start or day > self.end + timedelta(days=1):
                    continue
                covered = exam.get("covers") or [i for i in self.items if self.items[i]["subject"] == exam["subject"]]
                minutes = ceil_step(sum(self.progress[i]["estimate"] for i in covered if i in self.progress) * self.settings["exam_prep_ratio"])
                done = sum(r.get("minutes") or r.get("planned") or 0 for r in self.logged.values()
                           if (r.get("session") or "").startswith(exam["id"] + "@p") and r["status"] in ("completed", "partial"))
                minutes = ceil_step(max(0, minutes - done - self.prep_kept.get(exam["id"], 0)))
                if minutes < self.settings["min_session_minutes"]:
                    if minutes and not done and exam["id"] not in self.prep_kept:
                        self.warnings.append("No preparation time for {} ({}): it covers too little for a session of {} min; add "
                                             "one yourself if you want it.".format(exam.get("title") or exam["kind"], exam["date"],
                                                                                   self.settings["min_session_minutes"]))
                    continue
                self.tasks.append(Task(key=exam["id"] + "@p", item=None, subject=exam["subject"], type="exam-prep",
                                       title="Prepare · " + (exam.get("title") or exam["kind"]), remaining=minutes,
                                       deadline=day - timedelta(days=1), hard=False, optional=True,
                                       release=max(self.start, day - timedelta(days=self.settings["exam_prep_days"])), order=-2,
                                       exam=exam["id"], seq=len(self.tasks),
                                       deadline_why="preparation for {} on {}".format(exam.get("title") or exam["kind"], exam["date"])))

    def fill(self, n, day):
        """Place the day's study: the budget is the share of its free time that meets every deadline ahead."""
        capacity = self.free_minutes(day)
        if capacity <= 0:
            return
        prefix, level, mandatory_level = self.pace(n)
        overloaded = mandatory_level > 1
        # the budget covers the whole day's study: sessions that stay where they are already use part of it
        total = capacity + day.kept
        budget = total if overloaded or level > 1 else min(total, ceil_step(level * (1 + self.settings["buffer"]) * total))
        if any(self.ready(t, day) for t in self.tasks):
            budget = max(budget, min(total, self.settings["session_minutes"]))
        spent, guard = day.kept, 0
        while spent < budget and guard < 96:
            guard += 1
            budget_left = budget - spent
            gone = capacity - self.free_minutes(day)
            left = [p - gone for p in prefix]
            spare = self.spare(n, left)
            candidates = self.candidates(n, day, left, capacity, overloaded, spare)
            if not candidates:
                break
            placed = False
            # time that a nearer deadline needs is not given to other work, unless that work cannot use it today
            for protect, (rank, ready_tasks, need) in [(p, c) for p in (True, False) for c in candidates]:
                for task in ready_tasks:
                    room = self.cap_room(day, task.subject, rank[0] < 0 and task.hard)
                    if protect:
                        room = min(room, self.not_needed_before(task, spare))
                    length = self.length_for(task, budget_left, room)
                    if length <= 0:
                        continue
                    share_text = "{:.0%}".format(min(need, 1)) if need != math.inf else "all"
                    why = ["{} needs {} of your free time until {} ({}).".format(
                        self.subjects[task.subject]["name"], share_text, task.deadline.isoformat(), task.deadline_why)]
                    if task.catch_up:
                        why.append("Catches up on {} (missed or not recorded).".format(task.catch_up))
                    why.append("Overloaded period: the day's whole free time is used." if overloaded else
                               "Day budget {} of {} free min (pace {:.0%} + {:.0%} buffer).".format(
                                   budget, total, min(level, 1), self.settings["buffer"]))
                    if self.place(task, day, length, why):
                        spent += length
                        placed = True
                        break
                if placed:
                    break
            if not placed:
                break

    def fill_whole(self, day):
        """Give the day's free time to the work due by the date in trouble, nearest deadline first, leaving no useless gaps."""
        settings = self.settings
        longest = min(settings["max_session_minutes"], settings["max_consecutive_minutes"])
        while True:
            options = []
            for task in self.tasks:
                if not task.hard or task.optional or task.deadline > self.tight.until or not self.ready(task, day):
                    continue
                place = self.longest_place(task, day, longest)
                if place is not None:
                    begin, length, wasted = place
                    fit = (wasted, -length) if self.tight.best_fit else ()
                    last_day = task.item in self.tight.no_margin  # the others due that day still have their margin
                    options.append(((begin, task.due, not last_day, fit, task.order, task.seq), task, begin, length))
            if not options:
                return
            _, task, begin, length = min(options, key=lambda o: o[0])
            self.put(task, day, begin, length, ["The time until {} is tight: this uses all the free time there is ({}).".format(
                task.deadline.isoformat(), task.deadline_why)])

    def longest_place(self, task, day, longest):
        """(start, minutes, minutes of the gap that no session can use afterwards) of the earliest place for a task."""
        least, rest = self.settings["min_session_minutes"], self.settings["long_break_minutes"]
        for s, e in subtract(subtract(day.free, 0, self.not_before(task, day)), self.not_after(task, day), DAY_END):
            for begin in [s] + sorted(pe + rest for _, pe in day.placed if s < pe + rest < e):
                room = floor_step(min(e - begin, day.cap - day.used))
                length = self.trim(min(room, longest, task.remaining), task.remaining)
                while length > 0 and not self.chain_ok(day, begin, length):
                    length = self.trim(length - STEP, task.remaining)
                if length > 0:
                    after = e - begin - length
                    return begin, length, 0 if after - self.settings["break_minutes"] >= least else after
        return None

    def spare(self, n, prefix):
        """For each hard deadline from day n on: (its day, the minutes until then that the work due by then leaves free)."""
        hard = {}
        for task in self.tasks:
            if task.hard and not task.optional and task.remaining > 0 and self.day_index.get(task.deadline, -1) >= n:
                hard.setdefault(self.day_index[task.deadline], []).append(task)
        out, needed = [], 0
        for key in sorted(hard):
            for task in hard[key]:
                first = self.day_index.get(task.release, 0)
                before = prefix[first - 1 - n] if first > n else 0     # it cannot use the time before its release
                needed += min(task.remaining, max(0, prefix[key - n] - before))
            out.append((key, prefix[key - n] - needed))
        return out

    def not_needed_before(self, task, spare):
        """Minutes the task can take, with a break, without using the time of work due before it."""
        own = self.day_index[task.deadline] if task.hard and not task.optional else math.inf
        others = [free for key, free in spare if key < own]
        if others and self.tight:
            return 0
        return max(0, floor_step(min(others) - self.settings["break_minutes"])) if others else math.inf

    def candidates(self, n, day, prefix, capacity, overloaded, spare):
        """What could be studied now, best first: (rank, the subject's tasks in order, share of the time they need)."""
        groups = {}
        # the days to prepare an exam are few: what has no deadline waits
        preparing = any(t.type == "exam-prep" and self.ready(t, day) for t in self.tasks)
        for task in self.tasks:
            if task.remaining > 0 and not task.optional:
                groups.setdefault(task.subject, []).append(task)
        candidates = []
        for sid, group in groups.items():
            ready_tasks = [t for t in group if self.ready(t, day)]
            if preparing:
                ready_tasks = [t for t in ready_tasks if t.hard] or ([] if overloaded else ready_tasks)
            if not ready_tasks:
                continue
            can_wait = preparing and not ready_tasks[0].hard
            need = self._level(group, n, prefix)
            due = min((self.day_index[t.deadline] for t in ready_tasks if t.hard), default=None)
            another = self.settings["min_session_minutes"] + self.settings["break_minutes"]
            critical = due is not None and (need >= 0.9 or (self.tight and due == spare[0][0])
                                            or any(key == due and free < another for key, free in spare))
            if not critical:  # one sitting per item and day, if the days left are enough for the rest
                ready_tasks = [t for t in ready_tasks if t.key not in day.items or self.behind(t, n)]
                if not ready_tasks:
                    continue
            subject = self.subjects[sid]
            if not critical and subject.get("days") and weekday(day.date) not in subject["days"]:
                continue
            share = self.subject_minutes.get((sid, day.date), 0) / max(capacity, 1)
            score = (need if need != math.inf else 10.0) * self.weight.get(sid, 1) - share
            ready_tasks.sort(key=lambda t: (t.due, 0 if (t.placed or t.spawned or t.catch_up) else 1,
                                            self.balance_rank(t), t.order, t.seq))
            soonest = min(t.deadline for t in ready_tasks)
            pressing = critical or need >= 0.5 or (soonest - day.date).days <= 2
            idle = self.idle_days(sid, day)
            turn = (3, 0) if can_wait else (0, 0) if pressing else (1, -idle) if idle >= MAX_IDLE_DAYS else (2, 0)
            candidates.append(((-1 if critical else 0, turn, -round(score, 6), soonest, sid), ready_tasks, need))
        if not overloaded:
            for task in self.tasks:
                if task.optional and task.remaining > 0 and self.ready(task, day):
                    need = self._level([task], n, prefix)
                    urgency = (need if need != math.inf else 10.0) * 0.5 + (0.5 if task.deadline <= day.date else 0)
                    turn = (0, 1) if task.type == "exam-prep" else (2, 0)
                    candidates.append(((0, turn, -round(urgency, 6), task.deadline, task.key), [task], need))
        return sorted(candidates, key=lambda c: c[0])

    def behind(self, task, n):
        """Whether one sitting on each of the days after day n is not enough for what is left of the task."""
        if not task.hard:
            return False
        least, sitting = self.settings["min_session_minutes"], self.sitting(task.subject)
        days = sum(1 for d in self.day_list[n + 1:self.day_index[task.deadline] + 1] if self.free_minutes(d) >= least)
        return task.remaining > sitting * days

    def idle_days(self, sid, day):
        """Days since the subject was last studied (or since a week before the start, when it was not), up to four weeks."""
        first = (day.date - self.start).days + MAX_IDLE_DAYS
        return next((n for n in range(min(first, 28)) if self.subject_minutes.get((sid, day.date - timedelta(days=n)))), min(first, 28))

    def rescue(self):
        """Mandatory work still unplaced goes into spare time before its deadline (EDF), as late as possible so it stays
        in syllabus order, or as early as possible when other unplaced work waits for it. Then exam preparation, work without
        a deadline and the rest of the optional work: what the budget of a day left out still fits in its free time."""
        rank = lambda t: 0 if t.hard and not t.optional else 1 if t.type == "exam-prep" else 2 if not t.optional else 3  # noqa: E731
        for task in sorted((t for t in self.tasks if t.remaining > 0), key=lambda t: (rank(t), t.due, t.order, t.seq)):
            waited_for = any(other.remaining > 0 and task.item in other.after for other in self.tasks)
            for day in (self.day_list if waited_for else reversed(self.day_list)):
                if task.remaining <= 0:
                    break
                while self.ready(task, day) and self.free_minutes(day) >= min(task.remaining, self.settings["min_session_minutes"]):
                    length = self.trim(min(task.remaining, self.settings["max_session_minutes"], self.settings["max_consecutive_minutes"],
                                           floor_step(self.free_minutes(day)), self.cap_room(day, task.subject, task.hard)), task.remaining)
                    if length <= 0 or not self.place(task, day, length, ["Placed in spare time so that it is done by {} ({}).".format(
                            task.deadline.isoformat(), task.deadline_why)], rescue=True):
                        break

    def report_missing(self):
        """What does not fit: a conflict when it had to, a warning when it was optional or had no deadline."""
        for task in sorted(self.tasks, key=lambda t: not (t.hard and t.release > t.deadline)):  # what cannot begin in time goes first
            if task.remaining <= 0:
                continue
            name = self.subjects[task.subject]["name"]
            if task.optional and task.placed and task.remaining < self.settings["min_session_minutes"]:
                continue  # a crumb of what is planned
            if task.optional:
                self.warnings.append("{}: {} min of {} did not fit before {} and were left out.".format(
                         name, task.remaining, "review" if task.type == "review" else "exam preparation"
                         if task.type == "exam-prep" else "optional work ({})".format(task.title), task.deadline.isoformat()))
            elif task.hard:
                if task.release > task.deadline:
                    self.conflicts.append({"type": "release-after-deadline", "item": task.item, "subject": task.subject,
                                           "deadline": task.deadline.isoformat(), "missing_minutes": task.remaining,
                                           "message": "{} becomes available on {} but is due by {}.".format(
                                               task.title, task.release.isoformat(), task.deadline.isoformat())})
                    continue
                late = (self.finished.get(a, date.max) for a in task.after)  # None: finished before the start
                blocked = [a for a, when in zip(task.after, late) if when is not None and when > task.deadline]
                self.conflicts.append({
                         "type": "blocked" if blocked else "deadline", "item": task.item, "subject": task.subject,
                         "deadline": task.deadline.isoformat(), "missing_minutes": task.remaining,
                         "message": ("{}: waits for {}, which is not finished before {}.".format(
                             task.title, ", ".join(blocked), task.deadline.isoformat()) if blocked else
                             "{} ({}): {} min do not fit before {} ({}).".format(
                                 task.title, name, task.remaining, task.deadline.isoformat(), task.deadline_why))})
            else:
                self.warnings.append("{} ({}): {} min are not planned within the next {} days (no deadline).".format(
                         task.title, name, task.remaining, (self.end - self.start).days + 1))
        if self.conflicts:
            self.conflicts.extend(_overload_report(self.conflicts, self.subjects, self.day_list))

    def first_and_last(self):
        """When the first and the last session of each item begin."""
        first, last = {}, {}
        for sess in self.sessions:
            if sess.get("item") and sess.get("type") not in ("review", "exam-prep") and sess["id"] not in self.idle:
                when = sess["date"] + " " + sess["start"]
                first[sess["item"]] = min(first.get(sess["item"], when), when)
                last[sess["item"]] = max(last.get(sess["item"], when), when)
        return first, last

    def warn_locked_out_of_order(self):
        """A locked session is not moved, not even when what it needs is studied later: say it."""
        last = self.first_and_last()[1]
        for sess in self.sessions:
            item = self.items.get(sess.get("item"))
            if self.stay.get(sess["id"]) != "locked" or item is None:
                continue
            if item.get("start") and sess["date"] < item["start"] and sess["id"] not in self.idle:
                self.warnings.append("Locked session {} on {} {} is before its content is available ({}); it stays where you put "
                                     "it.".format(sess["title"], sess["date"], sess["start"], item["start"]))
            for other in [item["id"]] if sess.get("type") == "review" else item.get("after") or ():
                if other in self.items and (other not in self.finished or last.get(other, "") > sess["date"] + " " + sess["start"]):
                    self.warnings.append("Locked session {} on {} {} comes before {} is finished; it stays where you put it.".format(
                        sess["title"], sess["date"], sess["start"], self.items[other]["title"]))

    def violations(self):
        """Kept sessions whose order is no longer valid: a prerequisite or the reviewed item now ends later, or earlier
        content of the subject (by its ``order``) would begin more than a week after it. And content without a deadline in the
        days of an exam's preparation that found no room."""
        first, last = self.first_and_last()
        least = self.settings["min_session_minutes"]
        short = [t for t in self.tasks if t.type == "exam-prep" and t.remaining >= least]
        gives_room = lambda s, day: day and any(t.release <= day.date <= t.deadline and self.cap_room(day, t.subject) >= least for t in short)  # noqa: E731
        violations = {s["id"] for s in self.sessions if short and self.stay.get(s["id"]) == "kept" and not s.get("hard") and s.get("type") in ITEM_KINDS
                      and s["minutes"] >= least and gives_room(s, self.days.get(date.fromisoformat(s["date"])))}
        for sess in self.sessions:
            if self.stay.get(sess["id"]) != "kept":
                continue
            when = sess["date"] + " " + sess["start"]
            if sess.get("type") == "review":
                needed = [sess["item"]]
                done = self.finished.get(sess["item"]) or self.progress[sess["item"]]["done_date"]  # today's plan or the log
                if done and self.after_the_final(sess["item"], done, date.fromisoformat(sess["date"])):
                    violations.add(sess["id"])
            elif sess.get("item") in self.items:
                needed = [a for a in self.items[sess["item"]].get("after") or () if a in self.items]
                late = (date.fromisoformat(sess["date"]) + timedelta(days=MAX_IDLE_DAYS)).isoformat()
                if any(first[other][:10] > late for other in self.studied_before(sess["item"], when) if other in first):
                    violations.add(sess["id"])
            else:
                needed = []
            for other in needed:
                if other not in self.finished or (other in last and last[other] > when):
                    violations.add(sess["id"])
        return violations

    def studied_before(self, item_id, when):
        """Content of the same subject and kind that comes before an item not started yet and could begin by then."""
        task = self.by_item.get(item_id)
        if task is None or task.spawned:
            return []
        return [t.item for t in self.by_item.values()
                if t.subject == task.subject and t.order < task.order and (t.type in THEORY) == (task.type in THEORY)
                and t.deadline <= task.deadline and t.release.isoformat() <= when[:10]]


def _overload_report(conflicts, subjects, day_list):
    """Alternatives for the user when mandatory work does not fit."""
    worst = {}
    for c in conflicts:  # what passed its due date and does not fit before the exam either is the same work
        key = c.get("item") or id(c)
        worst[key] = max(worst.get(key, 0), c.get("missing_minutes", 0))
    missing = sum(worst.values())
    latest = max(c["deadline"] for c in conflicts if c.get("deadline"))
    days_with_time = max(1, sum(1 for d in day_list if d.date.isoformat() <= latest and d.cap > 0))
    short = {c["subject"] for c in conflicts if c.get("subject")}
    others = sorted((s for s in subjects.values() if s.get("auto") and s["id"] not in short and not s.get("archived")),
                    key=lambda s: (s.get("priority") or 3, s["id"]))
    options = ["Add about {} min of study time per available day until {} (availability or daily maximum).".format(
        ceil_step(missing / days_with_time), latest)]
    if others:
        options.append("Pause or lower the priority of {} so the nearest deadlines get their time.".format(
            ", ".join(s["name"] for s in others[:3])))
    options.append("Lower estimates you know are too high, mark content as optional, or archive it.")
    options.append("Ask whether a deadline can move, or accept the plan knowing that {} min are missing.".format(missing))
    return [{"type": "suggestion", "missing_minutes": missing, "until": latest, "options": options,
             "message": "{} min of required work do not fit before their deadlines.".format(missing)}]


def summarize(sessions, subjects):
    per_subject, per_week, per_day = {}, {}, {}
    for sess in sessions:
        per_subject[sess["subject"]] = per_subject.get(sess["subject"], 0) + sess["minutes"]
        year, week, _ = date.fromisoformat(sess["date"]).isocalendar()
        key = "{}-W{:02d}".format(year, week)
        per_week[key] = per_week.get(key, 0) + sess["minutes"]
        per_day[sess["date"]] = per_day.get(sess["date"], 0) + sess["minutes"]
    return {"sessions": len(sessions), "minutes": sum(per_subject.values()),
            "subjects": {k: per_subject[k] for k in sorted(per_subject)},
            "weeks": {k: per_week[k] for k in sorted(per_week)},
            "busiest_day": max(sorted(per_day.items()), key=lambda kv: kv[1])[0] if per_day else None}


def diff(previous, sessions, start, logged_ids=()):
    """How a new plan differs from the active one, from `start` on: kept, moved, added and removed sessions."""
    iso = start.isoformat()
    before = {s["id"]: s for s in previous if s["date"] >= iso and s["id"] not in logged_ids}
    after = {s["id"]: s for s in sessions}
    kept, moved, added, removed = [], [], [], []
    for sid, sess in after.items():
        old = before.get(sid)
        if old is None:
            added.append(sid)
        elif (old["date"], old["start"], old["minutes"]) == (sess["date"], sess["start"], sess["minutes"]):
            kept.append(sid)
        else:
            moved.append({"id": sid, "from": "{} {}".format(old["date"], old["start"]),
                          "to": "{} {}".format(sess["date"], sess["start"]),
                          "minutes": [old["minutes"], sess["minutes"]]})
    removed = sorted(sid for sid in before if sid not in after)
    return {"kept": len(kept), "moved": moved, "added": sorted(added), "removed": removed}
