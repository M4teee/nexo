"""The official curriculum of a degree: its format, checks and summary. Pure functions; no files.

Requirement expressions (``requires.enroll`` and ``requires.final`` of a subject)::

    null                                   no requirement
    [R, ...] or {"all": [R, ...]}          every one
    {"any": [R, ...]}                      at least one
    {"subject": "ID", "level": L}          L = "course" (course approved, or better) or "passed" (subject passed)
    {"credits": N}                         N credits from passed subjects
    {"count": N, "level": L, "from": [IDs]}   N of the listed subjects (or of the whole plan without "from")
    {"year": Y, "level": L}                every mandatory subject of official year Y
    {"condition": "ID"}                    a plan condition (language test, internship...) the student marks as met
"""

import json
import math
import re
import unicodedata
from datetime import date

from .errors import ValidationError

SCHEMA = 1
MAX_SUBJECTS = 1000
MAX_DEPTH = 12
LEVELS = ("course", "passed")
ANNUAL = "annual"  # the term of a subject that lasts the whole year
NO_YEAR = "none"  # summary key of subjects without an official year (year 0 holds the entry courses)
KINDS = ("mandatory", "elective", "optional")
REVIEW_KINDS = ("assumption", "ambiguity", "missing", "correction")
ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
PLAN_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,79}$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


# ---------------------------------------------------------------- small helpers

def clean_text(value, label, errors, *, required=False, limit=500, multiline=False):
    if value is None or value == "":
        if required:
            errors.append("{} is required".format(label))
        return None if value is None else ""
    if type(value) is not str:
        errors.append("{} must be text".format(label))
        return None
    value = value.strip()
    if len(value) > limit:
        errors.append("{} is longer than {} characters".format(label, limit))
    if not multiline and any(ch in value for ch in "\r\n"):
        errors.append("{} must be one line".format(label))
    return value


def clean_number(value, label, errors):
    if value is None:
        return None
    if type(value) not in (int, float) or not 0 <= value < math.inf:
        errors.append("{} must be a non-negative number or null".format(label))
        return None
    return value


def clean_flag(value, label, errors):
    if value is None or type(value) is bool:
        return value
    errors.append("{} must be true, false or null (unknown)".format(label))
    return None


def clean_date(value, label, errors):
    if value is None or value == "":
        return None
    if type(value) is not str or not _DATE.match(value):
        errors.append("{} must be a date YYYY-MM-DD".format(label))
        return None
    try:
        date.fromisoformat(value)
    except ValueError:
        errors.append("{} is not a real date: {}".format(label, value))
        return None
    return value


def clean_grade(value, errors):
    if value is None or value == "":
        return None
    if type(value) in (int, float) and 0 <= value <= 1000:
        return value
    if type(value) is str and 0 < len(value.strip()) <= 12 and "\n" not in value:
        text = value.strip()
        try:
            number = float(text.replace(",", "."))
        except ValueError:
            return text
        if 0 <= number <= 1000:
            return int(number) if number.is_integer() else number
    errors.append("grade must be a number from 0 to 1000 or a short text (up to 12 characters)")
    return None


def natural_key(text):
    """Sort key for personal periods: 2026-2 before 2026-10, numbers compared as numbers."""
    return [(0, int(part), "") if part.isdigit() else (1, 0, part.casefold()) for part in re.split(r"(\d+)", text or "") if part]


def fold(text):
    text = unicodedata.normalize("NFKD", text or "")
    return re.sub(r"[^a-z0-9]+", " ", "".join(ch for ch in text if not unicodedata.combining(ch)).casefold()).strip()


# ---------------------------------------------------------------- requirements

