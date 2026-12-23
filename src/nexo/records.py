"""Shared helpers for the JSON records and generated notes that the degree, calendar and project folders keep."""

import hashlib
import json
import re

from .errors import ValidationError
from .osfiles import is_link

_MARKER = re.compile(r"^<!-- nexo:generated sha256=([0-9a-f]{64}) -->$", re.M)


def _no_constant(name):
    raise ValueError("{} is not a JSON number".format(name))


def parse_json(text):
    """JSON as the standard defines it: Python's NaN and Infinity extensions are rejected (ValueError)."""
    return json.loads(text, parse_constant=_no_constant)


def read_json(path, relative, limit):
    """(value, bytes) of a regular UTF-8 JSON file of at most ``limit`` bytes."""
    if is_link(path) or not path.is_file():
        raise ValidationError("Not a regular file: {}".format(relative))
    data = path.read_bytes()
    if len(data) > limit:
        raise ValidationError("File too large ({} bytes): {}".format(len(data), relative))
    try:
        return parse_json(data.decode("utf-8")), data
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise ValidationError("{} is not valid UTF-8 JSON: {}".format(relative, exc)) from exc


def dump_json(data, limit=None):
    """The bytes of a data file. ``limit`` is the size at which ``read_json`` would refuse it: it is not written either."""
    payload = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if limit is not None and len(payload) > limit:
        raise ValidationError("This change would make a data file of {:.0f} MB, over the limit of {:.0f} MB; nothing was "
                              "written.".format(len(payload) / 1048576, limit / 1048576))
    return payload


def _shown(value, limit=100, skip=()):
    if value in (None, "", [], {}):
        return "nothing"
    if isinstance(value, dict):
        return ", ".join("{} {}".format(k, _shown(v, limit, skip)) for k, v in value.items() if k not in skip and v not in (None, "", [], {}))
    if isinstance(value, list):  # commands, criteria, hours: whole, because the end of a command can change what it does
        return ", ".join(_shown(v, None, skip) for v in value)
    text = " ".join((json.dumps(value) if isinstance(value, bool) else str(value)).split())
    return text if limit is None or len(text) <= limit else "{}… ({} characters)".format(text[:limit - 20], len(text))


def differences(before, after, name="", skip=("schema", "counters", "created", "updated", "history", "status_history")):
    """What a change does to a data file, a line for each difference, for whoever has to approve or undo it.

    Lists whose entries have an id are compared entry by entry: "exams net-mid date: 2027-01-01 → 2026-12-30". Every
    difference has its line, whatever their number: only a long text is cut. What is left out is not approved."""
    def entries(value):
        return {str(e["id"]): e for e in value} if isinstance(value, list) and all(isinstance(e, dict) and "id" in e for e in value) else None

    def walk(old, new, label):
        if old == new or (old in (None, "", [], {}) and new in (None, "", [], {})):
            return
        # what was not there is compared as empty, so that each thing in it gets its line
        old, new = (type(other)() if value is None and isinstance(other, (dict, list)) else value for value, other in ((old, new), (new, old)))
        mine, theirs = (entries(old), entries(new)) if old or new else (None, None)
        if mine is not None and theirs is not None:
            for key in [*mine, *(k for k in theirs if k not in mine)]:
                if key not in theirs:
                    yield "- {} {}: {}".format(label, key, _shown(mine[key].get("title") or mine[key].get("name") or ""))
                elif key not in mine:
                    yield "+ {} {}: {}".format(label, key, _shown({k: v for k, v in theirs[key].items() if k != "id"}, 300, skip))
                else:
                    yield from walk(mine[key], theirs[key], label + " " + key)
        elif isinstance(old, dict) and isinstance(new, dict):
            for key in [*old, *(k for k in new if k not in old)]:
                if key not in skip:
                    yield from walk(old.get(key), new.get(key), (label + " " + key).strip())
        else:
            yield "{}: {} → {}".format(label, _shown(old, skip=skip), _shown(new, skip=skip))
    return list(walk(before, after, name))


def summary_of(lines):
    """One line that says which change it was, kept with its transaction."""
    return "; ".join(line if len(line) <= 200 else line[:199] + "…" for line in lines[:2]) + ("; and {} more".format(len(lines) - 2) if len(lines) > 2 else "")


def generated_note(body, head=""):
    """A note Nexo rewrites: ``head`` (frontmatter), a marker with the hash of ``body``, and ``body``."""
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    return "{}<!-- nexo:generated sha256={} -->\n{}".format(head, digest, body)


def note_untouched(path, head=""):
    """Whether a generated note is exactly as Nexo wrote it, so it may be rewritten without losing anyone's text.

    ``head`` is the regular expression of what Nexo writes above the marker: anything else there (properties added
    in Obsidian, a paragraph) is the user's."""
    try:
        text = path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    match = _MARKER.search(text)
    if not match or not re.fullmatch(head, text[:match.start()]):
        return False
    body = text[match.end():]
    # Notes written before 0.2 hashed the line break after the marker in the degree report.
    return match.group(1) in (hashlib.sha256(part.encode("utf-8")).hexdigest() for part in (body[1:], body))


class Check:
    """Collects every problem of one change, each with the field that caused it, to report them together."""

    def __init__(self):
        self.errors = []

    def fail(self, label, message):
        self.errors.append("{}: {}".format(label, message))

    def done(self):
        if self.errors:
            raise ValidationError("; ".join(self.errors[:12]))

    def flag(self, value, label, default=False):
        if value is None:
            return default
        if type(value) is not bool:
            self.fail(label, "must be true or false")
            return default
        return value


def check_references(op, names):
    """The fields of a change that name something (an id, a kind) are text; anything else would fail in a lookup."""
    for name in names:
        if op.get(name) is not None and not isinstance(op[name], str):
            raise ValidationError("{}: must be text, not {!r:.60}".format(name, op[name]))


def find_cycle(graph):
    """A cycle of ``graph`` (node -> the nodes it depends on) as a list that starts and ends with the same node, or
    None. Iterative: a long chain is not an error."""
    done = set()
    for start in sorted(graph):
        if start in done:
            continue
        path, position = [start], {start: 0}
        stack = [iter(graph[start])]
        while stack:
            nxt = next(stack[-1], None)
            if nxt is None:
                stack.pop()
                node = path.pop()
                del position[node]
                done.add(node)
            elif nxt in position:
                return path[position[nxt]:] + [nxt]
            elif nxt in graph and nxt not in done:
                position[nxt] = len(path)
                path.append(nxt)
                stack.append(iter(graph[nxt]))
    return None
