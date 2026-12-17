"""Vault template, initialization, and integrity validation."""

from importlib import resources
from pathlib import Path

from . import __version__
from .config import load_vault_config
from .errors import ConflictError, ValidationError
from .manifest import MANIFEST_PATH, PRODUCT_OWNERSHIP, base_path, digest, encode_manifest, load_manifest, make_entry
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


def config_bytes():
    return 'schema_version = 1\nproduct_version = "{}"\n'.format(__version__).encode("utf-8")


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
    config = load_vault_config(checked_target(root, CONFIG_PATH, allow_missing=False))
    manifest = load_manifest(root)
    if config["product_version"] != manifest["product_version"]:
        raise ValidationError("Vault config and manifest product versions do not match.")
    if "Home.md" not in manifest["files"]:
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


def _visible_entries(root):
    return [entry for entry in root.iterdir() if entry.name != ".nexo"]


def initialize_vault(destination):
    root = Path(destination).expanduser().absolute()
    if root.is_symlink():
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
