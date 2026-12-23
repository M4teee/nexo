"""The student's record against a plan: progress format, evaluation of every subject and the rules to record an event.

Pure functions; no files. ``evaluate`` computes everything the graph shows, so the command line, the agent and the local
web app share one model.
"""

import re
from datetime import date, timedelta

from .degree_plan import (
    ANNUAL, ID, PLAN_ID, SCHEMA, achieved, blocking_requirements, clean_date, clean_grade, clean_number, clean_text,
    count_pool, natural_key, requirement_refs, year_key, year_order)
from .errors import ValidationError

EVENT_KINDS = ("course", "final", "equivalence")
OUTCOMES = {
    "course": ("in-progress", "passed", "promoted", "failed", "withdrawn", "expired"),
    "final": ("passed", "failed", "absent"),
    "equivalence": ("passed", "course"),
}
PLANNING = ("planned", "deferred")
STATES = ("passed", "course-approved", "in-progress", "failed", "available", "locked")


# ---------------------------------------------------------------- progress

def empty_progress():
    return {"schema": SCHEMA, "active_plan": None, "subjects": {}, "conditions": {}, "extra": [], "migrations": [],
            "events": []}


def normalize_progress(raw):
    """Validate Progress.json. Raises ValidationError: Nexo never rewrites a progress file it cannot read fully."""
    errors = []
    if not isinstance(raw, dict) or raw.get("schema") != SCHEMA:
        raise ValidationError("Progress.json is not a schema {} progress file.".format(SCHEMA))
    raw = dict(raw)
    for key, kind, name in (("subjects", dict, "an object"), ("conditions", dict, "an object"), ("extra", list, "a list"),
                            ("migrations", list, "a list"), ("events", list, "a list")):
        if raw.get(key) is not None and not isinstance(raw[key], kind):
            errors.append("{} must be {}".format(key, name))
            raw[key] = kind()
    out = empty_progress()
    active = raw.get("active_plan")
    if active is not None and (type(active) is not str or not PLAN_ID.match(active)):
        errors.append("active_plan must be a plan id or null")
    out["active_plan"] = active
    for sid, entry in (raw.get("subjects") or {}).items():
        if not isinstance(entry, dict):
            errors.append("subjects.{} must be an object".format(sid))
            continue
        item = {}
        if entry.get("planning") is not None:
            if entry["planning"] not in PLANNING:
                errors.append("subjects.{}.planning must be planned, deferred or null".format(sid))
            item["planning"] = entry["planning"]
        if entry.get("period"):
            item["period"] = clean_text(entry["period"], "subjects.{}.period".format(sid), errors, limit=40)
        if entry.get("note"):
            item["note"] = clean_text(entry["note"], "subjects.{}.note".format(sid), errors, limit=4000, multiline=True)
        if item:
            out["subjects"][sid] = item
    for cid, entry in (raw.get("conditions") or {}).items():
        if not isinstance(entry, dict) or type(entry.get("met")) is not bool:
            errors.append("conditions.{} needs met: true|false".format(cid))
            continue
        out["conditions"][cid] = {"met": entry["met"], "date": clean_date(entry.get("date"), "conditions." + cid, errors),
                                  "note": clean_text(entry.get("note"), "conditions." + cid, errors, limit=2000) or ""}
    extra_ids = set()
    for index, entry in enumerate(raw.get("extra") or []):
        if not isinstance(entry, dict) or type(entry.get("id")) is not str or not ID.match(entry["id"]):
            errors.append("extra[{}] needs an id".format(index))
            continue
        extra_ids.add(entry["id"])
        out["extra"].append({"id": entry["id"],
                             "name": clean_text(entry.get("name"), "extra name", errors, required=True, limit=200) or entry["id"],
                             "credits": clean_number(entry.get("credits"), "extra credits", errors),
                             "counts": bool(entry.get("counts", False)),
                             "institution": clean_text(entry.get("institution"), "extra institution", errors, limit=200) or "",
                             "note": clean_text(entry.get("note"), "extra note", errors, limit=2000, multiline=True) or ""})
    for index, entry in enumerate(raw.get("migrations") or []):
        if (not isinstance(entry, dict) or type(entry.get("from")) is not str or type(entry.get("to")) is not str
                or not isinstance(entry.get("map"), dict)):
            errors.append("migrations[{}] needs from, to and map".format(index))
            continue
        migration = {"from": entry["from"], "to": entry["to"], "date": entry.get("date"),
                     "map": {str(k): (v if type(v) is str else None) for k, v in entry["map"].items()},
                     "note": entry.get("note") or ""}
        if "events" in entry:
            if type(entry["events"]) is not int or entry["events"] < 0:
                errors.append("migrations[{}].events must be a count of events".format(index))
                continue
            migration["events"] = entry["events"]
        for key in ("planning",):
            if isinstance(entry.get(key), dict):
                migration[key] = entry[key]
        out["migrations"].append(migration)
    seen = set()
    for index, event in enumerate(raw.get("events") or []):
        if not isinstance(event, dict) or type(event.get("id")) is not str or event["id"] in seen:
            errors.append("events[{}] needs a unique id".format(index))
            continue
        seen.add(event["id"])
        problems = []
        clean = clean_event(event, problems)
        for key in ("recorded",):
            clean[key] = clean_date(event.get(key), "event {} {}".format(event["id"], key), problems)
        void = event.get("void")
        if void is not None:
            if not isinstance(void, dict) or not void.get("reason"):
                problems.append("void needs a reason")
            else:
                clean["void"] = {"reason": str(void["reason"]), "date": void.get("date")}
        revisions = event.get("revisions") or []
        if not isinstance(revisions, list):
            problems.append("revisions must be a list")
            revisions = []
        clean["revisions"] = revisions
        if problems:
            errors.extend("event {}: {}".format(event["id"], p) for p in problems)
        out["events"].append(clean)
    if errors:
        raise ValidationError("Progress.json has problems; Nexo will not change it until they are fixed: " + "; ".join(errors[:12]))
    return out


