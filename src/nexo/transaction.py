"""Locked, journaled multi-file writes with rollback and crash recovery."""

import json
import hashlib
import errno
import secrets
import os
import shutil
import stat
import tempfile
import time
import warnings
from datetime import datetime, timezone
import uuid
from contextlib import contextmanager
from pathlib import Path

from .errors import ConflictError, RecoveryError, ValidationError
from .paths import checked_target, safe_relative


LOCK_TIMEOUT_SECONDS = 10.0


@contextmanager
def vault_lock(root, *, create=False, timeout=LOCK_TIMEOUT_SECONDS):
    """Hold the exclusive per-root Nexo lock (POSIX advisory ``flock``).

    The lock is released by the OS when the process exits, so a crashed
    process never leaves a stale lock. Waiting is bounded by ``timeout``.
    """
    try:
        import fcntl
    except ImportError as exc:  # pragma: no cover - non-POSIX platforms
        raise ValidationError("Nexo requires a POSIX platform (Linux or macOS).") from exc
    root = Path(root).expanduser().absolute()
    if root.is_symlink():
        raise ValidationError("Refusing to use a symlink as the managed root.")
    state = root / ".nexo"
    if state.is_symlink():
        raise ValidationError("Refusing to use a symlink for Nexo state.")
    if create:
        state.mkdir(parents=True, exist_ok=True, mode=0o700)
    elif not root.is_dir() or not state.is_dir():
        raise ValidationError("Not an initialized Nexo directory: {}".format(root))
    _fsync_directory(root)
    try:
        os.chmod(state, 0o700)
    except OSError:
        pass
    lock_path = state / "lock"
    if lock_path.is_symlink():
        raise ValidationError("Refusing to use a symlink for the Nexo lock.")
    stream = lock_path.open("a+b")
    try:
        deadline = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise ConflictError("Another Nexo process holds the lock for {}; retry later.".format(root))
                time.sleep(0.05)
        try:
            os.chmod(lock_path, 0o600)
        except OSError:
            pass
        try:
            yield
        finally:
            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
    finally:
        stream.close()


