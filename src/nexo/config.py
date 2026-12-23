"""Vault and project TOML configuration with explicit schema checks."""

import tomllib
from pathlib import Path

from .errors import ValidationError
from .osfiles import is_link
from .paths import safe_relative

# "standard" vaults follow the packaged template; "custom" vaults keep the
# user's own folder structure and only use Nexo state, audit, and extensions.
LAYOUTS = ("standard", "custom")
# Folders of optional features, recorded in .nexo/config.toml: discovery inbox, degree roadmap, study calendar,
# project workspace.
FOLDER_KEYS = ("discovery", "degree", "calendar", "work")

_LINE_BREAKS = "\r\n\x85\u2028\u2029"


def load_toml(path):
    try:
        with Path(path).open("rb") as stream:
            data = tomllib.load(stream)
    except (OSError, UnicodeError, tomllib.TOMLDecodeError) as exc:
        raise ValidationError("Could not read TOML configuration {}: {}".format(path, exc)) from exc
    return data


def validate_vault_config(data):
    errors = []
    if type(data.get("schema_version")) is not int:
        errors.append("schema_version must be an integer")
    elif data["schema_version"] != 1:
        errors.append("unsupported vault schema_version {}".format(data["schema_version"]))
    if type(data.get("product_version")) is not str:
        errors.append("product_version must be a string")
    if data.get("layout", "standard") not in LAYOUTS:
        errors.append("layout must be one of: " + ", ".join(LAYOUTS))
    if "extension" in data:
        extension = data["extension"]
        if data.get("layout") != "custom":
            errors.append("extension requires layout = \"custom\"")
        elif type(extension) is not str or not extension.endswith(".py"):
            errors.append("extension must be a vault-relative path to a .py file")
        else:
            try:
                safe_relative(extension)
            except ValidationError as exc:
                errors.append("extension: {}".format(exc))
    for key in FOLDER_KEYS:
        if key not in data:
            continue
        folder = data[key]
        if type(folder) is not str:
            errors.append("{} must be a vault-relative folder path".format(key))
        else:
            try:
                parts = safe_relative(folder).parts
            except ValidationError as exc:
                errors.append("{}: {}".format(key, exc))
            else:
                if any(part.startswith(".") for part in parts):
                    errors.append("{} must not be or contain a hidden folder".format(key))
    if errors:
        raise ValidationError("Invalid vault configuration: " + "; ".join(errors))
    return data


def validate_project_config(data):
    if type(data.get("schema_version")) is not int or data["schema_version"] != 1:
        raise ValidationError("Invalid project configuration: schema_version must be 1.")
    name = data.get("name")
    if type(name) is not str or not name.strip() or len(name) > 200 or any(char in name for char in _LINE_BREAKS):
        raise ValidationError("Project name must be non-empty, single-line, and at most 200 characters.")
    docs = data.get("docs", {})
    if not isinstance(docs, dict) or set(docs) - {"public"}:
        raise ValidationError("Project configuration [docs] is a table that accepts `public`.")
    public = docs.get("public", [])
    if not isinstance(public, list) or not all(type(rule) is str and rule.strip() == rule and rule for rule in public):
        raise ValidationError("Project configuration: [docs] public must be a list of paths, for example [\"docs/\"].")
    for rule in public:
        if "\\" in rule or safe_relative(rule).as_posix() != rule.removesuffix("/"):
            raise ValidationError("Project configuration: write the path as docs/guide.md, not {!r}.".format(rule))
    return data


def load_project_config(path):
    target = Path(path)
    if is_link(target) or not target.is_file():
        raise ValidationError("Project configuration must be an existing regular non-symlink file: {}".format(target))
    return validate_project_config(load_toml(target))


def load_vault_config(path):
    return validate_vault_config(load_toml(path))


def is_custom(config):
    return config.get("layout", "standard") == "custom"
