"""Academic study calendar and adaptive study planner (`nexo calendar`).

The calendar folder of a vault (``calendar`` in ``.nexo/config.toml``, ``25-Courses/Calendar`` by default on
standard vaults) holds three JSON files with different owners and lifetimes:

- ``Inputs.json``: what the plan is made from. Subjects (and whether each takes part in automatic planning), their
  content items (theory units, practical work, assignments, projects, readings, exercises, custom tasks), recurring
  classes, exams and deadlines, personal events, weekly availability with exceptions, and the planning settings.
  Edited through validated changes (``change``); records that history refers to are archived, never removed.
- ``Plan.json``: the generated schedule as numbered versions. Each accepted plan is a new version that starts on a
  date; earlier versions stay as they were, so the original plan and every revision can still be inspected. Manual
  changes to the active version (move, lock, add) are applied in place and listed in its ``edits`` with the
  previous values.
- ``Log.json``: what actually happened, append-only: completed, partial, missed, cancelled, deferred or in-progress
  sessions with actual minutes, understanding, difficulty, notes and remaining work. Corrections keep the previous
  values; mistakes are voided with a reason; nothing is deleted.

``Agenda.md`` is a generated Markdown agenda for reading in any editor; Nexo leaves it alone once edited by hand.

The schedule itself is computed by ``scheduler.py`` (pure, deterministic). Every write takes the vault lock and is
one journaled transaction whose expected states are the files as read. Nothing here reads the network or runs a
model; extracting topics from a syllabus or estimating workload is the agent's work under the ``nexo-calendar``
skill, and it reaches the vault only through these validated changes.
"""

import hashlib
import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path

from . import ics, records, scheduler
from .config import is_custom
from .extensions import resolve_vault
from .errors import ConflictError, ValidationError
from .paths import checked_target, safe_relative
from .records import dump_json, find_cycle, generated_note, note_untouched, read_json
from .transaction import apply_transaction, atomic_write_new, file_state, naming_the_previous_version, recover_unfinished, vault_lock
from .vault import CONFIG_PATH, config_bytes, validate_vault

DEFAULT_FOLDER = "25-Courses/Calendar"
INPUTS = "Inputs.json"
PLAN = "Plan.json"
LOG = "Log.json"
AGENDA = "Agenda.md"
README = "README.md"
SCHEMA = 1
MAX_FILE_BYTES = 16 * 1024 * 1024
MAX_ENTRIES = 5000
MAX_BATCH = 500

EXAM_KINDS = ("exam", "midterm", "final", "quiz", "oral", "presentation")
EVENT_KINDS = ("personal", "milestone", "deadline", "other")
LOG_STATUSES = ("completed", "partial", "missed", "cancelled", "deferred", "in-progress")
FINAL_STATUSES = ("completed", "partial", "missed", "cancelled", "deferred")
SESSION_TYPES = scheduler.ITEM_KINDS + ("review", "exam-prep")
SESSION_CORE = ("id", "item", "subject", "type", "title", "date", "start", "end", "minutes", "exam", "locked", "catch_up")
INPUT_ACTIONS = ("settings", "availability", "exception", "subject", "item", "class", "exam", "event", "remove", "archive")
LOG_ACTIONS = ("log", "study", "amend", "void")
EDIT_ACTIONS = ("move", "lock", "unlock", "add")
CHANGE_ACTIONS = INPUT_ACTIONS + LOG_ACTIONS + EDIT_ACTIONS
COLLECTIONS = {"subject": "subjects", "item": "items", "class": "classes", "exam": "exams", "event": "events",
               "exception": "exceptions"}

_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$|^24:00$")
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


# ---------------------------------------------------------------- validation helpers

class _Check(records.Check):
    """Collects errors with the path of the value that caused them."""

    def text(self, value, label, required=False, limit=300, multiline=False):
        if value is None or value == "":
            if required:
                self.fail(label, "is required")
            return None if required or value is None else ""
        if type(value) is not str:
            self.fail(label, "must be text")
            return None
        value = value.strip()
        if len(value) > limit:
            self.fail(label, "is longer than {} characters".format(limit))
        if not multiline and any(ch in value for ch in "\r\n"):
            self.fail(label, "must be one line")
        return value

    def ident(self, value, label):
        if type(value) is not str or not _ID.match(value) or "@" in value:
            self.fail(label, "must be an id of letters, digits, '.', '_' or '-' (up to 64)")
            return None
        return value

    def integer(self, value, label, low, high, nullable=True):
        if value is None and nullable:
            return None
        if type(value) is float and value.is_integer():
            value = int(value)
        if type(value) is not int or not low <= value <= high:
            self.fail(label, "must be a whole number from {} to {}{}".format(low, high, " or null" if nullable else ""))
            return None
        return value

    def number(self, value, label, low, high, nullable=True):
        if value is None and nullable:
            return None
        if type(value) not in (int, float) or not low <= value <= high:
            self.fail(label, "must be a number from {} to {}".format(low, high))
            return None
        return value

    def day(self, value, label, required=False):
        if value is None or value == "":
            if required:
                self.fail(label, "is required (YYYY-MM-DD)")
            return None
        if type(value) is not str or not _DATE.match(value):
            self.fail(label, "must be a date YYYY-MM-DD")
            return None
        try:
            date.fromisoformat(value)
        except ValueError:
            self.fail(label, "is not a real date")
            return None
        return value

    def time(self, value, label, required=False):
        if value is None or value == "":
            if required:
                self.fail(label, "is required (HH:MM)")
            return None
        if type(value) is not str or not _TIME.match(value):
            self.fail(label, "must be a time HH:MM (24 h)")
            return None
        return value

    def windows(self, value, label):
        if value is None:
            return []
        if not isinstance(value, list):
            self.fail(label, "must be a list of [\"HH:MM\", \"HH:MM\"] windows")
            return []
        out = []
        for n, window in enumerate(value):
            if not isinstance(window, (list, tuple)) or len(window) != 2:
                self.fail("{}[{}]".format(label, n), "must be [\"HH:MM\", \"HH:MM\"]")
                continue
            a, b = self.time(window[0], label, True), self.time(window[1], label, True)
            if a and b:
                if scheduler.to_minutes(a) >= scheduler.to_minutes(b):
                    self.fail("{}[{}]".format(label, n), "ends before it starts")
                else:
                    out.append([a, b])
        out.sort()
        for prev, cur in zip(out, out[1:]):
            if scheduler.to_minutes(cur[0]) < scheduler.to_minutes(prev[1]):
                self.fail(label, "windows {}-{} and {}-{} overlap".format(prev[0], prev[1], cur[0], cur[1]))
        return out

    def days_list(self, value, label):
        if value is None:
            return None
        if not isinstance(value, list) or not all(v in scheduler.DAYS for v in value):
            self.fail(label, "must be a list of mon, tue, wed, thu, fri, sat, sun")
            return None
        return [d for d in scheduler.DAYS if d in value]

    def unknown(self, raw, allowed, label):
        extra = sorted(set(raw) - set(allowed))
        if extra:
            self.fail(label, "unknown field{} {}; it accepts {}".format("s" if len(extra) > 1 else "", ", ".join(extra),
                                                                         ", ".join(sorted(allowed))))


SETTING_RULES = {
    "session_minutes": (15, 240), "min_session_minutes": (5, 240), "max_session_minutes": (15, 480),
    "break_minutes": (0, 120), "max_consecutive_minutes": (30, 720), "long_break_minutes": (0, 240),
    "max_subject_minutes_per_day": (15, 1440), "horizon_days": (7, 366), "deadline_margin_days": (0, 14),
    "exam_prep_days": (0, 21), "class_buffer_minutes": (0, 180),
}


def _settings(raw, check):
    raw = raw if isinstance(raw, dict) else {}
    check.unknown(raw, scheduler.DEFAULT_SETTINGS, "settings")
    out = json.loads(json.dumps(scheduler.DEFAULT_SETTINGS))
    for key, (low, high) in SETTING_RULES.items():
        if key in raw:
            value = check.integer(raw[key], "settings." + key, low, high, nullable=False)
            if value is not None:
                out[key] = value
    if "max_daily_minutes" in raw:
        value = raw["max_daily_minutes"]
        if isinstance(value, dict):
            check.unknown(value, scheduler.DAYS, "settings.max_daily_minutes")
            limits = {}
            for day in scheduler.DAYS:
                if day in value:
                    limits[day] = check.integer(value[day], "settings.max_daily_minutes." + day, 0, 1440, False) or 0
                else:
                    limits[day] = scheduler.DEFAULT_SETTINGS["max_daily_minutes"]
            out["max_daily_minutes"] = limits
        else:
            limit = check.integer(value, "settings.max_daily_minutes", 0, 1440, nullable=False)
            if limit is not None:
                out["max_daily_minutes"] = limit
    for key, high in (("buffer", 1), ("exam_prep_ratio", 1)):
        if key in raw:
            value = check.number(raw[key], "settings." + key, 0, high, nullable=False)
            if value is not None:
                out[key] = value
    if "review" in raw:
        if type(raw["review"]) is not str or raw["review"] not in scheduler.REVIEW_POLICIES:
            check.fail("settings.review", "must be one of " + ", ".join(scheduler.REVIEW_POLICIES))
        else:
            out["review"] = raw["review"]
    for key in ("adapt_estimates", "auto_replan"):
        if key in raw:
            out[key] = check.flag(raw[key], "settings." + key, out[key])
    if "default_minutes" in raw:
        given = raw["default_minutes"]
        if not isinstance(given, dict):
            check.fail("settings.default_minutes", "must map content kinds to minutes")
        else:
            check.unknown(given, scheduler.ITEM_KINDS, "settings.default_minutes")
            for kind in scheduler.ITEM_KINDS:
                if kind in given:
                    value = check.integer(given[kind], "settings.default_minutes." + kind, 5, 10000, False)
                    if value is not None:
                        out["default_minutes"][kind] = value
    if not out["min_session_minutes"] <= out["session_minutes"] <= out["max_session_minutes"]:
        check.fail("settings", "min_session_minutes <= session_minutes <= max_session_minutes is required")
    if out["min_session_minutes"] > out["max_consecutive_minutes"]:
        check.fail("settings", "min_session_minutes must not exceed max_consecutive_minutes")
    return out


SUBJECT_FIELDS = ("id", "name", "auto", "priority", "difficulty", "weekly_minutes", "max_daily_minutes", "days",
                  "windows", "balance", "session_minutes", "target", "degree_subject", "course_folder", "color", "notes",
                  "archived")
ITEM_FIELDS = ("id", "subject", "kind", "title", "minutes", "due", "due_time", "start", "after", "optional", "order",
               "unit", "topics", "source", "notes", "archived")
CLASS_FIELDS = ("id", "subject", "title", "day", "start", "end", "from", "until", "cancelled", "location",
                "buffer_minutes")
EXAM_FIELDS = ("id", "subject", "kind", "title", "date", "start", "end", "covers", "notes")
EVENT_FIELDS = ("id", "title", "kind", "date", "start", "end", "subject", "blocks", "notes")
EXCEPTION_FIELDS = ("id", "from", "to", "windows", "note")


