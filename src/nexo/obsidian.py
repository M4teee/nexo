"""Install Nexo's Obsidian plugins and CSS snippet into a Nexo-managed vault.

New vaults get the plugins and snippet from the template (``nexo init``), as
managed files that ``nexo vault update`` keeps current. Adopted vaults
(``layout = "custom"``) own all their files, so the assets are copied on
request with ``nexo obsidian install``: one journaled transaction writes every
packaged plugin under ``.obsidian/plugins/*/`` plus ``.obsidian/snippets/nexo.css``
and, unless disabled, enables them in ``.obsidian/community-plugins.json`` and
``.obsidian/appearance.json``. Each plugin's own ``data.json`` and every other
file are left alone.
"""

import hashlib
import json
from pathlib import Path

from .config import is_custom
from .errors import ValidationError
from .osfiles import file_mode, is_link
from .paths import checked_target
from .transaction import apply_transaction, recover_unfinished, vault_lock
from .vault import template_files, validate_vault

PLUGIN_ID = "nexo-navigator"
PLUGINS_PREFIX = ".obsidian/plugins/"
PLUGIN_DIR = "{}{}/".format(PLUGINS_PREFIX, PLUGIN_ID)
COMMUNITY_PLUGINS = ".obsidian/community-plugins.json"
APPEARANCE = ".obsidian/appearance.json"
SNIPPET_ID = "nexo"
SNIPPET_PATH = ".obsidian/snippets/{}.css".format(SNIPPET_ID)
REQUIRED_PLUGIN_FILES = ("main.js", "manifest.json", "styles.css")


