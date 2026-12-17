"""Local privacy and secret scanner. Findings name a location and a rule, never the matched value.

Inside a Git working tree the scanner checks the files Git would publish:
tracked files plus untracked files that are not ignored. Elsewhere it walks
the directory. Archives (ZIP, wheel, tar, sdist) are inspected member by
member, including nested archives, within fixed size limits. The rules are
heuristics: a clean result does not prove that nothing private remains.
"""

import io
import os
import re
import stat
import subprocess
import tarfile
import zipfile
from pathlib import Path, PurePosixPath

from .errors import ValidationError

SECRET_PATTERNS = (
    ("private_key", re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----")),
    ("github_token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})")),
    ("openai_style_key", re.compile(r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{20,}")),
    ("aws_access_key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("slack_token", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}")),
    ("url_credentials", re.compile(r"\b[a-z][a-z0-9+.-]*://[^/\s:@'\"]+:[^/\s@'\"]+@", re.I)),
    ("credential_assignment", re.compile(r"(?i)\b[\w.-]*(?:api[_-]?key|access[_-]?key|secret|password|passwd|token)[\"']?\s*[:=]\s*[\"']?[A-Za-z0-9+/=_.~-]{12,}")),
)
PERSONAL_PATH = re.compile(r"(?:/Users/|/home/)[A-Za-z0-9._-]+|\b[A-Za-z]:\\Users\\[^\\\s]+", re.I)
SENSITIVE_NAMES = {".env", ".netrc", ".pgpass", ".npmrc", ".pypirc", ".htpasswd", "credentials.json", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519"}
SENSITIVE_SUFFIXES = (".pem", ".p12", ".pfx", ".key", ".keystore", ".jks", ".kdbx")
SENSITIVE_DIRS = {".ssh", ".gnupg", ".aws"}
ENV_TEMPLATES = {".env.example", ".env.sample", ".env.template"}
MACHINE_METADATA = {".ds_store", "thumbs.db", "desktop.ini"}
ZIP_SUFFIXES = (".zip", ".whl", ".egg", ".jar")
TAR_SUFFIXES = (".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tar.xz")
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_ARCHIVE_MEMBERS = 5000
MAX_ARCHIVE_BYTES = 50 * 1024 * 1024
MAX_ARCHIVE_DEPTH = 2


def _sensitive_name(relative):
    parts = [part.casefold() for part in PurePosixPath(relative).parts]
    name = parts[-1]
    if name in SENSITIVE_NAMES or name.endswith(SENSITIVE_SUFFIXES) or SENSITIVE_DIRS.intersection(parts[:-1]):
        return True
    return name.startswith(".env.") and name not in ENV_TEMPLATES


def _decode(raw):
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", "replace")
    if b"\x00" in raw[:8192]:
        return None
    return raw.decode("utf-8", "replace")


def _scan_bytes(display, raw, findings, budget, depth):
    lowered = display.casefold()
    if lowered.endswith(ZIP_SUFFIXES + TAR_SUFFIXES):
        if depth >= MAX_ARCHIVE_DEPTH:
            findings.append({"path": display, "kind": "archive_too_deep"})
        else:
            _scan_archive(display, io.BytesIO(raw), findings, budget, depth + 1)
        return
    text = _decode(raw)
    if text is None:
        return
    if PERSONAL_PATH.search(text):
        findings.append({"path": display, "kind": "personal_absolute_path"})
    for kind, pattern in SECRET_PATTERNS:
        if pattern.search(text):
            findings.append({"path": display, "kind": kind})


def _check_name(display, findings):
    name = PurePosixPath(display.rsplit("!", 1)[-1]).name.casefold()
    if name in MACHINE_METADATA:
        findings.append({"path": display, "kind": "machine_metadata"})
        return False
    if _sensitive_name(display.rsplit("!", 1)[-1]):
        findings.append({"path": display, "kind": "sensitive_path"})
        return False
    return True


def _member_name_ok(display, name, findings):
    clean = name.replace("\\", "/").rstrip("/")
    path = PurePosixPath(clean)
    if not clean or path.is_absolute() or ".." in path.parts or re.match(r"^[A-Za-z]:", clean):
        findings.append({"path": display, "kind": "archive_unsafe_path"})
        return False
    return True


def _scan_archive(display, source, findings, budget, depth):
    """Scan archive members; ``budget`` is a one-item list of remaining bytes."""
    try:
        if display.casefold().endswith(ZIP_SUFFIXES):
            with zipfile.ZipFile(source) as archive:
                members = archive.infolist()
                if len(members) > MAX_ARCHIVE_MEMBERS:
                    findings.append({"path": display, "kind": "archive_too_many_files"})
                    return
                for info in members:
                    member = "{}!{}".format(display, info.filename)
                    if not _member_name_ok(member, info.filename, findings) or info.is_dir():
                        continue
                    mode = info.external_attr >> 16
                    if stat.S_ISLNK(mode) or stat.S_IFMT(mode) not in {0, stat.S_IFREG}:
                        findings.append({"path": member, "kind": "archive_special_file"})
                        continue
                    if not _check_name(member, findings):
                        continue
                    if info.file_size > budget[0]:
                        findings.append({"path": display, "kind": "archive_too_large"})
                        return
                    with archive.open(info) as stream:
                        raw = stream.read(budget[0] + 1)
                    budget[0] -= len(raw)
                    if budget[0] < 0:
                        findings.append({"path": display, "kind": "archive_too_large"})
                        return
                    _scan_bytes(member, raw, findings, budget, depth)
        else:
            with tarfile.open(fileobj=source, mode="r:*") as archive:
                for count, info in enumerate(archive):
                    if count >= MAX_ARCHIVE_MEMBERS:
                        findings.append({"path": display, "kind": "archive_too_many_files"})
                        return
                    member = "{}!{}".format(display, info.name)
                    if not _member_name_ok(member, info.name, findings) or info.isdir():
                        continue
                    if not info.isfile():
                        findings.append({"path": member, "kind": "archive_special_file"})
                        continue
                    if not _check_name(member, findings):
                        continue
                    if info.size > budget[0]:
                        findings.append({"path": display, "kind": "archive_too_large"})
                        return
                    raw = archive.extractfile(info).read()
                    budget[0] -= len(raw)
                    _scan_bytes(member, raw, findings, budget, depth)
    except (OSError, EOFError, RuntimeError, ValueError, NotImplementedError, zipfile.BadZipFile, tarfile.TarError) as exc:
        findings.append({"path": display, "kind": "unreadable_archive", "detail": type(exc).__name__})


def _git_files(root):
    """Files Git would publish from ``root``, or None outside a working tree."""
    try:
        inside = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], cwd=str(root), capture_output=True, text=True)
        if inside.returncode or inside.stdout.strip() != "true":
            return None
        # An ignored directory (for example ``dist/``) has nothing Git would
        # publish; scan everything in it instead of reporting zero files.
        if subprocess.run(["git", "check-ignore", "-q", "."], cwd=str(root), capture_output=True).returncode == 0:
            return None
        listed = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=str(root), capture_output=True)
    except OSError:
        return None
    if listed.returncode:
        return None
    names = {item.decode("utf-8", "surrogateescape") for item in listed.stdout.split(b"\x00") if item}
    return sorted(name for name in names if os.path.lexists(root / name))