def _subject(raw, check, label):
    check.unknown(raw, SUBJECT_FIELDS, label)
    out = {"id": check.ident(raw.get("id"), label + ".id"), "name": check.text(raw.get("name"), label + ".name", True, 120),
           "auto": check.flag(raw.get("auto"), label + ".auto", True),
           "priority": check.integer(raw.get("priority", 3), label + ".priority", 1, 5, nullable=False),
           "difficulty": check.integer(raw.get("difficulty", 3), label + ".difficulty", 1, 5, nullable=False),
           "weekly_minutes": check.integer(raw.get("weekly_minutes"), label + ".weekly_minutes", 15, 10080),
           "max_daily_minutes": check.integer(raw.get("max_daily_minutes"), label + ".max_daily_minutes", 15, 1440),
           "days": check.days_list(raw.get("days"), label + ".days"),
           "windows": check.windows(raw.get("windows"), label + ".windows") or None,
           "balance": check.number(raw.get("balance"), label + ".balance", 0, 1),
           "session_minutes": check.integer(raw.get("session_minutes"), label + ".session_minutes", 15, 240),
           "target": check.day(raw.get("target"), label + ".target"),
           "degree_subject": check.text(raw.get("degree_subject"), label + ".degree_subject", limit=64),
           "course_folder": check.text(raw.get("course_folder"), label + ".course_folder", limit=300),
           "color": raw.get("color"), "notes": check.text(raw.get("notes"), label + ".notes", limit=2000, multiline=True) or "",
           "archived": check.flag(raw.get("archived"), label + ".archived", False)}
    if out["color"] is not None and (type(out["color"]) is not str or not _COLOR.match(out["color"])):
        check.fail(label + ".color", "must be #rrggbb")
        out["color"] = None
    if out["course_folder"]:
        try:
            safe_relative(out["course_folder"])
        except ValidationError as exc:
            check.fail(label + ".course_folder", str(exc))
    return out


def _item(raw, check, label):
    check.unknown(raw, ITEM_FIELDS, label)
    kind = raw.get("kind", "theory")
    if kind not in scheduler.ITEM_KINDS:
        check.fail(label + ".kind", "must be one of " + ", ".join(scheduler.ITEM_KINDS))
    after = raw.get("after") or []
    if not isinstance(after, list) or not all(type(a) is str for a in after):
        check.fail(label + ".after", "must be a list of item ids")
        after = []
    topics = raw.get("topics") or []
    if not isinstance(topics, list) or not all(type(t) is str and len(t) <= 200 for t in topics) or len(topics) > 100:
        check.fail(label + ".topics", "must be a list of short texts")
        topics = []
    return {"id": check.ident(raw.get("id"), label + ".id"), "subject": raw.get("subject"), "kind": kind,
            "title": check.text(raw.get("title"), label + ".title", True, 200),
            "minutes": check.integer(raw.get("minutes"), label + ".minutes", 5, 10000),
            "due": check.day(raw.get("due"), label + ".due"), "due_time": check.time(raw.get("due_time"), label + ".due_time"),
            "start": check.day(raw.get("start"), label + ".start"), "after": sorted(set(after)),
            "optional": check.flag(raw.get("optional"), label + ".optional", False),
            "order": check.integer(raw.get("order"), label + ".order", 0, 100000),
            "unit": check.text(raw.get("unit"), label + ".unit", limit=120),
            "topics": [t.strip() for t in topics if t.strip()],
            "source": check.text(raw.get("source"), label + ".source", limit=500),
            "notes": check.text(raw.get("notes"), label + ".notes", limit=2000, multiline=True) or "",
            "archived": check.flag(raw.get("archived"), label + ".archived", False)}


def _class(raw, check, label):
    check.unknown(raw, CLASS_FIELDS, label)
    if raw.get("day") not in scheduler.DAYS:
        check.fail(label + ".day", "must be one of " + ", ".join(scheduler.DAYS))
    cancelled = raw.get("cancelled") or []
    if not isinstance(cancelled, list):
        check.fail(label + ".cancelled", "must be a list of dates")
        cancelled = []
    out = {"id": check.ident(raw.get("id"), label + ".id"), "subject": raw.get("subject"),
           "title": check.text(raw.get("title"), label + ".title", limit=120) or "Class", "day": raw.get("day"),
           "start": check.time(raw.get("start"), label + ".start", True), "end": check.time(raw.get("end"), label + ".end", True),
           "from": check.day(raw.get("from"), label + ".from"), "until": check.day(raw.get("until"), label + ".until"),
           "cancelled": sorted({d for d in (check.day(c, label + ".cancelled") for c in cancelled) if d}),
           "location": check.text(raw.get("location"), label + ".location", limit=120) or "",
           "buffer_minutes": check.integer(raw.get("buffer_minutes"), label + ".buffer_minutes", 0, 180)}
    if out["start"] and out["end"] and out["start"] >= out["end"]:
        check.fail(label, "ends before it starts")
    if out["from"] and out["until"] and out["from"] > out["until"]:
        check.fail(label, "`until` is before `from`")
    return out


def _exam(raw, check, label):
    check.unknown(raw, EXAM_FIELDS, label)
    kind = raw.get("kind", "exam")
    if kind not in EXAM_KINDS:
        check.fail(label + ".kind", "must be one of " + ", ".join(EXAM_KINDS))
    covers = raw.get("covers")
    if covers is not None and (not isinstance(covers, list) or not all(type(c) is str for c in covers)):
        check.fail(label + ".covers", "must be a list of item ids, or null for the whole subject")
        covers = None
    out = {"id": check.ident(raw.get("id"), label + ".id"), "subject": raw.get("subject"), "kind": kind,
           "title": check.text(raw.get("title"), label + ".title", limit=120) or kind.capitalize(),
           "date": check.day(raw.get("date"), label + ".date", True),
           "start": check.time(raw.get("start"), label + ".start"), "end": check.time(raw.get("end"), label + ".end"),
           "covers": sorted(set(covers)) if covers else None,
           "notes": check.text(raw.get("notes"), label + ".notes", limit=2000, multiline=True) or ""}
    if out["end"] and not out["start"]:
        check.fail(label, "an end time needs a start time")
    if out["start"] and out["end"] and out["start"] >= out["end"]:
        check.fail(label, "ends before it starts")
    return out


def _event(raw, check, label):
    check.unknown(raw, EVENT_FIELDS, label)
    kind = raw.get("kind", "personal")
    if kind not in EVENT_KINDS:
        check.fail(label + ".kind", "must be one of " + ", ".join(EVENT_KINDS))
    out = {"id": check.ident(raw.get("id"), label + ".id"), "title": check.text(raw.get("title"), label + ".title", True, 120),
           "kind": kind, "date": check.day(raw.get("date"), label + ".date", True),
           "start": check.time(raw.get("start"), label + ".start"), "end": check.time(raw.get("end"), label + ".end"),
           "subject": raw.get("subject"), "blocks": check.flag(raw.get("blocks"), label + ".blocks", True),
           "notes": check.text(raw.get("notes"), label + ".notes", limit=2000, multiline=True) or ""}
    if out["end"] and not out["start"]:
        check.fail(label, "an end time needs a start time")
    if out["start"] and out["end"] and out["start"] >= out["end"]:
        check.fail(label, "ends before it starts")
    return out


def _exception(raw, check, label):
    check.unknown(raw, EXCEPTION_FIELDS, label)
    out = {"id": check.ident(raw.get("id"), label + ".id"), "from": check.day(raw.get("from"), label + ".from", True),
           "to": check.day(raw.get("to") or raw.get("from"), label + ".to", True),
           "windows": check.windows(raw.get("windows"), label + ".windows"),
           "note": check.text(raw.get("note"), label + ".note", limit=200) or ""}
    if out["from"] and out["to"] and out["from"] > out["to"]:
        check.fail(label, "`to` is before `from`")
    return out


NORMALIZERS = {"subjects": _subject, "items": _item, "classes": _class, "exams": _exam, "events": _event,
               "exceptions": _exception}


def empty_inputs():
    return {"schema": SCHEMA, "settings": json.loads(json.dumps(scheduler.DEFAULT_SETTINGS)),
            "availability": {d: [] for d in scheduler.DAYS}, "exceptions": [], "subjects": [], "items": [],
            "classes": [], "exams": [], "events": []}


def normalize_inputs(raw):
    """Canonical inputs and the list of errors (empty when valid): fields, references, unique ids, prerequisite cycles."""
    check = _Check()
    if not isinstance(raw, dict):
        return empty_inputs(), ["Inputs must be a JSON object"]
    check.unknown(raw, ("schema",) + tuple(empty_inputs()), "inputs")
    if raw.get("schema", SCHEMA) != SCHEMA:
        check.fail("schema", "unsupported version {} (this Nexo reads {})".format(raw.get("schema"), SCHEMA))
    out = {"schema": SCHEMA, "settings": _settings(raw.get("settings"), check), "availability": {}}
    availability = raw.get("availability") or {}
    if not isinstance(availability, dict):
        check.fail("availability", "must map mon..sun to windows")
        availability = {}
    check.unknown(availability, scheduler.DAYS, "availability")
    for day in scheduler.DAYS:
        out["availability"][day] = check.windows(availability.get(day), "availability." + day)
    seen = {}
    for name, normalize in NORMALIZERS.items():
        values = raw.get(name) or []
        if not isinstance(values, list):
            check.fail(name, "must be a list")
            values = []
        if len(values) > MAX_ENTRIES:
            check.fail(name, "more than {} entries".format(MAX_ENTRIES))
            values = values[:MAX_ENTRIES]
        out[name] = []
        for n, value in enumerate(values):
            label = "{}[{}]".format(name, n)
            if not isinstance(value, dict):
                check.fail(label, "must be an object")
                continue
            entry = normalize(value, check, label)
            if entry["id"]:
                if entry["id"] in seen:
                    check.fail(label, "id {} is already used by {}".format(entry["id"], seen[entry["id"]]))
                seen[entry["id"]] = name
            out[name].append(entry)
    subjects = {s["id"] for s in out["subjects"] if s["id"]}
    items = {i["id"]: i for i in out["items"] if i["id"]}
    for name in ("items", "classes", "exams"):
        for entry in out[name]:
            if type(entry["subject"]) is not str or entry["subject"] not in subjects:
                check.fail("{} {}".format(name[:-1] if name != "classes" else "class", entry["id"]),
                           "unknown subject {!r}".format(entry["subject"]))
    for event in out["events"]:
        if event["subject"] is not None and (type(event["subject"]) is not str or event["subject"] not in subjects):
            check.fail("event " + str(event["id"]), "unknown subject {!r}".format(event["subject"]))
    for item in out["items"]:
        for other in item["after"]:
            if other not in items:
                check.fail("item " + str(item["id"]), "`after` names unknown item {!r}".format(other))
            elif other == item["id"]:
                check.fail("item " + str(item["id"]), "cannot come after itself")
    for exam in out["exams"]:
        for other in exam["covers"] or ():
            if other not in items:
                check.fail("exam " + str(exam["id"]), "`covers` names unknown item {!r}".format(other))
            elif items[other]["subject"] != exam["subject"]:
                check.fail("exam " + str(exam["id"]), "covers {} of another subject".format(other))
    cycle = find_cycle({k: [o for o in v["after"] if o in items] for k, v in items.items()})
    if cycle:
        check.fail("items", "prerequisite cycle: " + " -> ".join(cycle))
    return out, check.errors