def normalize_requirement(raw, label, errors, depth=0):
    """Canonical requirement tree, or None. Lists are shorthand for {"all": [...]}."""
    if raw is None:
        return None
    if depth > MAX_DEPTH:
        errors.append("{}: requirements nested more than {} levels".format(label, MAX_DEPTH))
        return None
    if isinstance(raw, list):
        raw = {"all": raw}
    if not isinstance(raw, dict):
        errors.append("{}: a requirement must be an object, a list or null".format(label))
        return None
    keys = set(raw)
    if keys & {"all", "any"}:
        op = "all" if "all" in raw else "any"
        if keys - {op} or not isinstance(raw[op], list):
            errors.append("{}: {{\"{}\": [...]}} takes only a list".format(label, op))
            return None
        items = [normalize_requirement(item, label, errors, depth + 1) for item in raw[op]]
        items = [item for item in items if item is not None]
        if not items:
            return None
        if len(items) == 1:
            return items[0]
        return {op: items}
    if "subject" in raw:
        level = raw.get("level", "passed")
        if keys - {"subject", "level", "note"} or type(raw["subject"]) is not str or level not in LEVELS:
            errors.append("{}: a subject requirement is {{\"subject\": ID, \"level\": \"course\"|\"passed\"}}".format(label))
            return None
        node = {"subject": raw["subject"].strip(), "level": level}
        if raw.get("note"):
            node["note"] = str(raw["note"])[:300]
        return node
    if "credits" in raw:
        if keys - {"credits", "note"} or type(raw["credits"]) not in (int, float) or raw["credits"] <= 0:
            errors.append("{}: a credits requirement is {{\"credits\": N}} with N > 0".format(label))
            return None
        return {"credits": raw["credits"]}
    if "count" in raw:
        level = raw.get("level", "passed")
        pool = raw.get("from")
        if (keys - {"count", "level", "from", "note"} or type(raw["count"]) is not int or raw["count"] <= 0
                or level not in LEVELS or (pool is not None and (not isinstance(pool, list) or not pool
                                                                 or not all(type(i) is str for i in pool)))):
            errors.append("{}: a count requirement is {{\"count\": N, \"level\": L, \"from\": [IDs]}}".format(label))
            return None
        node = {"count": raw["count"], "level": level}
        if pool is not None:
            node["from"] = list(dict.fromkeys(item.strip() for item in pool))
        return node
    if "year" in raw:
        level = raw.get("level", "passed")
        if keys - {"year", "level", "note"} or type(raw["year"]) is not int or raw["year"] < 0 or level not in LEVELS:
            errors.append("{}: a year requirement is {{\"year\": N, \"level\": L}}".format(label))
            return None
        return {"year": raw["year"], "level": level}
    if "condition" in raw:
        if keys - {"condition", "note"} or type(raw["condition"]) is not str:
            errors.append("{}: a condition requirement is {{\"condition\": ID}}".format(label))
            return None
        return {"condition": raw["condition"].strip()}
    errors.append("{}: unknown requirement {}".format(label, json.dumps(raw, ensure_ascii=False)[:120]))
    return None


def requirement_refs(req):
    """(subject id, level) pairs a requirement names directly or through count lists."""
    if req is None:
        return []
    if "all" in req or "any" in req:
        return [ref for item in req.get("all", req.get("any", [])) for ref in requirement_refs(item)]
    if "subject" in req:
        return [(req["subject"], req["level"])]
    if "count" in req and "from" in req:
        return [(item, req["level"]) for item in req["from"]]
    return []


def _walk(req):
    if req is None:
        return
    yield req
    for item in req.get("all", req.get("any", [])) if ("all" in req or "any" in req) else []:
        yield from _walk(item)


def describe_requirement(req, names=None):
    names = names or {}
    if req is None:
        return "none"
    if "all" in req or "any" in req:
        op = "all" if "all" in req else "any"
        parts = [describe_requirement(item, names) for item in req[op]]
        joined = (" and " if op == "all" else " or ").join(
            "({})".format(p) if (" and " in p or " or " in p) else p for p in parts)
        return joined
    if "subject" in req:
        label = names.get(req["subject"], req["subject"])
        return "{} {}".format(label, "course approved" if req["level"] == "course" else "passed")
    if "credits" in req:
        return "{} credits".format(req["credits"])
    if "count" in req:
        where = "of {}".format(", ".join(names.get(i, i) for i in req["from"])) if "from" in req else "subjects"
        return "{} {} {}".format(req["count"], where, "with course approved" if req["level"] == "course" else "passed")
    if "year" in req:
        return "every mandatory subject of year {} {}".format(
            req["year"], "with course approved" if req["level"] == "course" else "passed")
    return "condition: {}".format(names.get("condition:" + req["condition"], req["condition"]))


