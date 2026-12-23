"""Vault manifest and managed-file base-version helpers.

The manifest records product-owned paths only. ``managed`` files are replaced
by updates when unmodified, ``mixed`` files have one Nexo-managed block, and
``generated`` files are rebuilt by Nexo. Every other path in a vault belongs
to the user. ``user`` records written by early development builds are
accepted and ignored.
"""

import hashlib
import json
import re
from pathlib import Path

from .errors import ValidationError
from .osfiles import is_link
from .paths import safe_relative

MANIFEST_PATH = ".nexo/manifest.json"
HASH_RE = re.compile(r"^[0-9a-f]{64}$")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode_manifest(data):
    return (json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")


def load_manifest(root):
    root = Path(root)
    state = root / ".nexo"
    path = root / MANIFEST_PATH
    if is_link(state) or is_link(path):
        raise ValidationError("Nexo manifest paths must not be symlinks.")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValidationError("Could not read Nexo manifest: {}".format(exc)) from exc
    if not isinstance(data, dict) or type(data.get("schema_version")) is not int or data.get("schema_version") != 1 or not isinstance(data.get("files"), dict):
        raise ValidationError("Unsupported or invalid Nexo manifest schema.")
    if not isinstance(data.get("product_version"), str):
        raise ValidationError("Manifest product_version must be a string.")
    for path, record in data["files"].items():
        if safe_relative(path).as_posix() != path or path.startswith(".nexo/"):
            raise ValidationError("Manifest path is not canonical: {!r}".format(path))
        if not isinstance(record, dict):
            raise ValidationError("Invalid manifest record for {}".format(path))
        if record.get("ownership") not in {"managed", "mixed", "generated", "user"}:
            raise ValidationError("Invalid ownership for manifest path {}".format(path))
        if not isinstance(record.get("sha256"), str) or not HASH_RE.match(record["sha256"]):
            raise ValidationError("Invalid content hash for manifest path {}".format(path))
        base_hash = record.get("base_sha256")
        if base_hash is not None and (not isinstance(base_hash, str) or not HASH_RE.match(base_hash)):
            raise ValidationError("Invalid base hash for manifest path {}".format(path))
    return data


def base_path(relative):
    return ".nexo/base/" + relative


def make_entry(data, ownership="managed"):
    return {"ownership": ownership, "sha256": digest(data), "base_sha256": digest(data)}


PRODUCT_OWNERSHIP = frozenset({"managed", "mixed", "generated"})