def empty_plan():
    return {"schema": SCHEMA, "active": None, "versions": []}


def normalize_plan(raw):
    if not isinstance(raw, dict) or raw.get("schema") != SCHEMA or not isinstance(raw.get("versions"), list):
        raise ValidationError("Plan.json is not a Nexo study plan (schema {}).".format(SCHEMA))
    ids = [v.get("id") for v in raw["versions"] if isinstance(v, dict)]
    if len(ids) != len(raw["versions"]) or ids != list(range(1, len(ids) + 1)):
        raise ValidationError("Plan.json: versions must be numbered 1, 2, 3... in order.")
    if raw.get("active") is not None and raw["active"] not in ids:
        raise ValidationError("Plan.json: the active version {} does not exist.".format(raw["active"]))
    for version in raw["versions"]:
        sessions = version.get("sessions")
        if not isinstance(sessions, list) or not isinstance(version.get("edits", []), list):
            raise ValidationError("Plan.json: version {} has no session list.".format(version["id"]))
        seen = set()
        for sess in sessions:
            if not isinstance(sess, dict) or not all(isinstance(sess.get(k), str) for k in ("id", "date", "start", "end")):
                raise ValidationError("Plan.json: version {} has a malformed session.".format(version["id"]))
            if sess["id"] in seen:
                raise ValidationError("Plan.json: version {} lists session {} twice.".format(version["id"], sess["id"]))
            seen.add(sess["id"])
    return raw


def empty_log():
    return {"schema": SCHEMA, "records": []}


def normalize_log(raw):
    if not isinstance(raw, dict) or raw.get("schema") != SCHEMA or not isinstance(raw.get("records"), list):
        raise ValidationError("Log.json is not a Nexo study log (schema {}).".format(SCHEMA))
    seen = set()
    for rec in raw["records"]:
        if not isinstance(rec, dict) or type(rec.get("id")) is not str or rec.get("status") not in LOG_STATUSES:
            raise ValidationError("Log.json has a malformed record: {!r}".format(rec)[:200])
        if rec["id"] in seen:
            raise ValidationError("Log.json lists record {} twice.".format(rec["id"]))
        seen.add(rec["id"])
    return raw


# ---------------------------------------------------------------- files

def _read_json(path, relative):
    return read_json(path, relative, MAX_FILE_BYTES)


class Workspace:
    """A vault's calendar folder: the three files as read, with their transaction states."""

    def __init__(self, vault, *, required=True):
        self.root = resolve_vault(vault)
        self.config = validate_vault(self.root)["config"]
        self.folder = self.config.get("calendar")
        if self.folder is None and required:
            raise ValidationError("The study calendar is not set up in this vault; run `nexo calendar init` first.")
        self.data, self.states, self.raw = {}, {}, {}

    def rel(self, name):
        return "{}/{}".format(self.folder, name)

    def load(self):
        for name, empty, normalize in ((INPUTS, empty_inputs, None), (PLAN, empty_plan, normalize_plan),
                                       (LOG, empty_log, normalize_log)):
            relative = self.rel(name)
            path = checked_target(self.root, relative)
            self.states[name] = file_state(self.root, relative)
            if not path.exists():
                self.data[name], self.raw[name] = empty(), b""
                continue
            with naming_the_previous_version(self.root, relative):
                raw, data = _read_json(path, relative)
                if self.states[name]["sha256"] != hashlib.sha256(data).hexdigest():
                    raise ConflictError("Your calendar changed while it was being read; try again.")
                self.raw[name] = data
                if normalize is None:
                    self.data[name], errors = normalize_inputs(raw)
                    if errors:
                        raise ValidationError("{} has errors (Nexo will not rewrite it): {}".format(relative, "; ".join(errors[:8])))
                else:
                    self.data[name] = normalize(raw)
        return self

    @property
    def inputs(self):
        return self.data[INPUTS]

    @property
    def plan(self):
        return self.data[PLAN]

    @property
    def log(self):
        return self.data[LOG]

    def revision(self):
        digest = hashlib.sha256()
        for name in (INPUTS, PLAN, LOG):
            digest.update(hashlib.sha256(self.raw.get(name) or b"").digest())
        return digest.hexdigest()[:16]


def _revision_of(inputs, plan, log):
    digest = hashlib.sha256()
    for data in (inputs, plan, log):
        digest.update(hashlib.sha256(dump_json(data)).digest())
    return digest.hexdigest()[:16]


def _inputs_revision(inputs):
    return hashlib.sha256(dump_json(inputs)).hexdigest()[:16]


def _active(plan):
    if plan["active"] is None:
        return None
    return plan["versions"][plan["active"] - 1]


# ---------------------------------------------------------------- init

README_TEXT = """# Study calendar

This folder holds your academic calendar and study plan, kept by Nexo (`nexo calendar`).

- `Inputs.json` — what the plan is made from: subjects (and which ones take part in automatic planning), their
  content (theory units, practical work, assignments, projects), classes, exams and deadlines, your availability
  and your planning settings.
- `Plan.json` — the study plan as numbered versions. A new version starts each time a plan is accepted; earlier
  versions are never rewritten, so your original plan and every revision stay visible.
- `Log.json` — what actually happened: completed, partial, missed, cancelled or deferred sessions, actual minutes
  and notes. Nothing in it is ever deleted: corrections keep the previous values and mistakes are voided with a
  reason.
- `Agenda.md` — the coming days in plain Markdown, regenerated after each change. If you edit it by hand, Nexo
  stops updating it.

Ask your agent ("plan my study for the Calculus midterm", "I missed yesterday's session", "move Physics to
Saturday") or open the calendar with `nexo calendar open` (or *Nexo: Study calendar* in Obsidian). Back up this
folder with the rest of your vault.
"""


def init(vault=None, folder=None, yes=False):
    """Create the calendar folder and record it as `calendar` in the vault configuration."""
    root = resolve_vault(vault)
    with vault_lock(root):
        recover_unfinished(root)
        config = validate_vault(root)["config"]
        current = config.get("calendar")
        if folder is not None:
            folder = safe_relative(str(folder).strip().strip("/")).as_posix()
        if current and folder and folder != current:
            raise ConflictError("The study calendar is already set up in {}; move it by hand and edit `calendar` in "
                                ".nexo/config.toml.".format(current))
        chosen = folder or current or (None if is_custom(config) else DEFAULT_FOLDER)
        if chosen is None:
            raise ValidationError("This vault keeps its own layout: choose a folder with --folder.")
        new_config = dict(config, calendar=chosen)
        from .config import validate_vault_config
        validate_vault_config(new_config)
        target = checked_target(root, chosen)
        if target.exists() and not target.is_dir():
            raise ValidationError("Not a folder: {}".format(chosen))
        changes, expected, kept = {}, {}, []
        wanted = {README: README_TEXT.encode("utf-8"), INPUTS: dump_json(empty_inputs()), PLAN: dump_json(empty_plan()),
                  LOG: dump_json(empty_log())}
        for name, data in wanted.items():
            relative = "{}/{}".format(chosen, name)
            if checked_target(root, relative).exists():
                kept.append(relative)
                continue
            changes[relative] = data
            expected[relative] = {"exists": False, "sha256": None, "mode": None}
        if current != chosen:
            changes[CONFIG_PATH] = config_bytes(new_config, version=config["product_version"])
            expected[CONFIG_PATH] = file_state(root, CONFIG_PATH)
        result = {"ok": True, "vault": str(root), "folder": chosen,
                  "create": sorted(p for p in changes if p != CONFIG_PATH), "keep": kept,
                  "config": CONFIG_PATH in changes, "applied": False, "transaction": None}
        if not changes:
            result["status"] = "already_set_up"
            return result
        if not yes:
            result["status"] = "planned"
            result["next"] = "Review this plan with the user, then run the same command with --yes."
            return result
        result["transaction"] = apply_transaction(root, changes, "calendar", validator=lambda: validate_vault(root),
                                                  expected=expected)
        result["applied"], result["status"] = True, "set_up"
    return result


# ---------------------------------------------------------------- the calendar view

def _all_sessions(plan):
    """session id -> (version id, session) for the latest version that lists it."""
    out = {}
    for version in plan["versions"]:
        for sess in version["sessions"]:
            out[sess["id"]] = (version["id"], sess)
    return out


def _latest_records(log):
    out = {}
    for rec in log["records"]:
        if rec.get("session") and not rec.get("voided"):
            out[rec["session"]] = rec
    return out


def visible_sessions(plan, log, version=None):
    """The sessions the calendar shows: each version for the dates it was active, plus every logged session.

    version=N shows that version alone, as it was planned (with its edits)."""
    versions = plan["versions"]
    records = _latest_records(log)
    if version is not None:
        if not 1 <= version <= len(versions):
            raise ValidationError("No plan version {}; there are {}.".format(version, len(versions)))
        return [(version, s) for s in versions[version - 1]["sessions"]]
    if plan["active"] is None:
        chosen = versions
    else:
        chosen = versions[:plan["active"]]
    out, seen = [], set()
    for n, ver in enumerate(chosen):
        until = chosen[n + 1]["from"] if n + 1 < len(chosen) else None
        for sess in ver["sessions"]:
            logged = sess["id"] in records and records[sess["id"]].get("version", ver["id"]) == ver["id"]
            if (sess["date"] >= ver["from"] and (until is None or sess["date"] < until)) or logged:
                out.append((ver["id"], sess))
    # a session listed in two versions appears once: the latest listing wins unless an older one is the logged one
    result = {}
    for vid, sess in out:
        rec = records.get(sess["id"])
        if sess["id"] in result and rec is not None and rec.get("version") == result[sess["id"]][0]:
            continue
        result[sess["id"]] = (vid, sess)
        seen.add(sess["id"])
    return sorted(result.values(), key=lambda vs: (vs[1]["date"], vs[1]["start"], vs[1]["id"]))


def _status(sess, rec, today, replaced):
    if rec is not None:
        if rec["status"] in ("missed", "cancelled", "deferred") and sess["id"] in replaced:
            return "rescheduled"
        return rec["status"]
    if sess["date"] < today:
        return "rescheduled" if sess["id"] in replaced else "overdue"
    return "planned"