# ---------------------------------------------------------------- plans

def _plan_header(raw, errors, warnings):
    """The plan's own fields, without its lists."""
    known = {"schema", "id", "status", "degree", "institution", "version", "duration_years", "credit_unit",
             "terms_per_year", "course_valid_months", "sources", "subjects", "groups", "conditions", "rules", "review", "supersedes",
             "notes", "confirmed", "imported"}
    for key in sorted(set(raw) - known):
        warnings.append("unknown plan field '{}' is ignored".format(key))
    plan = {"schema": SCHEMA}
    pid = raw.get("id")
    if type(pid) is not str or not PLAN_ID.match(pid):
        errors.append("id must be lowercase letters, digits, '.', '_' or '-' (for example 'example-engineering-2023')")
    plan["id"] = pid if type(pid) is str else None
    status = raw.get("status", "draft")
    if status not in ("draft", "confirmed"):
        errors.append("status must be draft or confirmed")
    plan["status"] = status
    plan["degree"] = clean_text(raw.get("degree"), "degree", errors, required=True, limit=200)
    plan["institution"] = clean_text(raw.get("institution"), "institution", errors, limit=200) or ""
    if not plan["institution"]:
        warnings.append("institution is missing")
    plan["version"] = clean_text(raw.get("version"), "version", errors, limit=80) or ""
    if not plan["version"]:
        warnings.append("curriculum version (plan year) is missing: different versions cannot be told apart")
    duration = raw.get("duration_years")
    if duration is not None and (type(duration) is not int or not 1 <= duration <= 15):
        errors.append("duration_years must be an integer from 1 to 15")
        duration = None
    plan["duration_years"] = duration
    plan["credit_unit"] = clean_text(raw.get("credit_unit"), "credit_unit", errors, limit=40) or "credits"
    terms = raw.get("terms_per_year")
    if terms is not None and (type(terms) is not int or not 1 <= terms <= 6):
        errors.append("terms_per_year must be an integer from 1 to 6")
        terms = None
    plan["terms_per_year"] = terms
    valid = raw.get("course_valid_months")
    if valid is not None and (type(valid) is not int or not 1 <= valid <= 240):
        errors.append("course_valid_months must be an integer from 1 to 240 (30 for two and a half years)")
        valid = None
    plan["course_valid_months"] = valid
    for key in ("supersedes", "notes"):
        plan[key] = clean_text(raw.get(key), key, errors, limit=4000, multiline=key == "notes") or ""
    for key in ("confirmed", "imported"):
        plan[key] = clean_date(raw.get(key), key, errors)
    return plan


def _plan_sources(raw, errors, warnings):
    sources = []
    for index, item in enumerate(raw.get("sources") or []):
        if not isinstance(item, dict):
            errors.append("sources[{}] must be an object".format(index))
            continue
        entry = {}
        for key in ("title", "url", "path", "pages", "note"):
            value = clean_text(item.get(key), "sources[{}].{}".format(index, key), errors, limit=1000)
            if value:
                entry[key] = value
        entry["retrieved"] = clean_date(item.get("retrieved"), "sources[{}].retrieved".format(index), errors)
        if not (entry.get("url") or entry.get("path") or entry.get("title")):
            errors.append("sources[{}] needs a title, url or path".format(index))
        sources.append(entry)
    if not sources:
        warnings.append("no source: record where the plan came from (official PDF, web page) so it can be checked")
    return sources