def _write_durable(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.open("wb") as stream:
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    _fsync_directory(path.parent)


def _fsync_directory(path):
    try:
        descriptor = os.open(str(path), os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        if exc.errno not in {errno.EINVAL, errno.ENOTSUP, errno.ENOSYS}:
            raise


def _fsync_file(path):
    try:
        descriptor = os.open(str(path), os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        if exc.errno not in {errno.EINVAL, errno.ENOTSUP, errno.ENOSYS}:
            raise


def _set_staged_mode(path, desired):
    """Best-effort chmod with descriptor fallback; the caller records stat()."""
    try:
        os.chmod(path, desired)
    except OSError:
        pass
    try:
        if stat.S_IMODE(Path(path).stat().st_mode) != desired:
            descriptor = os.open(str(path), os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
            try:
                os.fchmod(descriptor, desired)
            finally:
                os.close(descriptor)
    except OSError:
        pass


def _fsync_directory_chain(path, stop):
    current = Path(path).absolute()
    stop = Path(stop).absolute()
    while True:
        _fsync_directory(current)
        if current == stop:
            break
        if stop not in current.parents:
            raise OSError("directory sync boundary is not an ancestor")
        current = current.parent


def _journal_write(path, journal):
    raw = json.dumps(journal, indent=2, sort_keys=True).encode("utf-8") + b"\n"
    temporary = path.with_suffix(".tmp")
    _write_durable(temporary, raw)
    os.replace(temporary, path)
    _fsync_directory(path.parent)


def _file_state(root, relative):
    target = checked_target(root, relative)
    if not target.exists():
        return {"exists": False, "sha256": None, "mode": None}
    if target.is_symlink() or not target.is_file():
        raise ValidationError("Transaction target is not a regular file: {}".format(relative))
    return {"exists": True, "sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "mode": stat.S_IMODE(target.stat().st_mode)}


def _matches_state(current, expected):
    return all(current.get(key) == expected.get(key) for key in ("exists", "sha256", "mode"))


def _open_directory_chain(root, relative_parts, *, create=False):
    """Open a directory below root without following any managed symlink."""
    if not os.open in getattr(os, "supports_dir_fd", set()) or not hasattr(os, "O_NOFOLLOW"):
        raise RecoveryError("Safe descriptor-relative recovery is unavailable on this platform.")
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | os.O_NOFOLLOW
    root = Path(root).expanduser().absolute()
    if root.is_symlink():
        raise RecoveryError("Refusing a symlink as the recovery root.")
    descriptor = os.open(str(root), flags)
    try:
        traversed = []
        for component in relative_parts:
            try:
                child = os.open(component, flags, dir_fd=descriptor)
            except FileNotFoundError:
                if not create:
                    raise
                try:
                    os.mkdir(component, 0o700, dir_fd=descriptor)
                except FileExistsError:
                    pass
                _fsync_directory(os.path.join(str(root), *traversed, component))
                child = os.open(component, flags, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
            traversed.append(component)
        return descriptor
    except Exception:
        os.close(descriptor)
        raise


def _identity_at(directory_fd, name):
    try:
        info = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
    except FileNotFoundError:
        return None
    return (info.st_dev, info.st_ino, info.st_mode)


def _read_regular_at(directory_fd, name):
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(name, flags, dir_fd=directory_fd)
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode):
            raise RecoveryError("Recovery encountered a non-regular file.")
        chunks = []
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
        return b"".join(chunks), info
    finally:
        os.close(descriptor)


def _matches_recorded_output(directory_fd, name, item):
    identity = _identity_at(directory_fd, name)
    if identity is None or (identity[0], identity[1]) != (item.get("after_dev"), item.get("after_ino")):
        return False
    try:
        data, info = _read_regular_at(directory_fd, name)
    except (OSError, RecoveryError):
        return False
    return (
        (info.st_dev, info.st_ino) == (item.get("after_dev"), item.get("after_ino"))
        and
        hashlib.sha256(data).hexdigest() == item.get("after_sha256")
        and stat.S_IMODE(info.st_mode) == item.get("after_mode")
    )


def _unlink_owned_at(directory_fd, name, expected_identity):
    current = _identity_at(directory_fd, name)
    if current is None:
        return
    if current[:2] != tuple(expected_identity):
        raise RecoveryError("Refusing to remove a recovery artifact whose ownership changed.")
    os.unlink(name, dir_fd=directory_fd)


def _restore_slot(txn_dir, item, journal, journal_path):
    restore_root = Path(txn_dir) / "restore"
    if restore_root.is_symlink():
        raise RecoveryError("Restore artifact directory is a symlink.")
    restore_root.mkdir(mode=0o700, exist_ok=True)
    slot = item.get("restore_slot")
    if slot is None:
        slot = secrets.token_hex(16)
        item["restore_slot"] = slot
        _journal_write(journal_path, journal)
    if not isinstance(slot, str) or not slot.isalnum() or len(slot) != 32:
        raise RecoveryError("Invalid restore artifact identifier in journal.")
    try:
        os.mkdir(restore_root / slot, mode=0o700)
    except FileExistsError:
        pass
    return _open_directory_chain(txn_dir, ("restore", slot))


def _restore(root, txn_dir, journal, journal_path=None):
    """Restore before-images without replacing a concurrently changed name.

    The transaction output is moved into a private per-file quarantine. Its
    device/inode and content are checked after the atomic rename. A before-image
    is published with an exclusive hard link, so an intervening creator wins
    without being overwritten. Filesystems without the required descriptor and
    hard-link operations fail closed.
    """
    root = Path(root).expanduser().absolute()
    txn_dir = Path(txn_dir)
    journal_path = Path(journal_path or txn_dir / "journal.json")
    failures = []
    for item in reversed(journal["files"]):
        try:
            relative = safe_relative(item["path"]).as_posix()
            parts = relative.split("/")
            parent_fd = _open_directory_chain(root, parts[:-1], create=True)
            try:
                name = parts[-1]
                slot_fd = _restore_slot(txn_dir, item, journal, journal_path)
                try:
                    target_identity = _identity_at(parent_fd, name)
                    before_exists = bool(item["existed"])
                    if item.get("restore_conflict"):
                        raise RecoveryError("A concurrent replacement was preserved in the transaction restore area.")

                    # Before-image presence is a safe idempotent completion only
                    # when no displaced object remains unexplained.
                    if before_exists and target_identity is not None:
                        try:
                            target_bytes, target_info = _read_regular_at(parent_fd, name)
                            target_is_before = (
                                hashlib.sha256(target_bytes).hexdigest() == item.get("before_sha256")
                                and stat.S_IMODE(target_info.st_mode) == item.get("mode")
                            )
                        except (OSError, RecoveryError):
                            target_is_before = False
                        if target_is_before:
                            if _identity_at(slot_fd, "displaced") is not None:
                                item["preserved_displaced"] = True
                                warnings.warn("Displaced recovery object retained for inspection: {}".format(relative), RuntimeWarning)
                                _journal_write(journal_path, journal)
                            before_identity = _identity_at(slot_fd, "before")
                            if before_identity is not None and item.get("restore_dev") is not None:
                                _unlink_owned_at(slot_fd, "before", (item["restore_dev"], item["restore_ino"]))
                            continue

                    # A file this transaction has not replaced yet (journaled as
                    # not applied) is left alone unless it is provably our output
                    # (a crash between the rename and the journal update).
                    if item.get("applied") is False and target_identity is not None:
                        if not (item.get("after_exists") and _matches_recorded_output(parent_fd, name, item)):
                            item["left_unchanged"] = True
                            continue

                    # A transaction output may be displaced only when its inode
                    # was recorded before the commit became applying. Legacy
                    # journals lack that proof and are never allowed to replace
                    # an existing destination.
                    has_output = bool(item.get("after_exists"))
                    output_identity = (item.get("after_dev"), item.get("after_ino"))
                    displaced = _identity_at(slot_fd, "displaced")
                    if target_identity is not None and displaced is None:
                        if not has_output or None in output_identity:
                            raise RecoveryError("Legacy journal cannot prove ownership of the current destination; recovery stopped safely.")
                        os.rename(name, "displaced", src_dir_fd=parent_fd, dst_dir_fd=slot_fd)
                        displaced = _identity_at(slot_fd, "displaced")
                        _fsync_directory(os.path.dirname(str(root / Path(*parts))))
                        _fsync_directory(str(txn_dir / "restore" / item["restore_slot"]))

                    conflict = False
                    preserve_identical_replacement = False
                    if displaced is not None:
                        matches_output = has_output and _matches_recorded_output(slot_fd, "displaced", item)
                        if has_output and not matches_output:
                            try:
                                displaced_bytes, displaced_info = _read_regular_at(slot_fd, "displaced")
                                preserve_identical_replacement = (
                                    hashlib.sha256(displaced_bytes).hexdigest() == item.get("after_sha256")
                                    and stat.S_IMODE(displaced_info.st_mode) == item.get("after_mode")
                                )
                            except (OSError, RecoveryError):
                                preserve_identical_replacement = False
                        if not matches_output:
                            conflict = not preserve_identical_replacement

                    if before_exists:
                        backup_parent_fd = _open_directory_chain(txn_dir, ("backup",) + tuple(parts[:-1]))
                        try:
                            backup_data, _ = _read_regular_at(backup_parent_fd, name)
                        except (OSError, RecoveryError) as exc:
                            raise RecoveryError("Missing or unsafe before-image for {}".format(relative)) from exc
                        finally:
                            os.close(backup_parent_fd)
                        if hashlib.sha256(backup_data).hexdigest() != item.get("before_sha256"):
                            raise RecoveryError("Corrupt before-image for {}".format(relative))

                        before_identity = _identity_at(slot_fd, "before")
                        if before_identity is None:
                            fd = os.open("before", os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=slot_fd)
                            owned_info = os.fstat(fd)
                            try:
                                view = memoryview(backup_data)
                                while view:
                                    written = os.write(fd, view)
                                    view = view[written:]
                                if item.get("mode") is not None:
                                    os.fchmod(fd, item["mode"])
                                os.fsync(fd)
                                info = os.fstat(fd)
                            except Exception:
                                try:
                                    _unlink_owned_at(slot_fd, "before", (owned_info.st_dev, owned_info.st_ino))
                                except (OSError, RecoveryError):
                                    pass
                                raise
                            finally:
                                os.close(fd)
                            item["restore_dev"], item["restore_ino"] = info.st_dev, info.st_ino
                            _fsync_directory(str(txn_dir / "restore" / item["restore_slot"]))
                            _journal_write(journal_path, journal)
                        elif item.get("restore_dev") is None or before_identity[:2] != (item.get("restore_dev"), item.get("restore_ino")):
                            raise RecoveryError("Unowned restore artifact preserved for {}".format(relative))

                        # link() publishes atomically only if the destination is
                        # still absent. EEXIST is a conflict, never a replace.
                        try:
                            os.link("before", name, src_dir_fd=slot_fd, dst_dir_fd=parent_fd, follow_symlinks=False)
                        except FileExistsError as exc:
                            raise RecoveryError("Destination appeared during restore; concurrent file preserved.") from exc
                        _fsync_directory(os.path.dirname(str(root / Path(*parts))))

                    if conflict:
                        item["restore_conflict"] = True
                        _journal_write(journal_path, journal)
                        raise RecoveryError("Concurrent replacement preserved as a transaction conflict artifact.")

                    if preserve_identical_replacement:
                        item["preserved_identical_replacement"] = True
                        warnings.warn("A same-content replacement was preserved in the transaction restore area: {}".format(relative), RuntimeWarning)
                        _journal_write(journal_path, journal)
                    elif displaced is not None:
                        # Never unlink displaced data. Even inode/content checks
                        # cannot prevent mutation through another open descriptor.
                        item["preserved_displaced"] = True
                        warnings.warn("Displaced transaction output retained for inspection: {}".format(relative), RuntimeWarning)
                        _journal_write(journal_path, journal)
                    if before_exists:
                        _unlink_owned_at(slot_fd, "before", (item["restore_dev"], item["restore_ino"]))
                    _fsync_directory(str(txn_dir / "restore" / item["restore_slot"]))
                finally:
                    try:
                        if not item.get("restore_conflict") and not os.listdir(slot_fd):
                            restore_parent_fd = _open_directory_chain(txn_dir, ("restore",))
                            try:
                                os.rmdir(item["restore_slot"], dir_fd=restore_parent_fd)
                                _fsync_directory(str(txn_dir / "restore"))
                            except OSError:
                                pass
                            finally:
                                os.close(restore_parent_fd)
                    finally:
                        os.close(slot_fd)
            finally:
                os.close(parent_fd)

            if not item["existed"]:
                for relative_dir in reversed(item.get("created_dirs", [])):
                    directory = checked_target(root, relative_dir)
                    try:
                        directory.rmdir()
                    except OSError:
                        pass
        except (OSError, ValidationError, KeyError, TypeError, RecoveryError) as exc:
            failures.append("{}: {}".format(item.get("path", "<invalid>"), exc))
    if failures:
        raise RecoveryError("Rollback incomplete; recovery data kept: " + "; ".join(failures))


def recover_unfinished(root):
    """Restore before-images from any transaction interrupted during commit."""
    root = Path(root)
    txns = root / ".nexo" / "transactions"
    recovered = []
    if txns.is_symlink():
        raise RecoveryError("Transaction directory is a symlink; recovery stopped.")
    if not txns.exists():
        return recovered
    candidates = []
    problems = []
    for txn_dir in txns.iterdir():
        if txn_dir.is_symlink():
            raise RecoveryError("Transaction entry is a symlink; recovery stopped.")
        if not txn_dir.is_dir():
            continue
        journal_path = txn_dir / "journal.json"
        if journal_path.is_symlink():
            raise RecoveryError("Transaction journal is a symlink; recovery stopped.")
        if not journal_path.is_file():
            continue
        try:
            journal = json.loads(journal_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            problems.append("Unreadable transaction journal {}: {}".format(journal_path, exc)); continue
        if not isinstance(journal, dict) or journal.get("state") not in {"prepared", "applying", "committed", "rolled_back", "reverted"} or not isinstance(journal.get("files"), list):
            problems.append("Invalid transaction journal structure: {}".format(journal_path)); continue
        state = journal.get("state")
        stamp = journal.get("created_ns")
        if state == "prepared": problems.append("Prepared transaction requires manual inspection: {}".format(journal_path)); continue
        if "created_ns" in journal and (type(stamp) is not int or stamp < 0): problems.append("Invalid transaction timestamp: {}".format(journal_path)); continue
        if any(not isinstance(item, dict) or not isinstance(item.get("path"), str) or not isinstance(item.get("existed"), bool) for item in journal["files"]):
            problems.append("Invalid transaction file entry: {}".format(journal_path)); continue
        if state == "applying":
            candidates.append((stamp if stamp is not None else -1, journal.get("id", txn_dir.name), txn_dir, journal_path, journal))
    for _, _, txn_dir, journal_path, journal in sorted(candidates, reverse=True):
        _restore(root, txn_dir, journal, journal_path)
        journal["state"] = "rolled_back"
        _journal_write(journal_path, journal)
        recovered.append(journal.get("id", txn_dir.name))
    if problems: raise RecoveryError("Recovery stopped for preserved journals: " + "; ".join(problems))
    return recovered


def apply_transaction(root, changes, operation="update", validator=None, expected=None, *, modes=None, prune=True):
    """Apply {relative path: bytes|None}; caller must hold vault_lock."""
    root = Path(os.path.abspath(Path(root).expanduser()))
    normalized = {}
    mode_map = {}
    for raw_path, data in changes.items():
        rel = safe_relative(raw_path).as_posix()
        if rel in normalized:
            raise ValidationError("Duplicate transaction path: {}".format(rel))
        if data is not None and not isinstance(data, bytes):
            raise TypeError("transaction values must be bytes or None")
        normalized[rel] = data
    for raw_path, mode in (modes or {}).items():
        rel = safe_relative(raw_path).as_posix()
        if rel in mode_map or rel not in normalized or normalized[rel] is None or type(mode) is not int or not 0 <= mode <= 0o7777:
            raise ValidationError("Invalid mode override for transaction path: {}".format(rel))
        mode_map[rel] = mode
    txn_id = uuid.uuid4().hex
    txns_dir = root / ".nexo" / "transactions"
    if txns_dir.is_symlink():
        raise ValidationError("Refusing to use a symlink for transaction storage.")
    txns_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    _fsync_directory(txns_dir.parent)
    try:
        os.chmod(txns_dir, 0o700)
    except OSError:
        pass
    txn_dir = txns_dir / txn_id
    backup_dir, stage_dir = txn_dir / "backup", txn_dir / "stage"
    txn_dir.mkdir(mode=0o700, exist_ok=True)
    _fsync_directory(txns_dir)
    try:
        os.chmod(txn_dir, 0o700)
    except OSError:
        pass
    try:
        files = []
        ordered = sorted(normalized)
        for special in (".nexo/config.toml", ".nexo/manifest.json"):
            if special in ordered: ordered.remove(special)
        ordered.extend(path for path in (".nexo/config.toml", ".nexo/manifest.json") if path in normalized)
        for rel in ordered:
            data = normalized[rel]
            target = checked_target(root, rel)
            existed = target.exists()
            if existed and not target.is_file():
                raise ValidationError("Transaction target is not a regular file: {}".format(rel))
            current_state = _file_state(root, rel)
            if expected is not None and rel in expected and not _matches_state(current_state, expected[rel]):
                raise ConflictError("File changed after planning; refusing to write: {}".format(rel))
            mode = current_state["mode"]
            created_dirs = []
            parent = target.parent
            while parent != root and not parent.exists():
                created_dirs.append(parent.relative_to(root).as_posix()); parent = parent.parent
            created_dirs.reverse()
            files.append({"path": rel, "existed": existed, "before_sha256": current_state["sha256"], "mode": mode, "after_exists": data is not None, "after_sha256": hashlib.sha256(data).hexdigest() if data is not None else None, "after_mode": None, "after_dev": None, "after_ino": None, "created_dirs": created_dirs, "applied": False})
            if existed:
                backup = backup_dir / rel
                backup.parent.mkdir(parents=True, exist_ok=True)
                _write_durable(backup, target.read_bytes())
                _fsync_directory(backup.parent)
                _fsync_directory_chain(backup.parent, txns_dir)
                if hashlib.sha256(backup.read_bytes()).hexdigest() != current_state["sha256"]:
                    raise ConflictError("File changed while its before-image was being created: {}".format(rel))
            if data is not None:
                staged = stage_dir / rel
                _write_durable(staged, data)
                _fsync_directory_chain(staged.parent, txns_dir)
                desired = mode_map.get(rel, mode if mode is not None else (0o600 if rel.startswith(".nexo/") else 0o644))
                _set_staged_mode(staged, desired)
                _fsync_file(staged)
                staged_info = staged.stat()
                files[-1]["after_mode"] = stat.S_IMODE(staged_info.st_mode)
                files[-1]["after_dev"], files[-1]["after_ino"] = staged_info.st_dev, staged_info.st_ino
        now_ns = time.time_ns()
        journal = {"id": txn_id, "operation": operation, "state": "prepared", "created_at": datetime.now(timezone.utc).isoformat(), "created_ns": now_ns, "files": files}
        journal_path = txn_dir / "journal.json"
        _journal_write(journal_path, journal)
    except BaseException:
        # Nothing was applied and no journal exists: discard private staging.
        if not (txn_dir / "journal.json").exists():
            shutil.rmtree(str(txn_dir), ignore_errors=True)
        raise
    try:
        for item in files:
            current = _file_state(root, item["path"])
            before = {"exists": item["existed"], "sha256": item["before_sha256"], "mode": item["mode"]}
            if not _matches_state(current, before):
                raise ConflictError("File changed during transaction staging; refusing to write: {}".format(item["path"]))
    except BaseException:
        # Includes KeyboardInterrupt: no target has been touched yet.
        journal["state"] = "rolled_back"
        _journal_write(journal_path, journal)
        raise
    journal["state"] = "applying"
    _journal_write(journal_path, journal)
    try:
        for item in files:
            target = checked_target(root, item["path"])
            current = _file_state(root, item["path"])
            before = {"exists": item["existed"], "sha256": item["before_sha256"], "mode": item["mode"]}
            if not _matches_state(current, before):
                item["external_change"] = True
                _journal_write(journal_path, journal)
                raise ConflictError("File changed during transaction commit; preserving it: {}".format(item["path"]))
            data = normalized[item["path"]]
            if data is None:
                if target.exists():
                    target.unlink()
                    _fsync_directory(target.parent)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                os.replace(stage_dir / item["path"], target)
                _fsync_directory(target.parent)
            item["applied"] = True
            _journal_write(journal_path, journal)
        if validator is not None:
            validator()
        journal["state"] = "committed"
        _journal_write(journal_path, journal)
    except BaseException:
        # Includes KeyboardInterrupt: an interrupted commit is rolled back now.
        _restore(root, txn_dir, journal, journal_path)
        journal["state"] = "rolled_back"
        _journal_write(journal_path, journal)
        raise
    if prune:
        _prune_transactions(root, txn_id)
    return txn_id


def rollback_committed(root, transaction_id, validator=None, allowed_operations=("update",)):
    """Revert a completed transaction only while every after-image is unchanged."""
    import re
    from .errors import ConflictError

    if not re.fullmatch(r"[0-9a-f]{32}", transaction_id):
        raise ValidationError("Invalid transaction identifier.")
    root = Path(root)
    with vault_lock(root):
        recover_unfinished(root)
        txn_dir = root / ".nexo" / "transactions" / transaction_id
        journal_path = txn_dir / "journal.json"
        if txn_dir.is_symlink() or journal_path.is_symlink() or not journal_path.is_file():
            raise ValidationError("Transaction journal was not found or is unsafe.")
        try:
            journal = json.loads(journal_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise RecoveryError("Unreadable transaction journal: {}".format(exc)) from exc
        if journal.get("id") != transaction_id or journal.get("state") != "committed" or journal.get("operation") not in allowed_operations:
            raise ConflictError("Only a committed update can be rolled back.")
        changes = {}
        expected = {}
        if not isinstance(journal.get("files"), list):
            raise RecoveryError("Transaction journal has no file list.")
        for item in journal["files"]:
            if not isinstance(item, dict) or not isinstance(item.get("existed"), bool):
                raise RecoveryError("Transaction journal contains an invalid file entry.")
            relative = safe_relative(item.get("path", "")).as_posix()
            target = checked_target(root, relative)
            if item.get("after_exists"):
                current_state = _file_state(root, relative)
                after_state = {"exists": True, "sha256": item.get("after_sha256"), "mode": item.get("after_mode")}
                if not _matches_state(current_state, after_state):
                    raise ConflictError("File changed after the transaction; refusing rollback: {}".format(relative))
                expected[relative] = current_state
            elif target.exists():
                raise ConflictError("Path exists after the transaction; refusing rollback: {}".format(relative))
            else:
                expected[relative] = {"exists": False, "sha256": None, "mode": None}
            if item.get("existed"):
                if not os.path.lexists(txn_dir / "backup"):
                    raise ValidationError("Transaction {} is no longer revertible: its before-images were pruned (only the {} newest updates keep them).".format(transaction_id, KEEP_REVERTIBLE_UPDATES))
                backup = txn_dir / "backup" / relative
                if backup.is_symlink() or not backup.is_file():
                    raise RecoveryError("Rollback before-image is missing or unsafe: {}".format(relative))
                before_image = backup.read_bytes()
                if hashlib.sha256(before_image).hexdigest() != item.get("before_sha256"):
                    raise RecoveryError("Rollback before-image is corrupt: {}".format(relative))
                changes[relative] = before_image
            else:
                changes[relative] = None
        if not changes:
            raise RecoveryError("Transaction journal contains no rollback entries.")
        restore_modes = {item["path"]: item["mode"] for item in journal["files"] if item.get("existed") and item.get("mode") is not None}
        rollback_id = apply_transaction(root, changes, "rollback", validator=validator, expected=expected, modes=restore_modes)
        # The rollback transaction deletes files created by the original update;
        # remove only the now-empty directories recorded by that original journal.
        created_dirs = []
        for item in journal["files"]:
            for relative_dir in item.get("created_dirs", []):
                if relative_dir not in created_dirs:
                    created_dirs.append(relative_dir)
        for relative_dir in reversed(created_dirs):
            directory = checked_target(root, relative_dir)
            try:
                directory.rmdir()
                _fsync_directory(directory.parent)
            except OSError:
                pass
        journal["state"] = "reverted"
        journal["reverted_by"] = rollback_id
        _journal_write(journal_path, journal)
    return {"status": "reverted", "transaction": transaction_id, "rollback_transaction": rollback_id}


KEEP_REVERTIBLE_UPDATES = 10
KEEP_TERMINAL_JOURNALS = 10


def _prune_transactions(root, current_id):
    txns = Path(root) / ".nexo" / "transactions"
    valid = []
    protected = 0
    for directory in txns.iterdir():
        if directory.is_symlink():
            warnings.warn("Preserving symlinked transaction entry: {}".format(directory), RuntimeWarning)
            protected += 1
            continue
        if not directory.is_dir():
            continue
        path = directory / "journal.json"
        if path.is_symlink():
            warnings.warn("Preserving symlinked transaction journal: {}".format(path), RuntimeWarning)
            protected += 1
            continue
        if not path.exists():
            warnings.warn("Preserving transaction without a journal: {}".format(directory), RuntimeWarning)
            protected += 1
            continue
        try:
            journal = json.loads(path.read_text(encoding="utf-8"))
            state = journal["state"]
            stamp = journal.get("created_ns")
            if state not in {"prepared", "applying", "committed", "rolled_back", "reverted"} or ("created_ns" in journal and (type(stamp) is not int or stamp < 0)):
                warnings.warn("Preserving transaction journal with unknown state or invalid timestamp: {}".format(path), RuntimeWarning)
                protected += 1; continue
        except Exception as exc:
            warnings.warn("Preserving unreadable transaction journal {}: {}".format(path, exc), RuntimeWarning)
            protected += 1; continue
        if directory.name == current_id:
            protected += 1
            valid.append((stamp if stamp is not None else -1, str(journal.get("id", directory.name)), directory, journal))
            continue
        if state in {"prepared", "applying"}:
            protected += 1; continue
        valid.append((stamp if stamp is not None else -1, str(journal.get("id", directory.name)), directory, journal))
    valid.sort()
    updates = [entry for entry in valid if entry[3].get("state") == "committed" and entry[3].get("operation") == "update"]
    keep_updates = set(entry[2] for entry in updates[-KEEP_REVERTIBLE_UPDATES:])
    for entry in updates[:-KEEP_REVERTIBLE_UPDATES]:
        backup = entry[2] / "backup"
        if backup.is_symlink():
            warnings.warn("Preserving symlinked transaction backup: {}".format(backup), RuntimeWarning)
        elif backup.exists():
            shutil.rmtree(str(backup))
    terminals = [entry for entry in valid if entry[2] not in keep_updates and entry[2].name != current_id]
    for _, _, directory, _ in terminals[:-KEEP_TERMINAL_JOURNALS]:
        if not directory.is_symlink(): shutil.rmtree(str(directory))


def atomic_write_new(root, relative, data, *, mode=0o644):
    target = checked_target(root, relative)
    if not isinstance(data, bytes) or type(mode) is not int or not 0 <= mode <= 0o7777:
        raise ValidationError("Invalid atomic-create data or mode")
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".nexo-tmp-", dir=str(target.parent))
    created = False
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data); stream.flush(); os.fsync(stream.fileno())
        try:
            os.chmod(temp, mode)
            os.link(temp, target)
            created = True
        except FileExistsError as exc:
            raise ConflictError("Target already exists: {}".format(relative)) from exc
        except OSError as exc:
            if exc.errno not in {errno.EPERM, errno.ENOTSUP, errno.EOPNOTSUPP, errno.EXDEV, errno.ENOSYS}:
                raise
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
            try:
                out_fd = os.open(str(target), flags, mode)
            except FileExistsError as conflict:
                raise ConflictError("Target already exists: {}".format(relative)) from conflict
            created = True
            created_stat = os.fstat(out_fd)
            try:
                with os.fdopen(out_fd, "wb") as stream:
                    stream.write(data); stream.flush(); os.fsync(stream.fileno())
            except Exception:
                try:
                    current = target.lstat()
                    if (created_stat.st_dev, created_stat.st_ino) == (current.st_dev, current.st_ino):
                        target.unlink()
                except FileNotFoundError:
                    pass
                raise
        _fsync_directory_chain(target.parent, Path(root).absolute())
        return target
    finally:
        if os.path.exists(temp): os.unlink(temp)


def atomic_write_new_batch(root, changes, *, mode=0o644):
    normalized = {}
    for raw, data in changes.items():
        rel = safe_relative(raw).as_posix()
        if rel in normalized or not isinstance(data, bytes): raise ValidationError("Invalid batch path or data")
        normalized[rel] = data
    targets = [checked_target(root, rel) for rel in normalized]
    if any(target.exists() for target in targets): raise ConflictError("Batch target already exists")
    created = []
    try:
        for rel in sorted(normalized):
            atomic_write_new(root, rel, normalized[rel], mode=mode); created.append(rel)
    except Exception:
        for rel in reversed(created):
            try: checked_target(root, rel).unlink()
            except OSError: pass
        raise
    return created