def entries(ws, first, last, today, version=None):
    """Everything the calendar shows between two dates: fixed events and study sessions with their status."""
    inputs, plan, log = ws.inputs, ws.plan, ws.log
    subjects = {s["id"]: s for s in inputs["subjects"]}
    items = {i["id"]: i for i in inputs["items"]}
    records = _latest_records(log)
    shown = visible_sessions(plan, log, version)
    # a past session whose work was planned again later (a catch-up of the same item) counts as rescheduled
    catch_up_from = {}
    for _, sess in shown:
        if sess.get("catch_up") and sess.get("item"):
            catch_up_from[sess["item"]] = min(catch_up_from.get(sess["item"], "9999"), sess["date"])
    replaced = {s["id"] for _, s in shown if s.get("item") in catch_up_from and s["date"] < catch_up_from[s["item"]]
                and s.get("type") not in ("review", "exam-prep")}
    out = [dict(e, fixed=True) for e in scheduler.fixed_events(inputs, first, last)]
    for entry in out:
        if entry["type"] in ("exam", "final") and entry["date"] < today and entry.get("status") is None:
            entry["status"] = "past"
    lo, hi = first.isoformat(), last.isoformat()
    for vid, sess in shown:
        if not lo <= sess["date"] <= hi:
            continue
        rec = records.get(sess["id"])
        item = items.get(sess.get("item")) or {}
        entry = dict(sess, version=vid, fixed=False, status=_status(sess, rec, today, replaced),
                     subject_name=subjects.get(sess["subject"], {}).get("name"),
                     unit=item.get("unit"), source=item.get("source"), topics=item.get("topics") or [])
        if sess.get("moved_from") and entry["status"] == "planned":
            entry["rescheduled"] = True
        if rec is not None:
            entry["record"] = rec
        out.append(entry)
    out.sort(key=lambda e: (e["date"], e.get("start") or "", 0 if e["fixed"] else 1, e["id"]))
    return out


FILTER_TYPES = {"classes": ("class",), "exams": ("exam", "final"), "finals": ("final",), "deadlines": ("deadline",),
                "study": scheduler.ITEM_KINDS + ("review", "exam-prep"), "theory": scheduler.THEORY,
                "practice": scheduler.PRACTICE, "reviews": ("review", "exam-prep"),
                "events": ("personal", "milestone", "other")}
FILTER_STATUS = {"completed": ("completed",), "pending": ("planned", "in-progress", "overdue"),
                 "missed": ("missed", "overdue"), "partial": ("partial",), "rescheduled": ("rescheduled",)}


def apply_filters(items, subjects=None, types=None, statuses=None, search=None, priority=None, auto_only=False,
                  subject_rows=None):
    """Filtering never changes data: it only selects what to show. Each filter group combines with AND; values
    inside a group combine with OR."""
    wanted_types = set()
    for name in types or ():
        if name not in FILTER_TYPES:
            raise ValidationError("Unknown type filter {!r}; use {}.".format(name, ", ".join(FILTER_TYPES)))
        wanted_types.update(FILTER_TYPES[name])
    wanted_status = set()
    for name in statuses or ():
        if name not in FILTER_STATUS:
            raise ValidationError("Unknown status filter {!r}; use {}.".format(name, ", ".join(FILTER_STATUS)))
        wanted_status.update(FILTER_STATUS[name])
    rows = {s["id"]: s for s in subject_rows or ()}
    needle = (search or "").casefold().strip()
    out = []
    for entry in items:
        if subjects and entry.get("subject") not in subjects:
            continue
        if wanted_types and entry["type"] not in wanted_types:
            continue
        if wanted_status and (entry["fixed"] or entry.get("status") not in wanted_status):
            continue
        if auto_only and not rows.get(entry.get("subject"), {}).get("auto"):
            continue
        if priority and (rows.get(entry.get("subject"), {}).get("priority") or 3) < priority:
            continue
        if needle and needle not in " ".join(str(entry.get(k) or "") for k in ("title", "subject_name", "unit", "id")).casefold():
            continue
        out.append(entry)
    return out


# ---------------------------------------------------------------- status

def _snapshot(inputs):
    return {"exams": {e["id"]: e["date"] for e in inputs["exams"]},
            "due": {i["id"]: i["due"] for i in inputs["items"] if i["due"] and not i["archived"]},
            "auto": sorted(s["id"] for s in inputs["subjects"] if s["auto"] and not s["archived"]),
            "items": sorted(i["id"] for i in inputs["items"] if not i["archived"]),
            "availability": hashlib.sha256(dump_json([inputs["availability"], inputs["exceptions"], inputs["classes"],
                                                  inputs["settings"]])).hexdigest()[:12]}


def input_changes(old, new):
    """Readable differences between two snapshots: why a revision was needed."""
    if not old:
        return []
    out = []
    for key, label in (("exams", "exam"), ("due", "deadline")):
        for ident, day in sorted(new[key].items()):
            before = old[key].get(ident)
            if before is None:
                out.append("new {} {} on {}".format(label, ident, day))
            elif before != day:
                out.append("{} {} moved from {} to {}".format(label, ident, before, day))
        for ident in sorted(set(old[key]) - set(new[key])):
            out.append("{} {} removed".format(label, ident))
    for sid in sorted(set(new["auto"]) - set(old["auto"])):
        out.append("subject {} now planned automatically".format(sid))
    for sid in sorted(set(old["auto"]) - set(new["auto"])):
        out.append("subject {} paused".format(sid))
    added = sorted(set(new["items"]) - set(old["items"]))
    if added:
        out.append("{} new content item{}".format(len(added), "s" if len(added) > 1 else ""))
    removed = sorted(set(old["items"]) - set(new["items"]))
    if removed:
        out.append("{} content item{} archived".format(len(removed), "s" if len(removed) > 1 else ""))
    if old["availability"] != new["availability"]:
        out.append("availability, classes or settings changed")
    return out


def _replan_reasons(ws, today):
    version = _active(ws.plan)
    if version is None:
        return ["no plan yet"] if any(s["auto"] for s in ws.inputs["subjects"]) else []
    reasons = []
    if version.get("inputs") != _inputs_revision(ws.inputs):
        reasons.extend(input_changes(version.get("snapshot"), _snapshot(ws.inputs)) or ["inputs changed"])
    records = _latest_records(ws.log)
    iso = today.isoformat()
    # a day that is over needs a record; today's sessions count as soon as they are recorded as not done
    behind = [s for s in version["sessions"] if version["from"] <= s["date"]
              and (records[s["id"]]["status"] in ("missed", "cancelled", "deferred", "partial")
                   or records[s["id"]].get("item_done") is False
                   if s["id"] in records and records[s["id"]]["status"] != "in-progress" else s["date"] < iso)]
    if behind:
        reasons.append("{} session{} missed, partial or not recorded".format(len(behind), "s" if len(behind) > 1 else ""))
    seen = version.get("log")
    if seen:  # versions of an earlier Nexo do not say
        if _log_state(ws.log["records"][:seen["records"]]) != seen:
            reasons.append("what was recorded before this plan was corrected")
        ahead = {s["id"]: s for s in version["sessions"] if s["date"] >= version["from"]}
        pending = {s.get("item") for s in ahead.values() if s["id"] not in records and s.get("type") != "review"}
        extra = [r for r in ws.log["records"][seen["records"]:] if not r.get("voided") and r["status"] in ("completed", "partial") and r.get("type") != "review"
                 and (r.get("session") not in ahead or r.get("remaining") is not None or r.get("item_done") and r["item"] in pending)]
        if extra:
            reasons.append("{} record{} that this plan does not count yet".format(len(extra), "s" if len(extra) > 1 else ""))
    return reasons


def _log_state(records):
    """What the first records of the log say, to notice later that one was corrected."""
    said = [[r.get(key) for key in ("id", "status", "minutes", "remaining", "item_done", "date")] + [bool(r.get("voided"))] for r in records]
    return {"records": len(records), "hash": hashlib.sha256(dump_json(said)).hexdigest()[:12]}


def _elsewhere(ws, today):
    """What the degree and the projects of the vault say and this calendar does not know yet: [{message, change}].

    Read-only, and never a reason to fail: the calendar works without them."""
    out, inputs = [], ws.inputs
    active = [s for s in inputs["subjects"] if not s["archived"]]
    if ws.config.get("degree"):
        from . import degree
        try:
            info = degree.status(ws.root)
        except Exception:  # damaged or missing: `nexo degree status` says why
            info = {}
        states, names = info.get("subjects") or {}, {s["id"]: s["name"] for s in (info.get("plan") or {}).get("subjects", ())}
        linked = {s["degree_subject"]: s for s in inputs["subjects"] if s["degree_subject"]}
        for sid, state in sorted(states.items()):
            subject = linked.get(sid)
            if state["state"] == "in-progress" and subject is None:
                out.append({"message": "{} is in progress in your degree and is not in the calendar.".format(names.get(sid, sid)),
                            "change": {"action": "subject", "id": sid, "name": names.get(sid, sid), "degree_subject": sid}})
            elif state["state"] == "passed" and subject in active:
                out.append({"message": "{} is passed in your degree; archive it here if you finished with it.".format(subject["name"]),
                            "change": {"action": "archive", "what": "subject", "id": subject["id"]}})
    if ws.config.get("work"):
        from . import work_views
        try:
            projects = work_views.status(ws.root).get("projects", ())
        except Exception:  # `nexo work status` says why
            projects = ()
        dates = {i["due"] for i in inputs["items"]} | {e["date"] for e in inputs["events"]}
        for project in projects:
            target = project.get("target")
            if target and target >= today.isoformat() and project.get("status") == "active" and target not in dates:
                out.append({"message": "Project {} is due on {} and nothing in the calendar has that date.".format(project["name"], target),
                            "change": {"action": "event", "id": "project-" + project["id"], "title": project["name"] + ": due",
                                       "date": target, "kind": "milestone"}})
    return out


def status(vault=None, today=None):
    """Overview (read-only): subjects, upcoming exams and deadlines, today's agenda, plan version, what needs attention."""
    today = today or date.today()
    ws = Workspace(vault, required=False)
    result = {"ok": True, "vault": str(ws.root), "folder": ws.folder, "set_up": ws.folder is not None,
              "today": today.isoformat()}
    if ws.folder is None:
        result["next"] = "Set it up with `nexo calendar init` (preview), then --yes."
        return result
    ws.load()
    inputs, plan, log = ws.inputs, ws.plan, ws.log
    version = _active(plan)
    sessions = {sid: s for sid, (_, s) in _all_sessions(plan).items()}
    progress = scheduler.item_progress(inputs, log, sessions)
    subjects = []
    for subject in inputs["subjects"]:
        own = [i for i in inputs["items"] if i["subject"] == subject["id"] and not i["archived"]]
        total = sum(progress[i["id"]]["estimate"] for i in own)
        left = sum(progress[i["id"]]["remaining"] for i in own)
        subjects.append({"id": subject["id"], "name": subject["name"], "auto": subject["auto"],
                         "archived": subject["archived"], "priority": subject["priority"], "items": len(own),
                         "done": sum(1 for i in own if progress[i["id"]]["remaining"] <= 0),
                         "minutes": total, "remaining": left, "color": subject["color"],
                         "degree_subject": subject["degree_subject"]})
    horizon = today + timedelta(days=60)
    upcoming = [e for e in scheduler.fixed_events(inputs, today, horizon) if e["type"] in ("exam", "final", "deadline")]
    agenda = entries(ws, today, today, today.isoformat())
    result.update(revision=ws.revision(), subjects=subjects, upcoming=upcoming[:20], today_agenda=agenda,
                  versions=len(plan["versions"]), active=plan["active"], settings=inputs["settings"],
                  availability=inputs["availability"], exceptions=inputs["exceptions"],
                  counts={k: len(inputs[k]) for k in ("subjects", "items", "classes", "exams", "events")},
                  records=len(log["records"]))
    if version is not None:
        result["plan"] = {"id": version["id"], "from": version["from"], "to": version.get("to"),
                          "created": version["created"], "reason": version.get("reason"),
                          "conflicts": version.get("conflicts", []), "warnings": version.get("warnings", []),
                          "accepted_conflicts": version.get("accepted_conflicts", False)}
    iso = today.isoformat()
    result["overdue"] = [{"id": i["id"], "title": i["title"], "subject": i["subject"], "due": i["due"], "remaining": progress[i["id"]]["remaining"]}
                         for i in sorted(inputs["items"], key=lambda i: (i["due"] or "", i["id"]))
                         if i["due"] and i["due"] < iso and not i["archived"] and progress[i["id"]]["remaining"] > 0]
    first = plan["versions"][0]["from"] if version else iso  # also the ones that a revision left behind
    past = entries(ws, _as_date(first, "from"), today - timedelta(days=1), iso) if first < iso else []
    result["unrecorded"] = [{k: e[k] for k in ("id", "title", "subject", "date", "start", "minutes", "status")}
                            for e in past if e.get("status") in ("overdue", "in-progress")]
    result["suggestions"] = _elsewhere(ws, today)
    result["agenda_note"] = _agenda_note_state(ws)
    reasons = _replan_reasons(ws, today)
    result["replan"] = {"suggested": bool(reasons), "reasons": reasons}
    if not inputs["subjects"]:
        result["next"] = ("Add subjects, their content, classes, exams and your availability (`nexo calendar change`, "
                          "or `nexo calendar batch` for many at once), then `nexo calendar plan`.")
    elif not any(inputs["availability"].values()):
        result["next"] = "Set your weekly study availability (change action \"availability\"), then plan."
    elif reasons:
        result["next"] = "Preview a revised plan with `nexo calendar plan` and accept it with --yes."
    return result


