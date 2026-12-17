"""Inbox, Knowledge, and Reference note capture."""

import json
import re
import unicodedata
from datetime import date
from pathlib import Path

from .errors import ValidationError
from .transaction import atomic_write_new, recover_unfinished, vault_lock
from .vault import require_standard_layout

NOTE_FOLDERS = {"inbox": "10-Inbox", "knowledge": "30-Knowledge", "reference": "40-References"}
MAX_SLUG_LENGTH = 100
_WINDOWS_RESERVED = {"con", "prn", "aux", "nul"} | {"com{}".format(i) for i in range(1, 10)} | {"lpt{}".format(i) for i in range(1, 10)}


def slugify(title):
    """Portable file stem: lowercase letters and digits (any script) joined by hyphens."""
    text = unicodedata.normalize("NFKD", title)
    text = "".join(char for char in text if not unicodedata.combining(char))
    slug = re.sub(r"[\W_]+", "-", text.casefold()).strip("-")
    if slug in _WINDOWS_RESERVED:
        slug += "-note"
    if not slug or len(slug) > MAX_SLUG_LENGTH:
        raise ValidationError("Title must produce a non-empty file name of at most {} characters.".format(MAX_SLUG_LENGTH))
    return slug


def single_line(value, label):
    if not isinstance(value, str) or not value.strip() or any(char in value for char in "\r\n\x85\u2028\u2029"):
        raise ValidationError("{} must be a single non-empty line.".format(label))
    return value.strip()


def create_note(root, kind, title, body="", source=None):
    if kind not in NOTE_FOLDERS:
        raise ValidationError("Note kind must be inbox, knowledge, or reference.")
    title = single_line(title, "Title")
    if kind == "reference" and not source:
        raise ValidationError("Reference notes require --source for traceability.")
    if source is not None:
        source = single_line(source, "Source")
    relative = "{}/{}.md".format(NOTE_FOLDERS[kind], slugify(title))
    lines = ["---", "type: {}".format(kind), "created: {}".format(date.today().isoformat()), "title: {}".format(json.dumps(title, ensure_ascii=False))]
    if source:
        lines.append("source: {}".format(json.dumps(source, ensure_ascii=False)))
    content = "\n".join(lines) + "\n---\n\n# {}\n\n{}\n".format(title, body.strip())
    root = Path(root)
    with vault_lock(root):
        recover_unfinished(root)
        require_standard_layout(root, "nexo vault note")
        atomic_write_new(root, relative, content.encode("utf-8"))
    return {"path": relative, "title": title, "kind": kind}
