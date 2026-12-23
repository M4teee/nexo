"""Vault template, initialization, and integrity validation."""

from importlib import resources
from pathlib import Path

from . import __version__
import json

from .config import FOLDER_KEYS, is_custom, load_vault_config
from .errors import ConflictError, MissingPathError, ValidationError
from .manifest import MANIFEST_PATH, PRODUCT_OWNERSHIP, base_path, digest, encode_manifest, load_manifest, make_entry
from .osfiles import is_link
from .paths import checked_target
from .transaction import apply_transaction, recover_unfinished, vault_lock

CONFIG_PATH = ".nexo/config.toml"
REQUIRED_FOLDERS = ("10-Inbox", "20-Projects", "30-Knowledge", "40-References", "50-Resources", "90-Archive")
# Generated index path -> folder it lists.
INDEX_FOLDERS = {"00-System/Indexes/Knowledge.md": "30-Knowledge", "00-System/Indexes/References.md": "40-References"}
_IGNORED_TEMPLATE_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini", "__pycache__"}


def template_files():
    """Return the packaged vault template as {relative POSIX path: bytes}."""
    found = {}

    def walk(node, prefix):
        for child in node.iterdir():
            if child.name in _IGNORED_TEMPLATE_NAMES:
                continue
            relative = prefix + child.name
            if child.is_dir():
                walk(child, relative + "/")
            elif child.is_file():
                found[relative] = child.read_bytes()

    walk(resources.files("nexo").joinpath("data", "vault-template"), "")
    return dict(sorted(found.items()))


def ownership_for(relative):
    if relative == "AGENTS.md":
        return "mixed"
    if relative in INDEX_FOLDERS:
        return "generated"
    return "managed"


def config_bytes(config=None, version=None):
    """Render .nexo/config.toml, keeping the layout and feature folder keys of ``config``."""
    text = 'schema_version = 1\nproduct_version = "{}"\n'.format(version or __version__)
    if config and is_custom(config):
        text += 'layout = "custom"\n'
        if "extension" in config:
            text += "extension = {}\n".format(json.dumps(config["extension"], ensure_ascii=False))
    for key in FOLDER_KEYS:
        if config and key in config:
            text += "{} = {}\n".format(key, json.dumps(config[key], ensure_ascii=False))
    return text.encode("utf-8")


def initial_files(template=None):
    """All files of a freshly initialized vault, including Nexo state."""
    template = template_files() if template is None else template
    manifest = {"schema_version": 1, "product_version": __version__, "files": {}}
    files = {CONFIG_PATH: config_bytes()}
    for relative, data in template.items():
        if relative.startswith(".nexo/"):
            raise ValidationError("Template must not contain Nexo runtime state.")
        manifest["files"][relative] = make_entry(data, ownership_for(relative))
        files[relative] = data
        files[base_path(relative)] = data
    files[MANIFEST_PATH] = encode_manifest(manifest)
    return files


def validate_vault(root):
    """Check Nexo state integrity. User notes may be added, moved, or deleted freely.

    Product-owned files may be edited or deleted by the user; when present
    they must be regular files inside the vault, and their recorded base
    versions must be intact.
    """
    root = Path(root)
    if not (root / CONFIG_PATH).exists():
        raise MissingPathError("{} is not a Nexo vault ({} is missing). Create one with `nexo init`, or add Nexo to an "
                               "existing folder with `nexo vault adopt`.".format(root, CONFIG_PATH))
    config = load_vault_config(checked_target(root, CONFIG_PATH, allow_missing=False))
    manifest = load_manifest(root)
    if config["product_version"] != manifest["product_version"]:
        raise ValidationError("Vault config and manifest product versions do not match.")
    if not is_custom(config) and "Home.md" not in manifest["files"]:
        raise ValidationError("Vault manifest does not register Home.md.")
    for relative, record in manifest["files"].items():
        if record["ownership"] not in PRODUCT_OWNERSHIP:
            continue
        target = checked_target(root, relative)
        if target.exists() and not target.is_file():
            raise ValidationError("Product-owned path is not a regular file: {}".format(relative))
        base = checked_target(root, base_path(relative), allow_missing=False)
        if not base.is_file() or digest(base.read_bytes()) != record.get("base_sha256"):
            raise ValidationError("Managed base version is missing or corrupted: {}".format(relative))
    return {"config": config, "manifest": manifest}


def require_standard_layout(root, operation):
    """Refuse template-specific operations on a vault with its own layout."""
    if is_custom(validate_vault(root)["config"]):
        raise ValidationError("`{}` needs the standard Nexo layout; this vault uses layout = \"custom\".".format(operation))


def adopt_vault(destination, extension=None):
    """Put an existing vault under Nexo management without touching its notes.

    Only ``.nexo/config.toml`` and an empty manifest are written. The vault
    keeps its own folders; template operations stay disabled for it.
    """
    root = Path(destination).expanduser().absolute()
    if is_link(root) or not root.is_dir():
        raise ValidationError("Vault to adopt must be an existing directory, not a symlink: {}".format(root))
    config = {"schema_version": 1, "product_version": __version__, "layout": "custom"}
    if extension is not None:
        config["extension"] = str(extension).replace("\\", "/")
    from .config import validate_vault_config
    validate_vault_config(config)
    has_state = (root / ".nexo").exists()
    with vault_lock(root, create=not has_state):
        recover_unfinished(root)
        if (root / MANIFEST_PATH).is_file() or (root / CONFIG_PATH).is_file():
            info = validate_vault(root)
            if info["config"].get("layout") != "custom" or info["config"].get("extension") != config.get("extension"):
                raise ConflictError("Vault is already managed by Nexo with a different configuration; edit .nexo/config.toml instead.")
            return {"status": "already_adopted", "path": str(root)}
        files = {CONFIG_PATH: config_bytes(config), MANIFEST_PATH: encode_manifest({"schema_version": 1, "product_version": __version__, "files": {}})}
        expected = {relative: {"exists": False, "sha256": None, "mode": None} for relative in files}
        transaction = apply_transaction(root, files, "adopt", validator=lambda: validate_vault(root), expected=expected)
    return {"status": "adopted", "path": str(root), "layout": "custom", "extension": config.get("extension"), "transaction": transaction}


def _visible_entries(root):
    return [entry for entry in root.iterdir() if entry.name != ".nexo"]


def initialize_vault(destination):
    root = Path(destination).expanduser().absolute()
    if is_link(root):
        raise ValidationError("Vault destination must not be a symlink.")
    if root.exists() and not root.is_dir():
        raise ValidationError("Vault destination is not a directory: {}".format(root))
    root.mkdir(parents=True, exist_ok=True)
    has_state = (root / ".nexo").is_dir()
    if not has_state and _visible_entries(root):
        raise ConflictError("Destination is not empty; refusing to adopt or overwrite existing files.")
    with vault_lock(root, create=not has_state):
        # A previous interrupted init is rolled back before deciding anything.
        recover_unfinished(root)
        if (root / MANIFEST_PATH).is_file():
            validate_vault(root)
            return {"status": "already_initialized", "path": str(root)}
        if _visible_entries(root):
            raise ConflictError("Destination is not empty; refusing to adopt or overwrite existing files.")
        files = initial_files()
        for relative in files:
            checked_target(root, relative)
        expected = {relative: {"exists": False, "sha256": None, "mode": None} for relative in files}
        transaction = apply_transaction(root, files, "initialize", validator=lambda: validate_vault(root), expected=expected)
    template_count = sum(1 for relative in files if not relative.startswith(".nexo/"))
    return {"status": "initialized", "path": str(root), "files": template_count, "transaction": transaction}