def _plan_entries(raw, field, extra_keys, errors):
    """Groups or conditions: objects with a unique id."""
    items, seen = [], set()
    for index, item in enumerate(raw.get(field) or []):
        if not isinstance(item, dict) or type(item.get("id")) is not str or not ID.match(item["id"]):
            errors.append("{}[{}] needs an id (letters, digits, '.', '_', '-')".format(field, index))
            continue
        if item["id"] in seen:
            errors.append("duplicate {} id {}".format(field[:-1], item["id"]))
            continue
        seen.add(item["id"])
        entry = {"id": item["id"]}
        for key in extra_keys:
            if key in ("min_subjects",):
                value = item.get(key)
                if value is not None and (type(value) is not int or value < 0):
                    errors.append("{}.{} must be a non-negative integer".format(item["id"], key))
                    value = None
                entry[key] = value
            elif key in ("min_credits",):
                entry[key] = clean_number(item.get(key), "{}.{}".format(item["id"], key), errors)
            else:
                entry[key] = clean_text(item.get(key), "{}.{}".format(item["id"], key), errors,
                                   required=key in ("name", "text"), limit=1000) or ""
        items.append(entry)
    return items


def _plan_rules(raw, errors):
    rules = []
    for index, item in enumerate(raw.get("rules") or []):
        item = {"text": item} if type(item) is str else item
        if not isinstance(item, dict):
            errors.append("rules[{}] must be text or an object".format(index))
            continue
        text = clean_text(item.get("text"), "rules[{}].text".format(index), errors, required=True, limit=2000, multiline=True)
        rules.append({"text": text or "", "source": clean_text(item.get("source"), "rules[{}].source".format(index), errors) or ""})
    return rules


def _plan_review(raw, errors):
    review = []
    for index, item in enumerate(raw.get("review") or []):
        if not isinstance(item, dict) or item.get("kind") not in REVIEW_KINDS:
            errors.append("review[{}] needs kind: {}".format(index, ", ".join(REVIEW_KINDS)))
            continue
        review.append({"kind": item["kind"],
                       "subject": clean_text(item.get("subject"), "review[{}].subject".format(index), errors, limit=64) or "",
                       "text": clean_text(item.get("text"), "review[{}].text".format(index), errors, required=True,
                                     limit=2000, multiline=True) or ""})
    return review


_SUBJECT_KEYS = {"id", "code", "name", "year", "term", "credits", "hours", "kind", "group", "promotion",
                 "final_exam", "free_exam", "requires", "source", "notes"}


def _plan_subject(item, group_ids, duration, errors, warnings):
    """One subject whose id is already known to be valid and unique."""
    sid = item["id"]
    label = "subject {}".format(sid)
    for key in sorted(set(item) - _SUBJECT_KEYS):
        warnings.append("{}: unknown field '{}' is ignored".format(label, key))
    subject = {"id": sid}
    subject["code"] = clean_text(item.get("code"), label + ".code", errors, limit=64) or ""
    subject["name"] = clean_text(item.get("name"), label + ".name", errors, required=True, limit=200) or sid
    year = item.get("year")
    if year is not None and (type(year) is not int or not 0 <= year <= 15):
        errors.append("{}: year must be an integer from 0 (entry courses, before year 1) to 15, or null for subjects "
                      "without an official year".format(label))
        year = None
    subject["year"] = year
    term = item.get("term")
    if term is not None and term != ANNUAL and (type(term) is not int or not 1 <= term <= 6):
        errors.append("{}: term must be an integer from 1 to 6, \"annual\" or null".format(label))
        term = None
    subject["term"] = term
    subject["credits"] = clean_number(item.get("credits"), label + ".credits", errors)
    subject["hours"] = clean_number(item.get("hours"), label + ".hours", errors)
    kind = item.get("kind", "mandatory")
    if kind not in KINDS:
        errors.append("{}: kind must be one of {}".format(label, ", ".join(KINDS)))
        kind = "mandatory"
    subject["kind"] = kind
    group = item.get("group")
    if group is not None and (type(group) is not str or group not in group_ids):
        errors.append("{}: unknown group {}".format(label, group))
        group = None
    subject["group"] = group
    for key in ("promotion", "final_exam", "free_exam"):
        subject[key] = clean_flag(item.get(key), "{}.{}".format(label, key), errors)
    requires = item.get("requires") or {}
    if not isinstance(requires, dict) or set(requires) - {"enroll", "final"}:
        errors.append("{}: requires is {{\"enroll\": R, \"final\": R}}".format(label))
        requires = {}
    subject["requires"] = {
        "enroll": normalize_requirement(requires.get("enroll"), label + " enroll requirement", errors),
        "final": normalize_requirement(requires.get("final"), label + " final requirement", errors),
    }
    subject["source"] = clean_text(item.get("source"), label + ".source", errors, limit=300) or ""
    subject["notes"] = clean_text(item.get("notes"), label + ".notes", errors, limit=2000, multiline=True) or ""
    if year is None and kind == "mandatory":
        warnings.append("{}: mandatory subject without an official year".format(label))
    if duration and year and year > duration:
        warnings.append("{}: year {} is beyond the plan's {} years".format(label, year, duration))
    return subject