def agenda(vault=None, first=None, last=None, days=None, today=None, version=None, **filters):
    """Calendar entries between two dates (read-only), filtered."""
    today = today or date.today()
    ws = Workspace(vault).load()
    first = _as_date(first, "from") or today
    if days is not None and days < 1:
        raise ValidationError("--days must be 1 or more.")
    if last is None:
        last = first + timedelta(days=(7 if days is None else days) - 1)
    else:
        last = _as_date(last, "to")
    if last < first:
        raise ValidationError("--to is before --from.")
    if (last - first).days > 400:
        raise ValidationError("Ask for at most 400 days at once.")
    items = apply_filters(entries(ws, first, last, today.isoformat(), version), subject_rows=ws.inputs["subjects"],
                          **filters)
    return {"ok": True, "from": first.isoformat(), "to": last.isoformat(), "today": today.isoformat(),
            "entries": items, "count": len(items), "revision": ws.revision()}


def export(vault=None, output=None, first=None, last=None, days=None, today=None):
    """The classes, exams, deadlines and pending sessions between two dates (60 days by default) as an iCalendar file, to
    import in a phone. ``output`` replaces a file only when it is an earlier export."""
    found = agenda(vault, first, last, 60 if days is None else days, today)
    entries_ = [e for e in found["entries"] if e.get("status") not in ("cancelled", "missed", "deferred", "rescheduled", "completed")]
    text = ics.render(entries_, found["today"])
    result = {"ok": True, "from": found["from"], "to": found["to"], "events": len(entries_)}
    if output is None:
        return dict(result, ics=text)
    target = Path(output).expanduser().absolute()
    if target.is_symlink() or target.exists():
        if target.is_symlink() or not target.is_file() or "PRODID:" + ics.PRODUCT not in target.read_text(encoding="utf-8", errors="replace"):
            raise ConflictError("{} already exists and is not a calendar exported by Nexo; choose another name.".format(target))
        target.unlink()
    atomic_write_new(target.parent, target.name, text.encode("utf-8"))
    return dict(result, path=str(target), next="Import the file in the phone's calendar. It is a copy: export it again after the plan changes.")


def _as_date(value, label):
    if value is None or isinstance(value, date):
        return value
    check = _Check()
    text = check.day(value, label)
    if check.errors:
        raise ValidationError("; ".join(check.errors))
    return date.fromisoformat(text)


# ---------------------------------------------------------------- changes

def _find(inputs, collection, ident):
    for n, entry in enumerate(inputs[collection]):
        if entry["id"] == ident:
            return n, entry
    return None, None


def _history_refs(log, plan):
    """Ids that the log or any plan version refers to: they can be archived but never removed."""
    refs = set()
    for rec in log["records"]:
        refs.update(v for v in (rec.get("item"), rec.get("subject")) if v)
    for version in plan["versions"]:
        for sess in version["sessions"]:
            refs.update(v for v in (sess.get("item"), sess.get("subject"), sess.get("exam")) if v)
    return refs


# What a new entry cannot do without: an id that is not known and lacks this is a mistyped id.
NEEDED = {"subject": ("name",), "item": ("subject", "title"), "class": ("subject", "day", "start", "end"),
          "exam": ("subject", "date"), "event": ("title", "date"), "exception": ("from",)}


def _apply_input(inputs, plan, log, op, result):
    action = op["action"]
    if action == "settings":
        fields = {k: v for k, v in op.items() if k != "action"}
        merged = dict(inputs["settings"], **fields)
        inputs["settings"] = merged
        result["changed"] = sorted(fields)
        return
    if action == "availability":
        if "week" in op:
            if not isinstance(op["week"], dict):
                raise ValidationError("\"week\" must map mon..sun to windows.")
            for day, windows in op["week"].items():
                inputs["availability"][day] = windows
        elif op.get("day") in scheduler.DAYS:
            inputs["availability"][op["day"]] = op.get("windows") or []
        else:
            raise ValidationError("availability needs \"day\" (mon..sun) and \"windows\", or \"week\".")
        return
    if action in ("remove", "archive"):
        what, ident = op.get("what"), op.get("id")
        if what not in COLLECTIONS:
            raise ValidationError("\"what\" must be one of " + ", ".join(COLLECTIONS))
        collection = COLLECTIONS[what]
        index, entry = _find(inputs, collection, ident)
        if entry is None:
            raise ValidationError("No {} {!r}.".format(what, ident))
        if action == "archive":
            if what not in ("subject", "item"):
                raise ValidationError("Only subjects and items are archived; remove the others.")
            entry["archived"] = op.get("archived", True) is not False
            result["archived"] = entry["archived"]
            return
        refs = _history_refs(log, plan)
        if what in ("subject", "item") and ident in refs:
            raise ValidationError("{} {} has study history or planned sessions; archive it instead "
                                  "({{\"action\": \"archive\", \"what\": \"{}\", \"id\": \"{}\"}}).".format(
                                      what.capitalize(), ident, what, ident))
        if what == "subject":
            users = [e["id"] for name in ("items", "classes", "exams", "events") for e in inputs[name]
                     if e.get("subject") == ident]
            if users:
                raise ValidationError("Subject {} still has {}; remove or move them first, or archive the subject."
                                      .format(ident, ", ".join(users[:8])))
        if what == "item":
            users = [i["id"] for i in inputs["items"] if ident in i["after"]] + \
                    [e["id"] for e in inputs["exams"] if ident in (e["covers"] or ())]
            if users:
                raise ValidationError("Item {} is named by {}; change them first, or archive it.".format(
                    ident, ", ".join(users[:8])))
        del inputs[collection][index]
        result["removed"] = ident
        return
    collection = COLLECTIONS[action]
    fields = {k: v for k, v in op.items() if k != "action"}
    ident = fields.get("id")
    if type(ident) is not str:
        raise ValidationError("{} needs an \"id\".".format(action))
    index, entry = _find(inputs, collection, ident)
    if entry is None:
        missing = [key for key in NEEDED[action] if fields.get(key) in (None, "")]
        if missing:
            known = ", ".join(e["id"] for e in inputs[collection][:12]) or "none yet"
            raise ValidationError("No {0} {1!r} (known: {2}). To add a new {0}, give also: {3}.".format(
                action, ident, known, ", ".join(missing)))
        inputs[collection].append(fields)
        result["created"] = ident
    else:
        merged = dict(entry)
        merged.update(fields)
        inputs[collection][index] = merged
        result["updated"] = ident


def _session_lookup(plan, session_id):
    found = _all_sessions(plan).get(session_id)
    if found is None:
        raise ValidationError("No session {!r} in any plan version.".format(session_id))
    return found


def _next_record_id(log):
    numbers = [int(m.group(1)) for r in log["records"] for m in [re.match(r"^l(\d+)$", r["id"])] if m]
    return "l{:05d}".format(max(numbers, default=0) + 1)


LOG_FIELDS = ("action", "session", "item", "status", "minutes", "remaining", "item_done", "understanding",
              "difficulty", "note", "topics", "exercises", "until", "date")


def _apply_log(inputs, plan, log, op, today, result):
    check = _Check()
    action = op["action"]
    if action in ("amend", "void"):
        target = next((r for r in log["records"] if r["id"] == op.get("record")), None)
        if target is None:
            raise ValidationError("No log record {!r}.".format(op.get("record")))
        reason = check.text(op.get("reason"), "reason", True, 300)
        if check.errors:
            raise ValidationError("; ".join(check.errors))
        if target.get("voided"):
            raise ValidationError("Record {} is voided; record the session again instead.".format(target["id"]))
        if action == "void":
            target["voided"] = {"date": today.isoformat(), "reason": reason}
            result["record"] = target
            return
        allowed = ("status", "minutes", "remaining", "item_done", "understanding", "difficulty", "note", "topics",
                   "exercises", "until", "date")
        fields = {k: v for k, v in op.items() if k in allowed}
        extra = set(op) - set(allowed) - {"action", "record", "reason"}
        if extra or not fields:
            raise ValidationError("amend takes record, reason and any of: " + ", ".join(allowed))
        candidate = dict(target, **fields)
        _check_record(candidate, check, today, None)
        if check.errors:
            raise ValidationError("; ".join(check.errors))
        previous = {k: target.get(k) for k in fields}
        target.update(fields)
        target.setdefault("amended", []).append({"date": today.isoformat(), "reason": reason, "previous": previous})
        result["record"] = target
        return
    check.unknown(op, LOG_FIELDS, "log")
    if action == "study":
        item_id = op.get("item")
        items = {i["id"]: i for i in inputs["items"]}
        if item_id not in items:
            raise ValidationError("No content item {!r}.".format(item_id))
        rec = {"session": None, "version": None, "item": item_id, "subject": items[item_id]["subject"],
               "type": items[item_id]["kind"], "status": "completed", "planned": None,
               "date": op.get("date") or today.isoformat()}
        pace = scheduler.item_progress(inputs, log, {sid: s for sid, (_, s) in _all_sessions(plan).items()})[item_id]["pace"]
        if pace != 1:
            rec["pace"] = pace
    else:
        vid, sess = _session_lookup(plan, op.get("session"))
        records = _latest_records(log)
        previous = records.get(sess["id"])
        if previous is not None and previous["status"] in FINAL_STATUSES:
            raise ValidationError("Session {} is already recorded as {} ({}); correct it with "
                                  "{{\"action\": \"amend\", \"record\": \"{}\", \"reason\": ...}}.".format(
                                      sess["id"], previous["status"], previous["id"], previous["id"]))
        status = op.get("status")
        if status not in LOG_STATUSES:
            raise ValidationError("status must be one of " + ", ".join(LOG_STATUSES))
        rec = {"session": sess["id"], "version": vid, "item": sess.get("item"), "subject": sess["subject"],
               "type": sess.get("type"), "status": status, "planned": sess["minutes"],
               "date": op.get("date") or sess["date"]}
        if sess.get("pace"):
            rec["pace"] = sess["pace"]
    for key in ("minutes", "remaining", "item_done", "understanding", "difficulty", "note", "topics", "exercises", "until"):
        if op.get(key) is not None:
            rec[key] = op[key]
    _check_record(rec, check, today, op.get("session"))
    if check.errors:
        raise ValidationError("; ".join(check.errors))
    rec = dict({"id": _next_record_id(log)}, **rec, recorded=today.isoformat())
    log["records"].append(rec)
    result["record"] = rec


