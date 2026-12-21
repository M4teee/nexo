"""Degree plan, personal roadmap and academic history (`nexo degree`).

The degree folder of a vault (``degree`` in ``.nexo/config.toml``, ``25-Courses/Degree`` by default on standard vaults) holds:

- ``Plans/<plan-id>.json``: official curriculum versions. A plan is imported as a ``draft`` the user reviews and
  corrects, then ``confirmed``; a confirmed plan is never rewritten (a corrected or newer curriculum is a new plan).
- ``Progress.json``: the student's own data, kept apart from every plan: the active plan, personal planning per
  subject, conditions met, subjects outside the plan, plan migrations, and the academic history as a list of
  events (course attempts, final exams, equivalences). Events are never deleted: a correction amends an event and
  keeps the previous values, a mistake is voided with a reason.
- ``Roadmap.md``: a generated summary readable in Obsidian or any editor; Nexo leaves it alone once edited by hand.

Everything the graph shows is computed here (``evaluate``) from a plan and the history, so the command line, the
agent and the local web app (``degree_app.py``) share one model. Nothing here reads the network or runs a model;
extracting a plan from a PDF or a web page is the agent's work under the ``nexo-degree`` skill.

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

import hashlib
import json
import re
import unicodedata
from datetime import date
from pathlib import Path

from .config import is_custom
from .errors import ConflictError, ValidationError
from .paths import checked_target, safe_relative
from .transaction import _file_state, apply_transaction, recover_unfinished, vault_lock
from .vault import CONFIG_PATH, config_bytes, validate_vault

DEFAULT_FOLDER = "25-Courses/Degree"
PLANS = "Plans"
PROGRESS = "Progress.json"
REPORT = "Roadmap.md"
README = "README.md"
SCHEMA = 1
MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_SUBJECTS = 1000
MAX_DEPTH = 12

LEVELS = ("course", "passed")
NO_YEAR = "none"  # summary key of subjects without an official year (year 0 holds the entry courses)
KINDS = ("mandatory", "elective", "optional")
EVENT_KINDS = ("course", "final", "equivalence")
OUTCOMES = {
    "course": ("in-progress", "passed", "promoted", "failed", "withdrawn"),
    "final": ("passed", "failed", "absent"),
    "equivalence": ("passed", "course"),
}
PLANNING = ("planned", "deferred")
REVIEW_KINDS = ("assumption", "ambiguity", "missing", "correction")
STATES = ("passed", "course-approved", "in-progress", "failed", "available", "locked")
EDITABLE = ("outcome", "grade", "period", "date", "free", "source", "note")

_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_PLAN_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,79}$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MARKER = re.compile(r"^<!-- nexo:generated sha256=([0-9a-f]{64}) -->$", re.M)


# ---------------------------------------------------------------- small helpers

def _text(value, label, errors, *, required=False, limit=500, multiline=False):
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


def _number(value, label, errors):
    if value is None:
        return None
    if type(value) not in (int, float) or value < 0:
        errors.append("{} must be a non-negative number or null".format(label))
        return None
    return value


def _flag(value, label, errors):
    if value is None or type(value) is bool:
        return value
    errors.append("{} must be true, false or null (unknown)".format(label))
    return None


def _date(value, label, errors):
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


def _grade(value, errors):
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
        return int(number) if number.is_integer() else number
    errors.append("grade must be a number or a short text (up to 12 characters)")
    return None


def natural_key(text):
    """Sort key for personal periods: 2026-2 before 2026-10, numbers compared as numbers."""
    return [(0, int(part), "") if part.isdigit() else (1, 0, part.casefold()) for part in re.split(r"(\d+)", text or "") if part]


def _fold(text):
    text = unicodedata.normalize("NFKD", text or "")
    return re.sub(r"[^a-z0-9]+", " ", "".join(ch for ch in text if not unicodedata.combining(ch)).casefold()).strip()


def _dump(data):
    return (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=False) + "\n").encode("utf-8")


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
    known = {"schema", "id", "status", "degree", "institution", "version", "duration_years", "credit_unit",
             "terms_per_year", "sources", "subjects", "groups", "conditions", "rules", "review", "supersedes",
             "notes", "confirmed", "imported"}
    for key in sorted(set(raw) - known):
        warnings.append("unknown plan field '{}' is ignored".format(key))
    plan = {"schema": SCHEMA}
    pid = raw.get("id")
    if type(pid) is not str or not _PLAN_ID.match(pid):
        errors.append("id must be lowercase letters, digits, '.', '_' or '-' (for example 'example-engineering-2023')")
    plan["id"] = pid if type(pid) is str else None
    status = raw.get("status", "draft")
    if status not in ("draft", "confirmed"):
        errors.append("status must be draft or confirmed")
    plan["status"] = status
    plan["degree"] = _text(raw.get("degree"), "degree", errors, required=True, limit=200)
    plan["institution"] = _text(raw.get("institution"), "institution", errors, limit=200) or ""
    if not plan["institution"]:
        warnings.append("institution is missing")
    plan["version"] = _text(raw.get("version"), "version", errors, limit=80) or ""
    if not plan["version"]:
        warnings.append("curriculum version (plan year) is missing: different versions cannot be told apart")
    duration = raw.get("duration_years")
    if duration is not None and (type(duration) is not int or not 1 <= duration <= 15):
        errors.append("duration_years must be an integer from 1 to 15")
        duration = None
    plan["duration_years"] = duration
    plan["credit_unit"] = _text(raw.get("credit_unit"), "credit_unit", errors, limit=40) or "credits"
    terms = raw.get("terms_per_year")
    if terms is not None and (type(terms) is not int or not 1 <= terms <= 6):
        errors.append("terms_per_year must be an integer from 1 to 6")
        terms = None
    plan["terms_per_year"] = terms
    for key in ("supersedes", "notes"):
        plan[key] = _text(raw.get(key), key, errors, limit=4000, multiline=key == "notes") or ""
    for key in ("confirmed", "imported"):
        plan[key] = _date(raw.get(key), key, errors)

    sources = []
    for index, item in enumerate(raw.get("sources") or []):
        if not isinstance(item, dict):
            errors.append("sources[{}] must be an object".format(index))
            continue
        entry = {}
        for key in ("title", "url", "path", "pages", "note"):
            value = _text(item.get(key), "sources[{}].{}".format(index, key), errors, limit=1000)
            if value:
                entry[key] = value
        entry["retrieved"] = _date(item.get("retrieved"), "sources[{}].retrieved".format(index), errors)
        if not (entry.get("url") or entry.get("path") or entry.get("title")):
            errors.append("sources[{}] needs a title, url or path".format(index))
        sources.append(entry)
    if not sources:
        warnings.append("no source: record where the plan came from (official PDF, web page) so it can be checked")
    plan["sources"] = sources

    def _named(field, extra_keys):
        items, seen = [], set()
        for index, item in enumerate(raw.get(field) or []):
            if not isinstance(item, dict) or type(item.get("id")) is not str or not _ID.match(item["id"]):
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
                    entry[key] = _number(item.get(key), "{}.{}".format(item["id"], key), errors)
                else:
                    entry[key] = _text(item.get(key), "{}.{}".format(item["id"], key), errors,
                                       required=key in ("name", "text"), limit=1000) or ""
            items.append(entry)
        return items

    plan["groups"] = _named("groups", ("name", "min_subjects", "min_credits", "source"))
    plan["conditions"] = _named("conditions", ("text", "source"))
    rules = []
    for index, item in enumerate(raw.get("rules") or []):
        item = {"text": item} if type(item) is str else item
        if not isinstance(item, dict):
            errors.append("rules[{}] must be text or an object".format(index))
            continue
        text = _text(item.get("text"), "rules[{}].text".format(index), errors, required=True, limit=2000, multiline=True)
        rules.append({"text": text or "", "source": _text(item.get("source"), "rules[{}].source".format(index), errors) or ""})
    plan["rules"] = rules
    review = []
    for index, item in enumerate(raw.get("review") or []):
        if not isinstance(item, dict) or item.get("kind") not in REVIEW_KINDS:
            errors.append("review[{}] needs kind: {}".format(index, ", ".join(REVIEW_KINDS)))
            continue
        review.append({"kind": item["kind"],
                       "subject": _text(item.get("subject"), "review[{}].subject".format(index), errors, limit=64) or "",
                       "text": _text(item.get("text"), "review[{}].text".format(index), errors, required=True,
                                     limit=2000, multiline=True) or ""})
    plan["review"] = review

    subjects, ids = [], set()
    group_ids = {g["id"] for g in plan["groups"]}
    raw_subjects = raw.get("subjects")
    if not isinstance(raw_subjects, list) or (not raw_subjects and not structure_only):
        errors.append("subjects must be a non-empty list")
        raw_subjects = []
    if len(raw_subjects) > MAX_SUBJECTS:
        errors.append("more than {} subjects".format(MAX_SUBJECTS))
        raw_subjects = []
    subject_keys = {"id", "code", "name", "year", "term", "credits", "hours", "kind", "group", "promotion",
                    "final_exam", "free_exam", "requires", "source", "notes"}
    for index, item in enumerate(raw_subjects):
        label = "subjects[{}]".format(index)
        if not isinstance(item, dict):
            errors.append("{} must be an object".format(label))
            continue
        sid = item.get("id")
        if type(sid) is not str or not _ID.match(sid):
            errors.append("{}: id must be 1-64 letters, digits, '.', '_' or '-' (use the official code when there is one)".format(label))
            continue
        label = "subject {}".format(sid)
        if sid in ids:
            errors.append("duplicate subject id {}".format(sid))
            continue
        ids.add(sid)
        for key in sorted(set(item) - subject_keys):
            warnings.append("{}: unknown field '{}' is ignored".format(label, key))
        subject = {"id": sid}
        subject["code"] = _text(item.get("code"), label + ".code", errors, limit=64) or ""
        subject["name"] = _text(item.get("name"), label + ".name", errors, required=True, limit=200) or sid
        year = item.get("year")
        if year is not None and (type(year) is not int or not 0 <= year <= 15):
            errors.append("{}: year must be an integer from 0 (entry courses, before year 1) to 15, or null for subjects "
                          "without an official year".format(label))
            year = None
        subject["year"] = year
        term = item.get("term")
        if term is not None and (type(term) is not int or not 1 <= term <= 6):
            errors.append("{}: term must be an integer from 1 to 6 or null".format(label))
            term = None
        subject["term"] = term
        subject["credits"] = _number(item.get("credits"), label + ".credits", errors)
        subject["hours"] = _number(item.get("hours"), label + ".hours", errors)
        kind = item.get("kind", "mandatory")
        if kind not in KINDS:
            errors.append("{}: kind must be one of {}".format(label, ", ".join(KINDS)))
            kind = "mandatory"
        subject["kind"] = kind
        group = item.get("group")
        if group is not None and group not in group_ids:
            errors.append("{}: unknown group {}".format(label, group))
            group = None
        subject["group"] = group
        for key in ("promotion", "final_exam", "free_exam"):
            subject[key] = _flag(item.get(key), "{}.{}".format(label, key), errors)
        requires = item.get("requires") or {}
        if not isinstance(requires, dict) or set(requires) - {"enroll", "final"}:
            errors.append("{}: requires is {{\"enroll\": R, \"final\": R}}".format(label))
            requires = {}
        subject["requires"] = {
            "enroll": normalize_requirement(requires.get("enroll"), label + " enroll requirement", errors),
            "final": normalize_requirement(requires.get("final"), label + " final requirement", errors),
        }
        subject["source"] = _text(item.get("source"), label + ".source", errors, limit=300) or ""
        subject["notes"] = _text(item.get("notes"), label + ".notes", errors, limit=2000, multiline=True) or ""
        if year is None and kind == "mandatory":
            warnings.append("{}: mandatory subject without an official year".format(label))
        if duration and year and year > duration:
            warnings.append("{}: year {} is beyond the plan's {} years".format(label, year, duration))
        subjects.append(subject)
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


def _achieved(plan, reach_course, reach_passed, req, owner=None):
    """Truth of a requirement under a set of achieved course approvals and passes (conditions are achievable)."""
    if req is None:
        return True
    if "all" in req:
        return all(_achieved(plan, reach_course, reach_passed, item, owner) for item in req["all"])
    if "any" in req:
        return any(_achieved(plan, reach_course, reach_passed, item, owner) for item in req["any"])
    have = reach_course if req.get("level") == "course" else reach_passed
    if "subject" in req:
        return req["subject"] in have
    if "count" in req:
        pool = count_pool(req, [s["id"] for s in plan["subjects"]], owner)
        return sum(1 for item in pool if item in have) >= req["count"]
    if "year" in req:
        return all(s["id"] in have for s in plan["subjects"] if s["year"] == req["year"] and s["kind"] == "mandatory")
    if "credits" in req:
        return sum(s["credits"] or 0 for s in plan["subjects"] if s["id"] in reach_passed) >= req["credits"]
    return True


def _blocking(plan, course, passed, req, owner):
    """The (subject, level) nodes that keep an unmet requirement unmet; satisfied branches are skipped."""
    if req is None or _achieved(plan, course, passed, req, owner):
        return []
    if "all" in req or "any" in req:
        return list(dict.fromkeys(node for item in req.get("all") or req.get("any")
                                  for node in _blocking(plan, course, passed, item, owner)))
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
            if sid not in course and _achieved(plan, course, passed, req["enroll"], sid):
                course.add(sid)
                changed = True
            if sid in course and sid not in passed and _achieved(plan, course, passed, req["final"], sid):
                passed.add(sid)
                changed = True
    stuck = [s for s in plan["subjects"] if s["id"] not in passed]
    if not stuck:
        return
    by_id = {s["id"]: s for s in plan["subjects"]}

    def deps(node):
        sid, level = node
        req = by_id[sid]["requires"]
        out = (_blocking(plan, course, passed, req["enroll"], sid) if level == "course"
               else [(sid, "course")] + _blocking(plan, course, passed, req["final"], sid))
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


def _year_order(key):
    return (1, 0) if key == NO_YEAR else (0, int(key))


def year_label(year):
    if year is None:
        return "Without an official year"
    return "Entry courses" if year == 0 else "Year {}".format(year)


def plan_summary(plan):
    years = {}
    for subject in plan["subjects"]:
        years.setdefault(year_key(subject["year"]), []).append(subject["id"])
    edges = sum(len(requirement_refs(s["requires"]["enroll"])) + len(requirement_refs(s["requires"]["final"]))
                for s in plan["subjects"])
    return {"id": plan["id"], "degree": plan["degree"], "institution": plan["institution"], "version": plan["version"],
            "status": plan["status"], "subjects": len(plan["subjects"]),
            "mandatory": sum(1 for s in plan["subjects"] if s["kind"] == "mandatory"),
            "years": {k: len(years[k]) for k in sorted(years, key=_year_order)}, "requirements": edges,
            "credits": sum(s["credits"] or 0 for s in plan["subjects"] if s["kind"] == "mandatory"),
            "open_review": sum(1 for r in plan["review"] if r["kind"] in ("ambiguity", "missing"))}


# ---------------------------------------------------------------- tables (CSV / TSV)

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

    def number(value):
        if not value:
            return None
        try:
            parsed = float(value.replace(",", "."))
        except ValueError:
            raise ValidationError("Not a number in the table: {!r}".format(value)) from None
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
            if cell(row, key):
                value = number(cell(row, key))
                subject[key] = int(value) if isinstance(value, (int, float)) and float(value).is_integer() else value
        for key in ("credits", "hours"):
            if cell(row, key):
                subject[key] = number(cell(row, key))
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
    return plan


# ---------------------------------------------------------------- progress

def empty_progress():
    return {"schema": SCHEMA, "active_plan": None, "subjects": {}, "conditions": {}, "extra": [], "migrations": [],
            "events": []}


def normalize_progress(raw):
    """Validate Progress.json. Raises ValidationError: Nexo never rewrites a progress file it cannot read fully."""
    errors = []
    if not isinstance(raw, dict) or raw.get("schema") != SCHEMA:
        raise ValidationError("Progress.json is not a schema {} progress file.".format(SCHEMA))
    out = empty_progress()
    active = raw.get("active_plan")
    if active is not None and (type(active) is not str or not _PLAN_ID.match(active)):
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
            item["period"] = _text(entry["period"], "subjects.{}.period".format(sid), errors, limit=40)
        if entry.get("note"):
            item["note"] = _text(entry["note"], "subjects.{}.note".format(sid), errors, limit=4000, multiline=True)
        if item:
            out["subjects"][sid] = item
    for cid, entry in (raw.get("conditions") or {}).items():
        if not isinstance(entry, dict) or type(entry.get("met")) is not bool:
            errors.append("conditions.{} needs met: true|false".format(cid))
            continue
        out["conditions"][cid] = {"met": entry["met"], "date": _date(entry.get("date"), "conditions." + cid, errors),
                                  "note": _text(entry.get("note"), "conditions." + cid, errors, limit=2000) or ""}
    extra_ids = set()
    for index, entry in enumerate(raw.get("extra") or []):
        if not isinstance(entry, dict) or type(entry.get("id")) is not str or not _ID.match(entry["id"]):
            errors.append("extra[{}] needs an id".format(index))
            continue
        extra_ids.add(entry["id"])
        out["extra"].append({"id": entry["id"],
                             "name": _text(entry.get("name"), "extra name", errors, required=True, limit=200) or entry["id"],
                             "credits": _number(entry.get("credits"), "extra credits", errors),
                             "counts": bool(entry.get("counts", False)),
                             "institution": _text(entry.get("institution"), "extra institution", errors, limit=200) or "",
                             "note": _text(entry.get("note"), "extra note", errors, limit=2000, multiline=True) or ""})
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
        clean = _clean_event(event, problems)
        for key in ("recorded",):
            clean[key] = _date(event.get(key), "event {} {}".format(event["id"], key), problems)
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


def _clean_event(event, errors):
    kind = event.get("kind")
    if kind not in EVENT_KINDS:
        errors.append("kind must be one of {}".format(", ".join(EVENT_KINDS)))
        kind = "course"
    outcome = event.get("outcome")
    if outcome not in OUTCOMES[kind]:
        errors.append("a {} outcome is one of {}".format(kind, ", ".join(OUTCOMES[kind])))
    clean = {"id": event.get("id"), "subject": event.get("subject"), "plan": event.get("plan"), "kind": kind,
             "outcome": outcome}
    if type(clean["subject"]) is not str or not _ID.match(clean["subject"] or ""):
        errors.append("subject must be a subject id")
    clean["grade"] = _grade(event.get("grade"), errors)
    clean["period"] = _text(event.get("period"), "period", errors, limit=40) or None
    clean["date"] = _date(event.get("date"), "date", errors)
    clean["free"] = bool(event.get("free")) if kind == "final" else False
    clean["source"] = _text(event.get("source"), "source", errors, limit=300) or ""
    clean["note"] = _text(event.get("note"), "note", errors, limit=2000, multiline=True) or ""
    clean["exception"] = _text(event.get("exception"), "exception", errors, limit=1000) or ""
    return clean


# ---------------------------------------------------------------- evaluation

def _event_order(event):
    """Chronological order of events: period, then date, then the order they were recorded in."""
    return (natural_key(event.get("period") or ""), event.get("date") or "", natural_key(event["id"]))


def _before(a, b):
    """Whether event a happened before event b: by period when both have one, else by date, else as recorded."""
    if a.get("period") and b.get("period") and a["period"] != b["period"]:
        return natural_key(a["period"]) < natural_key(b["period"])
    if a.get("date") and b.get("date") and a["date"] != b["date"]:
        return a["date"] < b["date"]
    return natural_key(a["id"]) < natural_key(b["id"])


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
            info = self._academic(subject, self.history[sid])
            self.info[sid] = info
            if info["passed"]:
                self.passed.add(sid)
            if info["course_approved"]:
                self.course_ok.add(sid)
        self.extra_passed = {eid for eid in extra if any(_passing(e) for e in self.outside.get(eid, []))}
        self.extra_credits = sum(extra[eid]["credits"] or 0 for eid in self.extra_passed if extra[eid]["counts"])

    @staticmethod
    def _academic(subject, events):
        courses = [e for e in events if e["kind"] == "course"]
        finals = [e for e in events if e["kind"] == "final"]
        equivalences = [e for e in events if e["kind"] == "equivalence"]
        promoted = [e for e in courses if e["outcome"] == "promoted"]
        course_passed = [e for e in courses if e["outcome"] == "passed"]
        final_passed = [e for e in finals if e["outcome"] == "passed"]
        eq_passed = [e for e in equivalences if e["outcome"] == "passed"]
        no_final = subject["final_exam"] is False
        how, grade_event = None, None
        if final_passed:
            how, grade_event = "final", max(final_passed, key=_event_order)
        elif promoted:
            how, grade_event = "promotion", max(promoted, key=_event_order)
        elif eq_passed:
            how, grade_event = "equivalence", max(eq_passed, key=_event_order)
        elif no_final and course_passed:
            how, grade_event = "course", max(course_passed, key=_event_order)
        passed = how is not None
        course_approved = passed or bool(course_passed or promoted or equivalences)
        # an attempt is in progress until another course outcome that is not earlier closes it
        closing = [e for e in courses if e["outcome"] != "in-progress"]
        in_progress = not course_approved and any(
            e["outcome"] == "in-progress" and all(_before(c, e) for c in closing) for e in courses)
        failed_courses = [e for e in courses if e["outcome"] == "failed"]
        failed_finals = [e for e in finals if e["outcome"] == "failed"]
        if promoted:
            course_state = "promoted"
        elif course_passed:
            course_state = "passed"
        elif equivalences:
            course_state = "equivalence"
        elif in_progress:
            course_state = "in-progress"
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
        elif failed_finals:
            final_state = "failed"
        else:
            final_state = "pending"
        return {"passed": passed, "how": how, "course_approved": course_approved,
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
                    if s["year"] == req["year"] and s["kind"] == "mandatory" and s["id"] not in have]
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
        elif info["course"] == "failed":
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


def evaluate(plan, progress):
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
    for subject in sorted(plan["subjects"], key=lambda s: _year_order(year_key(s["year"]))):
        bucket = years.setdefault(year_key(subject["year"]), {"total": 0, "passed": 0})
        bucket["total"] += 1
        bucket["passed"] += subject["id"] in ev.passed
    counts = {state: 0 for state in STATES}
    for item in subjects.values():
        counts[item["state"]] += 1
    warnings = planning_conflicts(plan, progress, subjects)
    for sid, events in sorted(ev.outside.items()):
        if sid not in {e["id"] for e in progress["extra"]}:
            warnings.append("{} event(s) for {} have no equivalent in plan {}; they stay in the history".format(
                len(events), sid, plan["id"]))
    for sid in progress["subjects"]:
        if sid not in ev.by_id:
            warnings.append("planning for {} refers to a subject that is not in plan {}".format(sid, plan["id"]))
    summary = {
        "mandatory": len(mandatory), "mandatory_passed": sum(1 for s in mandatory if s["id"] in ev.passed),
        "credits": ev.credits(), "credits_total": sum(s["credits"] or 0 for s in mandatory),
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


def planning_conflicts(plan, progress, subjects):
    """Planned subjects whose enrollment requirements are not met, counting what is planned in an earlier period.

    A subject planned for a period may count on what is passed, approved or in progress now and on what is planned
    for an earlier period (assuming it goes well); one without a period counts only on what is already done.
    """
    warnings = []
    by_id = {s["id"]: s for s in plan["subjects"]}
    periods = {sid: s["period"] for sid, s in subjects.items() if s["planning"] == "planned" and s["period"]}
    for sid, item in sorted(subjects.items()):
        if item["planning"] != "planned" or item["state"] in ("passed", "course-approved", "in-progress"):
            continue
        if item["enroll"]["ok"]:
            continue
        period = item["period"]
        course, passed = set(), set()
        for ref, state in subjects.items():
            earlier = bool(period) and (state["state"] == "in-progress" or (
                ref in periods and natural_key(periods[ref]) < natural_key(period)))
            if state["state"] == "passed" or earlier:
                passed.add(ref)
            if state["academic"]["course_approved"] or ref in passed:
                course.add(ref)
        req = by_id[sid]["requires"]["enroll"]
        if _achieved(plan, course, passed, req, sid):
            continue
        blocking = [(ref, level) for ref, level in _blocking(plan, course, passed, req, sid) if ref in subjects]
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
        elif info["course_approved"] and outcome != "failed":
            errors.append("{} already has its course approved; record the final exam instead".format(sid))
        if outcome == "in-progress" and info["in_progress"]:
            errors.append("{} already has a course in progress; finish that attempt (amend its outcome) first".format(sid))
        if outcome == "promoted" and subject["promotion"] is False:
            errors.append("the plan says {} cannot be promoted".format(sid))
        if (outcome == "promoted" or (outcome == "passed" and subject["final_exam"] is False)) and not item["final"]["ok"]:
            warnings.append("passing {} while its final-exam requirements are not met: {}".format(
                sid, describe_missing(item["final"]["missing"], plan)))
        if not item["enroll"]["ok"]:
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
    return errors, warnings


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


# ---------------------------------------------------------------- vault files

def resolve_vault(vault):
    from .discovery import resolve_vault as resolve
    return resolve(vault)


def _read_json(path, relative):
    if path.is_symlink() or not path.is_file():
        raise ValidationError("Not a regular file: {}".format(relative))
    data = path.read_bytes()
    if len(data) > MAX_FILE_BYTES:
        raise ValidationError("File too large ({} bytes): {}".format(len(data), relative))
    try:
        return json.loads(data.decode("utf-8")), data
    except (UnicodeDecodeError, ValueError) as exc:
        raise ValidationError("{} is not valid UTF-8 JSON: {}".format(relative, exc)) from exc


def read_plan_file(path):
    """A plan document from any path (the draft an agent wrote); JSON only."""
    path = Path(path).expanduser()
    if path.suffix.lower() in (".csv", ".tsv"):
        raise ValidationError("Convert tables first: `nexo degree convert {} --id ... --degree ...`.".format(path.name))
    raw, _ = _read_json(path, str(path))
    return raw


class Workspace:
    """A vault's degree folder, loaded under the vault lock or for reading."""

    def __init__(self, vault, *, required=True):
        self.root = resolve_vault(vault)
        self.config = validate_vault(self.root)["config"]
        self.folder = self.config.get("degree")
        if self.folder is None and required:
            raise ValidationError("The degree roadmap is not set up in this vault; run `nexo degree init` first.")

    def rel(self, *parts):
        return "/".join((self.folder,) + parts)

    def plan_ids(self):
        if self.folder is None:
            return []
        directory = checked_target(self.root, self.rel(PLANS))
        if not directory.is_dir():
            return []
        return sorted(p.stem for p in directory.iterdir() if p.suffix == ".json" and _PLAN_ID.match(p.stem)
                      and not p.is_symlink())

    def plan(self, plan_id):
        if type(plan_id) is not str or not _PLAN_ID.match(plan_id):
            raise ValidationError("Not a plan id: {!r}".format(plan_id))
        relative = self.rel(PLANS, plan_id + ".json")
        path = checked_target(self.root, relative)
        if not path.exists():
            raise ValidationError("No plan {} in {}; available: {}".format(plan_id, self.rel(PLANS), ", ".join(self.plan_ids()) or "none"))
        raw, data = _read_json(path, relative)
        plan, errors, warnings = normalize_plan(raw)
        if plan and plan["id"] != plan_id:
            errors.append("the plan's id {} does not match its file name".format(plan["id"]))
        return plan, errors, warnings, data

    def progress(self):
        relative = self.rel(PROGRESS)
        path = checked_target(self.root, relative)
        if not path.exists():
            return empty_progress(), None
        raw, data = _read_json(path, relative)
        return normalize_progress(raw), data

    def state(self, relative):
        return _file_state(self.root, relative)


