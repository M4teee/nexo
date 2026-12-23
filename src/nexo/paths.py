"""Path validation shared by filesystem-mutating modules."""

from pathlib import Path, PurePosixPath

from .errors import MissingPathError, ValidationError
from . import osfiles
from .osfiles import is_link


def safe_relative(value, *, check_windows_reserved=False):
    text = str(value).replace("\\", "/")
    candidate = PurePosixPath(text)
    if not text or not candidate.parts or candidate.is_absolute() or ".." in candidate.parts or "\x00" in text:
        raise ValidationError("Unsafe relative path: {!r}".format(value))
    if candidate.parts and len(candidate.parts[0]) >= 2 and candidate.parts[0][0].isascii() and candidate.parts[0][0].isalpha() and candidate.parts[0][1] == ":":
        raise ValidationError("Drive-qualified paths are not allowed: {!r}".format(value))
    if any(0xD800 <= ord(char) <= 0xDFFF for char in text):
        raise ValidationError("Unicode surrogate in path")
    if check_windows_reserved:
        reserved = {"CON", "PRN", "AUX", "NUL"} | {"COM{}".format(i) for i in range(1, 10)} | {"LPT{}".format(i) for i in range(1, 10)}
        for part in candidate.parts:
            if part.endswith((".", " ")) or any(char in '<>:"|?*' or ord(char) < 32 for char in part):
                raise ValidationError("Windows-incompatible path component: {!r}".format(part))
            stem = part.rstrip(" .").split(".", 1)[0].rstrip(" ")
            if stem.upper() in reserved:
                raise ValidationError("Reserved Windows device name: {!r}".format(part))
    return candidate


def checked_target(root, relative, allow_missing=True, *, check_windows_reserved=False):
    root = Path(root).expanduser().absolute()
    if is_link(root):
        raise ValidationError("Refusing a symlink as target root")
    # On Windows `x:y` would write a hidden stream of the file x, and `nul` would write nowhere.
    rel = safe_relative(relative, check_windows_reserved=check_windows_reserved or osfiles.WINDOWS)
    target = root.joinpath(*rel.parts)
    try:
        target.resolve(strict=False).relative_to(root.resolve(strict=False))
    except (OSError, ValueError) as exc:
        raise ValidationError("Path escapes the target directory: {}".format(rel)) from exc
    current = root
    for part in rel.parts:
        current = current / part
        if is_link(current):
            raise ValidationError("Refusing to follow symlink in managed path: {}".format(rel))
    current = root
    try:
        for part in rel.parts[:-1]:
            current = current / part
            if current.exists() and not current.is_dir():
                raise ValidationError("Path component is not a directory: {}".format(current))
        if not allow_missing and not target.exists():
            raise MissingPathError("Path does not exist: {}".format(rel))
    except NotADirectoryError as exc:
        raise ValidationError("Path component is not a directory: {}".format(rel)) from exc
    return target
