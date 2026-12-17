"""Vault and project TOML configuration with explicit schema checks."""

import tomllib
from pathlib import Path

from .errors import ValidationError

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
    if errors:
        raise ValidationError("Invalid vault configuration: " + "; ".join(errors))
    return data


def validate_project_config(data):
    if type(data.get("schema_version")) is not int or data["schema_version"] != 1:
        raise ValidationError("Invalid project configuration: schema_version must be 1.")
    name = data.get("name")
    if type(name) is not str or not name.strip() or len(name) > 200 or any(char in name for char in _LINE_BREAKS):
        raise ValidationError("Project name must be non-empty, single-line, and at most 200 characters.")
    return data


def load_project_config(path):
    target = Path(path)
    if target.is_symlink() or not target.is_file():
        raise ValidationError("Project configuration must be an existing regular non-symlink file: {}".format(target))
    return validate_project_config(load_toml(target))


def load_vault_config(path):
    return validate_vault_config(load_toml(path))