def normalize_plan(raw, structure_only=False):
    """Validate a plan document. Returns (plan, errors, warnings); errors make it unusable.

    structure_only checks every field but not references, cycles or reachability, and accepts a plan without
    subjects yet (a draft being written in the editor).
    """
    errors, warnings = [], []
    if not isinstance(raw, dict):
        return None, ["a plan is a JSON object"], []
    if raw.get("schema", SCHEMA) != SCHEMA:
        errors.append("unsupported plan schema {!r} (this Nexo reads schema {})".format(raw.get("schema"), SCHEMA))
    raw = dict(raw)
    for key in ("sources", "groups", "conditions", "rules", "review"):
        if raw.get(key) is not None and not isinstance(raw[key], list):
            errors.append("{} must be a list".format(key))
            raw[key] = []
    plan = _plan_header(raw, errors, warnings)
    plan["sources"] = _plan_sources(raw, errors, warnings)
    plan["groups"] = _plan_entries(raw, "groups", ("name", "min_subjects", "min_credits", "source"), errors)
    plan["conditions"] = _plan_entries(raw, "conditions", ("text", "source"), errors)
    plan["rules"] = _plan_rules(raw, errors)
    plan["review"] = _plan_review(raw, errors)
    subjects, ids = [], set()
    group_ids = {g["id"] for g in plan["groups"]}
    raw_subjects = raw.get("subjects")
    if not isinstance(raw_subjects, list) or (not raw_subjects and not structure_only):
        errors.append("subjects must be a non-empty list")
        raw_subjects = []
    if len(raw_subjects) > MAX_SUBJECTS:
        errors.append("more than {} subjects".format(MAX_SUBJECTS))
        raw_subjects = []
    for index, item in enumerate(raw_subjects):
        label = "subjects[{}]".format(index)
        if not isinstance(item, dict):
            errors.append("{} must be an object".format(label))
            continue
        sid = item.get("id")
        if type(sid) is not str or not ID.match(sid):
            errors.append("{}: id must be 1-64 letters, digits, '.', '_' or '-' (use the official code when there is one)".format(label))
            continue
        if sid in ids:
            errors.append("duplicate subject id {}".format(sid))
            continue
        ids.add(sid)
        subjects.append(_plan_subject(item, group_ids, plan["duration_years"], errors, warnings))
    plan["subjects"] = subjects
    if not errors and not structure_only:
        _check_references(plan, errors, warnings)
    if not errors and not structure_only:
        _check_reachability(plan, errors)
    return plan, list(dict.fromkeys(errors)), list(dict.fromkeys(warnings))