def revision(data):
    return hashlib.sha256(data or b"").hexdigest()[:16]


# ---------------------------------------------------------------- commands

README_TEXT = """# Degree roadmap

This folder holds your degree plan and your academic history, kept by Nexo (`nexo degree`).

- `Plans/` — official curriculum versions, one JSON file each. A confirmed plan is never rewritten: a newer or
  corrected curriculum is imported as a new plan, and your history moves to it with `nexo degree use`.
- `Progress.json` — your own data: which plan you follow, what you planned, every course attempt, final exam and
  equivalence (failed ones too), conditions met and subjects taken outside the plan. Nothing in it is ever deleted:
  corrections keep the previous values and mistakes are voided with a reason.
- `Roadmap.md` — a summary Nexo regenerates after each change. If you edit it by hand, Nexo stops updating it.
- `Sources/` — put the official plan documents here so the plan can always be checked against them.

Ask your agent ("import my degree plan", "I passed the Calculus I final with a 7", "what can I enroll in next
semester?") or open the interactive graph with `nexo degree open`. Back up this folder with the rest of your vault.
"""


def init(vault=None, folder=None, yes=False):
    """Create the degree folder and record it as `degree` in the vault configuration."""
    root = resolve_vault(vault)
    with vault_lock(root):
        recover_unfinished(root)
        config = validate_vault(root)["config"]
        current = config.get("degree")
        if folder is not None:
            folder = safe_relative(str(folder).strip().strip("/")).as_posix()
        if current and folder and folder != current:
            raise ConflictError("The degree roadmap is already set up in {}; move it by hand and edit `degree` in "
                                ".nexo/config.toml.".format(current))
        chosen = folder or current or (None if is_custom(config) else DEFAULT_FOLDER)
        if chosen is None:
            raise ValidationError("This vault keeps its own layout: choose a folder with --folder.")
        new_config = dict(config, degree=chosen)
        from .config import validate_vault_config
        validate_vault_config(new_config)
        target = checked_target(root, chosen)
        if target.exists() and not target.is_dir():
            raise ValidationError("Not a folder: {}".format(chosen))
        changes, expected, kept = {}, {}, []
        wanted = {README: README_TEXT.encode("utf-8"), PROGRESS: _dump(empty_progress()),
                  PLANS + "/.keep": b"", "Sources/.keep": b""}
        for name, data in wanted.items():
            relative = "{}/{}".format(chosen, name)
            if name.endswith("/.keep"):
                folder_rel = relative.rsplit("/", 1)[0]
                if checked_target(root, folder_rel).is_dir():
                    kept.append(folder_rel)
                    continue
            elif checked_target(root, relative).exists():
                kept.append(relative)
                continue
            changes[relative] = data
            expected[relative] = {"exists": False, "sha256": None, "mode": None}
        if current != chosen:
            changes[CONFIG_PATH] = config_bytes(new_config, version=config["product_version"])
            expected[CONFIG_PATH] = _file_state(root, CONFIG_PATH)
        result = {"ok": True, "vault": str(root), "folder": chosen, "create": sorted(p for p in changes if p != CONFIG_PATH),
                  "keep": kept, "config": CONFIG_PATH in changes, "applied": False, "transaction": None}
        if not changes:
            result["status"] = "already_set_up"
            return result
        if not yes:
            result["status"] = "planned"
            result["next"] = "Review this plan with the user, then run the same command with --yes."
            return result
        result["transaction"] = apply_transaction(root, changes, "degree", validator=lambda: validate_vault(root),
                                                  expected=expected)
        result["applied"], result["status"] = True, "set_up"
    return result


