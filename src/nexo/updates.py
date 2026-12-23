"""Read-only update planning, conflict-preserving application, and resolution.

Every product-owned file has a base version in ``.nexo/base/``: the product
bytes it was last synchronized with. An update compares the vault file, its
base, and the new template:

* unchanged managed files are replaced;
* mixed files get only their Nexo-managed block replaced;
* generated indexes are rebuilt;
* locally edited files are kept and the new version is written beside them
  as ``<name>.nexo-new``; ``nexo vault resolve`` records the decision;
* files the user deleted stay deleted;
* Obsidian's own settings are written once, when the vault is created: which plugins are on is the user's choice;
* files removed from the product are released to the user, never deleted.
"""

import re
from pathlib import Path

from . import __version__
from .config import is_custom
from .errors import ConflictError, ValidationError
from .manifest import MANIFEST_PATH, PRODUCT_OWNERSHIP, base_path, digest, encode_manifest
from .paths import checked_target, safe_relative
from .transaction import file_state, apply_transaction, list_committed, recover_unfinished, rollback_committed, vault_lock
from .vault import CONFIG_PATH, config_bytes, ownership_for, template_files, validate_vault

CONFLICT_SUFFIX = ".nexo-new"
OBSIDIAN_SETTINGS = (".obsidian/community-plugins.json", ".obsidian/appearance.json")
_VERSION_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)")
_BEGIN = "<!-- nexo:begin managed -->"
_END = "<!-- nexo:end managed -->"


def version_key(value):
    match = _VERSION_RE.match(value) if isinstance(value, str) else None
    if match is None:
        raise ValidationError("Invalid product version: {!r}".format(value))
    return tuple(int(part) for part in match.groups())


def _block(data):
    """Return (text, start, end) of the single managed block, or None."""
    try:
        text = data.decode("utf-8")
    except UnicodeError:
        return None
    if text.count(_BEGIN) != 1 or text.count(_END) != 1:
        return None
    start = text.index(_BEGIN)
    end = text.index(_END) + len(_END)
    if end < start:
        return None
    return text, start, end


def merge_mixed(current, old_base, new_base):
    """Replace the managed block when the local copy still matches the old base."""
    local, old, new = _block(current), _block(old_base), _block(new_base)
    if local is None or old is None or new is None:
        return None
    if local[0][local[1]:local[2]] != old[0][old[1]:old[2]]:
        return None
    return (local[0][:local[1]] + new[0][new[1]:new[2]] + local[0][local[2]:]).encode("utf-8")


def _read(root, relative):
    path = checked_target(root, relative)
    return path.read_bytes() if path.is_file() else None


def _render_generated(root, relative):
    from .indexes import INDEX_KINDS, render_index

    kind = {path: name for name, path in INDEX_KINDS.items()}[relative]
    return render_index(root, kind)


def _plan(root, template):
    info = validate_vault(root)
    manifest = info["manifest"]
    current_version = manifest["product_version"]
    if version_key(current_version) > version_key(__version__):
        raise ConflictError("Vault was created by Nexo {}; this is {}. Downgrades are not supported.".format(current_version, __version__))
    version_changed = current_version != __version__
    entries = manifest["files"]
    actions, conflicts = [], []
    if is_custom(info["config"]):
        # A custom-layout vault owns its structure: only the version moves.
        template = {}
    for relative, upstream in template.items():
        record = entries.get(relative)
        current = _read(root, relative)
        if relative in OBSIDIAN_SETTINGS and current is not None:
            if record is None or digest(upstream) != record["base_sha256"]:
                actions.append({"path": relative, "action": "keep_settings"})
            continue
        if record is None or record["ownership"] not in PRODUCT_OWNERSHIP:
            if current is None and not checked_target(root, relative).exists():
                actions.append({"path": relative, "action": "add"})
            else:
                conflicts.append({"path": relative, "reason": "path_exists_but_not_managed"})
            continue
        old_base = _read(root, base_path(relative))
        ownership = record["ownership"]
        if current is None:
            if digest(upstream) != record["base_sha256"]:
                actions.append({"path": relative, "action": "keep_deleted"})
            continue
        if ownership == "generated":
            if version_changed or digest(upstream) != record["base_sha256"]:
                actions.append({"path": relative, "action": "regenerate"})
            continue
        if digest(upstream) == record["base_sha256"]:
            continue
        if ownership == "mixed":
            if merge_mixed(current, old_base, upstream) is not None:
                actions.append({"path": relative, "action": "merge_managed_block"})
            else:
                conflicts.append({"path": relative, "reason": "managed_block_modified_or_missing"})
        elif digest(current) == record["base_sha256"]:
            actions.append({"path": relative, "action": "replace"})
        else:
            conflicts.append({"path": relative, "reason": "local_edits"})
    for relative, record in sorted(entries.items()):
        if record["ownership"] in PRODUCT_OWNERSHIP and relative not in template:
            actions.append({"path": relative, "action": "release"})
    for conflict in conflicts:
        conflict["artifact"] = conflict["path"] + CONFLICT_SUFFIX
    return manifest, version_changed, actions, conflicts