def _check_references(plan, errors, warnings):
    by_id = {s["id"]: s for s in plan["subjects"]}
    conditions = {c["id"] for c in plan["conditions"]}
    years = {s["year"] for s in plan["subjects"] if s["kind"] == "mandatory"}
    for subject in plan["subjects"]:
        for which in ("enroll", "final"):
            req = subject["requires"][which]
            label = "subject {} {} requirement".format(subject["id"], which)
            for node in _walk(req):
                if "condition" in node and node["condition"] not in conditions:
                    errors.append("{}: unknown condition {}".format(label, node["condition"]))
                if "year" in node and node["year"] not in years:
                    errors.append("{}: no mandatory subject in year {}".format(label, node["year"]))
                if "count" in node:
                    pool = count_pool(node, [s["id"] for s in plan["subjects"]], subject["id"])
                    if node["count"] > len(pool):
                        errors.append("{}: needs {} subjects but only {} are listed".format(label, node["count"], len(pool)))
            for ref, level in requirement_refs(req):
                if ref == subject["id"]:
                    errors.append("{}: a subject cannot require itself".format(label))
                elif ref not in by_id:
                    errors.append("{}: unknown subject {}".format(label, ref))
                else:
                    other = by_id[ref]
                    if subject["year"] is not None and other["year"] is not None and other["year"] > subject["year"]:
                        warnings.append("subject {} (year {}) requires {} from a later year ({}): check the source".format(
                            subject["id"], subject["year"], ref, other["year"]))
        if subject["final_exam"] is False and subject["requires"]["final"]:
            warnings.append("subject {} has no final exam but lists final requirements: they apply when it is "
                            "passed".format(subject["id"]))
        if subject["final_exam"] is False and subject["promotion"]:
            warnings.append("subject {}: promotion is meaningless without a final exam".format(subject["id"]))
    unknown_promotion = [s["id"] for s in plan["subjects"] if s["promotion"] is None]
    if unknown_promotion and len(unknown_promotion) < len(plan["subjects"]):
        warnings.append("promotion unknown for {} subjects: {}".format(len(unknown_promotion), ", ".join(unknown_promotion[:12])))


def count_pool(req, subject_ids, owner):
    """The subjects a count requirement counts: its explicit list, or every other subject of the plan."""
    if req.get("from") is not None:
        return req["from"]
    return [sid for sid in subject_ids if sid != owner]


def achieved(plan, reach_course, reach_passed, req, owner=None, *, extra_credits=0, conditions=None):
    """Truth of a requirement under a set of achieved course approvals and passes, credits from outside the plan, and the
    conditions that are met (None: every condition can be met)."""
    if req is None:
        return True
    more = {"extra_credits": extra_credits, "conditions": conditions}
    if "all" in req:
        return all(achieved(plan, reach_course, reach_passed, item, owner, **more) for item in req["all"])
    if "any" in req:
        return any(achieved(plan, reach_course, reach_passed, item, owner, **more) for item in req["any"])
    have = reach_course if req.get("level") == "course" else reach_passed
    if "subject" in req:
        return req["subject"] in have
    if "count" in req:
        pool = count_pool(req, [s["id"] for s in plan["subjects"]], owner)
        return sum(1 for item in pool if item in have) >= req["count"]
    if "year" in req:
        return all(s["id"] in have for s in plan["subjects"]
                   if s["year"] == req["year"] and s["kind"] == "mandatory" and s["id"] != owner)
    if "credits" in req:
        return sum(s["credits"] or 0 for s in plan["subjects"] if s["id"] in reach_passed) + extra_credits >= req["credits"]
    return conditions is None or req.get("condition") in conditions


def blocking_requirements(plan, course, passed, req, owner, **more):
    """The (subject, level) nodes that keep an unmet requirement unmet; satisfied branches are skipped."""
    if req is None or achieved(plan, course, passed, req, owner, **more):
        return []
    if "all" in req or "any" in req:
        return list(dict.fromkeys(node for item in req.get("all") or req.get("any")
                                  for node in blocking_requirements(plan, course, passed, item, owner, **more)))
    have = course if req.get("level") == "course" else passed
    if "subject" in req:
        return [(req["subject"], req["level"])]
    if "count" in req:
        return [(ref, req["level"]) for ref in count_pool(req, [s["id"] for s in plan["subjects"]], owner)
                if ref not in have]
    return []


