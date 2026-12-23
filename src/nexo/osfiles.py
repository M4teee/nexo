"""What each system does differently: locks, moves, links, permissions, output and folders that must not be swapped.

Everything else in Nexo is the same on macOS, Linux and Windows. The two differences that shape this module:

- **Windows has no descriptor-relative calls.** ``PinnedFolder`` keeps a handle open on every folder of the path instead,
  without sharing deletion, so that no other program can rename one of them or put a link in its place meanwhile.
- **Windows publishes a file with a rename, not with a hard link.** There ``os.rename`` fails if the name exists, which is all
  that is needed, and cloud folders (OneDrive keeps ``Documents`` in many computers) refuse hard links by default.
"""

import errno
import os
import secrets
import shutil
import stat
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from .errors import RecoveryError, ValidationError

WINDOWS = os.name == "nt"
F_BARRIERFSYNC = 85  # <sys/fcntl.h> of macOS; Python does not name it
_JUNCTION = 0xA0000003  # IO_REPARSE_TAG_MOUNT_POINT, which Python only names on Windows
_BUSY = {5, 32, 33, 145}  # access denied, sharing violation, lock violation, folder not empty yet
_WAITS = (0.02, 0.05, 0.1, 0.2, 0.4, 0.8, 1.5)
_LOCK_AT = 0x40000000  # Windows locks are mandatory: a byte far from the content lets backups and sync tools read the file
_NOT_SUPPORTED = {errno.EINVAL, errno.ENOTSUP, errno.ENOSYS}


def prepare_output():
    """What cannot be shown never stops a command. Windows gives a pipe the old encoding of the system: agents, plugins and
    the installer read and write UTF-8."""
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        try:
            if WINDOWS and not stream.isatty():
                stream.reconfigure(encoding="utf-8")
            if stream is sys.stdout:
                stream.reconfigure(errors="backslashreplace")
        except (AttributeError, ValueError):  # pragma: no cover - replaced streams
            pass


def is_terminal(stream):
    """Whether there is a person to ask. On Windows ``isatty`` is also true for ``NUL``, the empty input that agents give."""
    if not stream.isatty():
        return False
    if not WINDOWS:
        return True
    import ctypes
    import msvcrt

    return bool(_kernel32().GetConsoleMode(msvcrt.get_osfhandle(stream.fileno()), ctypes.byref(ctypes.c_ulong())))


# ---------------------------------------------------------------- links

def is_link(path):
    """A symbolic link or, on Windows, a junction: a folder that leads to another one and needs no special permission."""
    if os.path.islink(path):
        return True
    if not WINDOWS:
        return False
    try:
        return getattr(os.lstat(path), "st_reparse_tag", 0) == _JUNCTION
    except (OSError, ValueError):
        return False


def link_folder(target, link):
    """Make ``link`` lead to the folder ``target``. Symbolic links need administrator rights on Windows; junctions do not."""
    if WINDOWS:
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        os.symlink(target, link, target_is_directory=True)


# ---------------------------------------------------------------- locks

def lock(stream):
    """Take the exclusive lock of an open file, or raise BlockingIOError. The system releases it if the process dies."""
    if not WINDOWS:
        import fcntl

        fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return
    import msvcrt

    os.lseek(stream.fileno(), _LOCK_AT, os.SEEK_SET)
    try:
        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError as exc:
        if exc.errno not in (errno.EACCES, errno.EDEADLK):
            raise
        raise BlockingIOError(errno.EAGAIN, "The file is locked by another process") from exc


def unlock(stream):
    if not WINDOWS:
        import fcntl

        fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
        return
    import msvcrt

    os.lseek(stream.fileno(), _LOCK_AT, os.SEEK_SET)
    msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


# ---------------------------------------------------------------- paths and permissions

def long_path(path):
    """The path in the form that Windows accepts beyond 260 characters, for the copies that Nexo keeps deep in ``.nexo``."""
    if not WINDOWS or str(path).startswith("\\\\?\\"):
        return Path(path)
    full = os.path.abspath(os.path.expanduser(path))
    return Path("\\\\?\\UNC\\" + full[2:] if full.startswith("\\\\") else "\\\\?\\" + full)


def shown(path):
    """The usual form of a ``long_path``, for messages."""
    text = str(path)
    return "\\\\" + text[8:] if text.startswith("\\\\?\\UNC\\") else text.removeprefix("\\\\?\\")


def as_stored(mode):
    """The permissions that the disk can hold: Windows only knows whether a file is read-only."""
    if mode is None or not WINDOWS:
        return mode
    return 0o666 if mode & stat.S_IWRITE else 0o444