def check_file(path):
    """Validate a draft plan file (read-only): errors, warnings, open review items and a summary."""
    plan, errors, warnings = normalize_plan(read_plan_file(path))
    return _check_result(plan, errors, warnings)


def _check_result(plan, errors, warnings):
    result = {"ok": not errors, "errors": errors, "warnings": warnings}
    if plan and plan.get("subjects") is not None and plan.get("id"):
        result["plan"] = plan_summary(plan)
        result["review"] = plan["review"]
        names = {s["id"]: s["name"] for s in plan["subjects"]}
        result["subjects"] = [{"id": s["id"], "name": s["name"], "year": s["year"], "term": s["term"],
                               "credits": s["credits"], "kind": s["kind"], "promotion": s["promotion"],
                               "final_exam": s["final_exam"],
                               "enroll": describe_requirement(s["requires"]["enroll"], names),
                               "final": describe_requirement(s["requires"]["final"], names)} for s in plan["subjects"]]
    return result


def convert(path, output, meta):
    """Turn a CSV/TSV table into a draft plan JSON file (created exclusively) and validate it."""
    source = Path(path).expanduser()
    data = source.read_bytes()
    if len(data) > MAX_FILE_BYTES:
        raise ValidationError("File too large: {}".format(source))
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationError("{} is not UTF-8; export the table as UTF-8 CSV.".format(source)) from exc
    raw = plan_from_table(text, {k: v for k, v in meta.items() if v is not None})
    plan, errors, warnings = normalize_plan(raw)
    result = _check_result(plan, errors, warnings)
    target = Path(output).expanduser()
    try:
        with target.open("xb") as stream:
            stream.write(_dump(raw))
    except FileExistsError:
        raise ConflictError("{} already exists; choose another --output.".format(target)) from None
    result.update(output=str(target), next="Review the draft (add sources, review notes, any/credits rules), then "
                                           "`nexo degree import {}`.".format(target))
    return result