def _check_record(rec, check, today, session_id):
    day = check.day(rec.get("date"), "date", True)
    status = rec.get("status")
    if status not in LOG_STATUSES:
        check.fail("status", "must be one of " + ", ".join(LOG_STATUSES))
    if day and status in ("completed", "partial", "missed", "in-progress") and day > today.isoformat():
        check.fail("date", "{} is in the future: only cancel or defer sessions that have not happened yet".format(day))
    check.integer(rec.get("minutes"), "minutes", 1, 1440)
    check.integer(rec.get("remaining"), "remaining", 0, 10000)
    check.integer(rec.get("understanding"), "understanding", 1, 5)
    check.integer(rec.get("difficulty"), "difficulty", 1, 5)
    check.integer(rec.get("exercises"), "exercises", 0, 10000)
    check.text(rec.get("note"), "note", limit=2000, multiline=True)
    check.text(rec.get("topics"), "topics", limit=500)
    if rec.get("item_done") is not None and type(rec["item_done"]) is not bool:
        check.fail("item_done", "must be true or false")
    if rec.get("until") is not None:
        check.day(rec["until"], "until")
        if status != "deferred":
            check.fail("until", "is only for deferred sessions")
    if status == "partial" and rec.get("minutes") is None and rec.get("remaining") is None:
        check.fail("partial", "say how long you studied (minutes) or how much is left (remaining)")
    if rec.get("session") is None and status == "completed" and all(rec.get(key) is None for key in ("minutes", "remaining", "item_done")):
        check.fail("study", "say how long you studied (minutes), how much is left (remaining) or that it is finished (item_done)")


def _check_edit_day(version, day, today):
    """A session placed where the active plan does not show it would disappear with its work."""
    if day and day < today.isoformat():
        raise ValidationError("{} is already past. If you studied then, record it (`nexo calendar log`, or the \"study\" action); "
                              "otherwise give a date from today on.".format(day))
    if day and day < version["from"]:
        raise ValidationError("The active plan starts on {}: give a date from then on.".format(version["from"]))


def _apply_edit(inputs, plan, log, op, today, result):
    version = _active(plan)
    if version is None:
        raise ValidationError("There is no accepted plan yet: run `nexo calendar plan` first.")
    action = op["action"]
    check = _Check()
    stamp = today.isoformat()
    if action == "add":
        subjects = {s["id"] for s in inputs["subjects"]}
        items = {i["id"]: i for i in inputs["items"]}
        subject = op.get("subject")
        item = op.get("item")
        if item is not None:
            if item not in items:
                raise ValidationError("No content item {!r}.".format(item))
            subject = subject or items[item]["subject"]
        if subject not in subjects:
            raise ValidationError("add needs a known \"subject\" (or an \"item\").")
        day = check.day(op.get("date"), "date", True)
        start = check.time(op.get("start"), "start", True)
        minutes = check.integer(op.get("minutes"), "minutes", 5, 720, nullable=False)
        title = check.text(op.get("title"), "title", limit=200) or (items[item]["title"] if item else "Study")
        kind = op.get("type") or (items[item]["kind"] if item else "custom")
        if kind not in SESSION_TYPES:
            check.fail("type", "must be one of " + ", ".join(SESSION_TYPES))
        if check.errors:
            raise ValidationError("; ".join(check.errors))
        _check_edit_day(version, day, today)
        used = scheduler._ids_in_use(list(_all_sessions(plan)))
        base = item or subject
        number = used.get((base, "m"), 0) + 1
        begin = scheduler.to_minutes(start)
        if begin + minutes > 24 * 60:
            raise ValidationError("The session would end after midnight.")
        sess = {"id": "{}@m{}".format(base, number), "item": item, "subject": subject, "type": kind, "title": title,
                "date": day, "start": start, "end": scheduler.to_hhmm(begin + minutes), "minutes": minutes,
                "deadline": None, "hard": False, "optional": False, "locked": True, "manual": True, "exam": None,
                "why": ["Added by you."]}
        version["sessions"].append(sess)
        version["sessions"].sort(key=lambda s: (s["date"], s["start"], s["id"]))
        version.setdefault("edits", []).append({"date": stamp, "action": "add", "session": sess["id"]})
        result["session"] = sess
        result["warnings"].extend(_placement_warnings(inputs, version, sess))
        return
    sess = next((s for s in version["sessions"] if s["id"] == op.get("session")), None)
    if sess is None:
        raise ValidationError("Session {!r} is not in the active plan (version {}).".format(op.get("session"), version["id"]))
    rec = _latest_records(log).get(sess["id"])
    if rec is not None and rec["status"] in FINAL_STATUSES:
        raise ValidationError("Session {} is already recorded as {}; its history is kept as it is.".format(
            sess["id"], rec["status"]))
    previous = {k: sess.get(k) for k in ("date", "start", "end", "minutes", "locked")}
    if action == "unlock" and sess.get("manual") and not sess.get("item"):
        raise ValidationError("You added {} yourself and it is not the work of any content item, so no plan would place it: move it, or "
                              "record it as cancelled.".format(sess["id"]))
    if action in ("lock", "unlock"):
        sess["locked"] = action == "lock"
    else:
        day = check.day(op.get("date") or sess["date"], "date", True)
        start = check.time(op.get("start"), "start")
        minutes = check.integer(op.get("minutes", sess["minutes"]), "minutes", 5, 720, nullable=False)
        if check.errors:
            raise ValidationError("; ".join(check.errors))
        _check_edit_day(version, day, today)
        if start is None:
            start = _first_free(inputs, version, day, minutes, sess["id"])
            if start is None:
                raise ValidationError("No free time of {} min on {}: give a start time.".format(minutes, day))
        begin = scheduler.to_minutes(start)
        if begin + minutes > 24 * 60:
            raise ValidationError("The session would end after midnight.")
        sess.update(date=day, start=start, end=scheduler.to_hhmm(begin + minutes), minutes=minutes,
                    locked=op.get("lock", True) is not False, moves=(sess.get("moves") or 0) + 1,
                    moved_from="{} {}".format(previous["date"], previous["start"]))
        sess["why"] = list(sess.get("why") or []) + ["Moved by you on {}.".format(stamp)]
        version["sessions"].sort(key=lambda s: (s["date"], s["start"], s["id"]))
        result["warnings"].extend(_placement_warnings(inputs, version, sess))
        if sess.get("deadline") and day > sess["deadline"] and sess.get("hard"):
            result["warnings"].append("{} is now after its deadline {}.".format(sess["title"], sess["deadline"]))
    version.setdefault("edits", []).append({"date": stamp, "action": action, "session": sess["id"], "previous": previous})
    result["session"] = sess


def _busy(inputs, version, day, skip=None):
    when = date.fromisoformat(day)
    busy = list(scheduler.blocked_intervals(inputs, when))
    for sess in version["sessions"]:
        if sess["date"] == day and sess["id"] != skip:
            busy.append((scheduler.to_minutes(sess["start"]), scheduler.to_minutes(sess["end"])))
    return busy


def _first_free(inputs, version, day, minutes, skip):
    free = scheduler.day_windows(inputs, date.fromisoformat(day))
    for s, e in _busy(inputs, version, day, skip):
        free = scheduler.subtract(free, s, e)
    for s, e in free:
        if e - s >= minutes:
            return scheduler.to_hhmm(s)
    return None


def _placement_warnings(inputs, version, sess):
    s, e = scheduler.to_minutes(sess["start"]), scheduler.to_minutes(sess["end"])
    out = []
    if any(not (e <= bs or s >= be) for bs, be in _busy(inputs, version, sess["date"], sess["id"])):
        out.append("{} on {} {} overlaps a class, exam, event or another session.".format(sess["title"], sess["date"], sess["start"]))
    windows = scheduler.day_windows(inputs, date.fromisoformat(sess["date"]))
    if not any(ws <= s and e <= we for ws, we in windows):
        out.append("{} on {} {} is outside your study availability.".format(sess["title"], sess["date"], sess["start"]))
    return out


def _check_change_op(op):
    if not isinstance(op, dict) or op.get("action") not in CHANGE_ACTIONS:
        raise ValidationError("A change is a JSON object whose \"action\" is one of: " + ", ".join(CHANGE_ACTIONS))
    records.check_references(op, ("id", "subject", "item", "session", "record", "kind", "exam"))


def _apply(inputs, plan, log, op, today, result):
    _check_change_op(op)
    action = op["action"]
    if action in INPUT_ACTIONS:
        _apply_input(inputs, plan, log, op, result)
        when = op.get({"exam": "date", "item": "due"}.get(action))
        if type(when) is str and when < today.isoformat():
            result["warnings"].append("{} {}: {} is already past, so nothing is planned for it. Check the date with the "
                                      "user.".format(action, op.get("id"), when))
        normalized, errors = normalize_inputs(inputs)
        if errors:
            raise ValidationError("; ".join(errors[:10]))
        inputs.clear()
        inputs.update(normalized)
    elif action in LOG_ACTIONS:
        _apply_log(inputs, plan, log, op, today, result)
    else:
        _apply_edit(inputs, plan, log, op, today, result)


def _agenda_note_state(ws):
    """Why the Markdown agenda is no longer kept up to date, or None."""
    path = checked_target(ws.root, ws.rel(AGENDA))
    if path.exists() and not note_untouched(path):
        return ("{} was edited by hand, so Nexo leaves it alone and it no longer follows the plan; delete or rename it to get "
                "it back".format(ws.rel(AGENDA)))
    return None


def _differences(ws, inputs, plan, log):
    """What a change does, in lines; sessions only when it edits the active plan, not when it makes a new version."""
    before, after = _active(ws.plan), _active(plan)
    lines = records.differences(ws.inputs, inputs) + records.differences(ws.log, log)
    if before and after and before["id"] == after["id"]:
        lines += records.differences({"session": before["sessions"]}, {"session": after["sessions"]}, skip=("why", "moves", "moved_from"))
    return lines