def clean_event(event, errors):
    kind = event.get("kind")
    if kind not in EVENT_KINDS:
        errors.append("kind must be one of {}".format(", ".join(EVENT_KINDS)))
        kind = "course"
    outcome = event.get("outcome")
    if outcome not in OUTCOMES[kind]:
        errors.append("a {} outcome is one of {}".format(kind, ", ".join(OUTCOMES[kind])))
    clean = {"id": event.get("id"), "subject": event.get("subject"), "plan": event.get("plan"), "kind": kind,
             "outcome": outcome}
    if type(clean["subject"]) is not str or not ID.match(clean["subject"] or ""):
        errors.append("subject must be a subject id")
    clean["grade"] = clean_grade(event.get("grade"), errors)
    clean["period"] = clean_text(event.get("period"), "period", errors, limit=40) or None
    clean["date"] = clean_date(event.get("date"), "date", errors)
    clean["free"] = bool(event.get("free")) if kind == "final" else False
    clean["source"] = clean_text(event.get("source"), "source", errors, limit=300) or ""
    clean["note"] = clean_text(event.get("note"), "note", errors, limit=2000, multiline=True) or ""
    clean["exception"] = clean_text(event.get("exception"), "exception", errors, limit=1000) or ""
    return clean


# ---------------------------------------------------------------- evaluation

def event_order(event):
    """Chronological order of events: period (or the year of the date), then date, then the order they were recorded in."""
    return (natural_key(event.get("period") or (event.get("date") or "")[:4]), event.get("date") or "", natural_key(event["id"]))


def _before(a, b):
    """Whether event a happened before event b: by period when both have one, else by date, else as recorded."""
    if a.get("period") and b.get("period") and a["period"] != b["period"]:
        return natural_key(a["period"]) < natural_key(b["period"])
    if a.get("date") and b.get("date") and a["date"] != b["date"]:
        return a["date"] < b["date"]
    years = [(e.get("date") or e.get("period") or "")[:4] for e in (a, b)]
    if all(re.fullmatch(r"\d{4}", year) for year in years) and years[0] != years[1]:
        return years[0] < years[1]  # one has only a period and the other only a date
    return natural_key(a["id"]) < natural_key(b["id"])