def _canonical_plan(plan):
    keep = dict(plan)
    for subject in keep["subjects"]:
        for key in ("code", "source", "notes"):
            if not subject.get(key):
                subject.pop(key, None)
    return keep


def import_plan(path, vault=None, yes=False, replace=False, today=None):
    """Store a reviewed draft as Plans/<id>.json (status draft). Confirmed plans are never replaced."""
    raw = read_plan_file(path)
    plan, errors, warnings = normalize_plan(raw)
    result = _check_result(plan, errors, warnings)
    result.update(applied=False, vault=None)
    if errors:
        result["status"] = "invalid"
        result["next"] = "Fix the errors in the draft and check it again with `nexo degree check`."
        return result
    ws = Workspace(vault)
    result["vault"] = str(ws.root)
    relative = ws.rel(PLANS, plan["id"] + ".json")
    with vault_lock(ws.root):
        recover_unfinished(ws.root)
        state = ws.state(relative)
        if state["exists"]:
            current, _, _, _ = ws.plan(plan["id"])
            if current and current["status"] == "confirmed":
                raise ConflictError("Plan {} is confirmed and never rewritten. Import the corrected or newer curriculum "
                                    "with a new id (for example {}-r2) and \"supersedes\": \"{}\", then move to it with "
                                    "`nexo degree use`.".format(plan["id"], plan["id"], plan["id"]))
            if not replace:
                raise ConflictError("A draft {} already exists; add --replace to replace it with this one.".format(plan["id"]))
        plan["status"] = "draft"
        plan["confirmed"] = None
        plan["imported"] = (today or date.today()).isoformat()
        result["path"] = relative
        result["replaces"] = state["exists"]
        if not yes:
            result["status"] = "planned"
            result["next"] = ("Show the user the subjects by year, every requirement and every review item; correct the "
                              "draft with them, then run the same command with --yes. Confirm it afterwards with "
                              "`nexo degree confirm {}`.".format(plan["id"]))
            return result
        result["transaction"] = apply_transaction(ws.root, {relative: _dump(_canonical_plan(plan))}, "degree",
                                                  validator=lambda: validate_vault(ws.root), expected={relative: state})
        result["applied"], result["status"] = True, "imported"
    return result


def _write(ws, progress, progress_state, extra_changes=None, extra_expected=None):
    """Write Progress.json and the generated Roadmap.md in one transaction; returns (transaction, report note)."""
    changes = {ws.rel(PROGRESS): _dump(progress)}
    expected = {ws.rel(PROGRESS): progress_state}
    report_note = None
    plan_id = progress.get("active_plan")
    if plan_id:
        plan, errors, _, _ = ws.plan(plan_id)
        if not errors:
            report_rel = ws.rel(REPORT)
            report_state = ws.state(report_rel)
            if report_state["exists"] and not _report_untouched(checked_target(ws.root, report_rel)):
                report_note = "{} was edited by hand, so Nexo left it alone; delete or rename it to get the summary back".format(report_rel)
            else:
                changes[report_rel] = render_report(plan, progress, evaluate(plan, progress)).encode("utf-8")
                expected[report_rel] = report_state
    changes.update(extra_changes or {})
    expected.update(extra_expected or {})
    txn = apply_transaction(ws.root, changes, "degree", validator=lambda: validate_vault(ws.root), expected=expected)
    return txn, report_note


def _report_untouched(path):
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    match = _MARKER.search(text)
    if not match:
        return False
    body = text[match.end():]
    return hashlib.sha256(body.encode("utf-8")).hexdigest() == match.group(1)


def confirm(plan_id, vault=None, yes=False, activate=None, today=None):
    """Mark a reviewed draft as the confirmed official plan; it becomes the active plan when none is active."""
    ws = Workspace(vault)
    with vault_lock(ws.root):
        recover_unfinished(ws.root)
        plan, errors, warnings, _ = ws.plan(plan_id)
        progress, progress_data = ws.progress()
        progress_state = _read_state(ws, progress_data)
        result = _check_result(plan, errors, warnings)
        result.update(applied=False, vault=str(ws.root))
        if errors:
            result["status"] = "invalid"
            return result
        if plan["status"] == "confirmed":
            result["status"] = "already_confirmed"
            return result
        current = progress["active_plan"]
        if activate is None:
            activate = current is None
        if activate and current and current != plan_id:
            raise ValidationError("Plan {} is active; move your history to {} with `nexo degree use {}` after "
                                  "confirming it.".format(current, plan_id, plan_id))
        result["activate"] = bool(activate)
        open_items = [r for r in plan["review"] if r["kind"] in ("ambiguity", "missing")]
        result["open_review"] = open_items
        if not yes:
            result["status"] = "planned"
            result["next"] = ("Confirm with the user that subjects, years and requirements match the official source"
                              "{}; then run the same command with --yes.".format(
                                  " and that they accept the open review items" if open_items else ""))
            return result
        plan["status"] = "confirmed"
        plan["confirmed"] = (today or date.today()).isoformat()
        plan_rel = ws.rel(PLANS, plan_id + ".json")
        extra = {plan_rel: _dump(_canonical_plan(plan))}
        extra_expected = {plan_rel: ws.state(plan_rel)}
        if activate:
            progress["active_plan"] = plan_id
            result["transaction"], result["report"] = _write(ws, progress, progress_state, extra, extra_expected)
        else:
            result["transaction"] = apply_transaction(ws.root, extra, "degree", validator=lambda: validate_vault(ws.root),
                                                      expected=extra_expected)
        result["applied"], result["status"] = True, "confirmed"
    return result


def migration_plan(old, new, progress, maps):
    """Map every subject of the old plan to the new one: explicit maps, then same id, then same name."""
    new_ids = {s["id"] for s in new["subjects"]}
    by_name = {}
    for subject in new["subjects"]:
        by_name.setdefault(_fold(subject["name"]), []).append(subject["id"])
    mapping, how = {}, {}
    for subject in old["subjects"]:
        sid = subject["id"]
        if sid in maps:
            target = maps[sid]
            if target is not None and target not in new_ids:
                raise ValidationError("--map {}={}: {} is not a subject of {}".format(sid, target, target, new["id"]))
            mapping[sid], how[sid] = target, "given"
        elif sid in new_ids:
            mapping[sid], how[sid] = sid, "same id"
        elif len(by_name.get(_fold(subject["name"]), [])) == 1:
            mapping[sid], how[sid] = by_name[_fold(subject["name"])][0], "same name"
        else:
            mapping[sid], how[sid] = None, "no equivalent"
    unknown = sorted(set(maps) - {s["id"] for s in old["subjects"]})
    if unknown:
        raise ValidationError("--map names subjects that are not in {}: {}".format(old["id"], ", ".join(unknown)))
    with_history = {resolve_subject(progress, e, old["id"], i) for i, e in enumerate(progress["events"])
                    if not e.get("void")}
    rows = [{"from": sid, "to": mapping[sid], "how": how[sid], "history": sid in with_history} for sid in mapping]
    targets = {}
    for sid, target in mapping.items():
        if target:
            targets.setdefault(target, []).append(sid)
    merged = {t: s for t, s in targets.items() if len(s) > 1}
    return mapping, rows, merged


