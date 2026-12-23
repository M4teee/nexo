"""Deterministic template archive creation and safe template extraction."""

import io
import os
import stat
import tempfile
import zipfile
from pathlib import Path

from .errors import ConflictError, ValidationError
from . import osfiles
from .osfiles import is_link
from .paths import checked_target, safe_relative
from .transaction import atomic_write_new
from .vault import initial_files, validate_vault

MAX_FILES = 2000
MAX_UNCOMPRESSED = 20 * 1024 * 1024
_FIXED_TIME = (1980, 1, 1, 0, 0, 0)


def template_archive_bytes():
    """The clean vault, Nexo state included, as a byte-for-byte reproducible ZIP."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for relative, data in sorted(initial_files().items()):
            info = zipfile.ZipInfo(relative, date_time=_FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            archive.writestr(info, data)
    return buffer.getvalue()


def build_template_archive(destination, force=False):
    output = Path(destination).expanduser().absolute()
    if not output.parent.is_dir():
        raise ValidationError("Output directory does not exist: {}".format(output.parent))
    data = template_archive_bytes()
    if not force:
        if os.path.lexists(output):
            raise ConflictError("Archive already exists; pass --force to replace it: {}".format(output))
        atomic_write_new(output.parent, output.name, data)
    else:
        if is_link(output) or (output.exists() and not output.is_file()):
            raise ValidationError("Refusing to replace a non-regular file: {}".format(output))
        descriptor, temporary = tempfile.mkstemp(prefix=".nexo-tmp-", suffix=".zip", dir=str(output.parent))
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.chmod(temporary, 0o644)
            osfiles.replace(temporary, output)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
    return {"path": str(output), "files": len(initial_files()), "bytes": len(data)}


def extract_template_archive(archive_path, destination):
    """Extract a template ZIP into a new directory, then verify it is a valid vault."""
    destination = Path(destination).expanduser().absolute()
    if os.path.lexists(destination):
        raise ConflictError("Extraction destination must not already exist: {}".format(destination))
    if not destination.parent.is_dir():
        raise ValidationError("Parent directory does not exist: {}".format(destination.parent))
    stage = osfiles.temporary_folder(".nexo-extract-", destination.parent)
    try:
        try:
            archive = zipfile.ZipFile(archive_path)
        except (OSError, zipfile.BadZipFile) as exc:
            raise ValidationError("Not a readable ZIP archive: {}".format(archive_path)) from exc
        with archive:
            infos = archive.infolist()
            if len(infos) > MAX_FILES:
                raise ValidationError("Archive contains too many entries.")
            if sum(info.file_size for info in infos) > MAX_UNCOMPRESSED:
                raise ValidationError("Archive expands beyond the size limit.")
            written = 0
            for info in infos:
                name = info.filename
                if not name or name.startswith("/") or "\\" in name:
                    raise ValidationError("Archive contains an unsafe path: {!r}".format(name))
                mode = info.external_attr >> 16
                file_type = stat.S_IFMT(mode)
                if stat.S_ISLNK(mode) or file_type not in {0, stat.S_IFREG, stat.S_IFDIR}:
                    raise ValidationError("Archive contains a symlink or special file: {!r}".format(name))
                relative = safe_relative(name.rstrip("/"), check_windows_reserved=True).as_posix()
                target = checked_target(stage, relative, check_windows_reserved=True)
                if info.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                try:
                    with archive.open(info) as source, target.open("xb") as output:
                        while True:
                            block = source.read(1024 * 1024)
                            if not block:
                                break
                            written += len(block)
                            if written > MAX_UNCOMPRESSED:
                                raise ValidationError("Archive expands beyond the size limit.")
                            output.write(block)
                except FileExistsError as exc:
                    raise ValidationError("Archive contains a duplicate entry: {!r}".format(name)) from exc
                except (zipfile.BadZipFile, NotImplementedError, EOFError, RuntimeError) as exc:
                    raise ValidationError("Archive member cannot be read: {!r}".format(name)) from exc
                os.chmod(target, 0o644)
        validate_vault(stage)
        osfiles.rename_new(stage, destination)
    except BaseException:
        osfiles.remove_tree(stage, ignore_errors=True)
        raise
    return {"path": str(destination), "files": sum(1 for path in destination.rglob("*") if path.is_file())}