def _approval_end(event, months):
    """The date (ISO) until which a course approval lasts; a period without a date counts to the end of its year."""
    found = re.match(r"(\d{4})(?:-(\d{2})-\d{2})?", event.get("date") or event.get("period") or "")
    if not found:
        return None
    index = int(found.group(1)) * 12 + int(found.group(2) or 12) - 1 + months
    following = date(index // 12 + (index % 12 == 11), (index % 12 + 1) % 12 + 1, 1)
    return (following - timedelta(days=1)).isoformat()


def resolve_subject(progress, event, active_id, position=None):
    """The active plan's subject an event counts for, following plan migrations; None when it has no equivalent.

    An event belongs to the plan that was active when it was recorded; the migrations made after it was recorded
    (each one stores how many events existed when it was made) carry it forward, each through its subject map.
    position is the event's index in the history (looked up when not given).
    """
    sid, plan_id = event["subject"], event.get("plan") or active_id
    migrations = progress["migrations"]
    if all("events" in m for m in migrations):
        if position is None:
            position = next((i for i, e in enumerate(progress["events"]) if e["id"] == event["id"]),
                            len(progress["events"]))
        steps = [m for m in migrations if m["events"] > position]
    else:   # migrations without a position: those made after the event's plan last became active
        if plan_id == active_id:
            return sid
        start = max((index + 1 for index, m in enumerate(migrations) if m["to"] == plan_id), default=0)
        steps = migrations[start:]
    for step in steps:
        if step["from"] == plan_id:
            sid = step["map"].get(sid)
            if sid is None:
                return None
            plan_id = step["to"]
    return sid if plan_id == active_id else None


def _passing(event):
    """True for an event that by itself passes a subject outside the plan (no plan rules apply to it)."""
    return ((event["kind"] == "final" and event["outcome"] == "passed")
            or (event["kind"] == "course" and event["outcome"] == "promoted")
            or (event["kind"] == "equivalence" and event["outcome"] == "passed"))


class Evaluation:
    """Academic status and availability of every subject of the active plan, computed from the history."""

    def __init__(self, plan, progress):
        self.plan, self.progress = plan, progress
        self.by_id = {s["id"]: s for s in plan["subjects"]}
        extra = {e["id"]: e for e in progress["extra"]}
        self.history = {sid: [] for sid in self.by_id}
        self.outside, self.resolved = {}, {}
        for position, event in enumerate(progress["events"]):
            sid = resolve_subject(progress, event, plan["id"], position) if event["subject"] not in extra else None
            self.resolved[event["id"]] = sid if sid in self.by_id else None
            if event.get("void"):
                continue
            if sid in self.by_id:
                self.history[sid].append(event)
            else:
                self.outside.setdefault(event["subject"], []).append(event)
        self.course_ok, self.passed = set(), set()
        self.info = {}
        for sid, subject in self.by_id.items():
            info = self._academic(subject, self.history[sid], plan.get("course_valid_months"))
            self.info[sid] = info
            if info["passed"]:
                self.passed.add(sid)
            if info["course_approved"]:
                self.course_ok.add(sid)
        self.extra_passed = {eid for eid in extra if any(_passing(e) for e in self.outside.get(eid, []))}
        self.extra_credits = sum(extra[eid]["credits"] or 0 for eid in self.extra_passed if extra[eid]["counts"])

    @staticmethod
    def _academic(subject, events, valid_months=None):
        ended = [e for e in events if e["outcome"] == "expired"]
        live = lambda e: not any(_before(e, end) for end in ended)  # noqa: E731 - since the approval was last lost
        courses = [e for e in events if e["kind"] == "course" and e["outcome"] != "expired"]
        finals = [e for e in events if e["kind"] == "final"]
        equivalences = [e for e in events if e["kind"] == "equivalence"]
        promoted = [e for e in courses if e["outcome"] == "promoted"]
        course_passed = [e for e in courses if e["outcome"] == "passed" and live(e)]
        final_passed = [e for e in finals if e["outcome"] == "passed"]
        eq_passed = [e for e in equivalences if e["outcome"] == "passed"]
        eq_course = [e for e in equivalences if e["outcome"] == "course" and live(e)]
        no_final = subject["final_exam"] is False
        how, grade_event = None, None
        if final_passed:
            how, grade_event = "final", max(final_passed, key=event_order)
        elif promoted:
            how, grade_event = "promotion", max(promoted, key=event_order)
        elif eq_passed:
            how, grade_event = "equivalence", max(eq_passed, key=event_order)
        elif no_final and course_passed:
            how, grade_event = "course", max(course_passed, key=event_order)
        elif no_final and eq_course:
            how, grade_event = "equivalence", max(eq_course, key=event_order)
        passed = how is not None
        course_approved = passed or bool(course_passed or eq_course)
        # an attempt is in progress until another course outcome that is not earlier closes it
        closing = [e for e in courses if e["outcome"] != "in-progress"] + ended
        in_progress = not course_approved and any(
            e["outcome"] == "in-progress" and all(_before(c, e) for c in closing) for e in courses)
        failed_courses = [e for e in courses if e["outcome"] == "failed"]
        failed_finals = [e for e in finals if e["outcome"] == "failed"]
        if promoted:
            course_state = "promoted"
        elif course_passed:
            course_state = "passed"
        elif eq_passed or eq_course:
            course_state = "equivalence"
        elif in_progress:
            course_state = "in-progress"
        elif ended and not any(live(e) for e in failed_courses):
            course_state = "expired"
        elif failed_courses:
            course_state = "failed"
        elif passed:
            course_state = "not-taken"      # passed through a free exam
        else:
            course_state = "none"
        if final_passed:
            final_state = "passed"
        elif passed or no_final:
            final_state = "not-required"
        elif any(live(e) for e in failed_finals):
            final_state = "failed"
        else:
            final_state = "pending"
        ends = [_approval_end(e, valid_months) for e in course_passed + eq_course] if valid_months and not passed else []
        return {"passed": passed, "how": how, "course_approved": course_approved,
                "approval_ends": max(ends) if ends and None not in ends else None,
                "grade": grade_event.get("grade") if grade_event else None,
                "course": course_state, "final": final_state, "in_progress": in_progress and not passed,
                "attempts": {"course": len(courses), "course_failed": len(failed_courses), "final": len(finals),
                             "final_failed": len(failed_finals)}}

    # requirement evaluation against the actual history
    def check(self, req, owner=None):
        """(satisfied, missing) where missing lists what is still needed, as structured items."""
        if req is None:
            return True, []
        if "all" in req:
            missing = []
            for item in req["all"]:
                ok, need = self.check(item, owner)
                if not ok:
                    missing.extend(need)
            return not missing, missing
        if "any" in req:
            options = []
            for item in req["any"]:
                ok, need = self.check(item, owner)
                if ok:
                    return True, []
                options.append(need)
            return False, [{"type": "any", "options": options}]
        have = self.course_ok if req.get("level") == "course" else self.passed
        if "subject" in req:
            if req["subject"] in have:
                return True, []
            return False, [{"type": "subject", "id": req["subject"], "level": req["level"]}]
        if "count" in req:
            pool = count_pool(req, list(self.by_id), owner)
            done = sum(1 for item in pool if item in have)
            if done >= req["count"]:
                return True, []
            return False, [{"type": "count", "need": req["count"], "have": done, "level": req["level"],
                            "from": req.get("from")}]
        if "year" in req:
            left = [s["id"] for s in self.plan["subjects"]
                    if s["year"] == req["year"] and s["kind"] == "mandatory" and s["id"] not in have and s["id"] != owner]
            if not left:
                return True, []
            return False, [{"type": "year", "year": req["year"], "level": req["level"], "left": left}]
        if "credits" in req:
            have_credits = self.credits()
            if have_credits >= req["credits"]:
                return True, []
            return False, [{"type": "credits", "need": req["credits"], "have": have_credits}]
        condition = self.progress["conditions"].get(req["condition"])
        if condition and condition["met"]:
            return True, []
        return False, [{"type": "condition", "id": req["condition"]}]

    def credits(self):
        return sum(self.by_id[sid]["credits"] or 0 for sid in self.passed) + self.extra_credits

    def subject(self, sid):
        subject, info = self.by_id[sid], self.info[sid]
        enroll_ok, enroll_missing = self.check(subject["requires"]["enroll"], sid)
        final_ok, final_missing = self.check(subject["requires"]["final"], sid)
        needs_final = not info["passed"] and info["course_approved"] and subject["final_exam"] is not False
        if info["passed"]:
            state = "passed"
        elif info["in_progress"]:
            state = "in-progress"
        elif info["course_approved"]:
            state = "course-approved"
        elif info["course"] in ("failed", "expired"):
            state = "failed"
        elif enroll_ok:
            state = "available"
        else:
            state = "locked"
        planning = self.progress["subjects"].get(sid, {})
        free_ok = (subject["free_exam"] is True and subject["final_exam"] is not False and not info["passed"]
                   and not info["course_approved"] and enroll_ok and final_ok)
        result = {
            "id": sid, "state": state, "academic": info,
            "enroll": {"ok": enroll_ok, "missing": enroll_missing,
                       "open": not info["course_approved"] and not info["in_progress"] and enroll_ok},
            "final": {"ok": final_ok, "missing": final_missing, "open": needs_final and final_ok,
                      "needed": needs_final, "free_open": free_ok},
            "planning": planning.get("planning"), "period": planning.get("period"), "note": planning.get("note", ""),
            "failed_retry": state == "failed" or (needs_final and info["final"] == "failed"),
        }
        result["remaining"] = self._remaining(subject, result)
        return result

    def _remaining(self, subject, result):
        info = self.info[subject["id"]]
        if info["passed"]:
            return []
        steps = []
        if not info["course_approved"]:
            if not result["enroll"]["ok"]:
                steps.append("meet the enrollment requirements")
            steps.append("pass the course" + (" (or promote it)" if subject["promotion"] else ""))
        if not result["final"]["ok"]:
            steps.append("meet the final-exam requirements")
        if subject["final_exam"] is not False:
            steps.append("pass the final exam")
        return steps

    def all_subjects(self):
        return {sid: self.subject(sid) for sid in self.by_id}


def unlock_map(plan):
    """For each subject, the subjects whose enroll or final requirements name it."""
    out = {s["id"]: [] for s in plan["subjects"]}
    for subject in plan["subjects"]:
        for which in ("enroll", "final"):
            for ref, level in requirement_refs(subject["requires"][which]):
                if ref in out:
                    out[ref].append({"id": subject["id"], "for": which, "level": level})
    return out


def evaluate(plan, progress, today=None):
    """Everything the interfaces show: per-subject status, availability, planning, summary and warnings."""
    ev = Evaluation(plan, progress)
    subjects = ev.all_subjects()
    unlocks = unlock_map(plan)
    for sid, item in subjects.items():
        item["unlocks"] = unlocks[sid]
    mandatory = [s for s in plan["subjects"] if s["kind"] == "mandatory"]
    groups = []
    for group in plan["groups"]:
        members = [s for s in plan["subjects"] if s["group"] == group["id"]]
        done = [s for s in members if s["id"] in ev.passed]
        credits = sum(s["credits"] or 0 for s in done)
        ok = ((group["min_subjects"] is None or len(done) >= group["min_subjects"])
              and (group["min_credits"] is None or credits >= group["min_credits"]))
        groups.append({"id": group["id"], "name": group["name"], "passed": len(done), "credits": credits,
                       "min_subjects": group["min_subjects"], "min_credits": group["min_credits"], "ok": ok})
    conditions = [{"id": c["id"], "text": c["text"], "met": bool(progress["conditions"].get(c["id"], {}).get("met"))}
                  for c in plan["conditions"]]
    years = {}
    for subject in sorted(plan["subjects"], key=lambda s: year_order(year_key(s["year"]))):
        bucket = years.setdefault(year_key(subject["year"]), {"total": 0, "passed": 0})
        bucket["total"] += 1
        bucket["passed"] += subject["id"] in ev.passed
    counts = {state: 0 for state in STATES}
    for item in subjects.values():
        counts[item["state"]] += 1
    warnings = planning_conflicts(plan, ev, subjects)
    iso = (today or date.today()).isoformat()
    for sid, item in sorted(subjects.items()):
        ends = item["academic"]["approval_ends"]
        if item["state"] == "course-approved" and ends and ends < iso:
            warnings.append("{}: under the plan's rule of {} months, its course approval ended on {}. Ask the user: if it was lost, "
                            "record it (course expired); until then Nexo counts it as approved".format(
                                sid, plan["course_valid_months"], ends))
    for sid, events in sorted(ev.outside.items()):
        if sid not in {e["id"] for e in progress["extra"]}:
            warnings.append("{} event(s) for {} have no equivalent in plan {}; they stay in the history".format(
                len(events), sid, plan["id"]))
    for sid in progress["subjects"]:
        if sid not in ev.by_id:
            warnings.append("planning for {} refers to a subject that is not in plan {}".format(sid, plan["id"]))
    summary = {
        "mandatory": len(mandatory), "mandatory_passed": sum(1 for s in mandatory if s["id"] in ev.passed),
        "average": _averages(ev), "credits": ev.credits(), "credits_total": sum(s["credits"] or 0 for s in mandatory) + sum(g["min_credits"] or 0 for g in groups),
        "states": counts, "years": years, "groups": groups, "conditions": conditions,
        "enroll_open": sorted(sid for sid, s in subjects.items() if s["enroll"]["open"]),
        "final_open": sorted(sid for sid, s in subjects.items() if s["final"]["open"]),
        "in_progress": sorted(sid for sid, s in subjects.items() if s["state"] == "in-progress"),
    }
    summary["complete"] = (summary["mandatory_passed"] == summary["mandatory"] and all(g["ok"] for g in groups)
                           and all(c["met"] for c in conditions))
    outside = [{"subject": sid, "events": events,
                "extra": next((e for e in progress["extra"] if e["id"] == sid), None)} for sid, events in sorted(ev.outside.items())]
    return {"subjects": subjects, "summary": summary, "warnings": warnings, "outside": outside, "resolved": ev.resolved}


def _averages(ev):
    """The average of the numeric grades of passed subjects, and the one that also counts failed finals (institutions
    use one or the other); None without grades."""
    mean = lambda values: round(sum(values) / len(values), 2) if values else None  # noqa: E731
    numeric = lambda grade: type(grade) in (int, float)  # noqa: E731
    passed = [ev.info[sid]["grade"] for sid in ev.passed if numeric(ev.info[sid]["grade"])]
    failed = [e["grade"] for events in ev.history.values() for e in events
              if e["kind"] == "final" and e["outcome"] == "failed" and numeric(e.get("grade"))]
    return {"passed": mean(passed), "with_failed_finals": mean(passed + failed), "graded": len(passed)}


def planning_conflicts(plan, ev, subjects):
    """Planned subjects whose enrollment requirements are not met, counting what is planned in an earlier period.

    A subject planned for a period may count on what is passed, approved or in progress now and on what is planned
    for an earlier period (assuming it goes well); one without a period counts only on what is already done.
    A subject that lasts the whole year is finished for the next year, not for the second term of its own. Credits from
    outside the plan count, and a condition counts once it is met.
    """
    warnings = []
    known = {"extra_credits": ev.extra_credits, "conditions": {cid for cid, c in ev.progress["conditions"].items() if c["met"]}}
    by_id = {s["id"]: s for s in plan["subjects"]}

    def finished_before(ref, period):
        if subjects[ref]["state"] == "in-progress":
            begun = max((e.get("date") or "" for e in ev.history[ref] if e["outcome"] == "in-progress"), default="") or periods.get(ref, "")
            return by_id[ref]["term"] != ANNUAL or begun[:4] != period[:4]
        if ref not in periods:
            return False
        same_year = by_id[ref]["term"] == ANNUAL and periods[ref][:4].isdigit() and periods[ref][:4] == period[:4]
        return not same_year and natural_key(periods[ref]) < natural_key(period)
    periods = {sid: s["period"] for sid, s in subjects.items() if s["planning"] == "planned" and s["period"]}
    for sid, item in sorted(subjects.items()):
        if item["planning"] != "planned" or item["state"] in ("passed", "course-approved", "in-progress"):
            continue
        if item["enroll"]["ok"]:
            continue
        period = item["period"]
        course, passed = set(), set()
        for ref, state in subjects.items():
            earlier = bool(period) and ref in by_id and finished_before(ref, period)
            if state["state"] == "passed" or earlier:
                passed.add(ref)
            if state["academic"]["course_approved"] or ref in passed:
                course.add(ref)
        req = by_id[sid]["requires"]["enroll"]
        if achieved(plan, course, passed, req, sid, **known):
            continue
        blocking = [(ref, level) for ref, level in blocking_requirements(plan, course, passed, req, sid, **known) if ref in subjects]
        for ref, level in blocking:
            ref_period = periods.get(ref)
            warnings.append("{} is planned{} but needs {} {} first{}".format(
                sid, " for " + period if period else "", ref, "course approved" if level == "course" else "passed",
                " (planned for {})".format(ref_period) if ref_period else " (not planned)"))
        if not blocking:
            warnings.append("{} is planned{} but its enrollment requirements are not met: {}".format(
                sid, " for " + period if period else "", describe_missing(item["enroll"]["missing"], plan)))
    return warnings


# ---------------------------------------------------------------- recording rules

def check_event(plan, progress, event, ignore=None):
    """Errors (need an explicit exception to record) and warnings for a new or amended event.

    A new event is checked against the whole history; an amended one (ignore = its id) against the history that
    existed when it was recorded, so correcting an old record is not judged by what happened after it.
    """
    errors, warnings = [], []
    events = progress["events"]
    position = next((i for i, e in enumerate(events) if e["id"] == ignore), len(events))
    others = dict(progress, events=events[:position])
    extra_ids = {e["id"] for e in progress["extra"]}
    if event["subject"] in extra_ids:
        return errors, warnings      # outside the plan: no plan rules to check
    sid = resolve_subject(progress, event, plan["id"], position)
    if sid is None:
        return errors, ["{} has no equivalent in plan {}: its plan rules are not checked".format(
            event["subject"], plan["id"])]
    subject = next((s for s in plan["subjects"] if s["id"] == sid), None)
    if subject is None:
        return ["{} is not a subject of plan {}; add it with `nexo degree extra` if it is outside the plan".format(
            sid, plan["id"])], warnings
    ev = Evaluation(plan, others)
    info = ev.info[sid]
    item = ev.subject(sid)
    kind, outcome = event["kind"], event["outcome"]
    if kind == "course":
        if info["passed"]:
            errors.append("{} is already passed ({}); another course attempt is unusual".format(sid, info["how"]))
        elif outcome == "expired" and not info["course_approved"]:
            errors.append("{} has no approved course that could expire".format(sid))
        elif info["course_approved"] and outcome != "expired":
            errors.append("{} already has its course approved: record the final exam or, if that approval was lost (it expired, "
                          "or the attempts at the final ran out), record first `course expired`".format(sid))
        if outcome == "in-progress" and info["in_progress"]:
            errors.append("{} already has a course in progress; finish that attempt (amend its outcome) first".format(sid))
        if outcome == "promoted" and subject["promotion"] is False:
            errors.append("the plan says {} cannot be promoted".format(sid))
        if (outcome == "promoted" or (outcome == "passed" and subject["final_exam"] is False)) and not item["final"]["ok"]:
            warnings.append("passing {} while its final-exam requirements are not met: {}".format(
                sid, describe_missing(item["final"]["missing"], plan)))
        if not item["enroll"]["ok"] and outcome != "expired":
            warnings.append("enrollment requirements of {} are not met in the recorded history: {}".format(
                sid, describe_missing(item["enroll"]["missing"], plan)))
    elif kind == "final":
        if info["how"] == "promotion":
            errors.append("{} was promoted: it needs no final exam".format(sid))
        elif info["passed"] and outcome == "passed":
            errors.append("{} is already passed ({}); a second passed final would be a duplicate".format(sid, info["how"]))
        if subject["final_exam"] is False:
            errors.append("the plan says {} has no final exam".format(sid))
        if event.get("free"):
            if subject["free_exam"] is False:
                errors.append("the plan says {} cannot be taken as a free exam".format(sid))
            elif subject["free_exam"] is None:
                warnings.append("the plan does not say whether {} allows free exams".format(sid))
        elif not info["course_approved"]:
            errors.append("{} has no approved course: a final needs the course approved first (or mark it as a "
                          "free exam with --free)".format(sid))
        if not item["final"]["ok"]:
            warnings.append("final-exam requirements of {} are not met in the recorded history: {}".format(
                sid, describe_missing(item["final"]["missing"], plan)))
    else:
        if info["passed"]:
            errors.append("{} is already passed ({})".format(sid, info["how"]))
        if not event.get("source"):
            warnings.append("an equivalence should say where it comes from (--source)")
    today = date.today().isoformat()
    if event.get("date") and event["date"] > today and outcome not in ("in-progress",):
        warnings.append("the date {} is in the future".format(event["date"]))
    if outcome in ("passed", "promoted") and kind != "equivalence" and event.get("grade") is None:
        warnings.append("no grade recorded (it can be added later)")
    warnings += _odd_grade(progress, event)
    return errors, warnings


def _odd_grade(progress, event):
    """Nexo does not know the institution's scale, but a slip of the keyboard stands out against the other grades."""
    grade = event.get("grade")
    if type(grade) not in (int, float):
        return []
    if grade <= 0 and event["outcome"] in ("passed", "promoted"):
        return ["passed with grade {}: check it".format(grade)]
    if event["kind"] == "final" and event["outcome"] in ("passed", "failed"):
        passed = event["outcome"] == "passed"
        contrary = [e["grade"] for e in progress["events"] if not e.get("void") and e["id"] != event.get("id") and e["kind"] == "final"
                    and e["outcome"] == ("failed" if passed else "passed") and type(e.get("grade")) in (int, float)]
        if contrary and (grade <= max(contrary) if passed else grade >= min(contrary)):
            return ["{} with grade {}, and another final was {} with {}: check it".format(
                event["outcome"], grade, *(("failed", max(contrary)) if passed else ("passed", min(contrary))))]
    others = [e["grade"] for e in progress["events"] if not e.get("void") and e["id"] != event.get("id")
              and type(e.get("grade")) in (int, float)]
    if others and max(others) <= 10 < grade:
        return ["grade {} is far from the others on record (at most {}): check it".format(grade, max(others))]
    return []


def describe_missing(missing, plan, names=None):
    names = names or {s["id"]: s["name"] for s in plan["subjects"]}
    parts = []
    for item in missing:
        if item["type"] == "subject":
            parts.append("{} {}".format(names.get(item["id"], item["id"]),
                                         "course approved" if item["level"] == "course" else "passed"))
        elif item["type"] == "any":
            parts.append("one of: " + " | ".join(describe_missing(option, plan, names) for option in item["options"]))
        elif item["type"] == "credits":
            parts.append("{} credits (has {})".format(item["need"], item["have"]))
        elif item["type"] == "count":
            parts.append("{} subjects {} (has {})".format(item["need"], item["level"], item["have"]))
        elif item["type"] == "year":
            parts.append("year {} complete ({} left)".format(item["year"], len(item["left"])))
        else:
            text = next((c["text"] for c in plan["conditions"] if c["id"] == item["id"]), item["id"])
            parts.append("condition: " + text)
    return "; ".join(parts)