def _walk_files(root):
    found = []
    for current, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(name for name in dirs if name != ".git")
        for name in files:
            relative = (Path(current) / name).relative_to(root).as_posix()
            if relative != ".git":
                found.append(relative)
        for name in dirs:
            if (Path(current) / name).is_symlink():
                found.append((Path(current) / name).relative_to(root).as_posix())
    return sorted(found)


def _load_denylist(path):
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise ValidationError("Could not read denylist {}: {}".format(path, exc)) from exc
    return {line.strip().replace("\\", "/").strip("/") for line in lines if line.strip() and not line.lstrip().startswith("#")}


def scan_tree(target, denylist=None):
    """Scan a directory, a single file, or an archive."""
    target = Path(target).expanduser().absolute()
    if not os.path.lexists(target):
        raise ValidationError("Scan target does not exist: {}".format(target))
    denied = _load_denylist(denylist) if denylist else set()
    if target.is_dir() and not target.is_symlink():
        root = target
        relatives = _git_files(root)
        if relatives is None:
            relatives = _walk_files(root)
    else:
        root, relatives = target.parent, [target.name]
    findings = []
    for relative in relatives:
        path = root / relative
        if any(relative == item or relative.startswith(item + "/") for item in denied):
            findings.append({"path": relative, "kind": "local_denylist"})
            continue
        if path.is_symlink():
            findings.append({"path": relative, "kind": "symlink"})
            continue
        if not path.is_file() or not _check_name(relative, findings):
            continue
        try:
            if path.stat().st_size > MAX_FILE_BYTES and not relative.casefold().endswith(ZIP_SUFFIXES + TAR_SUFFIXES):
                findings.append({"path": relative, "kind": "too_large_to_scan"})
                continue
            if relative.casefold().endswith(ZIP_SUFFIXES + TAR_SUFFIXES):
                with path.open("rb") as stream:
                    _scan_archive(relative, stream, findings, [MAX_ARCHIVE_BYTES], 1)
                continue
            raw = path.read_bytes()
        except OSError:
            findings.append({"path": relative, "kind": "unreadable"})
            continue
        _scan_bytes(relative, raw, findings, [MAX_ARCHIVE_BYTES], 0)
    return {"ok": not findings, "scanned": len(relatives), "findings": findings}