def _migrate(progress, old, new, maps, today=None, note=None):
    """Make new the active plan of progress (in memory), recording the migration from old; returns what to report."""
    mapping, rows, merged = migration_plan(old, new, progress, maps)
    result = {"mapping": rows, "merged": merged,
              "unmapped_with_history": [r["from"] for r in rows if r["to"] is None and r["history"]]}
    planning, left = {}, {}
    for sid, entry in progress["subjects"].items():
        target = mapping.get(sid)
        if target is None or target in planning:
            left[sid] = entry          # no single equivalent: kept with the migration, not carried over
        else:
            planning[target] = entry
    progress["subjects"] = planning
    migration = {"from": old["id"], "to": new["id"], "date": (today or date.today()).isoformat(),
                 "map": mapping, "note": note or "", "events": len(progress["events"])}
    if left:
        migration["planning"] = left
        result["planning_left"] = sorted(left)
    progress["migrations"].append(migration)
    progress["active_plan"] = new["id"]
    return result


def use(plan_id, vault=None, maps=None, yes=False, note=None, today=None):
    """Make a confirmed plan the active one, mapping the history of the previous plan onto it (never rewriting it)."""
    ws = Workspace(vault)
    with vault_lock(ws.root):
        recover_unfinished(ws.root)
        new, errors, _, _ = ws.plan(plan_id)
        if errors:
            raise ValidationError("Plan {} has errors: {}".format(plan_id, "; ".join(errors[:5])))
        if new["status"] != "confirmed":
            raise ValidationError("Confirm plan {} first (`nexo degree confirm {}`).".format(plan_id, plan_id))
        progress, data = ws.progress()
        progress_state = _read_state(ws, data)
        current = progress["active_plan"]
        result = {"ok": True, "vault": str(ws.root), "from": current, "to": plan_id, "applied": False}
        if current == plan_id:
            result["status"] = "already_active"
            return result
        if current is None:
            progress["active_plan"] = plan_id
            result["mapping"] = []
        else:
            old, old_errors, _, _ = ws.plan(current)
            if old_errors:
                raise ValidationError("The active plan {} has errors; fix it before migrating.".format(current))
            result.update(_migrate(progress, old, new, maps or {}, today, note))
        if not yes:
            result["status"] = "planned"
            result["next"] = ("Review the mapping with the user (correct it with --map OLD=NEW or OLD= for no "
                              "equivalent); history is never rewritten. Then run the same command with --yes.")
            return result
        result["transaction"], result["report"] = _write(ws, progress, progress_state)
        result["applied"], result["status"] = True, "active"
    return result


def _read_state(ws, data):
    """The transaction state of Progress.json, checked to be the bytes that were just read."""
    state = ws.state(ws.rel(PROGRESS))
    if state["sha256"] != (hashlib.sha256(data).hexdigest() if data is not None else None):
        raise ConflictError("Your academic data changed while it was being read; try again.")
    return state


def _load_active(ws):
    progress, data = ws.progress()
    if not progress["active_plan"]:
        raise ValidationError("No active plan yet: import a plan, review it with the user and confirm it "
                              "(`nexo degree import`, `nexo degree confirm`).")
    plan, errors, warnings, _ = ws.plan(progress["active_plan"])
    if errors:
        raise ValidationError("The active plan {} has errors: {}".format(progress["active_plan"], "; ".join(errors[:5])))
    return plan, progress, data


def status(vault=None, draft=False):
    """Everything about the degree (read-only): plans, the active plan, every subject's status and availability.

    draft adds the plan the editor works on (see editable_draft) with its issues and a preview of the status the
    history would have under it.
    """
    ws = Workspace(vault, required=False)
    result = {"ok": True, "vault": str(ws.root), "folder": ws.folder, "set_up": ws.folder is not None}
    if ws.folder is None:
        result["next"] = "Set it up with `nexo degree init` (preview), then --yes."
        return result
    plans = []
    for pid in ws.plan_ids():
        plan, errors, warnings, _ = ws.plan(pid)
        entry = plan_summary(plan) if plan and plan.get("id") else {"id": pid}
        entry["errors"] = errors
        plans.append(entry)
    result["plans"] = plans
    progress, data = ws.progress()
    result["active_plan"] = progress["active_plan"]
    result["revision"] = revision(data)
    if draft:
        result["draft"] = draft_preview(ws, progress)
    if not progress["active_plan"]:
        result["next"] = "Import the official plan (`nexo degree import <draft.json>`), review it, then confirm it."
        return result
    plan, errors, warnings, _ = ws.plan(progress["active_plan"])
    if errors:
        result.update(ok=False, errors=errors)
        return result
    result["plan"] = plan
    result["progress"] = progress
    result.update(evaluate(plan, progress))
    return result


def show(subject_id, vault=None):
    ws = Workspace(vault)
    plan, progress, data = _load_active(ws)
    evaluation = evaluate(plan, progress)
    if subject_id not in evaluation["subjects"]:
        extra = next((o for o in evaluation["outside"] if o["subject"] == subject_id), None)
        if extra:
            return {"ok": True, "outside": extra}
        raise ValidationError("{} is not a subject of plan {}.".format(subject_id, plan["id"]))
    subject = next(s for s in plan["subjects"] if s["id"] == subject_id)
    names = {s["id"]: s["name"] for s in plan["subjects"]}
    item = evaluation["subjects"][subject_id]
    history = [e for i, e in enumerate(progress["events"]) if resolve_subject(progress, e, plan["id"], i) == subject_id]
    return {"ok": True, "subject": subject, "status": item, "history": history,
            "requirements": {"enroll": describe_requirement(subject["requires"]["enroll"], names),
                             "final": describe_requirement(subject["requires"]["final"], names)},
            "missing": {"enroll": describe_missing(item["enroll"]["missing"], plan),
                        "final": describe_missing(item["final"]["missing"], plan)}}


def _next_event_id(progress):
    numbers = [int(m.group(1)) for e in progress["events"] for m in [re.match(r"^e(\d+)$", e["id"])] if m]
    return "e{:04d}".format(max(numbers, default=0) + 1)


CHANGE_ACTIONS = ("record", "amend", "void", "schedule", "condition", "extra")


def _check_change_op(op):
    if not isinstance(op, dict) or op.get("action") not in CHANGE_ACTIONS:
        raise ValidationError("Unknown change; actions: {}.".format(", ".join(CHANGE_ACTIONS)))
    for key in ("subject", "event", "reason", "exception", "condition", "planning", "period", "id"):
        if op.get(key) is not None and type(op[key]) is not str:
            raise ValidationError("{} must be text.".format(key))