def _snapshot(root, template):
    """File states taken before planning reads any file.

    The transaction refuses to write a path whose state differs from this
    snapshot, so an edit made while the plan is computed becomes a conflict
    instead of being overwritten.
    """
    entries = validate_vault(root)["manifest"]["files"]
    paths = {CONFIG_PATH, MANIFEST_PATH}
    for relative in set(template) | set(entries):
        paths.update((relative, base_path(relative), relative + CONFLICT_SUFFIX))
    return {path: file_state(root, path) for path in paths}


def plan_update(root):
    root = Path(root)
    manifest, version_changed, actions, conflicts = _plan(root, template_files())
    return _report(manifest["product_version"], version_changed, actions, conflicts)


def _report(current_version, version_changed, actions, conflicts, transaction=None, dry_run=True):
    return {
        "ok": not conflicts,
        "dry_run": dry_run,
        "current_version": current_version,
        "target_version": __version__,
        "version_changed": version_changed,
        "actions": actions,
        "conflicts": conflicts,
        "transaction": transaction,
    }


def apply_update(root, dry_run=False):
    root = Path(root)
    if dry_run:
        return plan_update(root)
    with vault_lock(root):
        recover_unfinished(root)
        template = template_files()
        snapshot = _snapshot(root, template)
        manifest, version_changed, actions, conflicts = _plan(root, template)
        previous_version = manifest["product_version"]
        files = manifest["files"]
        changes = {}
        for item in actions:
            relative, action = item["path"], item["action"]
            if action == "release":
                del files[relative]
                changes[base_path(relative)] = None
                continue
            upstream = template[relative]
            if action == "add":
                changes[relative] = upstream
            elif action == "replace":
                changes[relative] = upstream
            elif action == "merge_managed_block":
                changes[relative] = merge_mixed(_read(root, relative), _read(root, base_path(relative)), upstream)
            elif action == "regenerate":
                changes[relative] = _render_generated(root, relative)
            current = changes.get(relative, _read(root, relative))
            files[relative] = {"ownership": (files.get(relative) or {}).get("ownership", ownership_for(relative)), "sha256": digest(current if current is not None else upstream), "base_sha256": digest(upstream)}
            changes[base_path(relative)] = upstream
        for conflict in conflicts:
            artifact = conflict["artifact"]
            existing = _read(root, artifact)
            upstream = template[conflict["path"]]
            if existing is None and not checked_target(root, artifact).exists():
                changes[artifact] = upstream
            elif existing != upstream:
                conflict["artifact_stale"] = True
        if version_changed:
            manifest["product_version"] = __version__
            changes[CONFIG_PATH] = config_bytes(validate_vault(root)["config"])
        transaction = None
        if changes:
            changes[MANIFEST_PATH] = encode_manifest(manifest)
            expected = {relative: snapshot.get(relative) or file_state(root, relative) for relative in changes}
            transaction = apply_transaction(root, changes, "update", validator=lambda: validate_vault(root), expected=expected)
    return _report(previous_version, version_changed, actions, conflicts, transaction, dry_run=False)


def resolve_conflict(root, relative, take_upstream=False):
    """Record that a conflicted file was reviewed.

    By default the local file is kept as the resolution; with
    ``take_upstream`` the product version replaces it. The ``.nexo-new``
    artifact is removed only when it still holds the unmodified product bytes.
    """
    root = Path(root)
    relative = safe_relative(relative).as_posix()
    with vault_lock(root):
        recover_unfinished(root)
        template = template_files()
        snapshot = _snapshot(root, template)
        manifest, _, _, conflicts = _plan(root, template)
        if relative not in {item["path"] for item in conflicts}:
            raise ValidationError("No pending update conflict for {}.".format(relative))
        upstream = template[relative]
        changes = {base_path(relative): upstream}
        if take_upstream:
            changes[relative] = upstream
        current = changes.get(relative, _read(root, relative))
        manifest["files"][relative] = {"ownership": ownership_for(relative), "sha256": digest(current if current is not None else upstream), "base_sha256": digest(upstream)}
        artifact = relative + CONFLICT_SUFFIX
        removed_artifact = _read(root, artifact) == upstream
        if removed_artifact:
            changes[artifact] = None
        changes[MANIFEST_PATH] = encode_manifest(manifest)
        expected = {path: snapshot.get(path) or file_state(root, path) for path in changes}
        transaction = apply_transaction(root, changes, "resolve", validator=lambda: validate_vault(root), expected=expected)
    return {"path": relative, "resolution": "upstream" if take_upstream else "local", "artifact_removed": removed_artifact, "transaction": transaction}


UNDOABLE = ("update", "resolve", "calendar", "degree", "work", "discovery", "index")


def rollback_change(root, transaction_id=None):
    """Undo a change whose files are as it left them; without an id, list (read-only) what can be undone."""
    if transaction_id is None:
        return {"changes": list_committed(root, UNDOABLE)}
    return rollback_committed(root, transaction_id, validator=lambda: validate_vault(root), allowed_operations=UNDOABLE)