def _write(ws, inputs, plan, log, today, operation="calendar", summary=""):
    try:  # what Nexo cannot read back would leave the calendar closed
        normalize_plan(json.loads(json.dumps(plan)))
        normalize_log(json.loads(json.dumps(log)))
    except ValidationError as exc:
        raise ValidationError("Nexo made a calendar that it could not open again, so nothing was written. This is a defect of Nexo: "
                              "please report it. ({})".format(exc)) from exc
    changes, expected = {}, {}
    for name, data in ((INPUTS, inputs), (PLAN, plan), (LOG, log)):
        payload = dump_json(data, MAX_FILE_BYTES)
        if payload != ws.raw.get(name):
            changes[ws.rel(name)] = payload
            expected[ws.rel(name)] = ws.states[name]
    agenda_rel = ws.rel(AGENDA)
    agenda_state = file_state(ws.root, agenda_rel)
    note = _agenda_note_state(ws)
    if note is None and changes:
        view = Workspace.__new__(Workspace)
        view.data = {INPUTS: inputs, PLAN: plan, LOG: log}
        text = render_agenda_note(view, today)
        changes[agenda_rel] = text.encode("utf-8")
        expected[agenda_rel] = agenda_state
    if not changes:
        return None, note
    txn = apply_transaction(ws.root, changes, operation, validator=lambda: validate_vault(ws.root), expected=expected, summary=summary,
                            derived=(agenda_rel,))
    return txn, note


def _start(ws, expected, today):
    recover_unfinished(ws.root)
    ws.load()
    if expected is not None and expected != ws.revision():
        raise ConflictError("Your calendar changed since it was read (another window, the agent or an editor); "
                            "reload and try again.")
    return json.loads(json.dumps(ws.inputs)), json.loads(json.dumps(ws.plan)), json.loads(json.dumps(ws.log))


def _clock(today, now):
    """Today and the minutes gone since midnight; a caller that sets the date sets the time too, or plans the whole day."""
    if today is not None:
        return today, now
    current = datetime.now()
    return current.date(), current.hour * 60 + current.minute


def change(op, vault=None, yes=False, expected=None, today=None):
    """One change: inputs (subjects, items, classes, exams, events, availability, exceptions, settings, remove,
    archive), the log (log, study, amend, void) or the active plan (move, lock, unlock, add). Preview without yes."""
    return change_batch([op], vault, yes, expected, today, single=True)


def change_batch(ops, vault=None, yes=False, expected=None, today=None, single=False, now=None):
    """Many changes in order, all or nothing (an imported syllabus, a semester's classes and exams)."""
    if not isinstance(ops, list) or not ops:
        raise ValidationError("Give a non-empty JSON list of changes.")
    if len(ops) > MAX_BATCH:
        raise ValidationError("At most {} changes at once; split the list.".format(MAX_BATCH))
    today, now = _clock(today, now)
    ws = Workspace(vault)
    with vault_lock(ws.root):
        inputs, plan, log = _start(ws, expected, today)
        items, refused = [], 0
        for index, op in enumerate(ops):
            item = {"index": index, "action": op.get("action") if isinstance(op, dict) else None, "warnings": []}
            try:
                _apply(inputs, plan, log, op, today, item)
                item["ok"] = True
            except ValidationError as exc:
                item.update(ok=False, error=str(exc))
                refused += 1
            items.append(item)
        if single:
            result = dict(items[0], vault=str(ws.root), applied=False)
            result.pop("index")
            if not result["ok"]:
                raise ValidationError(result["error"])
        else:
            result = {"ok": not refused, "action": "batch", "changes": items, "count": len(items), "refused": refused,
                      "applied": False, "vault": str(ws.root),
                      "errors": ["change {}: {}".format(i["index"] + 1, i["error"]) for i in items if not i["ok"]],
                      "warnings": ["change {}: {}".format(i["index"] + 1, w) for i in items for w in i["warnings"]]}
            if refused:
                result.update(status="refused", next="Nothing was written. Fix the changes with errors and run the whole "
                                                     "list again.")
                return result
        result["difference"] = _differences(ws, inputs, plan, log)
        summary = records.summary_of(result["difference"])
        reasons = None
        if inputs["settings"]["auto_replan"] and plan["active"] is not None:
            begin = max(today, date.fromisoformat(_active(plan)["from"]))
            proposal = _propose(inputs, plan, log, begin, today, "repair", now)
            if proposal["feasible"] and (proposal["diff"]["moved"] or proposal["diff"]["added"] or proposal["diff"]["removed"]):
                _accept(plan, proposal, today, "automatic revision after a change", inputs, log, False)
                reasons = proposal["changes"]
                result["replanned"] = {"version": plan["active"], "diff": proposal["diff"], "because": reasons}
            elif not proposal["feasible"]:
                result.setdefault("warnings", []).append("Automatic revision skipped: it has conflicts; preview it with "
                                                         "`nexo calendar plan`.")
        if not yes:
            result["status"] = "planned"
            result["next"] = "Review this with the user, then repeat with --yes."
            return result
        result["transaction"], result["agenda"] = _write(ws, inputs, plan, log, today, summary=summary)
        result["applied"], result["status"] = True, "applied"
        result["revision"] = _revision_of(inputs, plan, log)
    return result


# ---------------------------------------------------------------- plans

def _propose(inputs, plan, log, start, today, mode, now=None):
    version = _active(plan)
    logged = set(_latest_records(log))
    previous = version["sessions"] if version else []
    # what was studied today under an earlier version still takes its time
    own = {s["id"] for s in previous}
    previous = previous + [s for sid, (_, s) in _all_sessions(plan).items()
                           if sid in logged and sid not in own and s["date"] >= start.isoformat()]
    if not version:
        mode = "full"  # nothing to repair: the first plan is built from scratch
    history_ids = list(_all_sessions(plan))
    result = scheduler.build(inputs, log, start, previous, history_ids, mode, today, now)
    result["mode"] = mode
    if mode == "repair" and not result["feasible"] and previous:
        full = scheduler.build(inputs, log, start, previous, history_ids, "full", today, now)
        missing = lambda r: sum(c.get("missing_minutes", 0) for c in r["conflicts"] if c["type"] != "suggestion")
        if missing(full) < missing(result):
            full["mode"] = "full"
            full["warnings"].insert(0, "Rebuilt the whole plan: keeping the current sessions would miss more work.")
            result = full
    result["diff"] = scheduler.diff(previous, result["sessions"], start, logged)
    result["changes"] = input_changes(version.get("snapshot") if version else None, _snapshot(inputs))
    for sess in result["sessions"]:
        if (sess.get("moves") or 0) >= 3 and not sess.get("locked"):
            result["warnings"].append("{} has been moved {} times: consider splitting it, changing its estimate or "
                                      "locking a time you will keep.".format(sess["title"], sess["moves"]))
    return result


def _accept(plan, proposal, today, reason, inputs, log, accepted_conflicts):
    version = {"id": len(plan["versions"]) + 1, "created": today.isoformat(), "from": proposal["from"],
               "to": proposal["to"], "mode": proposal["mode"], "reason": reason, "because": proposal["changes"],
               "inputs": _inputs_revision(inputs), "snapshot": _snapshot(inputs), "log": _log_state(log["records"]),
               "conflicts": [c for c in proposal["conflicts"]], "warnings": proposal["warnings"],
               "accepted_conflicts": bool(accepted_conflicts), "diff": {k: (v if isinstance(v, int) else len(v))
                                                                        for k, v in proposal["diff"].items()},
               "sessions": proposal["sessions"], "edits": []}
    # The first plan stays whole. The revisions between it and the active one keep when each session was, but its reasons
    # only once, in the latest version that lists it: with a revision a day, the file would grow without end.
    listed = {s["id"] for s in version["sessions"]}
    for older in plan["versions"][1:]:
        older["sessions"] = [{k: v for k, v in s.items() if k in SESSION_CORE} if s["id"] in listed else s for s in older["sessions"]]
    plan["versions"].append(version)
    plan["active"] = version["id"]
    return version


def plan(vault=None, yes=False, start=None, full=False, reason=None, allow_conflicts=False, expected=None, today=None, now=None):
    """Generate the study plan from `start` (default today) and preview it; with yes, accept it as a new version."""
    today, now = _clock(today, now)
    ws = Workspace(vault)
    with vault_lock(ws.root):
        inputs, plan_data, log = _start(ws, expected, today)
        if not any(s["auto"] and not s["archived"] for s in inputs["subjects"]):
            raise ValidationError("No subject takes part in automatic planning: add one, or set \"auto\": true on a "
                                  "subject.")
        if not any(inputs["availability"].values()) and not inputs["exceptions"]:
            raise ValidationError("No study availability yet: set it first (change action \"availability\").")
        version = _active(plan_data)
        active_from = date.fromisoformat(version["from"]) if version else today
        start = _as_date(start, "from") or max(today, active_from)
        if version is not None and start < active_from:
            raise ValidationError("A revision cannot start before the active version ({}).".format(version["from"]))
        done = _latest_records(log)
        between = [s for _, s in visible_sessions(plan_data, log) if today.isoformat() <= s["date"] < start.isoformat() and s["id"] not in done]
        if between:
            raise ValidationError("{} session{} of the active plan {} between today and {}, and a plan from then on would repeat that work. "
                                  "Revise from today (without --from); to keep a session where it is, lock it; to keep days free, add an "
                                  "exception.".format(len(between), *(("", "is") if len(between) == 1 else ("s", "are")), start.isoformat()))
        proposal = _propose(inputs, plan_data, log, start, today, "full" if full else "repair", now)
        result = {"ok": True, "vault": str(ws.root), "applied": False, "from": proposal["from"], "to": proposal["to"],
                  "mode": proposal["mode"], "feasible": proposal["feasible"], "conflicts": proposal["conflicts"],
                  "warnings": proposal["warnings"], "summary": proposal["summary"], "diff": proposal["diff"],
                  "because": proposal["changes"], "sessions": proposal["sessions"],
                  "subject_names": {s["id"]: s["name"] for s in ws.inputs["subjects"]}, "factors": proposal["factors"],
                  "removed": [{k: s[k] for k in ("id", "subject", "title", "date", "start")} for s in (version or {}).get("sessions", ())
                              if s["id"] in proposal["diff"]["removed"]],
                  "version": (version["id"] + 1) if version else 1, "revision": ws.revision()}
        unchanged = (version is not None and not proposal["diff"]["moved"] and not proposal["diff"]["added"]
                     and not proposal["diff"]["removed"] and not _replan_reasons(ws, today))
        if unchanged:
            result.update(status="unchanged", next="The active plan is already up to date.")
            return result
        if not proposal["feasible"] and not allow_conflicts:
            result.update(ok=yes is False, status="conflicts",
                          next="Some required work does not fit. Discuss the options with the user; accept anyway "
                               "only with --allow-conflicts (the conflicts are kept with the version).")
            if yes:
                return result
        if not yes:
            result.setdefault("status", "planned")
            result.setdefault("next", "Show the user this plan; accept it with --yes (same options).")
            return result
        _accept(plan_data, proposal, today, reason or ("initial plan" if version is None else "revision"), inputs, log,
                allow_conflicts and not proposal["feasible"])
        summary = "plan version {}: {} kept, {} moved, {} new, {} removed".format(
            plan_data["active"], proposal["diff"]["kept"], *(len(proposal["diff"][k]) for k in ("moved", "added", "removed")))
        result["transaction"], result["agenda"] = _write(ws, inputs, plan_data, log, today, summary=summary)
        result.update(applied=True, status="accepted", version=plan_data["active"],
                      revision=_revision_of(inputs, plan_data, log))
    return result