def _apply_change(plan, progress, op, today, result):
    """Apply one change to progress in memory; fills result and returns (errors, warnings, exception)."""
    action = op["action"]
    errors, warnings = [], []
    exception = (op.get("exception") or "").strip()
    if action == "record":
        event = {"id": _next_event_id(progress), "subject": op.get("subject"), "plan": plan["id"],
                 "kind": op.get("kind"), "outcome": op.get("outcome"), "grade": op.get("grade"),
                 "period": op.get("period"), "date": op.get("date"), "free": op.get("free", False),
                 "source": op.get("source"), "note": op.get("note"), "exception": exception}
        problems = []
        event = _clean_event(event, problems)
        event["recorded"] = today
        event["revisions"] = []
        if problems:
            raise ValidationError("; ".join(problems))
        if (event["subject"] not in {s["id"] for s in plan["subjects"]}
                and event["subject"] not in {e["id"] for e in progress["extra"]}):
            raise ValidationError("{} is not a subject of plan {}; add it with `nexo degree extra` if it is "
                                  "outside the plan.".format(event["subject"], plan["id"]))
        errors, warnings = check_event(plan, progress, event)
        progress["events"].append(event)
        result["event"] = event
    elif action in ("amend", "void"):
        target = next((e for e in progress["events"] if e["id"] == op.get("event")), None)
        if target is None:
            raise ValidationError("No event {} in the history.".format(op.get("event")))
        reason = (op.get("reason") or "").strip()
        if not reason or "\n" in reason:
            raise ValidationError("Say why in one line (--reason); it is kept with the record.")
        if target.get("void"):
            raise ValidationError("Event {} is already voided.".format(target["id"]))
        if action == "void":
            target["void"] = {"reason": reason, "date": today}
            result["event"] = target
        else:
            changed = {}
            updated = dict(target)
            for key in EDITABLE:
                if key in op and op[key] is not None:
                    changed[key] = target.get(key)
                    updated[key] = op[key] if not (key in ("grade", "date", "period") and op[key] == "") else None
            if not changed:
                raise ValidationError("Nothing to amend: give a new outcome, grade, period, date, free, source or note.")
            problems = []
            clean = _clean_event(dict(updated, exception=exception or target.get("exception")), problems)
            if problems:
                raise ValidationError("; ".join(problems))
            changed = {k: v for k, v in changed.items() if clean.get(k) != v}
            if not changed:
                raise ValidationError("Nothing changes: the event already has those values.")
            if clean["exception"] != (target.get("exception") or ""):
                changed["exception"] = target.get("exception") or ""
            exception = clean["exception"]      # an exception already on the record still covers it
            errors, warnings = check_event(plan, progress, clean, ignore=target["id"])
            if "outcome" in changed:
                position = progress["events"].index(target)
                later = [e["id"] for i, e in enumerate(progress["events"]) if i > position and not e.get("void")
                         and resolve_subject(progress, e, plan["id"], i)
                         == resolve_subject(progress, target, plan["id"], position)]
                if later:
                    warnings.append("events recorded after this one for the same subject ({}) may no longer "
                                    "hold; review them".format(", ".join(later)))
            for key in ("recorded", "revisions", "void"):
                if key in target:
                    clean[key] = target[key]
            clean["revisions"] = list(target.get("revisions") or []) + [
                {"date": today, "reason": reason, "previous": changed}]
            progress["events"][progress["events"].index(target)] = clean
            result["event"] = clean
    elif action == "schedule":
        sid = op.get("subject")
        item = Evaluation(plan, progress)
        if sid not in item.by_id:
            raise ValidationError("{} is not a subject of plan {}.".format(sid, plan["id"]))
        planning = op.get("planning")
        if planning not in PLANNING + (None,):
            raise ValidationError("planning is planned, deferred or none.")
        if planning and item.info[sid]["passed"]:
            raise ValidationError("{} is already passed; there is nothing to plan.".format(sid))
        entry = dict(progress["subjects"].get(sid, {}))
        for key, value in (("planning", planning), ("period", op.get("period"))):
            if value:
                entry[key] = value
            elif key in op or key == "planning":
                entry.pop(key, None)
        if "note" in op:
            if op["note"]:
                entry["note"] = op["note"]
            else:
                entry.pop("note", None)
        problems = []
        _text(entry.get("period"), "period", problems, limit=40)
        _text(entry.get("note"), "note", problems, limit=4000, multiline=True)
        if problems:
            raise ValidationError("; ".join(problems))
        if entry:
            progress["subjects"][sid] = entry
        else:
            progress["subjects"].pop(sid, None)
        status_now = item.subject(sid)
        if planning == "planned" and not status_now["enroll"]["ok"]:
            warnings.append("{} is still locked: {}".format(sid, describe_missing(status_now["enroll"]["missing"], plan)))
        result["subject"] = sid
        result["planning"] = progress["subjects"].get(sid, {})
    elif action == "condition":
        cid = op.get("condition")
        if cid not in {c["id"] for c in plan["conditions"]}:
            raise ValidationError("{} is not a condition of plan {}.".format(cid, plan["id"]))
        if type(op.get("met")) is not bool:
            raise ValidationError("Say whether the condition is met (true or false).")
        problems = []
        entry = {"met": op["met"], "date": _date(op.get("date"), "date", problems),
                 "note": _text(op.get("note"), "note", problems, limit=2000) or ""}
        if problems:
            raise ValidationError("; ".join(problems))
        progress["conditions"][cid] = entry
        result["condition"] = dict(entry, id=cid)
    else:
        eid = op.get("id")
        if type(eid) is not str or not _ID.match(eid):
            raise ValidationError("An extra subject needs an id (letters, digits, '.', '_', '-').")
        if eid in {s["id"] for s in plan["subjects"]} or eid in {e["id"] for e in progress["extra"]}:
            raise ValidationError("{} already exists.".format(eid))
        problems = []
        entry = {"id": eid, "name": _text(op.get("name"), "name", problems, required=True, limit=200),
                 "credits": _number(op.get("credits"), "credits", problems), "counts": bool(op.get("counts")),
                 "institution": _text(op.get("institution"), "institution", problems, limit=200) or "",
                 "note": _text(op.get("note"), "note", problems, limit=2000, multiline=True) or ""}
        if problems:
            raise ValidationError("; ".join(problems))
        progress["extra"].append(entry)
        result["extra"] = entry
    return errors, warnings, exception


def change(op, vault=None, yes=False, expected=None, today=None):
    """Apply one change to the student's data. Without yes, only validates and previews.

    op is a dict with "action":
      record     subject, kind (course|final|equivalence), outcome, grade, period, date, free, source, note, exception
      amend      event, reason, and any of outcome, grade, period, date, free, source, note; exception
      void       event, reason
      schedule   subject, planning (planned|deferred|null), period, note
      condition  condition, met (bool), date, note
      extra      id, name, credits, counts, institution, note
    expected, when given, is the revision the caller last read; a different one means someone else changed the data.
    """
    _check_change_op(op)
    ws = Workspace(vault)
    today = (today or date.today()).isoformat()
    with vault_lock(ws.root):
        recover_unfinished(ws.root)
        plan, progress, data = _load_active(ws)
        progress_state = _read_state(ws, data)
        if expected is not None and expected != revision(data):
            raise ConflictError("Your academic data changed since it was read (another window, the agent or an editor); "
                                "reload and try again.")
        result = {"ok": True, "action": op["action"], "applied": False, "vault": str(ws.root)}
        errors, warnings, exception = _apply_change(plan, progress, op, today, result)
        result["errors"], result["warnings"] = errors, warnings
        if errors and not exception:
            result.update(ok=False, status="refused",
                          next="These look like mistakes. If this really happened (an academic exception, an "
                               "equivalence, an old record), repeat with an exception that explains it.")
            return result
        if errors:
            result["exception"] = exception
        try:
            normalize_progress(json.loads(_dump(progress)))
        except ValidationError as exc:
            raise ValidationError("The change would leave Progress.json invalid: {}".format(exc)) from exc
        if not yes:
            result["status"] = "planned"
            return result
        result["transaction"], result["report"] = _write(ws, progress, progress_state)
        result["applied"], result["status"] = True, "applied"
        result["revision"] = revision(_dump(progress))
    return result



MAX_BATCH = 500


def change_batch(ops, vault=None, yes=False, expected=None, today=None):
    """Apply many changes at once (an academic transcript, a term's results), in order, all or nothing.

    ops is a list of the changes `change` takes. Each one is checked against the history as it stands after the
    previous ones, so a transcript can be loaded oldest first exactly as it happened. Without yes, only previews:
    every change with its errors and warnings. Nothing is written if any change is invalid, or has errors without
    an exception that explains it; otherwise everything is written in one transaction.
    """
    if not isinstance(ops, list) or not ops:
        raise ValidationError("Give a non-empty JSON list of changes.")
    if len(ops) > MAX_BATCH:
        raise ValidationError("At most {} changes at once; split the list.".format(MAX_BATCH))
    ws = Workspace(vault)
    today = (today or date.today()).isoformat()
    with vault_lock(ws.root):
        recover_unfinished(ws.root)
        plan, progress, data = _load_active(ws)
        progress_state = _read_state(ws, data)
        if expected is not None and expected != revision(data):
            raise ConflictError("Your academic data changed since it was read (another window, the agent or an editor); "
                                "reload and try again.")
        items, blocked = [], 0
        for index, op in enumerate(ops):
            item = {"index": index, "action": op.get("action") if isinstance(op, dict) else None}
            try:
                _check_change_op(op)
                errors, warnings, exception = _apply_change(plan, progress, op, today, item)
            except ValidationError as exc:
                item.update(ok=False, errors=[str(exc)], warnings=[])
                blocked += 1
            else:
                item.update(ok=not errors or bool(exception), errors=errors, warnings=warnings)
                if errors and exception:
                    item["exception"] = exception
                blocked += 0 if item["ok"] else 1
            item.pop("applied", None)
            item.pop("vault", None)
            items.append(item)
        result = {"ok": not blocked, "action": "batch", "applied": False, "vault": str(ws.root), "changes": items,
                  "count": len(items), "refused": blocked,
                  "warnings": ["change {}: {}".format(i["index"] + 1, w) for i in items for w in i["warnings"]],
                  "errors": ["change {}: {}".format(i["index"] + 1, e) for i in items if not i["ok"] for e in i["errors"]]}
        if blocked:
            result.update(status="refused",
                          next="Nothing was written. Fix the changes with errors, or add an exception to those that "
                               "really happened that way, and run the whole list again.")
            return result
        try:
            normalize_progress(json.loads(_dump(progress)))
        except ValidationError as exc:
            raise ValidationError("The changes would leave Progress.json invalid: {}".format(exc)) from exc
        if not yes:
            result["status"] = "planned"
            return result
        result["transaction"], result["report"] = _write(ws, progress, progress_state)
        result["applied"], result["status"] = True, "applied"
        result["revision"] = revision(_dump(progress))
    return result


def render_batch(result):
    """A batch result as text: one line per change, its problems under it, and what happened."""
    lines = []
    for item in result["changes"]:
        op = item.get("event") or {}
        what = " ".join(str(v) for v in (op.get("subject") or item.get("subject"), op.get("kind"), op.get("outcome"),
                                         op.get("grade"), op.get("date")) if v not in (None, ""))
        lines.append("{} {:>3}. {} {}".format("ok" if item["ok"] else "!!", item["index"] + 1, item["action"] or "?", what).rstrip())
        lines += ["        error: {}".format(e) for e in item["errors"]]
        lines += ["        warning: {}".format(w) for w in item["warnings"]]
    status = {"applied": "Recorded {} changes.", "planned": "Preview of {} changes; nothing written (add --yes to record them).",
              "refused": "Nothing was written: {} change(s) have errors."}[result["status"]]
    lines += ["", status.format(result["refused"] if result["status"] == "refused" else result["count"])]
    if result.get("report"):
        lines.append(result["report"])
    return "\n".join(lines)


# ---------------------------------------------------------------- plan editor (used by the degree graph)

EDIT_ACTIONS = ("create", "revise", "meta", "subject", "every", "remove", "link", "unlink", "reset", "apply")
EVERY_FIELDS = ("promotion", "final_exam", "free_exam")
META_FIELDS = ("degree", "institution", "version", "duration_years", "terms_per_year", "credit_unit", "notes")
SUBJECT_FIELDS = ("code", "name", "year", "term", "credits", "hours", "kind", "group", "promotion", "final_exam",
                  "free_exam", "requires", "notes")
_REVISION = re.compile(r"-r(\d+)$")


def editable_draft(ws, progress):
    """The draft the editor works on: the newest one revising the active plan or, with no active plan, the newest
    draft. None when there is none (the editor then offers to create or revise one)."""
    active, found = progress["active_plan"], []
    for pid in ws.plan_ids():
        plan, errors, _, _ = ws.plan(pid)
        if not plan or plan.get("status") != "draft" or plan.get("id") != pid:
            continue
        if (active and plan.get("supersedes") == active) or not active:
            found.append((plan.get("imported") or "", natural_key(pid), pid))
    return max(found)[2] if found else None


