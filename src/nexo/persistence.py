"""Task wrap-ups (in a vault) and project decision records (in a repository)."""

from datetime import datetime, timezone
from pathlib import Path

from .errors import ValidationError
from .notes import single_line, slugify
from .projects import discover_project
from .transaction import atomic_write_new, recover_unfinished, vault_lock
from .vault import validate_vault

WRAPUP_LIST_FIELDS = ("completed", "files", "tests", "results", "decisions", "open_issues", "risks", "lessons", "integration_updates")
WRAPUP_REQUIRED = ("task", "objective", "completed", "tests", "results", "decisions", "open_issues", "risks", "lessons", "next_action", "integration_updates")
WRAPUP_FOLDER = "90-Archive/Task Wrap-ups"


def _flat(text):
    return " ".join(str(text).split())


def _bullets(items):
    items = [_flat(item) for item in items or [] if _flat(item)]
    return "\n".join("- " + item for item in items) if items else "- None recorded."


def write_wrapup(vault, fields):
    missing = [key for key in WRAPUP_REQUIRED if not fields.get(key)]
    if missing:
        raise ValidationError("Wrap-up requires: {}".format(", ".join(missing)))
    task = single_line(fields["task"], "Task")
    now = datetime.now(timezone.utc)
    relative = "{}/{}-{}.md".format(WRAPUP_FOLDER, now.strftime("%Y%m%dT%H%M%SZ"), slugify(task))
    sections = ["# Task wrap-up: {}".format(task), "", "- Date: {}".format(now.date().isoformat()), "- Objective: {}".format(_flat(fields["objective"]))]
    headings = (("completed", "Work completed"), ("files", "Files modified"), ("tests", "Tests performed"), ("results", "Results"), ("decisions", "Decisions made"), ("open_issues", "Open issues"), ("risks", "Risks"), ("lessons", "Lessons worth retaining"))
    for key, heading in headings:
        sections.extend(["", "## " + heading, _bullets(fields.get(key))])
    sections.extend(["", "## Recommended next action", _flat(fields["next_action"]), "", "## Required integration updates", _bullets(fields["integration_updates"]), ""])
    root = Path(vault)
    with vault_lock(root):
        recover_unfinished(root)
        validate_vault(root)
        atomic_write_new(root, relative, "\n".join(sections).encode("utf-8"))
    return {"path": relative}


def record_decision(start, title, context, decision):
    """Add ``docs/decisions/<date>-<slug>.md`` to the active checkout; never overwrites."""
    title = single_line(title, "Decision title")
    if not str(context).strip() or not str(decision).strip():
        raise ValidationError("Decision requires context and decision text.")
    info = discover_project(start)
    date_text = datetime.now(timezone.utc).date().isoformat()
    relative = "docs/decisions/{}-{}.md".format(date_text, slugify(title))
    body = "# {}\n\n- Date: {}\n- Context: {}\n- Decision: {}\n".format(title, date_text, _flat(context), _flat(decision))
    atomic_write_new(info["active_root"], relative, body.encode("utf-8"))
    return {"path": relative, "active_root": str(info["active_root"])}