def _check_reachability(plan, errors):
    """Find subjects no trajectory can ever pass: dependency cycles or requirements that cannot be met."""
    course, passed = set(), set()
    changed = True
    while changed:
        changed = False
        for subject in plan["subjects"]:
            sid, req = subject["id"], subject["requires"]
            if sid not in course and achieved(plan, course, passed, req["enroll"], sid):
                course.add(sid)
                changed = True
            if sid in course and sid not in passed and achieved(plan, course, passed, req["final"], sid):
                passed.add(sid)
                changed = True
    stuck = [s for s in plan["subjects"] if s["id"] not in passed]
    if not stuck:
        return
    by_id = {s["id"]: s for s in plan["subjects"]}

    def deps(node):
        sid, level = node
        req = by_id[sid]["requires"]
        out = (blocking_requirements(plan, course, passed, req["enroll"], sid) if level == "course"
               else [(sid, "course")] + blocking_requirements(plan, course, passed, req["final"], sid))
        return [(ref, lvl) for ref, lvl in out if ref in by_id]

    def blocked(node):
        return node[0] not in (course if node[1] == "course" else passed)

    def find_cycle(start):
        path, on_path, visited = [start], {start: 0}, {start}
        stack = [iter([d for d in deps(start) if blocked(d)])]
        while stack:
            nxt = next(stack[-1], None)
            if nxt is None:
                stack.pop()
                del on_path[path.pop()]
                continue
            if nxt in on_path:
                return path[on_path[nxt]:] + [nxt]
            if nxt in visited:
                continue
            visited.add(nxt)
            on_path[nxt] = len(path)
            path.append(nxt)
            stack.append(iter([d for d in deps(nxt) if blocked(d)]))
        return None

    reported, in_cycles = set(), set()
    for subject in stuck:
        start = (subject["id"], "course" if subject["id"] not in course else "passed")
        found = find_cycle(start)
        if found:
            key = frozenset(sid for sid, _ in found)
            if key in reported:
                continue
            reported.add(key)
            in_cycles |= key
            chain = " → ".join("{} ({})".format(sid, "enroll" if lvl == "course" else "pass") for sid, lvl in found)
            errors.append("prerequisite cycle: {}. No student could ever take these subjects; check the source "
                          "and correct the requirements".format(chain))
    for subject in stuck:
        if subject["id"] not in in_cycles:
            which = "enroll in" if subject["id"] not in course else "pass"
            errors.append("subject {}: no trajectory can {} it (a requirement can never be met, or it depends on a "
                          "subject that cannot be passed)".format(subject["id"], which))


def year_key(year):
    """Key of an official year in summaries: "0" for entry courses, "1".."15", "none" for subjects without a year."""
    return NO_YEAR if year is None else str(year)


def year_order(key):
    return (1, 0) if key == NO_YEAR else (0, int(key))


def year_label(year):
    if year is None:
        return "Without an official year"
    return "Entry courses" if year == 0 else "Year {}".format(year)


def term_label(term):
    return "" if term is None else "annual" if term == ANNUAL else "term {}".format(term)


def starts_in(subject, term):
    """Whether the subject can begin in a term, as far as the plan says: annual ones begin with the year."""
    return subject["term"] in (None, term) or (subject["term"] == ANNUAL and term == 1)


def plan_summary(plan):
    years = {}
    for subject in plan["subjects"]:
        years.setdefault(year_key(subject["year"]), []).append(subject["id"])
    edges = sum(len(requirement_refs(s["requires"]["enroll"])) + len(requirement_refs(s["requires"]["final"]))
                for s in plan["subjects"])
    return {"id": plan["id"], "degree": plan["degree"], "institution": plan["institution"], "version": plan["version"],
            "status": plan["status"], "subjects": len(plan["subjects"]),
            "mandatory": sum(1 for s in plan["subjects"] if s["kind"] == "mandatory"),
            "years": {k: len(years[k]) for k in sorted(years, key=year_order)}, "requirements": edges,
            "credits": sum(s["credits"] or 0 for s in plan["subjects"] if s["kind"] == "mandatory"),
            "open_review": sum(1 for r in plan["review"] if r["kind"] in ("ambiguity", "missing"))}