def packaged_plugins():
    """Return all packaged plugins as {plugin_id: {vault-relative path: bytes}}, sorted by id."""
    grouped = {}
    for path, data in template_files().items():
        if not path.startswith(PLUGINS_PREFIX):
            continue
        parts = path.split("/")
        if len(parts) != 4 or not parts[2]:
            continue
        grouped.setdefault(parts[2], {})[parts[3]] = data
    if not grouped or PLUGIN_ID not in grouped:
        raise ValidationError("The packaged Obsidian plugins are incomplete; reinstall Nexo.")
    result = {}
    for plugin_id in sorted(grouped):
        files = grouped[plugin_id]
        if sorted(files) != list(REQUIRED_PLUGIN_FILES):
            raise ValidationError(
                "The packaged Obsidian plugin {} is incomplete; reinstall Nexo.".format(plugin_id)
            )
        try:
            manifest = json.loads(files["manifest.json"].decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValidationError(
                "The packaged Obsidian plugin {} has an invalid manifest; reinstall Nexo.".format(plugin_id)
            ) from exc
        if manifest.get("id") != plugin_id or not isinstance(manifest.get("version"), str):
            raise ValidationError(
                "The packaged Obsidian plugin {} has an invalid manifest; reinstall Nexo.".format(plugin_id)
            )
        prefix = "{}{}/".format(PLUGINS_PREFIX, plugin_id)
        result[plugin_id] = {prefix + name: files[name] for name in sorted(files)}
    return result


def plugin_ids():
    """Sorted plugin ids shipped in the vault template."""
    return list(packaged_plugins())


def plugin_files(plugin_id=None):
    """Packaged plugin files as {vault-relative path: bytes} (all plugins, or one by id)."""
    plugins = packaged_plugins()
    if plugin_id is not None:
        if plugin_id not in plugins:
            raise ValidationError("Unknown packaged Obsidian plugin: {}".format(plugin_id))
        return dict(plugins[plugin_id])
    merged = {}
    for files in plugins.values():
        merged.update(files)
    return dict(sorted(merged.items()))


def snippet_files():
    """The packaged CSS snippet as {vault-relative path: bytes}."""
    template = template_files()
    if SNIPPET_PATH not in template:
        raise ValidationError("The packaged Obsidian CSS snippet is missing; reinstall Nexo.")
    return {SNIPPET_PATH: template[SNIPPET_PATH]}


def asset_files():
    """All packaged Obsidian plugins and the CSS snippet as {vault-relative path: bytes}."""
    return dict(sorted({**plugin_files(), **snippet_files()}.items()))


def plugin_version(plugin_id=PLUGIN_ID):
    prefix = "{}{}/".format(PLUGINS_PREFIX, plugin_id)
    return json.loads(plugin_files(plugin_id)[prefix + "manifest.json"].decode("utf-8"))["version"]


def _state(root, relative):
    target = checked_target(root, relative)
    if not target.exists():
        return {"exists": False, "sha256": None, "mode": None}
    if is_link(target) or not target.is_file():
        raise ValidationError("Not a regular file: {}".format(relative))
    return {
        "exists": True,
        "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
        "mode": file_mode(target.stat()),
    }


def _enabled_list(root):
    """Current community-plugins.json as a list of plugin ids (None if absent)."""
    target = checked_target(root, COMMUNITY_PLUGINS)
    if not target.exists():
        return None
    if is_link(target) or not target.is_file():
        raise ValidationError("Not a regular file: {}".format(COMMUNITY_PLUGINS))
    try:
        value = json.loads(target.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValidationError(
            "{} is not valid JSON; fix it or use --no-enable: {}".format(COMMUNITY_PLUGINS, exc)
        ) from exc
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValidationError(
            "{} must be a JSON list of plugin ids; fix it or use --no-enable.".format(COMMUNITY_PLUGINS)
        )
    return value


def _appearance_data(root):
    """Current appearance.json as a JSON object preserving key order (None if absent)."""
    target = checked_target(root, APPEARANCE)
    if not target.exists():
        return None
    if is_link(target) or not target.is_file():
        raise ValidationError("Not a regular file: {}".format(APPEARANCE))
    try:
        value = json.loads(target.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValidationError(
            "{} is not valid JSON; fix it or use --no-enable: {}".format(APPEARANCE, exc)
        ) from exc
    if not isinstance(value, dict):
        raise ValidationError(
            "{} must be a JSON object; fix it or use --no-enable.".format(APPEARANCE)
        )
    if "enabledCssSnippets" in value:
        snippets = value["enabledCssSnippets"]
        if not isinstance(snippets, list) or not all(isinstance(item, str) for item in snippets):
            raise ValidationError(
                "{} field enabledCssSnippets must be a list of strings; fix it or use --no-enable.".format(
                    APPEARANCE
                )
            )
    return value


def install_plugin(vault, enable=True, plugin_ids=None, snippet=True):
    """Copy the packaged plugins (all, or `plugin_ids`) and the CSS snippet into the vault and optionally enable them.

    Idempotent. Plugins that are not selected are neither copied nor enabled; nothing is ever removed.
    """
    root = Path(vault).expanduser().absolute()
    plugins = packaged_plugins()
    if plugin_ids is not None:
        unknown = sorted(set(plugin_ids) - set(plugins))
        if unknown:
            raise ValidationError("Unknown packaged Obsidian plugin: {}".format(", ".join(unknown)))
        plugins = {pid: files for pid, files in plugins.items() if pid in plugin_ids}
    files = {}
    for plugin in plugins.values():
        files.update(plugin)
    if snippet:
        files.update(snippet_files())
    with vault_lock(root):
        recover_unfinished(root)
        info = validate_vault(root)
        changes = {}
        for relative, data in sorted(files.items()):
            target = checked_target(root, relative)
            if is_link(target) or (target.exists() and not target.is_file()):
                raise ValidationError("Not a regular file: {}".format(relative))
            if not target.exists() or target.read_bytes() != data:
                changes[relative] = data
        if enable:
            enabled_before = _enabled_list(root)
            appearance_before = _appearance_data(root)
            existing_plugins = list(enabled_before or [])
            missing_plugins = [pid for pid in plugins if pid not in existing_plugins]
            if missing_plugins:
                changes[COMMUNITY_PLUGINS] = (
                    json.dumps(existing_plugins + missing_plugins, indent=2) + "\n"
                ).encode("utf-8")
            if not snippet:
                pass
            elif appearance_before is None:
                changes[APPEARANCE] = (
                    json.dumps({"enabledCssSnippets": [SNIPPET_ID]}, indent=2) + "\n"
                ).encode("utf-8")
            else:
                snippets = appearance_before.get("enabledCssSnippets")
                if snippets is None:
                    updated_appearance = dict(appearance_before)
                    updated_appearance["enabledCssSnippets"] = [SNIPPET_ID]
                    changes[APPEARANCE] = (
                        json.dumps(updated_appearance, indent=2, ensure_ascii=False) + "\n"
                    ).encode("utf-8")
                elif SNIPPET_ID not in snippets:
                    updated_appearance = dict(appearance_before)
                    updated_appearance["enabledCssSnippets"] = list(snippets) + [SNIPPET_ID]
                    changes[APPEARANCE] = (
                        json.dumps(updated_appearance, indent=2, ensure_ascii=False) + "\n"
                    ).encode("utf-8")
        if not is_custom(info["config"]) and changes and set(changes) <= {COMMUNITY_PLUGINS, APPEARANCE}:
            raise ValidationError(
                "The files are in this vault already, turned off. Turn them on in Obsidian › Settings: "
                "{} in Community plugins, the `nexo` snippet in Appearance.".format(", ".join(plugins))
            )
        if not is_custom(info["config"]) and changes:
            raise ValidationError(
                "This vault uses the standard layout: the Obsidian plugins and snippet are part of its template. "
                "Run `nexo vault update` instead."
            )
        plugins_info = [
            {
                "id": pid,
                "version": plugin_version(pid),
                "path": str(root / ".obsidian" / "plugins" / pid),
            }
            for pid in plugins
        ]
        result = {
            "plugin": PLUGIN_ID,
            "version": plugin_version(PLUGIN_ID),
            "path": str(root / PLUGIN_DIR.rstrip("/")),
            "plugins": plugins_info,
            "snippet": {
                "id": SNIPPET_ID,
                "path": str(root / SNIPPET_PATH),
            },
        }
        if not changes:
            result.update(status="up_to_date", written=[], enabled=enable)
            return result
        expected = {relative: _state(root, relative) for relative in changes}
        transaction = apply_transaction(
            root,
            changes,
            "obsidian",
            validator=lambda: validate_vault(root),
            expected=expected,
        )
    result.update(status="installed", written=sorted(changes), enabled=enable, transaction=transaction)
    return result