def file_mode(info):
    return as_stored(stat.S_IMODE(info.st_mode))


def private_mode():
    """For the folders of Nexo's state. Python 3.13 turns 0o700 into an access list on Windows, which a file keeps when it is
    moved out of the folder: there they inherit the one of the vault, like everything in it."""
    return 0o777 if WINDOWS else 0o700


def temporary_folder(prefix, parent):
    """A new folder that will be moved into its place, with the permissions that things have there (see ``private_mode``)."""
    if not WINDOWS:
        return Path(tempfile.mkdtemp(prefix=prefix, dir=parent))
    folder = Path(parent) / (prefix + secrets.token_hex(8))
    folder.mkdir()
    return folder


# ---------------------------------------------------------------- moves

def _patiently(action, *args):
    """On Windows a file that another program has open cannot be moved or deleted; antivirus, indexers, sync tools and
    Obsidian hold them for a moment. Try for about three seconds before giving up."""
    for wait in _WAITS if WINDOWS else ():
        try:
            return action(*args)
        except OSError as exc:
            if getattr(exc, "winerror", None) not in _BUSY:
                raise
        time.sleep(wait)
    return action(*args)


def replace(source, target):
    """Move a file over another one, atomically."""
    protected = WINDOWS and _make_writable(target)  # Windows refuses to replace a read-only file; POSIX asks the folder
    try:
        _patiently(os.replace, source, target)
    except BaseException:
        if protected:
            os.chmod(target, stat.S_IREAD)
        raise


def _make_writable(path):
    """Whether the file was read-only. A link is left alone: the change would reach what it leads to."""
    if not os.path.lexists(path) or is_link(path) or os.lstat(path).st_mode & stat.S_IWRITE:
        return False
    os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
    return True


def rename_new(source, target):
    """Move something to a name that must not exist: FileExistsError, never a replacement."""
    if WINDOWS:
        _patiently(os.rename, source, target)
        return
    if not os.path.isdir(source):
        os.link(source, target)
        os.unlink(source)
        return
    if os.path.lexists(target):
        raise FileExistsError(errno.EEXIST, os.strerror(errno.EEXIST), str(target))
    os.rename(source, target)


def remove(path):
    """Delete a file or a link; Python's ``os.unlink`` also takes junctions away, without touching where they lead."""
    protected = WINDOWS and _make_writable(path)
    try:
        _patiently(os.unlink, path)
    except BaseException:
        if protected:
            os.chmod(path, stat.S_IREAD)
        raise


def remove_tree(path, ignore_errors=False):
    """``shutil.rmtree`` that on Windows also deletes read-only files and waits for the ones in use."""
    if not WINDOWS:
        shutil.rmtree(path, ignore_errors=ignore_errors)
        return

    def again(action, name, failure):
        error = failure[1] if isinstance(failure, tuple) else failure
        if action not in (os.unlink, os.remove, os.rmdir):
            raise error
        _make_writable(name)
        _patiently(action, name)
    try:
        shutil.rmtree(path, **{"onexc" if sys.version_info >= (3, 12) else "onerror": again})
    except OSError:
        if not ignore_errors:
            raise


# ---------------------------------------------------------------- reaching the disk

def _kernel32():
    import ctypes
    from ctypes import wintypes

    dll = ctypes.WinDLL("kernel32", use_last_error=True)
    dll.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD,
                                wintypes.HANDLE)
    dll.CreateFileW.restype = wintypes.HANDLE
    dll.FlushFileBuffers.argtypes = dll.CloseHandle.argtypes = (wintypes.HANDLE,)
    dll.GetConsoleMode.argtypes = (wintypes.HANDLE, wintypes.LPDWORD)
    dll.FlushFileBuffers.restype = dll.CloseHandle.restype = dll.GetConsoleMode.restype = wintypes.BOOL
    return dll


def _open_handle(path, access, sharing, flags=0):
    """A Windows handle on an existing folder, as an integer."""
    import ctypes

    handle = _kernel32().CreateFileW(str(path), access, sharing, None, 3, 0x02000000 | flags, None)  # OPEN_EXISTING, BACKUP_SEMANTICS
    if handle is None or handle == ctypes.c_void_p(-1).value:
        code = ctypes.get_last_error()
        raise OSError(0, ctypes.FormatError(code).strip(), str(path), code)
    return handle


def _close_handle(handle):
    _kernel32().CloseHandle(handle)


