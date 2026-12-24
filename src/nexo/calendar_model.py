"""The records of a study calendar: the format of its three files, their validation, and how they are read."""

import hashlib
import json
import re
from datetime import date

from . import records, study_load, study_time, timetable
from .errors import ConflictError, ValidationError
from .extensions import resolve_vault
from .paths import checked_target, safe_relative
from .records import dump_json, find_cycle, read_json
from .transaction import file_state, naming_the_previous_version
from .vault import validate_vault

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
SESSION_TYPES = study_load.ITEM_KINDS + ("review", "exam-prep")
SESSION_CORE = ("id", "item", "subject", "type", "title", "date", "start", "end", "minutes", "exam", "locked", "catch_up")
INPUT_ACTIONS = ("settings", "availability", "exception", "subject", "item", "class", "exam", "event", "remove", "archive")
LOG_ACTIONS = ("log", "study", "amend", "void", "pomodoro")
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
                if study_time.to_minutes(a) >= study_time.to_minutes(b):
                    self.fail("{}[{}]".format(label, n), "ends before it starts")
                else:
                    out.append([a, b])
        out.sort()
        for prev, cur in zip(out, out[1:]):
            if study_time.to_minutes(cur[0]) < study_time.to_minutes(prev[1]):
                self.fail(label, "windows {}-{} and {}-{} overlap".format(prev[0], prev[1], cur[0], cur[1]))
        return out

    def days_list(self, value, label):
        if value is None:
            return None
        if not isinstance(value, list) or not all(v in study_time.DAYS for v in value):
            self.fail(label, "must be a list of mon, tue, wed, thu, fri, sat, sun")
            return None
        return [d for d in study_time.DAYS if d in value]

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
    check.unknown(raw, (*study_time.DEFAULT_SETTINGS, "pomodoro"), "settings")
    out = json.loads(json.dumps(study_time.DEFAULT_SETTINGS))
    for key, (low, high) in SETTING_RULES.items():
        if key in raw:
            value = check.integer(raw[key], "settings." + key, low, high, nullable=False)
            if value is not None:
                out[key] = value
    if "max_daily_minutes" in raw:
        value = raw["max_daily_minutes"]
        if isinstance(value, dict):
            check.unknown(value, study_time.DAYS, "settings.max_daily_minutes")
            limits = {}
            for day in study_time.DAYS:
                if day in value:
                    limits[day] = check.integer(value[day], "settings.max_daily_minutes." + day, 0, 1440, False) or 0
                else:
                    limits[day] = study_time.DEFAULT_SETTINGS["max_daily_minutes"]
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
        if type(raw["review"]) is not str or raw["review"] not in timetable.REVIEW_POLICIES:
            check.fail("settings.review", "must be one of " + ", ".join(timetable.REVIEW_POLICIES))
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
            check.unknown(given, study_load.ITEM_KINDS, "settings.default_minutes")
            for kind in study_load.ITEM_KINDS:
                if kind in given:
                    value = check.integer(given[kind], "settings.default_minutes." + kind, 5, 10000, False)
                    if value is not None:
                        out["default_minutes"][kind] = value
    if raw.get("pomodoro"):
        out["pomodoro"] = _pomodoro(raw["pomodoro"], check)
    if not out["min_session_minutes"] <= out["session_minutes"] <= out["max_session_minutes"]:
        check.fail("settings", "min_session_minutes <= session_minutes <= max_session_minutes is required")
    if out["min_session_minutes"] > out["max_consecutive_minutes"]:
        check.fail("settings", "min_session_minutes must not exceed max_consecutive_minutes")
    return out


def _pomodoro(raw, check):
    """The timer's settings that the user chose."""
    if not isinstance(raw, dict):
        check.fail("settings.pomodoro", "must be an object")
        return {}
    check.unknown(raw, study_time.POMODORO, "settings.pomodoro")
    out = {}
    for key, (low, high) in {"focus": (1, 180), "short_break": (0, 60), "long_break": (0, 120), "rounds": (1, 12)}.items():
        if key in raw:
            out[key] = check.integer(raw[key], "settings.pomodoro." + key, low, high, nullable=False)
    for key in ("auto", "sound"):
        if key in raw:
            out[key] = check.flag(raw[key], "settings.pomodoro." + key, study_time.POMODORO[key])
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
    if kind not in study_load.ITEM_KINDS:
        check.fail(label + ".kind", "must be one of " + ", ".join(study_load.ITEM_KINDS))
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
    if raw.get("day") not in study_time.DAYS:
        check.fail(label + ".day", "must be one of " + ", ".join(study_time.DAYS))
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
    return {"schema": SCHEMA, "settings": json.loads(json.dumps(study_time.DEFAULT_SETTINGS)),
            "availability": {d: [] for d in study_time.DAYS}, "exceptions": [], "subjects": [], "items": [],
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
    check.unknown(availability, study_time.DAYS, "availability")
    for day in study_time.DAYS:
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
    timed = raw.get("pomodoros", [])
    if not isinstance(timed, list) or not all(isinstance(p, dict) and type(p.get("id")) is str and type(p.get("minutes")) is int
                                              and type(p.get("date")) is str and type(p.get("complete")) is bool for p in timed):
        raise ValidationError("Log.json has a malformed pomodoro.")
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


def revision_of(inputs, plan, log):
    digest = hashlib.sha256()
    for data in (inputs, plan, log):
        digest.update(hashlib.sha256(dump_json(data)).digest())
    return digest.hexdigest()[:16]


def planning_settings(inputs):
    """The settings that a plan depends on: how the timer runs is not one of them."""
    return {k: v for k, v in inputs["settings"].items() if k != "pomodoro"}


def inputs_revision(inputs):
    return hashlib.sha256(dump_json(dict(inputs, settings=planning_settings(inputs)))).hexdigest()[:16]


def active_version(plan):
    if plan["active"] is None:
        return None
    return plan["versions"][plan["active"] - 1]


# ---------------------------------------------------------------- sessions and records

def all_sessions(plan):
    """session id -> (version id, session) for the latest version that lists it."""
    out = {}
    for version in plan["versions"]:
        for sess in version["sessions"]:
            out[sess["id"]] = (version["id"], sess)
    return out


def latest_records(log):
    out = {}
    for rec in log["records"]:
        if rec.get("session") and not rec.get("voided"):
            out[rec["session"]] = rec
    return out


def as_date(value, label):
    if value is None or isinstance(value, date):
        return value
    check = _Check()
    text = check.day(value, label)
    if check.errors:
        raise ValidationError("; ".join(check.errors))
    return date.fromisoformat(text)


def session_lookup(plan, session_id):
    found = all_sessions(plan).get(session_id)
    if found is None:
        raise ValidationError("No session {!r} in any plan version.".format(session_id))
    return found