def history(vault=None):
    """Plan versions (without their sessions), with why each was made and what it changed (read-only)."""
    ws = Workspace(vault).load()
    versions = []
    for version in ws.plan["versions"]:
        entry = {k: v for k, v in version.items() if k not in ("sessions", "snapshot", "log")}
        entry["sessions"] = len(version["sessions"])
        entry["minutes"] = sum(s["minutes"] for s in version["sessions"])
        versions.append(entry)
    return {"ok": True, "active": ws.plan["active"], "versions": versions, "records": len(ws.log["records"])}


def explain(session_id, vault=None, today=None):
    """Why a session is where it is, its deadline, item progress, versions that listed it and its log (read-only)."""
    today = today or date.today()
    ws = Workspace(vault).load()
    vid, sess = _session_lookup(ws.plan, session_id)
    listed = [v["id"] for v in ws.plan["versions"] if any(s["id"] == session_id for s in v["sessions"])]
    sessions = {sid: s for sid, (_, s) in _all_sessions(ws.plan).items()}
    progress = scheduler.item_progress(ws.inputs, ws.log, sessions)
    item = next((i for i in ws.inputs["items"] if i["id"] == sess.get("item")), None)
    edits = [e for v in ws.plan["versions"] for e in v.get("edits", []) if e.get("session") == session_id]
    records = [r for r in ws.log["records"] if r.get("session") == session_id]
    return {"ok": True, "session": sess, "version": vid, "listed_in": listed, "why": sess.get("why") or [],
            "item": item, "progress": progress.get(sess.get("item")), "edits": edits, "records": records,
            "status": _status(sess, _latest_records(ws.log).get(session_id), today.isoformat(), set())}


def sources(vault=None):
    """Academic data already in the vault that a calendar can start from (read-only): subjects the degree roadmap
    shows as in progress or planned, and course folders."""
    ws = Workspace(vault, required=False)
    result = {"ok": True, "vault": str(ws.root), "degree": None, "courses": []}
    if ws.config.get("degree"):
        from . import degree
        try:
            info = degree.status(ws.root)
        except Exception as exc:  # the calendar never depends on the degree roadmap
            result["degree"] = {"error": str(exc)}
        else:
            subjects = []
            for sid, item in sorted((info.get("subjects") or {}).items()):
                if item.get("state") == "in-progress" or item.get("planning") == "planned":
                    name = next((s["name"] for s in info["plan"]["subjects"] if s["id"] == sid), sid)
                    subjects.append({"id": sid, "name": name, "state": item.get("state"),
                                     "period": item.get("period")})
            result["degree"] = {"plan": info.get("active_plan"), "subjects": subjects}
    courses_root = "25-Courses"
    root = checked_target(ws.root, courses_root) if not ws.config.get("layout") == "custom" else None
    if root is not None and root.is_dir():
        skip = {(ws.config.get(k) or "").split("/")[-1] for k in ("degree", "calendar")}
        for child in sorted(root.iterdir()):
            if child.is_dir() and not child.is_symlink() and not child.name.startswith(".") and child.name not in skip:
                result["courses"].append("{}/{}".format(courses_root, child.name))
    return result


# ---------------------------------------------------------------- text

def render_agenda_note(ws, today, days=14):
    first, last = today, today + timedelta(days=days - 1)
    items = entries(ws, first, last, today.isoformat())
    version = _active(ws.plan)
    lines = ["# Study agenda", "",
             "Generated by Nexo from this folder's data on {}. Plan version: {}. Edit your plan with your agent or "
             "the calendar, and tell your agent what you studied; this file is rewritten after each change.".format(
                 today.isoformat(), version["id"] if version else "none"), ""]
    exams = [e for e in scheduler.fixed_events(ws.inputs, today, today + timedelta(days=60)) if e["type"] in ("exam", "final")]
    if exams:
        lines += ["## Upcoming exams", ""]
        lines += ["- {} · {} · {}".format(e["date"], e.get("subject_name") or e["subject"], e["title"]) for e in exams]
        lines.append("")
    current = None
    for entry in items:
        if entry["date"] != current:
            if current is not None:
                lines.append("")
            current = entry["date"]
            label = date.fromisoformat(current).strftime("%a")
            lines += ["## {} {}".format(label, current), ""]
        when = entry.get("start") or "--:--"
        if entry.get("end"):
            when += "–" + entry["end"]
        # no checkboxes: ticking one in Obsidian would edit this file, not record the session
        state = entry["type"] if entry["fixed"] else entry.get("status")
        lines.append("- {} · {} · {}{}".format(when, entry.get("subject_name") or entry.get("subject") or "", entry["title"],
                                               "" if state == "planned" else " ({})".format(state)))
    if current is None:
        lines += ["Nothing planned in the next {} days.".format(days)]
    body = "\n".join(lines).rstrip() + "\n"
    return generated_note(body)


def render_status(result):
    if not result.get("set_up"):
        return "Study calendar: not set up. {}".format(result.get("next", ""))
    lines = ["Study calendar ({})".format(result["folder"])]
    plan_info = result.get("plan")
    lines.append("Plan: " + ("version {} from {} ({})".format(plan_info["id"], plan_info["from"], plan_info["reason"])
                             if plan_info else "none yet"))
    for subject in result["subjects"]:
        lines.append("  {} {:<28} {:>3}/{:<3} items  {:>5} min left{}".format(
            "*" if subject["auto"] else "-", subject["name"][:28], subject["done"], subject["items"],
            subject["remaining"], "  (archived)" if subject["archived"] else ""))
    if result["upcoming"]:
        lines.append("Upcoming:")
        for event in result["upcoming"][:8]:
            lines.append("  {}  {:<9} {} · {}".format(event["date"], event["type"], event.get("subject_name") or "",
                                                      event["title"]))
    if result.get("overdue"):
        names = {s["id"]: s["name"] for s in result["subjects"]}
        lines.append("Overdue:")
        lines += ["  {}  {} · {} ({} min left)".format(i["due"], names.get(i["subject"], i["subject"]), i["title"], i["remaining"])
                  for i in result["overdue"][:8]]
    if result.get("unrecorded"):
        lines.append("What happened with:")
        lines += ["  {} {}  {} ({} min, {})".format(s["date"], s["start"], s["title"], s["minutes"],
                                                    "still open" if s["status"] == "in-progress" else "no record")
                  for s in result["unrecorded"][-8:]]
    missing = [c for c in (plan_info or {}).get("conflicts", ()) if c.get("type") != "suggestion"]
    if missing:
        lines.append("Does not fit in this plan{}:".format(" (you accepted it)" if plan_info.get("accepted_conflicts") else ""))
        lines += ["  " + c["message"] for c in missing[:8]]
    lines.append("Today:")
    if not result["today_agenda"]:
        lines.append("  nothing planned")
    for entry in result["today_agenda"]:
        lines.append("  {}-{}  {:<10} {} · {}".format(entry.get("start") or "", entry.get("end") or "",
                                                       entry.get("status") or entry["type"], entry.get("subject_name") or "",
                                                       entry["title"]))
    if result.get("agenda_note"):
        lines.append("Note: " + result["agenda_note"])
    lines += ["Suggestion: " + s["message"] for s in result.get("suggestions", ())]
    if result["replan"]["suggested"]:
        lines.append("Revision suggested: " + "; ".join(result["replan"]["reasons"]))
    if result.get("next"):
        lines.append("Next: " + result["next"])
    return "\n".join(lines)


def render_agenda(result):
    lines, current = [], None
    for entry in result["entries"]:
        if entry["date"] != current:
            current = entry["date"]
            lines.append(date.fromisoformat(current).strftime("%a ") + current)
        lines.append("  {:>5}-{:<5} {:<11} {:<10} {} · {}{}".format(
            entry.get("start") or "", entry.get("end") or "", entry["type"],
            "" if entry["fixed"] else entry.get("status", ""), entry.get("subject_name") or "", entry["title"],
            "" if entry["fixed"] else "  [{}]".format(entry["id"])))
    return "\n".join(lines) if lines else "Nothing in {} .. {}.".format(result["from"], result["to"])


def _render_changes(diff, sessions, names, removed=(), limit=10):
    """The sessions that a revision moves, adds and removes, one per line."""
    def title(sid):
        sess = sessions.get(sid)
        return "{} · {}".format(names.get(sess["subject"], sess["subject"]), sess["title"]) if sess else sid

    changes = ["  moved    {}: {} → {}".format(title(m["id"]), m["from"], m["to"]) if m["from"] != m["to"] else
               "  resized  {}: {} → {} min, {}".format(title(m["id"]), *m["minutes"], m["to"]) for m in diff["moved"]]
    changes += ["  new      {}: {} {}".format(title(sid), sessions[sid]["date"], sessions[sid]["start"]) for sid in diff["added"]]
    changes += ["  removed  {} · {}: {} {}".format(names.get(s["subject"], s["subject"]), s["title"], s["date"], s["start"]) for s in removed]
    more = ["  ... {} more changes (use --json)".format(len(changes) - limit)] if len(changes) > limit else []
    return ["Changes:"] + changes[:limit] + more + ["The whole plan:"] if changes else []


def render_plan(result):
    lines = ["Plan {} from {} to {} ({}): {} sessions, {} min.".format(
        "version {}".format(result["version"]), result["from"], result["to"], result["mode"],
        result["summary"]["sessions"], result["summary"]["minutes"])]
    diff = result["diff"]
    lines.append("Compared with the active plan: {} kept, {} moved, {} new, {} removed.".format(
        diff["kept"], len(diff["moved"]), len(diff["added"]), len(diff["removed"])))
    if result["because"]:
        lines.append("Because: " + "; ".join(result["because"]))
    for conflict in result["conflicts"]:
        lines.append("CONFLICT: " + conflict["message"])
        for option in conflict.get("options", ()):
            lines.append("  - " + option)
    for warning in result["warnings"]:
        lines.append("Note: " + warning)
    current = None
    names = result.get("subject_names") or {}
    if diff["kept"]:
        lines += _render_changes(diff, {s["id"]: s for s in result["sessions"]}, names, result.get("removed", ()))
    for sess in result["sessions"][:60]:
        if sess["date"] != current:
            current = sess["date"]
            lines.append(date.fromisoformat(current).strftime("%a ") + current)
        lines.append("  {}-{}  {:<9} {} · {}".format(sess["start"], sess["end"], sess["type"],
                                                     names.get(sess["subject"], sess["subject"]), sess["title"]))
    if len(result["sessions"]) > 60:
        lines.append("  ... {} more (use --json)".format(len(result["sessions"]) - 60))
    if result.get("agenda"):
        lines.append("Note: " + result["agenda"])
    lines.append("Status: {}. {}".format(result["status"], result.get("next", "")))
    return "\n".join(lines)