def _projected(ws, progress, draft):
    """A copy of progress as it would be after applying draft (history moved to it the way `use` would)."""
    projected = json.loads(_dump(progress))
    active = projected["active_plan"]
    if active and active != draft["id"]:
        old, errors, _, _ = ws.plan(active)
        if not errors:
            _migrate(projected, old, draft, {})
            return projected
    projected["active_plan"] = draft["id"]
    return projected


def draft_preview(ws, progress):
    pid = editable_draft(ws, progress)
    if pid is None:
        return None
    plan, errors, warnings, data = ws.plan(pid)
    out = {"id": pid, "plan": plan, "issues": errors, "warnings": warnings, "revision": revision(data)}
    structural = normalize_plan(json.loads(data), structure_only=True)[1]
    out["editable"] = not structural
    if not structural and plan["subjects"]:
        out.update(evaluate(plan, _projected(ws, progress, plan)))
        out["warnings"] = warnings + out.pop("warnings")
    return out


def _slug(text):
    return re.sub(r"\s+", "-", _fold(text))[:60].strip("-") or "plan"


def _load_draft(ws, pid):
    if type(pid) is not str or not _PLAN_ID.match(pid):
        raise ValidationError("Say which draft plan to edit.")
    relative = ws.rel(PLANS, pid + ".json")
    path = checked_target(ws.root, relative)
    if not path.exists():
        raise ValidationError("No plan {}.".format(pid))
    raw, data = _read_json(path, relative)
    plan, errors, _ = normalize_plan(raw, structure_only=True)
    if errors:
        raise ValidationError("Plan {} has errors the editor cannot fix ({}); ask your agent to correct the file.".format(
            pid, "; ".join(errors[:3])))
    if plan["status"] != "draft":
        raise ValidationError("Plan {} is confirmed and never changes; edit a revision of it instead.".format(pid))
    return plan, data, relative


def _check_subject(plan, subject):
    """A subject validated alone (fields, groups, requirement syntax); raises with what is wrong."""
    doc = {"schema": SCHEMA, "id": "check", "degree": "check", "groups": plan["groups"],
           "conditions": plan["conditions"], "subjects": [subject]}
    checked, errors, _ = normalize_plan(doc, structure_only=True)
    if errors:
        raise ValidationError("; ".join(e.replace("subjects[0]", "the subject") for e in errors))
    return checked["subjects"][0]


def _add_ref(req, node):
    if req is None:
        return node
    items = list(req["all"]) if "all" in req else [req]
    if node in items:
        raise ValidationError("That requirement is already there.")
    return {"all": items + [node]}


def _strip_ref(req, sid, level=None):
    """req without its references to sid (only those at level when given); None when nothing is left."""
    if req is None:
        return None
    if "all" in req or "any" in req:
        key = "all" if "all" in req else "any"
        items = [r for r in (_strip_ref(item, sid, level) for item in req[key]) if r is not None]
        if not items:
            return None
        return items[0] if len(items) == 1 else {key: items}
    if "subject" in req:
        return None if req["subject"] == sid and level in (None, req["level"]) else req
    if "count" in req and req.get("from") and sid in req["from"] and level in (None, req["level"]):
        pool = [item for item in req["from"] if item != sid]
        return dict(req, **{"from": pool, "count": min(req["count"], len(pool))}) if pool else None
    return req


def _history_of(ws, progress, sid):
    """Events that count for sid of the active plan (none without an active plan)."""
    active = progress["active_plan"]
    if not active:
        return []
    return [e["id"] for i, e in enumerate(progress["events"])
            if not e.get("void") and resolve_subject(progress, e, active, i) == sid]


def edit_plan(op, vault=None, yes=False, expected=None, today=None):
    """Change the degree plan from the editor. Without yes, only validates and previews.

    Only drafts change; a confirmed plan is revised as a new draft (`revise`) that `apply` confirms and makes active,
    moving the history to it as `nexo degree use` does. op is a dict with "action":
      create    degree, institution, version, duration_years (no active plan yet)
      revise    (none) a draft copy of the active plan, or the existing one
      meta      plan, any of degree, institution, version, duration_years, terms_per_year, credit_unit, notes
      subject   plan, subject {id, name, year, ...}; replaces the subject with that id or adds it (new: true
                refuses an id already in use)
      every     plan, any of promotion, final_exam, free_exam (true, false or null), optionally subjects (a list
                of ids; default every subject): sets those fields on all of them at once ("every subject can be
                promoted")
      remove    plan, subject
      link      plan, subject, requires, which (enroll|final), level (course|passed)
      unlink    plan, subject, requires, which, level
      reset     plan (a revision): back to the plan it revises
      apply     plan: confirm it and make it the active plan
    expected, when given, is the draft's revision as last read.
    """
    if not isinstance(op, dict) or op.get("action") not in EDIT_ACTIONS:
        raise ValidationError("Unknown plan change; actions: {}.".format(", ".join(EDIT_ACTIONS)))
    for key in ("plan", "subject", "requires", "which", "level"):
        if key in op and op[key] is not None and type(op[key]) is not str and not (key == "subject" and isinstance(op[key], dict)):
            raise ValidationError("{} must be text.".format(key))
    ws = Workspace(vault)
    stamp = (today or date.today()).isoformat()
    action = op["action"]
    with vault_lock(ws.root):
        recover_unfinished(ws.root)
        progress, progress_data = ws.progress()
        result = {"ok": True, "action": action, "applied": False, "vault": str(ws.root), "warnings": []}
        warnings = result["warnings"]
        if action in ("create", "revise"):
            plan, relative, state = _new_draft(ws, progress, op, stamp, result)
            if plan is None:
                return result
        elif action == "apply":
            return _apply_draft(ws, progress, progress_data, op.get("plan"), yes, expected, stamp, result)
        else:
            plan, data, relative = _load_draft(ws, op.get("plan"))
            state = ws.state(relative)
            if state["sha256"] != hashlib.sha256(data).hexdigest() or (expected is not None and expected != revision(data)):
                raise ConflictError("The plan changed since it was read (another window, the agent or an editor); "
                                    "reload and try again.")
            by_id = {x["id"]: x for x in plan["subjects"]}
            if action == "meta":
                doc = dict(plan)
                for key in META_FIELDS:
                    if key in op:
                        doc[key] = op[key] if op[key] != "" else None
                checked, errors, _ = normalize_plan(doc, structure_only=True)
                if errors:
                    raise ValidationError("; ".join(errors))
                plan = checked
            elif action == "subject":
                raw = op.get("subject")
                if not isinstance(raw, dict):
                    raise ValidationError("Give the subject's fields.")
                sid = raw.get("id")
                current = by_id.get(sid)
                if current and op.get("new"):
                    raise ValidationError("There is already a subject {} ({}); use another code.".format(sid, current["name"]))
                merged = dict(current or {}, **{k: v for k, v in raw.items() if k in SUBJECT_FIELDS or k == "id"})
                group = merged.get("group")
                if group and group not in {g["id"] for g in plan["groups"]}:
                    if type(group) is not str or not _ID.match(group):
                        raise ValidationError("A group id uses letters, digits, '.', '_' or '-'.")
                    plan["groups"].append({"id": group, "name": group, "min_subjects": None, "min_credits": None,
                                           "source": ""})
                    warnings.append("new elective group {}: set how many subjects or credits it needs".format(group))
                subject = _check_subject(plan, merged)
                if current:
                    plan["subjects"][plan["subjects"].index(current)] = subject
                else:
                    if len(plan["subjects"]) >= MAX_SUBJECTS:
                        raise ValidationError("A plan has at most {} subjects.".format(MAX_SUBJECTS))
                    plan["subjects"].append(subject)
                result["subject"] = subject
            elif action == "every":
                fields = {k: op[k] for k in EVERY_FIELDS if k in op}
                if not fields:
                    raise ValidationError("Say which of {} to set.".format(", ".join(EVERY_FIELDS)))
                if any(v is not None and type(v) is not bool for v in fields.values()):
                    raise ValidationError("promotion, final_exam and free_exam are true, false or null.")
                ids = op.get("subjects")
                if ids is None:
                    ids = [x["id"] for x in plan["subjects"]]
                if not isinstance(ids, list) or any(i not in by_id for i in ids):
                    raise ValidationError("subjects must list ids of {}.".format(plan["id"]))
                changed = 0
                for sid in ids:
                    current = by_id[sid]
                    subject = _check_subject(plan, dict(current, **fields))
                    if subject != current:
                        changed += 1
                    plan["subjects"][plan["subjects"].index(current)] = subject
                result["changed"] = changed
            elif action == "remove":
                sid = op.get("subject")
                if sid not in by_id:
                    raise ValidationError("{} is not a subject of {}.".format(sid, plan["id"]))
                plan["subjects"].remove(by_id[sid])
                for other in plan["subjects"]:
                    for which in ("enroll", "final"):
                        before = other["requires"][which]
                        other["requires"][which] = _strip_ref(before, sid)
                        if before != other["requires"][which]:
                            warnings.append("{} no longer requires {} ({})".format(other["id"], sid, which))
                history = _history_of(ws, progress, sid)
                if history:
                    warnings.append("{} has {} record(s); once applied they stay in your history, outside the plan".format(
                        sid, len(history)))
            elif action in ("link", "unlink"):
                sid, ref = op.get("subject"), op.get("requires")
                which, level = op.get("which", "enroll"), op.get("level", "course")
                if sid not in by_id or ref not in by_id:
                    raise ValidationError("Both subjects must be in {}.".format(plan["id"]))
                if which not in ("enroll", "final") or level not in LEVELS:
                    raise ValidationError("which is enroll or final; level is course or passed.")
                if sid == ref:
                    raise ValidationError("A subject cannot require itself.")
                req = by_id[sid]["requires"][which]
                if action == "link":
                    by_id[sid]["requires"][which] = _add_ref(req, {"subject": ref, "level": level})
                else:
                    stripped = _strip_ref(req, ref, level)
                    if stripped == req:
                        raise ValidationError("{} does not have that requirement.".format(sid))
                    by_id[sid]["requires"][which] = stripped
            elif action == "reset":
                base_id = plan["supersedes"]
                if not base_id or base_id not in ws.plan_ids():
                    raise ValidationError("{} does not revise another plan.".format(plan["id"]))
                base, errors, _, _ = ws.plan(base_id)
                if errors:
                    raise ValidationError("Plan {} has errors.".format(base_id))
                plan = dict(base, id=plan["id"], status="draft", confirmed=None, supersedes=base_id,
                            imported=plan["imported"])
        full, issues, plan_warnings = normalize_plan(json.loads(_dump(plan)))
        result.update(plan=plan["id"], issues=issues, plan_warnings=plan_warnings)
        if not yes:
            result["status"] = "planned"
            return result
        content = _dump(_canonical_plan(json.loads(_dump(plan))))
        result["transaction"] = apply_transaction(ws.root, {relative: content}, "degree",
                                                  validator=lambda: validate_vault(ws.root), expected={relative: state})
        result["applied"], result["status"] = True, "saved"
        result["revision"] = revision(content)
    return result