def sync_directory(path):
    """Make the names of a folder reach the disk. On Windows it is a best effort: NTFS keeps the order of the changes of
    names in its own journal, and some disks refuse the request."""
    if WINDOWS:
        try:
            handle = _open_handle(path, 0x40000000, 7)  # GENERIC_WRITE; share everything
        except OSError:
            return
        try:
            _kernel32().FlushFileBuffers(handle)
        finally:
            _close_handle(handle)
        return
    _sync(path, os.O_RDONLY)


def sync_file(path):
    """Make a file reach the disk. Windows needs it open for writing; a read-only one was already flushed when written."""
    try:
        _sync(path, os.O_RDWR | os.O_BINARY if WINDOWS else os.O_RDONLY)
    except PermissionError:
        if not WINDOWS:
            raise


def _sync(path, flags):
    try:
        descriptor = os.open(str(path), flags)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        if exc.errno not in _NOT_SUPPORTED:
            raise


def flush_drive(descriptor):
    """On macOS ``fsync`` leaves data in the drive's own cache, which a power cut can lose in any order. The barrier
    makes everything written before the journal reach the drive before what is written after it. (On Windows ``os.fsync``
    is ``FlushFileBuffers``, which already empties that cache.)"""
    if sys.platform == "darwin":
        import fcntl

        try:
            fcntl.fcntl(descriptor, F_BARRIERFSYNC)
        except OSError:
            pass  # a network or external drive without support: fsync is what there is


# ---------------------------------------------------------------- what undoing a change needs from the disk

_NO_HARD_LINKS = {errno.EPERM, errno.ENOTSUP, errno.EOPNOTSUPP, errno.EXDEV, errno.ENOSYS}


def no_hard_links(error):
    return error.errno in _NO_HARD_LINKS


PROBES = ("probe", "probe-link", "probe-folder")


def require_undo_support(folder):
    """Putting a file back after an interrupted change is too late to find out that the disk cannot do it."""
    probe, link, moved = (folder / name for name in PROBES)
    probe.touch()
    try:
        if not WINDOWS:
            os.link(probe, link)
            link.unlink()
            return
        before = probe.stat()
        moved.mkdir()
        rename_new(probe, moved / "probe")
        after = (moved / "probe").stat()
        rename_new(moved / "probe", probe)
        if not before.st_ino or (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino):
            raise ValidationError("This disk does not keep the identity of a file that moves (FAT32 and exFAT drives, some network and "
                                  "cloud drives), and Nexo needs it to undo an interrupted change. Keep the vault on the computer's own "
                                  "disk. Nothing was changed.")
    except OSError as exc:
        if WINDOWS or not no_hard_links(exc):
            raise
        raise ValidationError("This disk has no hard links (exFAT and FAT32 drives, some network folders), and Nexo needs them to undo "
                              "an interrupted change. Keep the vault on the computer's own disk. Nothing was changed.") from exc
    finally:
        _patiently(probe.unlink, True)
        if WINDOWS:
            remove_tree(moved, ignore_errors=True)


# ---------------------------------------------------------------- folders that stay the same while a file is put back

@contextmanager
def open_folder(root, parts, *, create=False):
    """The folder ``parts`` below ``root``, reached without following any link, and the same one until it is closed."""
    folder = (PinnedFolder if WINDOWS else DescriptorFolder)(root, parts, create)
    try:
        yield folder
    finally:
        folder.close()


def _regular(info):
    if not stat.S_ISREG(info.st_mode):
        raise RecoveryError("Recovery encountered a non-regular file.")
    return info


def _read_all(descriptor):
    info = _regular(os.fstat(descriptor))
    chunks = []
    while chunk := os.read(descriptor, 1024 * 1024):
        chunks.append(chunk)
    return b"".join(chunks), info


def _write_all(descriptor, data):
    view = memoryview(data)
    while view:
        view = view[os.write(descriptor, view):]


class _Folder:
    """What both kinds share. Names are single components; an identity is (device, file id)."""

    def unlink_owned(self, name, expected):
        current = self.identity(name)
        if current is None:
            return
        if current != tuple(expected):
            raise RecoveryError("Refusing to remove a recovery artifact whose ownership changed.")
        self.unlink(name)

    def write_new(self, name, data, mode):
        """Write a new file and return its identity; a failed write leaves nothing behind."""
        descriptor = self.create(name)
        try:
            info = os.fstat(descriptor)
            owned = info.st_dev, info.st_ino
            try:
                _write_all(descriptor, data)
                if mode is not None and not WINDOWS:
                    os.fchmod(descriptor, mode)
                os.fsync(descriptor)
            except Exception:
                if WINDOWS:  # an open file cannot be deleted there
                    os.close(descriptor)
                    descriptor = None
                try:
                    self.unlink_owned(name, owned)
                except (OSError, RecoveryError):
                    pass
                raise
        finally:
            if descriptor is not None:
                os.close(descriptor)
        if mode is not None and WINDOWS:
            try:
                self.set_mode(name, mode)
            except OSError:
                self.unlink_owned(name, owned)
                raise
        return owned