# ---------------------------------------------------------------- tables (CSV / TSV)

TABLE_COLUMNS = ("id", "code", "name", "year", "term", "credits", "hours", "kind", "group", "promotion", "final_exam",
                 "free_exam", "enroll_course", "enroll_passed", "final_course", "final_passed", "notes")


def plan_from_table(text, meta):
    """Build a draft plan from a table with a header row.

    Columns (case-insensitive; only id, name and year are required): id, code, name, year, term, credits, hours,
    kind, group, promotion, final_exam, free_exam, enroll_course, enroll_passed, final_course, final_passed, notes.
    Requirement columns list subject ids separated by spaces, commas or semicolons; all of them are required.
    """
    import csv
    import io
    sample = text[:4096]
    delimiter = "\t" if sample.count("\t") > sample.count(",") and sample.count("\t") > sample.count(";") else (
        ";" if sample.count(";") > sample.count(",") else ",")
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    if not reader.fieldnames:
        raise ValidationError("The table is empty.")
    fields = {name.strip().casefold(): name for name in reader.fieldnames if name}
    for needed in ("id", "name"):
        if needed not in fields:
            raise ValidationError("The table needs an '{}' column; columns found: {}".format(needed, ", ".join(reader.fieldnames)))

    def cell(row, key):
        return (row.get(fields[key]) or "").strip() if key in fields else ""

    def boolean(value):
        value = value.casefold()
        if value in ("yes", "y", "true", "1", "si", "sí", "x"):
            return True
        if value in ("no", "n", "false", "0"):
            return False
        return None

    def number(row, key):
        value = cell(row, key)
        try:
            parsed = float(value.replace(",", "."))
        except ValueError:
            raise ValidationError("Row of {}, column '{}': {!r} is not a number{}.".format(
                cell(row, "id") or "(no id)", key, value, " or \"annual\"" if key == "term" else "")) from None
        return int(parsed) if parsed.is_integer() else parsed

    subjects = []
    for row in reader:
        if not any((value or "").strip() for value in row.values() if isinstance(value, str)):
            continue
        subject = {"id": cell(row, "id"), "name": cell(row, "name")}
        for key in ("code", "kind", "group", "notes"):
            if cell(row, key):
                subject[key] = cell(row, key)
        for key in ("year", "term"):
            if key == "term" and cell(row, key).casefold() in ("annual", "anual", "yearly", "full year"):
                subject[key] = ANNUAL
            elif cell(row, key):
                subject[key] = number(row, key)
        for key in ("credits", "hours"):
            if cell(row, key):
                subject[key] = number(row, key)
        for key in ("promotion", "final_exam", "free_exam"):
            if cell(row, key):
                subject[key] = boolean(cell(row, key))
        requires = {}
        for which in ("enroll", "final"):
            items = []
            for level in LEVELS:
                for ref in re.split(r"[\s,;]+", cell(row, "{}_{}".format(which, level))):
                    if ref:
                        items.append({"subject": ref, "level": level})
            if items:
                requires[which] = items
        if requires:
            subject["requires"] = requires
        subjects.append(subject)
    plan = dict(meta)
    plan.update(schema=SCHEMA, status="draft", subjects=subjects)
    unread = [name for key, name in fields.items() if key not in TABLE_COLUMNS]
    if unread:
        plan["review"] = [{"kind": "missing", "text": "These columns of the table were not read: {}. If one of them "
                           "lists prerequisites, rename it to enroll_course, enroll_passed, final_course or "
                           "final_passed and convert the table again.".format(", ".join(unread))}]
    return plan