def _new_draft(ws, progress, op, stamp, result):
    active = progress["active_plan"]
    existing = editable_draft(ws, progress)
    if op["action"] == "revise":
        if not active:
            raise ValidationError("There is no active plan to revise yet.")
        if existing:
            result.update(status="exists", plan=existing)
            return None, None, None
        base, errors, _, _ = ws.plan(active)
        if errors:
            raise ValidationError("The active plan {} has errors.".format(active))
        stem = _REVISION.sub("", active)
        number = int(_REVISION.search(active).group(1)) + 1 if _REVISION.search(active) else 2
        while "{}-r{}".format(stem, number) in ws.plan_ids():
            number += 1
        plan = dict(json.loads(_dump(base)), id="{}-r{}".format(stem, number), status="draft", confirmed=None,
                    supersedes=active, imported=stamp)
    else:
        if active:
            raise ValidationError("You already follow plan {}; change it with a revision instead.".format(active))
        doc = {"schema": SCHEMA, "status": "draft", "subjects": [], "imported": stamp,
               "sources": [{"title": "Entered by hand in the degree graph"}]}
        for key in META_FIELDS:
            if op.get(key) not in (None, ""):
                doc[key] = op[key]
        base_id = _slug("{} {}".format(op.get("degree") or "", op.get("version") or ""))
        pid, number = base_id, 2
        while pid in ws.plan_ids():
            pid, number = "{}-{}".format(base_id, number), number + 1
        doc["id"] = pid
        plan, errors, _ = normalize_plan(doc, structure_only=True)
        if errors:
            raise ValidationError("; ".join(errors))
    relative = ws.rel(PLANS, plan["id"] + ".json")
    return plan, relative, ws.state(relative)


def _apply_draft(ws, progress, progress_data, pid, yes, expected, stamp, result):
    progress_state = _read_state(ws, progress_data)
    plan, data, relative = _load_draft(ws, pid)
    if expected is not None and expected != revision(data):
        raise ConflictError("The plan changed since it was read; reload and try again.")
    full, issues, plan_warnings = normalize_plan(json.loads(data))
    result.update(plan=pid, issues=issues, plan_warnings=plan_warnings)
    if issues:
        result.update(ok=False, status="invalid",
                      next="Fix these issues in the plan first: {}".format("; ".join(issues[:5])))
        return result
    active = progress["active_plan"]
    if active and full["supersedes"] != active:
        raise ValidationError("{} does not revise the active plan {}.".format(pid, active))
    full["status"], full["confirmed"] = "confirmed", stamp
    if active:
        old, errors, _, _ = ws.plan(active)
        if errors:
            raise ValidationError("The active plan {} has errors.".format(active))
        moved = _migrate(progress, old, full, {}, date.fromisoformat(stamp), "edited in the degree graph")
        result.update(moved)
        for sid in moved["unmapped_with_history"]:
            result["warnings"].append("{} is no longer in the plan: its records stay in your history, outside the "
                                      "plan".format(sid))
    else:
        progress["active_plan"] = pid
    if not yes:
        result["status"] = "planned"
        return result
    extra = {relative: _dump(_canonical_plan(full))}
    result["transaction"], result["report"] = _write(ws, progress, progress_state, extra,
                                                     {relative: ws.state(relative)})
    result["applied"], result["status"] = True, "active"
    return result


# ---------------------------------------------------------------- report

_STATE_LABEL = {"passed": "passed", "course-approved": "course approved, final pending", "in-progress": "in progress",
                "failed": "failed, to retake", "available": "available", "locked": "locked"}


def _cell(text):
    return str(text if text is not None else "").replace("|", "\\|").replace("\n", " ")


def render_report(plan, progress, evaluation):
    s = evaluation["summary"]
    lines = ["# Degree roadmap", "",
             "**{}** — {}{}".format(_cell(plan["degree"]), _cell(plan["institution"]) or "institution not recorded",
                                    ", plan {}".format(_cell(plan["version"])) if plan["version"] else ""), "",
             "- Mandatory subjects passed: {} of {}".format(s["mandatory_passed"], s["mandatory"]),
             "- {}: {:g} of {:g}".format(plan["credit_unit"].capitalize(), s["credits"], s["credits_total"])
             if s["credits_total"] else "- Credits: not in the plan",
             "- Available to enroll: {}".format(", ".join(s["enroll_open"]) or "none"),
             "- Final exams available: {}".format(", ".join(s["final_open"]) or "none"),
             "- In progress: {}".format(", ".join(s["in_progress"]) or "none"), ""]
    for group in s["groups"]:
        lines.insert(-1, "- {}: {} passed{}".format(group["name"], group["passed"], " (requirement met)" if group["ok"] else ""))
    for condition in s["conditions"]:
        lines.insert(-1, "- Condition — {}: {}".format(condition["text"], "met" if condition["met"] else "pending"))
    if evaluation["warnings"]:
        lines += ["> [!warning] To check"] + ["> - {}".format(_cell(w)) for w in evaluation["warnings"]] + [""]
    by_year = {}
    for subject in plan["subjects"]:
        by_year.setdefault(year_key(subject["year"]), []).append(subject)
    for key in sorted(by_year, key=_year_order):
        lines += ["## {}".format(year_label(by_year[key][0]["year"])), "",
                  "| Subject | Status | Grade | Enroll | Final | Plan |", "|---|---|---|---|---|---|"]
        for subject in by_year[key]:
            item = evaluation["subjects"][subject["id"]]
            enroll = "—" if item["academic"]["course_approved"] or item["state"] == "in-progress" else (
                "open" if item["enroll"]["ok"] else "locked")
            final = "—" if not item["final"]["needed"] else ("open" if item["final"]["ok"] else "locked")
            plan_cell = "{}{}".format(item["planning"] or "", " " + item["period"] if item["period"] else "")
            lines.append("| {} {} | {} | {} | {} | {} | {} |".format(
                _cell(subject["id"]), _cell(subject["name"]), _STATE_LABEL[item["state"]],
                _cell(item["academic"]["grade"]), enroll, final, _cell(plan_cell.strip())))
        lines.append("")
    lines += ["## History", ""]
    names = {s["id"]: s["name"] for s in plan["subjects"]}
    names.update({e["id"]: e["name"] for e in progress["extra"]})
    events = sorted(progress["events"], key=lambda e: (_event_order(e), e["id"]))
    if not events:
        lines.append("No records yet.")
    for event in events:
        parts = [event.get("date") or event.get("period") or "undated", _cell(event["subject"]),
                 _cell(names.get(event["subject"], "")), event["kind"], event["outcome"]]
        if event.get("grade") is not None:
            parts.append("grade {}".format(event["grade"]))
        if event.get("free"):
            parts.append("free exam")
        if event.get("plan") and event["plan"] != plan["id"]:
            parts.append("plan {}".format(event["plan"]))
        text = " · ".join(str(p) for p in parts if p != "")
        if event.get("void"):
            text = "~~{}~~ (voided: {})".format(text, _cell(event["void"]["reason"]))
        if event.get("exception"):
            text += " — exception: {}".format(_cell(event["exception"]))
        lines.append("- `{}` {}".format(event["id"], text))
    lines.append("")
    body = "\n" + "\n".join(lines)
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    head = ("---\ntype: degree-roadmap\nplan: {}\n---\n<!-- nexo:generated sha256={} -->".format(plan["id"], digest))
    return head + body


def render_status(result):
    """Plain-text status for people at a terminal; agents read --json."""
    if not result.get("set_up"):
        return "Degree roadmap: not set up. Run `nexo degree init` to preview it."
    lines = ["Degree folder: {}".format(result["folder"])]
    for plan in result.get("plans", []):
        lines.append("  plan {} ({}){}{}".format(plan["id"], plan.get("status", "?"),
                                                 " — active" if plan["id"] == result.get("active_plan") else "",
                                                 " — {} error(s)".format(len(plan["errors"])) if plan.get("errors") else ""))
    if "summary" not in result:
        if result.get("next"):
            lines.append(result["next"])
        return "\n".join(lines + ["; ".join(result.get("errors", []))]).strip()
    s, plan = result["summary"], result["plan"]
    lines += ["", "{} — {}".format(plan["degree"], plan["institution"]),
              "Mandatory subjects passed: {} of {}".format(s["mandatory_passed"], s["mandatory"])]
    if s["credits_total"]:
        lines.append("{}: {:g} of {:g}".format(plan["credit_unit"].capitalize(), s["credits"], s["credits_total"]))
    names = {x["id"]: x["name"] for x in plan["subjects"]}
    for label, ids in (("In progress", s["in_progress"]), ("Can enroll", s["enroll_open"]),
                       ("Can take the final", s["final_open"])):
        lines.append("{}: {}".format(label, ", ".join("{} {}".format(i, names[i]) for i in ids) or "none"))
    for warning in result["warnings"]:
        lines.append("! " + warning)
    return "\n".join(lines)
