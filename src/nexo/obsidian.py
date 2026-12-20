"""Install the Nexo Navigator Obsidian plugin into a Nexo-managed vault.

New vaults get the plugin from the template (``nexo init``), as managed files that ``nexo vault update`` keeps
current. Adopted vaults (``layout = "custom"``) own all their files, so the plugin is copied on request with
``nexo obsidian install``: one journaled transaction writes the three plugin files and, unless disabled, adds the
plugin to ``.obsidian/community-plugins.json``. The plugin's own ``data.json`` and every other file are left alone.
"""

import hashlib
import json
import stat
from pathlib import Path

from .config import is_custom
from .errors import ValidationError
from .paths import checked_target
from .transaction import apply_transaction, recover_unfinished, vault_lock
from .vault import template_files, validate_vault

PLUGIN_ID = "nexo-navigator"
PLUGIN_DIR = ".obsidian/plugins/{}/".format(PLUGIN_ID)
COMMUNITY_PLUGINS = ".obsidian/community-plugins.json"


def plugin_files():
    """The packaged plugin as {vault-relative path: bytes}."""
    files = {path: data for path, data in template_files().items() if path.startswith(PLUGIN_DIR)}
    if sorted(path[len(PLUGIN_DIR):] for path in files) != ["main.js", "manifest.json", "styles.css"]:
        raise ValidationError("The packaged Obsidian plugin is incomplete; reinstall Nexo.")
    return files


def plugin_version():
    return json.loads(plugin_files()[PLUGIN_DIR + "manifest.json"].decode("utf-8"))["version"]


def _state(root, relative):
    target = checked_target(root, relative)
    if not target.exists():
        return {"exists": False, "sha256": None, "mode": None}
    if target.is_symlink() or not target.is_file():
        raise ValidationError("Not a regular file: {}".format(relative))
    return {"exists": True, "sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "mode": stat.S_IMODE(target.stat().st_mode)}


def _enabled_list(root):
    """Current community-plugins.json as a list of plugin ids ([] if absent)."""
    target = checked_target(root, COMMUNITY_PLUGINS)
    if not target.exists():
        return None
    if target.is_symlink() or not target.is_file():
        raise ValidationError("Not a regular file: {}".format(COMMUNITY_PLUGINS))
    try:
        value = json.loads(target.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValidationError("{} is not valid JSON; fix it or use --no-enable: {}".format(COMMUNITY_PLUGINS, exc)) from exc
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValidationError("{} must be a JSON list of plugin ids; fix it or use --no-enable.".format(COMMUNITY_PLUGINS))
    return value


def install_plugin(vault, enable=True):
    """Copy the plugin into the vault and, with ``enable``, list it in community-plugins.json. Idempotent."""
    root = Path(vault).expanduser().absolute()
    files = plugin_files()
    with vault_lock(root):
        recover_unfinished(root)
        info = validate_vault(root)
        changes = {}
        for relative, data in files.items():
            target = checked_target(root, relative)
            if target.is_symlink() or (target.exists() and not target.is_file()):
                raise ValidationError("Not a regular file: {}".format(relative))
            if not target.exists() or target.read_bytes() != data:
                changes[relative] = data
        enabled_before = _enabled_list(root) if enable else None
        if enable and PLUGIN_ID not in (enabled_before or []):
            changes[COMMUNITY_PLUGINS] = (json.dumps((enabled_before or []) + [PLUGIN_ID], indent=2) + "\n").encode("utf-8")
        if not is_custom(info["config"]) and changes:
            raise ValidationError("This vault uses the standard layout: the plugin is part of its template. Run `nexo vault update` instead.")
        result = {"plugin": PLUGIN_ID, "version": plugin_version(), "path": str(root / PLUGIN_DIR.rstrip("/"))}
        if not changes:
            result.update(status="up_to_date", written=[], enabled=enable)
            return result
        expected = {relative: _state(root, relative) for relative in changes}
        transaction = apply_transaction(root, changes, "obsidian", validator=lambda: validate_vault(root), expected=expected)
    result.update(status="installed", written=sorted(changes), enabled=enable, transaction=transaction)
    return result
