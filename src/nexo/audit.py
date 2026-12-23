"""Read-only vault consistency checks."""

import json
import os
from pathlib import Path

from .config import is_custom
from .errors import ConflictError, ValidationError
from .indexes import INDEX_KINDS, render_index
from .manifest import PRODUCT_OWNERSHIP, digest
from .osfiles import is_link
from .paths import checked_target
from .vault import REQUIRED_FOLDERS, validate_vault

CONFLICT_SUFFIX = ".nexo-new"


def _finding(severity, path, message):
    return {"severity": severity, "path": path, "message": message}


def _pending_transactions(root):
    txns = root / ".nexo" / "transactions"
    if is_link(txns) or not txns.is_dir():
        return []
    pending = []
    for directory in sorted(txns.iterdir()):
        journal = directory / "journal.json"
        if is_link(directory) or is_link(journal) or not journal.is_file():
            continue
        try:
            state = json.loads(journal.read_text(encoding="utf-8")).get("state")
        except (OSError, ValueError, AttributeError):
            state = "unreadable"
        if state not in {"committed", "rolled_back", "reverted"}:
            pending.append((directory.name, state))
    return pending


def _conflict_artifacts(root):
    found = []
    for current, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [name for name in dirs if not name.startswith(".")]
        found.extend(Path(current, name).relative_to(root).as_posix() for name in files if name.endswith(CONFLICT_SUFFIX))
    return sorted(found)


def _data_files(root, config):
    """Findings of the calendar, the projects, the degree and the discovery inbox, each one read by its own code.

    ``user_data`` tells the installer that the vault itself is well: the user has a file to look at."""
    from . import calendar_model, degree, discovery, work_model

    def attempt(relative, read):
        try:
            yield from read() or ()
        except (ValidationError, ConflictError, OSError) as exc:  # one that cannot be read does not hide the rest
            yield dict(_finding("error", relative, str(exc)), user_data=True)

    def read_degree():
        ws = degree.Workspace(root)
        for plan_id in ws.plan_ids():
            relative = ws.rel(degree.PLANS, plan_id + ".json")
            try:
                errors = ws.plan(plan_id)[1]
            except ValidationError as exc:
                errors = [str(exc)]
            if errors:
                yield dict(_finding("error", relative, "; ".join(errors[:5])), user_data=True)
        ws.progress()

    def read_discovery():
        for item in discovery.status(root)["problems"]:  # notes that the user writes: nothing is blocked
            yield _finding("warning", item["path"], item["problem"])

    if config.get("calendar"):
        yield from attempt(config["calendar"], lambda: calendar_model.Workspace(root).load() and ())
    if config.get("degree"):
        yield from attempt(config["degree"], read_degree)
    if config.get("work"):
        ws = work_model.Workspace(root)
        for project in ws.projects():
            yield from attempt("{}/{}".format(config["work"], project), lambda: work_model.Workspace(root).load(project) and ())
    if config.get("discovery"):
        yield from attempt(config["discovery"], read_discovery)


def audit_vault(root):
    """Report errors (state that blocks Nexo operations) and warnings (attention needed)."""
    root = Path(root)
    if not root.is_dir():
        raise ValidationError("Vault directory does not exist: {}".format(root))
    try:
        info = validate_vault(root)
        manifest = info["manifest"]
    except ValidationError as exc:
        return {"ok": False, "findings": [_finding("error", ".nexo", str(exc))]}
    findings = []
    for txn_id, state in _pending_transactions(root):
        findings.append(_finding("error", ".nexo/transactions/" + txn_id, "Unfinished transaction ({}); run `nexo vault recover`.".format(state)))
    for relative, entry in sorted(manifest["files"].items()):
        if entry["ownership"] not in PRODUCT_OWNERSHIP:
            continue
        path = checked_target(root, relative)
        if not path.exists():
            findings.append(_finding("warning", relative, "Product file was deleted; updates will leave it deleted."))
        elif relative.startswith(".obsidian/") and relative.count("/") == 1:
            continue  # Obsidian and the installer write its settings (enabled plugins, theme) all the time
        elif entry["ownership"] == "managed" and digest(path.read_bytes()) != entry["base_sha256"]:
            findings.append(_finding("warning", relative, "Product file has local edits; updates will offer a .nexo-new copy instead of replacing it."))
    findings.extend(_data_files(root, info["config"]))
    custom = is_custom(info["config"])
    for name in () if custom else REQUIRED_FOLDERS:
        try:
            folder = checked_target(root, name)
        except ValidationError as exc:
            findings.append(_finding("error", name, str(exc)))
            continue
        if not folder.is_dir():
            findings.append(_finding("error", name, "Required folder is missing."))
    for kind, relative in () if custom else INDEX_KINDS.items():
        try:
            expected_index = render_index(root, kind)
        except ValidationError as exc:
            findings.append(_finding("error", relative, str(exc)))
            continue
        path = checked_target(root, relative)
        if path.is_file() and path.read_bytes() != expected_index:
            findings.append(_finding("warning", relative, "Generated index is stale; run `nexo vault index`."))
    for artifact in _conflict_artifacts(root):
        findings.append(_finding("warning", artifact, "Unresolved update conflict; merge it, then run `nexo vault resolve`."))
    return {"ok": not any(item["severity"] == "error" for item in findings), "findings": findings}
