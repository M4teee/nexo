"""Local privacy and secret scanner. Findings name a location and a rule, never the matched value.

Inside a Git working tree the scanner checks the files Git would publish:
tracked files plus untracked files that are not ignored. Elsewhere it walks
the directory. Archives (ZIP, wheel, tar, sdist) are inspected member by
member, including nested archives, within fixed size limits. The rules are
heuristics: a clean result does not prove that nothing private remains.
"""

import gzip
import io
import os
import re
import stat
import tarfile
import zipfile
import zlib
from pathlib import Path, PurePosixPath

from .errors import ValidationError
from .osfiles import is_link

# Linear on any input: a repetition before the telling part of a pattern would make a long line take minutes.
SECRET_PATTERNS = (
    # the whole key: up to its END line or, in a text cut before it, the lines that look like part of the key
    ("private_key", re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----"
                               r"(?:(?:(?!-----BEGIN )[\s\S])*?-----END (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----"
                               r"|(?:(?:\s|\\[nr])*(?:[A-Za-z0-9+/=]{16,}|[A-Za-z-]+: [^\n]*))*)")),
    ("github_token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})")),
    # a digit or a capital: `sk-fading-circle-container-wrap` is a style
    ("openai_style_key", re.compile(r"\bsk-(?:proj-|ant-)?(?=[a-z_-]{0,200}[A-Z0-9])[A-Za-z0-9_-]{20,}")),
    ("aws_access_key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("slack_token", re.compile(r"\bxox[abposre][-.][A-Za-z0-9.-]{10,}")),
    ("slack_token", re.compile(r"\bxapp-[0-9]-[A-Za-z0-9-]{20,}")),
    ("discord_token", re.compile(r"(?<![A-Za-z0-9_-])[MNO][A-Za-z0-9_-]{23,27}\.[A-Za-z0-9_-]{6}\.[A-Za-z0-9_-]{27,40}(?![A-Za-z0-9_-])")),
    ("notion_token", re.compile(r"\bntn_[A-Za-z0-9]{40,}")),
    ("groq_key", re.compile(r"\bgsk_[A-Za-z0-9]{40,}")),
    ("slack_webhook", re.compile(r"\bhooks\.slack\.com/(?:services|workflows)/[A-Za-z0-9/_-]{20,}")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}")),
    ("google_client_secret", re.compile(r"\bGOCSPX-[A-Za-z0-9_-]{20,}")),
    ("private_calendar_address", re.compile(r"(?i)\bcalendar\.google\.com/calendar/ical/[^\s/]{1,200}/private-[0-9a-f]{16,}")),
    ("google_access_token", re.compile(r"\bya29\.[A-Za-z0-9_-]{20,}")),
    ("private_calendar_address", re.compile(r"(?i)\boutlook\.(?:office365|office|live)\.com/owa/calendar/[^\s/]{1,200}/[^\s/]{16,200}/")),
    ("digitalocean_token", re.compile(r"\bdo[opr]_v1_[0-9a-f]{64}\b")),
    ("supabase_key", re.compile(r"\b(?:sbp_[0-9a-f]{40}\b|sb_secret_[A-Za-z0-9_-]{20,})")),
    ("linear_key", re.compile(r"\blin_(?:api|oauth)_[A-Za-z0-9]{32,}")),
    ("atlassian_token", re.compile(r"\bATATT3[A-Za-z0-9_=-]{40,}")),
    ("replicate_token", re.compile(r"\br8_[A-Za-z0-9]{37}\b")),
    ("databricks_token", re.compile(r"\bdapi[0-9a-f]{32}\b")),
    ("xai_key", re.compile(r"\bxai-[A-Za-z0-9]{60,}")),
    ("perplexity_key", re.compile(r"\bpplx-[A-Za-z0-9]{40,}")),
    ("age_key", re.compile(r"\bAGE-SECRET-KEY-1[0-9A-Z]{50,}")),
    ("stripe_key", re.compile(r"\bwhsec_[A-Za-z0-9+/]{24,}")),
    ("figma_token", re.compile(r"\bfigd_[A-Za-z0-9_-]{30,}")),
    ("airtable_token", re.compile(r"\bpat[A-Za-z0-9]{14}\.[0-9a-f]{64}\b")),
    ("docker_token", re.compile(r"\bdckr_(?:pat|oat)_[A-Za-z0-9_-]{20,}")),
    ("shopify_token", re.compile(r"\bshp(?:at|ca|pa|ss)_[0-9a-fA-F]{32}\b")),
    ("vault_token", re.compile(r"\bhv[sb]\.[A-Za-z0-9_-]{24,}")),
    ("canvas_token", re.compile(r"(?<![\w~])[0-9]{1,6}~[A-Za-z0-9]{60,72}(?![A-Za-z0-9])")),
    ("mailgun_key", re.compile(r"\bkey-[0-9a-f]{32}\b")),
    ("pypi_token", re.compile(r"\bpypi-[A-Za-z0-9_-]{50,}")),
    ("telegram_bot_token", re.compile(r"(?<![0-9])[0-9]{8,10}:AA[A-Za-z0-9_-]{33}(?![A-Za-z0-9_-])")),
    ("azure_key", re.compile(r"\b(?:AccountKey|SharedAccessKey)=[A-Za-z0-9+/]{40,}={0,2}")),
    ("gitlab_token", re.compile(r"\bgl(?:pat|rt|dt|cbt|ptt|ft|soat)-[A-Za-z0-9_-]{20,}")),
    ("stripe_key", re.compile(r"\b[sr]k_(?:live|test)_[A-Za-z0-9]{16,}")),
    ("hugging_face_token", re.compile(r"\bhf_[A-Za-z0-9]{30,}")),
    ("sendgrid_key", re.compile(r"\bSG\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}")),
    ("authorization_header", re.compile(r"(?i)\bauthorization[\"']?\s*[:=]\s*[\"']?(?:bearer|basic|token)\s+[A-Za-z0-9+/=_.~-]{12,}")),
    ("npm_token", re.compile(r"\bnpm_[A-Za-z0-9]{36}")),
    ("json_web_token", re.compile(r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
    ("url_credentials", re.compile(r"\b[a-z][a-z0-9+.-]{0,30}://[^/\s:@'\"]*:[^/\s@'\"]+@", re.I)),
    ("url_credentials", re.compile(r"\bhttps?://[A-Za-z0-9_-]{20,}@", re.I)),
    # not an attribute of the program nor a call: `token = read_it(x)`; nor `YOUR_API_KEY_HERE`
    ("credential_assignment", re.compile(r"(?i)(?:api[_-]?key|access[_-]?key|secret(?![\"']?\s{0,3}[:=]\s{0,3}[\"']?[a-z]{2,20}(?:-(?:[a-z]{2,20}|[0-9]{1,3})){1,8}(?:[\s\"'`,;)]|$))|password|passwd|contrase[nñ]a)[\"']?\s*[:=]\s*[\"']?"
                                         r"(?!(?:self|os|process)\.|your[_-])"
                                         r"(?![A-Za-z_]{1,60}(?:\.[A-Za-z_]{1,60}){1,9}(?:[\s\"'`,;)]|$))(?![a-z_][\w.]{0,100}\()[A-Za-z0-9+/=_.~-]{12,}")),
    # nor, for a token, one plain word: `token: authentication`
    ("credential_assignment", re.compile(r"(?i)token[\"']?\s*[:=]\s*[\"']?(?!(?:self|os|process)\.)"
                                         r"(?![A-Za-z_]{1,60}(?:\.[A-Za-z_]{1,60}){1,9}(?:[\s\"'`,;)]|$))(?![a-z_][\w.]{0,100}\()"
                                         r"(?!(?-i:[a-z]{1,20})(?:[\s\"'`,;)]|$))[A-Za-z0-9+/=_.~-]{12,}")),
    # a shorter password, when it has letters and digits, as people write them in a note
    ("credential_assignment", re.compile(r"(?i)\b(?:(?:password|passwd|pass|contrase[nñ]a)[\"']?[ \t]*[:=][ \t]*[\"']?(?=[a-z0-9]{6})|clave[\"']?[ \t]*[:=][ \t]*[\"']?(?=[a-z0-9]{8}))(?=[a-z]{0,20}[0-9])(?=[0-9]{0,20}[a-z])[a-z0-9]{6,11}(?![\w.(\[-])")),
    # and with symbols, without quotes: as people type them; brackets, dots and quotes are code
    ("credential_assignment", re.compile(r"(?i)\b(?:password|passwd|contrase[nñ]a|clave)[ \t]*[:=][ \t]*(?=[^\s!@#$%&*?+^]{1,40}[!@#$%&*?+^])(?=[^\s0-9]{0,40}[0-9])"
                                         r"(?=[^\sa-z]{0,40}[a-z])(?![$%&*])[^\s\"'()\[\]{}<>.,;:`\\/|]{8,64}(?=\s|$)")),
    # with the marks of a Markdown note: `**Password:** x1`, ``password: `x1` ``, `password:: x1` (a property of Obsidian)
    ("credential_assignment", re.compile(r"(?i)\b(?:password|passwd|contrase[nñ]a|clave)(?:[*_]{1,3}[ \t]*[:=]|[ \t]*[:=][*_]{1,3}|[ \t]*::(?=[ \t])|[ \t]*[:=](?=[ \t]*`))"
                                         r"[ \t]*[`*_]{0,3}(?=[^\s`]{0,40}[0-9])(?=[^\sa-z`]{0,40}[a-z])[^\s`<>{}()$]{6,64}(?=[\s`]|$)")),
    # that says of what it is, `contraseña del campus: …`, in a sentence, `la clave es …`, or in a table, `| Password | … |`
    ("credential_assignment", re.compile(r"(?i:\b(?:password|passwd|contrase[nñ]a|clave(?![ \t]+de[ \t]+lectura))(?:[ \t]+[^\W\d][\w-]{0,30}){0,4}"
                                         r"(?:[*_]{0,3}[ \t]*[:=]|[ \t]+(?:es|is)(?=[ \t]))[*_]{0,3}[ \t]*`?)(?=[^\s`]{0,40}(?:[0-9]{3}|[0-9][^\s`]{0,40}[A-Z]|[A-Z][^\s`]{0,40}[0-9]))(?=[^\s`]{0,40}[A-Za-z])"
                                         r"[^\s`<>{}()$/]{8,64}(?=[\s`]|$)")),
    ("credential_assignment", re.compile(r"(?i)\|[ \t]*[*_]{0,3}(?:password|passwd|contrase[nñ]a|clave)[*_]{0,3}[ \t]*\|[ \t]*`?(?=[^\s`|]{0,40}[0-9])(?=[^\s`|]{0,40}[a-z])"
                                         r"[^\s`|<>{}()$]{8,64}`?[ \t]*(?=\||$)")),
    ("credential_assignment", re.compile(r"(?i)\bapi key[ \t]*[:=][ \t]*[\"'`]?(?=[a-z_-]{0,64}[0-9])[a-z0-9_-]{16,}")),
    ("credential_assignment", re.compile(r"(?i)\bprivate[_-]?key[\"']?\s*[:=]\s*[\"']?(?:0x)?[0-9a-f]{40,}")),
    # a line of an environment file, whatever the value has: `DB_PASSWORD=x&y1`
    ("credential_assignment", re.compile(r"(?m)^[ \t]*(?:export[ \t]+)?(?=[A-Z0-9_]{1,200}=)[A-Z0-9_]*(?:SECRET|PASSWORD|PASSWD|PASS|TOKEN)[A-Z0-9_]*="
                                         r"(?![\"'$<{%])(?=[^\s()]*[0-9])[^\s()]{8,}$")),
    # a quoted password with symbols; `$VAR`, `<your password>` and `{field}` are placeholders
    ("credential_assignment", re.compile(r"(?i)(?:secret|password|passwd|contrase[nñ]a)[\"']?\s*[:=]\s*([\"'])(?![$<{%])(?=[^\"'\s]*[0-9])(?=[^\"'\s]*[^\w\"'\s])[^\"'\s]{8,}\1")),
)
# Too common in code and documentation to report as findings, and worth hiding from a stored output or a prompt.
REDACTED_ONLY = (
    ("credential_option", re.compile(r"(?i)(?<![\w-])--[a-z0-9-]{0,30}(?:token|password|passwd|secret|api-?key)[ =][\"']?"
                                     r"(?![$<{%])(?=[^\s\"']{0,200}[0-9])[^\s\"']{6,}")),
    ("credential_option", re.compile(r"(?<![\w-])(?:-u|--user)[ =]?[\"']?(?![0-9]+:[0-9]+\b)(?![$<{%])[^\s:\"'/]{1,100}:(?![/$<{%])[^\s\"']{3,}")),
    ("cookie", re.compile(r"(?i)\b(?:set-)?cookie[\"']?\s{0,3}[:=]\s{0,3}[\"']?[^\s=;:\"'()]{1,80}=[^\s;\"']{8,}[^\n\"']*")),
    ("credential_assignment", re.compile(r"(?i)[\"'](?:[a-z0-9]{1,20}[_-])?(?:password|passwd|secret|token|contrase[nñ]a)[\"']\s{0,3}:\s{0,3}"
                                         r"([\"'])(?![$<{%])(?=[^\"'\s]{0,200}[^a-z\"'\s])[^\"'\s]{4,}\1")),
)
_CREDENTIAL_FLAG = re.compile(r"(?i)--?[a-z0-9-]*(?:token|password|passwd|secret|api-?key)")
TERMINAL_CODES = re.compile(r"\x1b(?:\[[0-9;?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\))")
# In a binary file (a compiled module, an image) only patterns that do not appear by chance.
BINARY_KINDS = {"private_key", "github_token", "aws_access_key", "slack_token", "google_api_key", "gitlab_token", "stripe_key", "json_web_token"}
GZIP_MAGIC = b"\x1f\x8b"
ZIP_MAGIC = b"PK\x03\x04"  # office documents, packages and many other formats are ZIP files with another suffix
# A note of a project's private notebook (`nexo project docs`), or any document that says it is private.
PRIVATE_NOTE = re.compile(r"\A\ufeff?---[ \t]*\r?\n(?:(?!---[ \t]*\r?$)[^\n]*\n){0,500}?audience[ \t]*:[ \t]*[\"']?private\b", re.I | re.M)
PERSONAL_PATH = re.compile(r"(?:/Users/|/home/)[A-Za-z0-9._-]+|\b[A-Za-z]:\\(?i:users)\\[^\\\s]+")
SENSITIVE_NAMES = {".env", ".netrc", ".pgpass", ".npmrc", ".pypirc", ".htpasswd", "credentials.json", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519"}
SENSITIVE_SUFFIXES = (".pem", ".p12", ".pfx", ".key", ".keystore", ".jks", ".kdbx")
SENSITIVE_DIRS = {".ssh", ".gnupg", ".aws"}
ENV_TEMPLATES = {".env.example", ".env.sample", ".env.template"}
STAGED = " (version in Git's index)"
MACHINE_METADATA = {".ds_store", "thumbs.db", "desktop.ini"}
ZIP_SUFFIXES = (".zip", ".whl", ".egg", ".jar")
TAR_SUFFIXES = (".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tar.xz")
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_ARCHIVE_MEMBERS = 5000
MAX_ARCHIVE_BYTES = 50 * 1024 * 1024
MAX_ARCHIVE_DEPTH = 2


def redact(text):
    """Replace what looks like a known form of credential; returns (text, kinds found). A best effort, not a proof."""
    found = []
    for kind, pattern in SECRET_PATTERNS + REDACTED_ONLY:
        if pattern.search(text):
            if kind not in found:
                found.append(kind)
            text = pattern.sub("[redacted: possible {}]".format(kind), text)
    return text, found


def redact_command(argv):
    """The arguments of a command without the values of its credential options, whatever they look like."""
    clean, hide = [], False
    for arg in argv:
        flag, equals, _ = arg.partition("=")
        if hide and not arg.startswith("-"):
            arg = "[redacted]"
        elif equals and _CREDENTIAL_FLAG.fullmatch(flag):
            arg = flag + "=[redacted]"
        hide = not equals and bool(_CREDENTIAL_FLAG.fullmatch(arg))
        clean.append(arg)
    return clean


def _sensitive_name(relative):
    parts = [part.casefold() for part in PurePosixPath(relative).parts]
    name = parts[-1]
    if name in SENSITIVE_NAMES or name.endswith(SENSITIVE_SUFFIXES) or SENSITIVE_DIRS.intersection(parts[:-1]):
        return True
    return name.startswith(".env.") and name not in ENV_TEMPLATES


def decode_text(raw):
    """The text to search, and whether it comes from a binary file."""
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", "replace"), False
    start = raw[:8192]
    for encoding, high in (("utf-16-le", 1), ("utf-16-be", 0)):  # text of two bytes per letter without the mark that says so
        if len(start) >= 8 and start[high::2].count(0) > .8 * len(start[high::2]) and not start[1 - high::2].count(0):
            return raw.decode(encoding, "replace"), False
    if b"\x00" in start:
        return raw.decode("latin-1"), True
    return raw.decode("utf-8", "replace"), False


def _scan_bytes(display, raw, findings, budget, depth):
    lowered = display.casefold()
    if lowered.endswith(ZIP_SUFFIXES + TAR_SUFFIXES) or raw.startswith(ZIP_MAGIC):
        if depth >= MAX_ARCHIVE_DEPTH:
            findings.append({"path": display, "kind": "archive_too_deep"})
        else:
            _scan_archive(display, io.BytesIO(raw), findings, budget, depth + 1)
        return
    if raw.startswith(GZIP_MAGIC):  # one compressed file, not an archive
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
                raw = stream.read(budget[0] + 1)
        except (OSError, EOFError, zlib.error):
            findings.append({"path": display, "kind": "unreadable_archive"})
            return
        budget[0] -= len(raw)
        if budget[0] < 0:
            findings.append({"path": display, "kind": "archive_too_large"})
            return
    text, binary = decode_text(raw)
    if PERSONAL_PATH.search(text):
        findings.append({"path": display, "kind": "personal_absolute_path"})
    if lowered.removesuffix(STAGED.casefold()).endswith((".md", ".markdown", ".mdx")) and PRIVATE_NOTE.match(text):
        findings.append({"path": display, "kind": "private_document"})
    for kind, pattern in SECRET_PATTERNS:
        if (not binary or kind in BINARY_KINDS) and pattern.search(text):
            finding = {"path": display, "kind": kind}
            if finding not in findings:
                findings.append(finding)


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
        magic = source.read(len(ZIP_MAGIC))
        source.seek(0)
        if magic == ZIP_MAGIC or display.casefold().endswith(ZIP_SUFFIXES):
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


def _git(root, *args):
    from .projects import git  # which needs this module
    return git(root, *args, check=False, binary=True)


def git_files(root):
    """Files Git would publish from ``root``, or None outside a working tree."""
    try:
        inside = _git(root, "rev-parse", "--is-inside-work-tree")
        if inside.returncode or inside.stdout.strip() != b"true":
            return None
        # An ignored directory (for example ``dist/``) has nothing Git would
        # publish; scan everything in it instead of reporting zero files.
        if _git(root, "check-ignore", "-q", ".").returncode == 0:
            return None
        listed = _git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    except ValidationError:  # Git is not installed
        return None
    if listed.returncode:
        return None
    names = {item.decode("utf-8", "surrogateescape") for item in listed.stdout.split(b"\x00") if item}
    return sorted(name for name in names if os.path.lexists(root / name))


def staged_versions(root):
    """(path, content) of tracked files whose version in the index is not the one on disk: Git publishes the index's."""
    listed = _git(root, "diff-files", "--name-only", "--relative", "-z")
    for item in sorted(listed.stdout.split(b"\x00")):
        if item:
            name = item.decode("utf-8", "surrogateescape")
            blob = _git(root, "cat-file", "blob", ":./" + name)
            if blob.returncode == 0:
                yield name, blob.stdout


def _walk_files(root):
    found = []
    for current, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(name for name in dirs if name != ".git")
        for name in files:
            relative = (Path(current) / name).relative_to(root).as_posix()
            if relative != ".git":
                found.append(relative)
        for name in dirs:
            if is_link(Path(current) / name):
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
    staged = []
    if target.is_dir() and not is_link(target):
        root = target
        relatives = git_files(root)
        if relatives is None:
            relatives = _walk_files(root)
        else:
            staged = staged_versions(root)
    else:
        root, relatives = target.parent, [target.name]
    findings, not_scanned = [], []
    for relative in relatives:
        path = root / relative
        if any(relative == item or relative.startswith(item + "/") for item in denied):
            findings.append({"path": relative, "kind": "local_denylist"})
            continue
        if is_link(path):
            findings.append({"path": relative, "kind": "symlink"})
            continue
        if path.is_dir():
            not_scanned.append(relative.rstrip("/"))  # another repository: Git publishes its commit, not its files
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
    for relative, raw in staged:
        display = relative + STAGED
        if len(raw) > MAX_FILE_BYTES:
            findings.append({"path": display, "kind": "too_large_to_scan"})
        elif _check_name(relative, []):  # a sensitive name was already reported above, unless the file is gone
            _scan_bytes(display, raw, findings, [MAX_ARCHIVE_BYTES], 0)
        elif not os.path.lexists(root / relative):
            _check_name(relative, findings)
    if (root / ".nexo" / "config.toml").is_file():  # a vault: its private notes are at home
        findings = [f for f in findings if f["kind"] != "private_document"]
    return {"ok": not findings, "scanned": len(relatives) - len(not_scanned), "not_scanned": not_scanned, "findings": findings}