class DescriptorFolder(_Folder):
    """POSIX: every call is relative to the descriptor of the folder."""

    def __init__(self, root, parts, create):
        if os.open not in getattr(os, "supports_dir_fd", set()) or not hasattr(os, "O_NOFOLLOW"):
            raise RecoveryError("Safe descriptor-relative recovery is unavailable on this platform.")
        flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | os.O_NOFOLLOW
        root = Path(root).expanduser().absolute()
        if root.is_symlink():
            raise RecoveryError("Refusing a symlink as the recovery root.")
        self.fd = os.open(str(root), flags)
        try:
            traversed = []
            for component in parts:
                try:
                    child = os.open(component, flags, dir_fd=self.fd)
                except FileNotFoundError:
                    if not create:
                        raise
                    try:
                        os.mkdir(component, 0o700, dir_fd=self.fd)
                    except FileExistsError:
                        pass
                    sync_directory(os.path.join(str(root), *traversed))  # the new entry is in the parent
                    child = os.open(component, flags, dir_fd=self.fd)
                os.close(self.fd)
                self.fd = child
                traversed.append(component)
        except Exception:
            os.close(self.fd)
            raise

    def close(self):
        os.close(self.fd)

    def identity(self, name):
        try:
            info = os.stat(name, dir_fd=self.fd, follow_symlinks=False)
        except FileNotFoundError:
            return None
        return info.st_dev, info.st_ino

    def read(self, name):
        descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=self.fd)
        try:
            return _read_all(descriptor)
        finally:
            os.close(descriptor)

    def create(self, name):
        return os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=self.fd)

    def unlink(self, name):
        os.unlink(name, dir_fd=self.fd)

    def move(self, name, other, new):
        os.rename(name, new, src_dir_fd=self.fd, dst_dir_fd=other.fd)

    def publish(self, name, other, new):
        """Give ``new`` to the file, atomically and only if nobody has that name. The first name stays."""
        os.link(name, new, src_dir_fd=self.fd, dst_dir_fd=other.fd, follow_symlinks=False)

    def remove_folder(self, name):
        os.rmdir(name, dir_fd=self.fd)


class PinnedFolder(_Folder):
    """Windows: calls by path, while a handle on every folder of that path keeps other programs from moving any of them."""

    def __init__(self, root, parts, create):
        self.path, self.handles = Path(root).expanduser().absolute(), []
        try:
            self._pin("Refusing a link as the recovery root.")
            for component in parts:
                self.path = self.path / component
                if create and not os.path.lexists(self.path):
                    self.path.mkdir(exist_ok=True)
                self._pin("Refusing to follow a link in the path of a recovery: {}".format(shown(self.path)))
        except BaseException:
            self.close()
            raise

    def _pin(self, refusal):
        # FILE_LIST_DIRECTORY, sharing reads and writes but not deletion; the link itself is opened, not where it leads
        self.handles.append(_patiently(_open_handle, self.path, 1, 3, 0x00200000))
        if is_link(self.path):
            raise RecoveryError(refusal)
        if not self.path.is_dir():
            raise NotADirectoryError(errno.ENOTDIR, os.strerror(errno.ENOTDIR), shown(self.path))

    def close(self):
        while self.handles:
            _close_handle(self.handles.pop())

    def identity(self, name):
        try:
            info = os.lstat(self.path / name)
        except FileNotFoundError:
            return None
        return info.st_dev, info.st_ino

    def read(self, name):
        if is_link(self.path / name):
            raise RecoveryError("Recovery encountered a non-regular file.")
        descriptor = _patiently(os.open, self.path / name, os.O_RDONLY | getattr(os, "O_BINARY", 0))
        try:
            return _read_all(descriptor)
        finally:
            os.close(descriptor)

    def create(self, name):
        return os.open(self.path / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)

    def set_mode(self, name, mode):
        _patiently(os.chmod, self.path / name, as_stored(mode))

    def unlink(self, name):
        remove(self.path / name)

    def move(self, name, other, new):
        rename_new(self.path / name, other.path / new)

    publish = move  # the first name goes away with it, which `unlink_owned` accepts

    def remove_folder(self, name):
        os.rmdir(self.path / name)
