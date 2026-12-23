"""User configuration and the trusted vault extension runner.

A vault with ``layout = "custom"`` may declare ``extension``: a Python file
inside the vault that adds the user's own commands, run as
``nexo run COMMAND ...``. Running it executes code, so Nexo loads an
extension only from the vault named in the user's own configuration file,
never from a vault found by walking directories or passed on the command line.
"""

import importlib.util
import os
import sys
from pathlib import Path

from .config import is_custom, load_toml
from .errors import ValidationError
from .osfiles import is_link
from .paths import checked_target


def user_config_path():
    explicit = os.environ.get("NEXO_CONFIG")
    if explicit:
        return Path(explicit).expanduser()
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base).expanduser() / "nexo" / "config.toml"


def load_user_config(path=None):
    """Return {"path", "vault", "settings"}; raise if the file is missing or invalid."""
    path = Path(path) if path is not None else user_config_path()
    if not path.is_file():
        raise ValidationError("No user configuration at {}; create it with `vault = \"/path/to/vault\"`.".format(path))
    data = load_toml(path)
    vault = data.get("vault")
    if type(vault) is not str or not vault.strip():
        raise ValidationError("User configuration {} must set vault to a path.".format(path))
    settings = data.get("extension", {})
    if not isinstance(settings, dict):
        raise ValidationError("User configuration [extension] must be a table.")
    return {"path": path, "vault": Path(vault).expanduser().absolute(), "settings": settings}


class ExtensionContext:
    """What an extension receives: the trusted vault and its settings."""

    def __init__(self, vault, settings, config_path):
        self.vault = vault
        self.settings = settings
        self.config_path = config_path


def load_extension(user_config=None):
    from .vault import validate_vault

    user_config = user_config or load_user_config()
    root = user_config["vault"]
    if is_link(root) or not root.is_dir():
        raise ValidationError("Configured vault must be an existing directory, not a symlink: {}".format(root))
    config = validate_vault(root)["config"]
    if not is_custom(config) or "extension" not in config:
        raise ValidationError("The configured vault declares no extension in .nexo/config.toml.")
    target = checked_target(root, config["extension"], allow_missing=False)
    if not target.is_file():
        raise ValidationError("Vault extension is not a regular file: {}".format(config["extension"]))
    spec = importlib.util.spec_from_file_location("nexo_vault_extension", target)
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True  # keep __pycache__ out of the vault
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    if not callable(getattr(module, "main", None)):
        raise ValidationError("Vault extension must define main(context, argv).")
    return module, ExtensionContext(root, user_config["settings"], user_config["path"])


def run_extension(argv):
    module, context = load_extension()
    code = module.main(context, list(argv))
    return code if isinstance(code, int) else 0


def resolve_vault(vault):
    """The vault given, or the one in the user configuration."""
    if vault is not None:
        return Path(vault).expanduser().absolute()
    try:
        return load_user_config()["vault"]
    except ValidationError as exc:
        raise ValidationError("Say which vault (--vault PATH; `nexo vault` commands take the path itself), or name yours in the user "
                              "configuration ({}).".format(exc)) from exc
