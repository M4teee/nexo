"""Explicit, forward-only Nexo state schema migrations."""

import json
import re
from pathlib import Path

from .config import load_toml
from .errors import ConflictError, ValidationError
from .manifest import HASH_RE, MANIFEST_PATH, PRODUCT_OWNERSHIP, base_path, digest, encode_manifest
from .osfiles import is_link
from .paths import checked_target
from .transaction import file_state, apply_transaction, recover_unfinished, vault_lock
from .vault import CONFIG_PATH, validate_vault

CURRENT_SCHEMA = 1


def migrate_config_text(text, schema_version):
    if schema_version == CURRENT_SCHEMA:
        return text
    if schema_version != 0:
        raise ConflictError("No migration path from vault config schema {}.".format(schema_version))
    migrated, count = re.subn(r"(?m)^([ \t]*schema_version[ \t]*=[ \t]*)0([ \t]*(?:#[^\r\n]*)?\r?)$", r"\g<1>1\g<2>", text)
    if count != 1:
        raise ValidationError("Legacy config schema marker is missing or ambiguous.")
    return migrated


def migrate_manifest_data(data, root):
    schema = data.get("schema_version")
    if schema == CURRENT_SCHEMA:
        return data
    if schema != 0:
        raise ConflictError("No migration path from manifest schema {}.".format(schema))
    files = data.get("files")
    if not isinstance(files, dict):
        raise ValidationError("Legacy manifest has no file ownership table.")
    migrated = dict(data)
    migrated_files = {}
    for relative, old_record in files.items():
        checked_target(root, relative)
        if not isinstance(old_record, dict):
            raise ValidationError("Legacy manifest entry is not structured: {}".format(relative))
        record = dict(old_record)
        if "ownership" not in record and "type" in record:
            record["ownership"] = record.pop("type")
        if record.get("ownership") not in {"managed", "mixed", "generated", "user"}:
            raise ValidationError("Legacy ownership is unknown for {}.".format(relative))
        if not isinstance(record.get("sha256"), str) or not HASH_RE.match(record["sha256"]):
            raise ValidationError("Legacy file hash is missing for {}.".format(relative))
        if record["ownership"] in PRODUCT_OWNERSHIP:
            expected = record.get("base_sha256")
            base = checked_target(root, base_path(relative))
            if not isinstance(expected, str) or is_link(base) or not base.is_file() or digest(base.read_bytes()) != expected:
                raise ValidationError("Cannot safely migrate missing or mismatched base version for {}.".format(relative))
        migrated_files[relative] = record
    migrated["schema_version"] = CURRENT_SCHEMA
    migrated["files"] = migrated_files
    return migrated


def plan_migration(root):
    root = Path(root)
    config_path = checked_target(root, CONFIG_PATH, allow_missing=False)
    manifest_path = checked_target(root, MANIFEST_PATH, allow_missing=False)
    config = load_toml(config_path)
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValidationError("Could not read manifest for migration: {}".format(exc)) from exc
    if not isinstance(manifest, dict):
        raise ValidationError("Manifest must be a JSON object.")
    config_schema, manifest_schema = config.get("schema_version"), manifest.get("schema_version")
    if config_schema != manifest_schema:
        raise ConflictError("Config and manifest schema versions differ; automatic migration is unsafe.")
    if config_schema == CURRENT_SCHEMA:
        validate_vault(root)
        return {"from_schema": CURRENT_SCHEMA, "to_schema": CURRENT_SCHEMA, "actions": [], "status": "current"}
    if type(config_schema) is not int or not isinstance(config.get("product_version"), str) or config.get("product_version") != manifest.get("product_version"):
        raise ValidationError("Legacy config and manifest versions are invalid or inconsistent.")
    new_config = migrate_config_text(config_path.read_text(encoding="utf-8"), config_schema)
    new_manifest = migrate_manifest_data(manifest, root)
    expected = {CONFIG_PATH: file_state(root, CONFIG_PATH), MANIFEST_PATH: file_state(root, MANIFEST_PATH)}
    return {"from_schema": config_schema, "to_schema": CURRENT_SCHEMA, "actions": ["rename legacy ownership fields", "upgrade config and manifest schema markers"], "_changes": {CONFIG_PATH: new_config.encode("utf-8"), MANIFEST_PATH: encode_manifest(new_manifest)}, "_expected": expected}


def migrate_vault(root, apply=False):
    root = Path(root)
    plan = plan_migration(root)
    public = {key: value for key, value in plan.items() if not key.startswith("_")}
    if not apply or not plan.get("_changes"):
        return {"dry_run": not apply, **public}
    with vault_lock(root):
        recover_unfinished(root)
        plan = plan_migration(root)
        changes = plan.get("_changes", {})
        if changes:
            transaction = apply_transaction(root, changes, "schema-migration", validator=lambda: validate_vault(root), expected=plan.get("_expected"))
        else:
            transaction = None
    return {"dry_run": False, **{key: value for key, value in plan.items() if not key.startswith("_")}, "transaction": transaction}
