import errno
import json
import os
import subprocess
import tempfile
import sys
import time
import unittest
import warnings
from pathlib import Path
from unittest.mock import patch

from nexo.errors import ConflictError, RecoveryError, ValidationError
from nexo import osfiles
from nexo.osfiles import WINDOWS, as_stored
from nexo.paths import checked_target, safe_relative
from nexo.transaction import apply_transaction, recover_unfinished, rollback_committed, vault_lock

# The call that gives a restored file its name: a hard link, or on Windows a rename.
PUBLISH = "nexo.transaction.os.rename" if WINDOWS else "nexo.transaction.os.link"


class PathTests(unittest.TestCase):
    def test_drive_surrogate_and_windows_reserved_names(self):
        from nexo.errors import MissingPathError
        for value in ("C:evil.txt", "C:outside/evil.md", "c:a/b", "C:\\x", chr(0xdcff), "a/" + chr(0xdcff) + ".md", "a\x00b"):
            with self.subTest(value=value), self.assertRaises(ValidationError): safe_relative(value)
        for value in ("src/aux.py", "docs/con.md", "30-Knowledge/10:00.md"):
            safe_relative(value)
        for value in ("aux.py", "x/CON", "Lpt1.txt", "a:b.md", "name.", "CON .txt", "con..."):
            with self.subTest(value=value), self.assertRaises(ValidationError): safe_relative(value, check_windows_reserved=True)
        safe_relative("COM¹", check_windows_reserved=True)
        safe_relative(".CON", check_windows_reserved=True)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(MissingPathError): checked_target(root, "missing", allow_missing=False)

    def test_rejects_absolute_and_traversal_paths(self):
        for value in ("/etc/passwd", "../outside", "a/../../b", "C:\\Users\\name\\file", "", "."):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                safe_relative(value)

    def test_rejects_symlink_components(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            outside = Path(tmp) / "outside"
            root.mkdir()
            outside.mkdir()
            (root / "link").symlink_to(outside, target_is_directory=True)
            with self.assertRaises(ValidationError):
                checked_target(root, "link/file.txt")

    def test_root_and_ancestor_symlink_containment(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp); real = base / "real"; real.mkdir(); (real / "inside").mkdir()
            root_alias = base / "root-alias"
            try:
                root_alias.symlink_to(real, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("directory symlinks are unavailable")
            with self.assertRaises(ValidationError):
                checked_target(root_alias, "note.md")
            ancestor = base / "ancestor"; ancestor.symlink_to(base, target_is_directory=True)
            self.assertTrue(os.path.samefile(checked_target(ancestor / "real", "inside/note.md").parent, real / "inside"))
            (real / "not-a-dir").write_text("x", encoding="utf-8")
            with self.assertRaises(ValidationError) as caught:
                checked_target(real, "not-a-dir/child.md")
            self.assertNotIn("does not exist", str(caught.exception))


class TransactionTests(unittest.TestCase):
    def test_lock_wait_is_bounded_and_reports_conflict(self):
        from nexo.errors import ConflictError
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            code = "from nexo.transaction import vault_lock; import sys;\nwith vault_lock(sys.argv[1], create=True):\n print('locked', flush=True); sys.stdin.read(1)\n"
            holder = subprocess.Popen([sys.executable, "-c", code, str(root)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=os.environ.copy())
            try:
                self.assertEqual(holder.stdout.readline().strip(), b"locked")
                started = time.monotonic()
                with self.assertRaises(ConflictError):
                    with vault_lock(root, timeout=0.2):
                        pass
                self.assertLess(time.monotonic() - started, 5)
            finally:
                holder.stdin.write(b"x")
                holder.stdin.close()
                holder.wait(timeout=5)
                holder.stdout.close()
                holder.stderr.close()

    def test_failure_before_journal_discards_private_staging(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.txt").write_bytes(b"current")
            with vault_lock(root, create=True), self.assertRaises(ConflictError):
                apply_transaction(root, {"a.txt": b"new"}, expected={"a.txt": {"exists": False, "sha256": None, "mode": None}})
            self.assertEqual(list((root / ".nexo" / "transactions").iterdir()), [])
            self.assertEqual((root / "a.txt").read_bytes(), b"current")

    def test_a_crash_at_any_write_leaves_all_or_nothing_and_no_copies(self):
        """The process dies without cleaning up at each durable step in turn; the next command must find one state."""
        before = {"a.md": b"old a", "d/b.md": b"old b", "gone.md": b"old gone"}
        after = {"a.md": b"new a", "d/b.md": b"new b", "new/c.md": b"new c"}
        code = ("import os, sys\nfrom nexo.transaction import apply_transaction, vault_lock\nleft = [int(sys.argv[2])]\n"
                "def dying(real):\n    def call(*args, **kwargs):\n        if not left[0]: os._exit(9)\n        left[0] -= 1\n"
                "        return real(*args, **kwargs)\n    return call\n"
                "with vault_lock(sys.argv[1], create=True):\n"
                "    os.fsync, os.replace, os.rename = dying(os.fsync), dying(os.replace), dying(os.rename)\n"
                "    apply_transaction(sys.argv[1], {!r})\n".format({**after, "gone.md": None}))
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(sys.path))
        seen, step = set(), 0
        while True:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                for rel, data in before.items():
                    (root / rel).parent.mkdir(exist_ok=True)
                    (root / rel).write_bytes(data)
                run = subprocess.run([sys.executable, "-c", code, str(root), str(step)], env=env, capture_output=True)
                self.assertIn(run.returncode, (0, 9), run.stderr)
                died = run.returncode == 9
                with vault_lock(root, create=True):
                    recover_unfinished(root)
                found = {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*")
                         if p.is_file() and ".nexo" not in p.parts}
                self.assertIn(found, (before, after), "mixed after dying at step {}".format(step))
                for txn in (root / ".nexo" / "transactions").glob("*"):
                    self.assertTrue((txn / "journal.json").is_file(), "private copies left at step {}".format(step))
                seen.add(found == after)
            if not died:
                break
            step += 1
        self.assertGreater(step, 20 if WINDOWS else 30)
        self.assertEqual({True, False}, seen)

    def test_copies_without_a_journal_stay_when_the_file_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.md").write_bytes(b"text")
            for name, copy in (("0" * 32, b"text"), ("1" * 32, b"another text"), ("not-ours", b"text")):
                backup = root / ".nexo/transactions" / name / "backup"
                backup.mkdir(parents=True)
                (backup / "a.md").write_bytes(copy)
            with vault_lock(root, create=True):
                recover_unfinished(root)
            self.assertEqual({"1" * 32, "not-ours"}, {p.name for p in (root / ".nexo/transactions").iterdir()})

    def test_metadata_replace_failures_preserve_order_and_restore(self):
        import nexo.transaction as tx
        for failing in (".nexo/config.toml", ".nexo/manifest.json"):
            with self.subTest(failing=failing), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp); (root / ".nexo").mkdir()
                for rel in (".nexo/config.toml", ".nexo/manifest.json"):
                    (root / rel).write_bytes(b"before")
                real_replace = tx.os.replace
                def fail_metadata(src, dst):
                    if Path(dst).as_posix().endswith(failing) and "stage" in str(src): raise OSError("injected metadata failure")
                    return real_replace(src, dst)
                with vault_lock(root), patch("nexo.transaction.os.replace", side_effect=fail_metadata), self.assertRaises(OSError):
                    apply_transaction(root, {".nexo/manifest.json": b"new-m", ".nexo/config.toml": b"new-c"})
                self.assertEqual((root / ".nexo/config.toml").read_bytes(), b"before")
                self.assertEqual((root / ".nexo/manifest.json").read_bytes(), b"before")
                journal = json.loads(next((root / ".nexo/transactions").glob("*/journal.json")).read_text())
                self.assertEqual([x["path"] for x in journal["files"]], [".nexo/config.toml", ".nexo/manifest.json"])

    def test_recovery_and_rollback_refuse_symlinked_backup_parent(self):
        from nexo.errors import RecoveryError
        from nexo.transaction import rollback_committed
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); state = root / ".nexo/transactions"; state.mkdir(parents=True)
            outside = root / "outside"; outside.mkdir(); (outside / "x").write_bytes(b"sensitive")
            txn = state / "recover"; (txn / "backup").mkdir(parents=True)
            (txn / "backup" / "nested").symlink_to(outside, target_is_directory=True)
            (root / "nested").mkdir(); (root / "nested/note").write_bytes(b"after")
            j = {"id":"recover","state":"applying","files":[{"path":"nested/note","existed":True,"before_sha256":"x","mode":420,"after_exists":True,"after_sha256":"y","after_mode":420}]}
            (txn / "journal.json").write_text(json.dumps(j))
            with self.assertRaises(RecoveryError): recover_unfinished(root)
            self.assertEqual((outside / "x").read_bytes(), b"sensitive")
            rollback_id = "a" * 32
            rollback_dir = state / rollback_id; (rollback_dir / "backup").mkdir(parents=True)
            (rollback_dir / "backup" / "nested").symlink_to(outside, target_is_directory=True)
            target = root / "nested/current"; target.write_bytes(b"after")
            item = {"path":"nested/current","existed":True,"before_sha256":"bad","mode":420,"after_exists":True,"after_sha256":__import__("hashlib").sha256(b"after").hexdigest(),"after_mode":target.stat().st_mode & 0o777}
            (rollback_dir / "journal.json").write_text(json.dumps({"id":rollback_id,"operation":"update","state":"committed","files":[item]}))
            with self.assertRaises((RecoveryError, ValidationError)):
                rollback_committed(root, rollback_id)
            self.assertEqual((outside / "x").read_bytes(), b"sensitive")

    @unittest.skipUnless(sys.platform == "darwin", "macOS only")
    def test_the_journal_is_ordered_on_the_drive_and_a_drive_without_support_is_fine(self):
        import nexo.transaction as tx
        for error in (None, OSError(errno.ENOTSUP, "no support")):
            with tempfile.TemporaryDirectory() as tmp, patch("fcntl.fcntl", side_effect=error) as flush:
                apply_transaction(Path(tmp), {"note.md": b"x"}, "test")
                self.assertEqual((Path(tmp) / "note.md").read_bytes(), b"x")
                self.assertEqual({call.args[1] for call in flush.call_args_list}, {tx.osfiles.F_BARRIERFSYNC})
                self.assertGreater(flush.call_count, 1)

    @unittest.skipIf(WINDOWS, "there it is a best effort (test_osfiles)")
    def test_directory_fsync_tolerates_only_documented_unsupported_errors(self):
        import errno
        import nexo.transaction as tx
        with tempfile.TemporaryDirectory() as tmp:
            with patch("nexo.transaction.os.name", "posix"), patch("nexo.transaction.os.open", side_effect=OSError(errno.EINVAL, "unsupported")):
                tx._fsync_directory(Path(tmp))
            with patch("nexo.transaction.os.name", "posix"), patch("nexo.transaction.os.open", side_effect=OSError(errno.EIO, "real failure")):
                with self.assertRaises(OSError): tx._fsync_directory(Path(tmp))

    def test_relative_directory_sync_stops_at_root(self):
        import nexo.transaction as tx
        calls = []
        with patch("nexo.transaction._fsync_directory", side_effect=lambda path: calls.append(Path(path))):
            tx._fsync_directory_chain(Path("relative/root/a/b"), Path("relative/root"))
        self.assertEqual(calls, [Path("relative/root/a/b").absolute(), Path("relative/root/a").absolute(), Path("relative/root").absolute()])

    def test_prune_keeps_ten_revertible_backups_and_protected_journals(self):
        from nexo.transaction import _prune_transactions
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); txns = root / ".nexo/transactions"; txns.mkdir(parents=True)
            for i in range(13):
                d = txns / ("t%02d" % i); (d / "backup").mkdir(parents=True)
                (d / "backup/file").write_text("b")
                (d / "journal.json").write_text(json.dumps({"state":"committed","operation":"update","created_ns":i,"id":"t%02d" % i}))
            for name, state in (("protected", "applying"), ("prepared", "prepared")):
                d = txns / name; d.mkdir(); (d / "journal.json").write_text(json.dumps({"state":state,"files":[]}))
            _prune_transactions(root, "t12")
            self.assertEqual(sum((d / "backup/file").exists() for d in txns.iterdir()), 10)
            self.assertTrue((txns / "protected/journal.json").exists())
            self.assertTrue((txns / "prepared/journal.json").exists())
            for i in range(30):
                d = txns / ("terminal%02d" % i); d.mkdir()
                (d / "journal.json").write_text(json.dumps({"state":"rolled_back","created_ns":100+i,"id":d.name}))
            _prune_transactions(root, "t12")
            self.assertLessEqual(len(list(txns.iterdir())), 20 + 3)

    def test_undoing_does_not_use_up_the_changes_that_can_be_undone(self):
        from nexo.transaction import list_committed
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for n in range(12):
                apply_transaction(root, {"a.md": str(n).encode()}, "calendar", summary="change {}".format(n))
            undone = []
            while True:
                newest = [c for c in list_committed(root, ("calendar",)) if c["can_undo"]]
                if not newest:
                    break
                undone.append(newest[0]["summary"])
                rollback_committed(root, newest[0]["id"], allowed_operations=("calendar",))
            self.assertEqual(undone[:10], ["change {}".format(n) for n in range(11, 1, -1)])

    @unittest.skipIf(WINDOWS, "Nexo makes no hard links there (test_osfiles)")
    def test_a_disk_without_hard_links_is_refused_before_writing(self):
        import errno
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.md").write_text("mine", encoding="utf-8")
            with patch("nexo.transaction.os.link", side_effect=OSError(errno.ENOTSUP, "no")), self.assertRaisesRegex(ValidationError, "no hard links"):
                apply_transaction(root, {"a.md": b"new"})
            self.assertEqual((root / "a.md").read_text(encoding="utf-8"), "mine")
            self.assertEqual(list((root / ".nexo" / "transactions").iterdir()), [])

    def test_prune_keeps_the_backup_of_a_resolved_conflict(self):
        from nexo.transaction import _prune_transactions
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); txns = root / ".nexo/transactions"
            for i in range(20):
                d = txns / ("t%02d" % i); (d / "backup").mkdir(parents=True); (d / "backup/file").write_text("mine")
                (d / "journal.json").write_text(json.dumps({"state": "committed", "operation": "calendar" if i else "resolve", "created_ns": i, "id": d.name}))
            _prune_transactions(root, "t19")
            self.assertTrue((txns / "t00/backup/file").exists())

    def test_a_backup_that_cannot_be_removed_does_not_fail_the_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch("nexo.transaction._remove_old_transactions", side_effect=PermissionError("read only")), \
                    warnings.catch_warnings(record=True) as seen:
                warnings.simplefilter("always")
                apply_transaction(root, {"note.md": b"x"}, "test")
            self.assertEqual((root / "note.md").read_bytes(), b"x")
            self.assertIn("could not be removed", str(seen[0].message))

    def test_prune_keeps_what_a_rollback_did_not_dare_to_delete(self):
        from nexo.transaction import _prune_transactions
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); txns = root / ".nexo/transactions"; txns.mkdir(parents=True)
            for i in range(30):
                d = txns / ("t%02d" % i); d.mkdir()
                item = {0: {"preserved_displaced": True}, 1: {"restore_conflict": True}}.get(i, {})
                (d / "journal.json").write_text(json.dumps({"state": "rolled_back", "created_ns": i, "id": d.name, "files": [item]}))
            (txns / "t02/restore/slot").mkdir(parents=True)
            (txns / "t02/restore/slot/displaced").write_text("the user's version")
            (txns / "t03/restore/slot").mkdir(parents=True)
            _prune_transactions(root, "current")
            kept = {d.name for d in txns.iterdir()}
            self.assertLessEqual({"t00", "t01", "t02"}, kept)
            self.assertNotIn("t03", kept)

    def test_recovery_does_not_restore_a_damaged_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".nexo").mkdir()
            (root / "a.md").write_text("before", encoding="utf-8")
            with vault_lock(root):
                txn = apply_transaction(root, {"a.md": b"after"})
            folder = root / ".nexo" / "transactions" / txn
            journal = json.loads((folder / "journal.json").read_text(encoding="utf-8"))
            (folder / "journal.json").write_text(json.dumps(dict(journal, state="applying")), encoding="utf-8")
            (folder / "backup" / "a.md").write_text("damage", encoding="utf-8")
            with vault_lock(root), self.assertRaisesRegex(RecoveryError, "before-image"):
                recover_unfinished(root)
            self.assertEqual((root / "a.md").read_text(encoding="utf-8"), "after")

    def test_prune_preserves_and_reports_corrupt_unknown_and_bad_timestamp(self):
        import warnings
        from nexo.transaction import _prune_transactions
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); txns = root / ".nexo/transactions"; txns.mkdir(parents=True)
            entries = {"corrupt": "{" , "unknown": json.dumps({"state":"mystery"}), "badtime": json.dumps({"state":"committed","created_ns":True})}
            paths = []
            for name, raw in entries.items():
                d = txns / name; d.mkdir(); path = d / "journal.json"; path.write_text(raw); paths.append((path, raw.encode()))
            missing = txns / "missing-journal"; missing.mkdir()
            external = root / "external-journal"; external.write_text(json.dumps({"state":"rolled_back"}))
            linked = txns / "linked-journal"; linked.mkdir()
            try:
                (linked / "journal.json").symlink_to(external)
            except (OSError, NotImplementedError):
                self.skipTest("file symlinks are unavailable")
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                _prune_transactions(root, "current")
            self.assertEqual(len(caught), 5)
            for path, content in paths: self.assertEqual(path.read_bytes(), content)
            self.assertEqual(external.read_text(), json.dumps({"state":"rolled_back"}))
            self.assertTrue((linked / "journal.json").is_symlink())

    def test_prune_removes_nothing_while_there_is_room(self):
        from nexo.transaction import _prune_transactions
        for finished, undoable, kept in ((9, 0, 9), (12, 0, 10), (9, 5, 10), (3, 12, 10)):
            with self.subTest(finished=finished, undoable=undoable), tempfile.TemporaryDirectory() as tmp:
                txns = Path(tmp) / ".nexo/transactions"
                for i in range(finished + undoable):
                    folder = txns / ("t-%02d" % i)
                    folder.mkdir(parents=True)
                    (folder / "journal.json").write_text(json.dumps({"state": "rolled_back" if i < finished else "committed", "created_ns": i, "id": folder.name}))
                _prune_transactions(Path(tmp), "current")
                self.assertEqual(len(list(txns.iterdir())), kept)

    def test_prune_bound_accounts_for_variable_protected_journals(self):
        import warnings
        from nexo.transaction import _prune_transactions
        for protected_count in (0, 1, 4):
            with self.subTest(protected_count=protected_count), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp); txns = root / ".nexo/transactions"; txns.mkdir(parents=True)
                for i in range(35):
                    directory = txns / ("terminal-%02d" % i); directory.mkdir()
                    (directory / "journal.json").write_text(json.dumps({"state":"rolled_back","created_ns":i,"id":directory.name}))
                protected = []
                for i in range(protected_count):
                    directory = txns / ("unknown-%02d" % i); directory.mkdir()
                    (directory / "journal.json").write_text(json.dumps({"state":"mystery","created_ns":i}))
                    protected.append(directory)
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    _prune_transactions(root, "current")
                self.assertLessEqual(len(list(txns.iterdir())), 20 + protected_count + 1)
                self.assertTrue(all(path.exists() for path in protected))

    def test_nonregular_fifo_transaction_target_rejected(self):
        if not hasattr(os, "mkfifo"):
            self.skipTest("FIFO unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); (root / ".nexo").mkdir(); os.mkfifo(root / "pipe")
            with vault_lock(root), self.assertRaises(ValidationError):
                apply_transaction(root, {"pipe": b"x"})

    def test_final_symlink_transaction_target_is_rejected_without_following(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); (root / ".nexo").mkdir(); outside = root / "outside"; outside.write_bytes(b"keep")
            (root / "link").symlink_to(outside)
            with vault_lock(root), self.assertRaises(ValidationError):
                apply_transaction(root, {"link": b"replace"})
            self.assertEqual(outside.read_bytes(), b"keep")
            self.assertTrue((root / "link").is_symlink())

    def test_atomic_exclusive_create_preserves_existing_and_cleans_owned_failure(self):
        import errno
        import nexo.transaction as tx
        from nexo.errors import ConflictError
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); root.mkdir(exist_ok=True)
            target = root / "present"; target.write_bytes(b"keep"); target.chmod(0o640); mode = target.stat().st_mode & 0o777
            original_link = tx.os.link
            with patch("nexo.transaction.os.link", side_effect=OSError(errno.EPERM, "fallback")), self.assertRaises(ConflictError):
                tx.atomic_write_new(root, "present", b"replace")
            self.assertEqual(target.read_bytes(), b"keep"); self.assertEqual(target.stat().st_mode & 0o777, mode)
            original_open = tx.os.open
            def create_then_fail(path, flags, mode=0o777):
                if str(path).endswith("owned"):
                    return original_open(path, flags, mode)
                return original_open(path, flags, mode)
            with patch("nexo.transaction.os.link", side_effect=OSError(errno.EPERM, "fallback")), patch("nexo.transaction.os.fsync", side_effect=OSError("sync fail")), self.assertRaises(OSError):
                tx.atomic_write_new(root, "owned", b"partial")
            self.assertFalse((root / "owned").exists())
            self.assertEqual(list(root.glob(".nexo-new-*")), [])

    @unittest.skipIf(WINDOWS, "a rename needs no fallback there")
    def test_atomic_fallback_does_not_unlink_replacement_after_write_failure(self):
        import errno
        import nexo.transaction as tx
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); destination = root / "target"
            real_fsync = tx.os.fsync
            def race_then_fail(fd):
                if destination.exists():
                    destination.unlink(); destination.write_bytes(b"replacement")
                    raise OSError("write durability failure")
                return real_fsync(fd)
            with patch("nexo.transaction.os.link", side_effect=OSError(errno.EPERM, "fallback")), patch("nexo.transaction.os.fsync", side_effect=race_then_fail), self.assertRaises(OSError):
                tx.atomic_write_new(root, "target", b"owned")
            self.assertEqual(destination.read_bytes(), b"replacement")
            self.assertEqual(list(root.glob(".nexo-new-*")), [])

    def test_recovery_closes_prepared_journals_and_preserves_unknown_ones(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); saved = []
            for name, state in (("a", "prepared"), ("b", "mystery")):
                path = root / ".nexo/transactions" / name / "journal.json"; path.parent.mkdir(parents=True)
                path.write_text(json.dumps({"id": name, "state": state, "files": []})); saved.append((path, path.read_bytes()))
            with self.assertRaises(RecoveryError): recover_unfinished(root)
            self.assertEqual(json.loads(saved[0][0].read_text())["state"], "rolled_back")
            self.assertEqual(saved[1][0].read_bytes(), saved[1][1])

    def test_created_dirs_recorded_shallow_first_and_pruned_on_rollback(self):
        from nexo.transaction import rollback_committed
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); (root / ".nexo").mkdir(); (root / "existing").mkdir()
            with vault_lock(root): txn = apply_transaction(root, {"existing/a/b/c.txt": b"x"})
            journal = json.loads(next((root / ".nexo/transactions").glob("*/journal.json")).read_text())
            self.assertEqual(journal["files"][0]["created_dirs"], ["existing/a", "existing/a/b"])
            rollback_committed(root, txn)
            self.assertTrue((root / "existing").is_dir()); self.assertFalse((root / "existing/a").exists())

    def test_defaults_modes_journal_order_and_atomic_create(self):
        from nexo.transaction import atomic_write_new, atomic_write_new_batch
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); (root / ".nexo").mkdir()
            with vault_lock(root):
                txn = apply_transaction(root, {"z": b"z", ".nexo/manifest.json": b"m", ".nexo/config.toml": b"c"})
            journal = json.loads(next((root / ".nexo/transactions").glob("*/journal.json")).read_text())
            self.assertIn("created_at", journal); self.assertIs(type(journal["created_ns"]), int)
            self.assertEqual([x["path"] for x in journal["files"]][-2:], [".nexo/config.toml", ".nexo/manifest.json"])
            if not WINDOWS:
                self.assertEqual((root / "z").stat().st_mode & 0o777, 0o644)
                self.assertEqual((root / ".nexo/config.toml").stat().st_mode & 0o777, 0o600)
            atomic_write_new(root, "external/a", b"one")
            self.assertEqual(atomic_write_new_batch(root, {"external/b": b"two", "external/c": b"three"}), ["external/b", "external/c"])
            self.assertFalse((root / ".nexo/transactions" / "external").exists())

    def test_vault_lock_read_only_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "missing"
            with self.assertRaises(ValidationError):
                with vault_lock(root): pass
            self.assertFalse(root.exists())
            plain = Path(tmp) / "plain"; plain.mkdir()
            with self.assertRaises(ValidationError):
                with vault_lock(plain): pass
            self.assertEqual(list(plain.iterdir()), [])

    def test_deleted_file_rollback_restores_original_modes(self):
        from nexo.transaction import rollback_committed
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); (root / ".nexo").mkdir()
            for name, mode in (("a", 0o644), ("b", 0o640)):
                (root / name).write_bytes(name.encode()); (root / name).chmod(mode)
            with vault_lock(root): txn = apply_transaction(root, {"a": None, "b": None})
            rollback_committed(root, txn)
            for name, mode in (("a", 0o644), ("b", 0o640)):
                self.assertEqual((root / name).read_bytes(), name.encode())
                self.assertEqual((root / name).stat().st_mode & 0o777, as_stored(mode))

    def test_chmod_failure_records_observed_mode_and_rollback_restores_before_mode(self):
        from nexo.transaction import rollback_committed
        import nexo.transaction as tx
        for failure in (None, OSError("chmod unavailable")):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp); (root / ".nexo").mkdir(); target = root / "note.md"
                target.write_bytes(b"before"); target.chmod(0o640)
                mode_patch = patch("nexo.transaction.os.chmod", side_effect=failure) if failure else patch("nexo.transaction.os.chmod", return_value=None)
                with mode_patch:
                    with vault_lock(root):
                        txn_id = apply_transaction(root, {"note.md": b"after"})
                    journal = json.loads((root / ".nexo/transactions" / txn_id / "journal.json").read_text())
                    self.assertEqual(journal["files"][0]["after_mode"], as_stored(target.stat().st_mode & 0o7777))
                    rollback_committed(root, txn_id)
                self.assertEqual(target.read_bytes(), b"before")
                self.assertEqual(as_stored(target.stat().st_mode & 0o777), as_stored(0o640))

    def test_mode_map_rejects_invalid_before_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); (root / ".nexo").mkdir()
            with vault_lock(root):
                for modes in ({"new": True}, {"new": -1}, {"other": 0o644}, {"new": 0o10000}):
                    with self.subTest(modes=modes), self.assertRaises(ValidationError): apply_transaction(root, {"new": b"x"}, modes=modes)
            self.assertFalse((root / "new").exists())

    def test_recovery_reports_and_preserves_invalid_journal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); journal = root / ".nexo/transactions/bad/journal.json"
            journal.parent.mkdir(parents=True); journal.write_text(json.dumps({"id":"bad", "state":"committed", "created_ns":True, "files":[]}))
            original = journal.read_bytes()
            with self.assertRaises(RecoveryError): recover_unfinished(root)
            self.assertEqual(journal.read_bytes(), original)

    def test_a_rollback_interrupted_anywhere_can_be_finished(self):
        """Stops the transaction, then its rollback at each of its writes, as a crash or a full disk would."""
        import nexo.transaction as tx
        before = {"a.md": b"mine a", "folder/b.md": b"mine b"}

        class Killed(BaseException):
            pass

        def stop_at(number, error, names=("link", "rename", "replace", "mkdir", "fsync", "open", "unlink", "write")):
            count = [0]

            def wrap(real):
                def call(*args, **kwargs):
                    count[0] += 1
                    if count[0] == number:
                        raise error
                    return real(*args, **kwargs)
                return call
            patches = [patch.object(tx.os, name, wrap(getattr(os, name))) for name in names]
            # the module asks whether the system's own os.open accepts folder descriptors
            patches.append(patch.object(tx.os, "supports_dir_fd", {patches[names.index("open")].new}))
            return count, patches

        def attempt(root, number, error):
            count, patches = stop_at(number, error)
            for item in patches:
                item.start()
            try:
                recover_unfinished(root)
            except (Killed, OSError, RecoveryError):
                pass
            finally:
                for item in patches:
                    item.stop()
            return count[0]

        real_write = tx._journal_write
        for error in (Killed(), OSError(28, "No space left on device")):
            number, reached = 0, True
            while reached:
                number += 1
                with tempfile.TemporaryDirectory() as tmp, self.subTest(error=error, stopped_at=number):
                    root = Path(tmp)
                    for name, data in before.items():
                        (root / name).parent.mkdir(exist_ok=True)
                        (root / name).write_bytes(data)

                    def crash(path, journal):
                        if journal["state"] == "committed":
                            raise Killed()
                        real_write(path, journal)
                    with vault_lock(root, create=True), patch.object(tx, "_journal_write", crash), \
                            patch.object(tx, "_restore", side_effect=Killed()):
                        with self.assertRaises(Killed):
                            apply_transaction(root, {name: b"new" for name in before})
                    self.assertEqual((root / "a.md").read_bytes(), b"new")
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore")
                        reached = attempt(root, number, error) >= number
                        recover_unfinished(root)
                    self.assertEqual({name: (root / name).read_bytes() for name in before}, before)
            self.assertGreater(number, 35 if WINDOWS else 40)  # there a restored file is moved, not linked and unlinked

    def test_staged_mode_is_fsynced_after_chmod_before_commit(self):
        import nexo.transaction as transaction
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "note.md"
            target.write_bytes(b"before")
            target.chmod(0o640)
            events = []
            original_chmod = transaction.os.chmod
            original_fsync_file = transaction._fsync_file
            original_journal_write = transaction._journal_write

            def record_chmod(path, mode):
                result = original_chmod(path, mode)
                if "/stage/" in Path(path).as_posix():
                    events.append("stage-chmod")
                return result

            def record_file_sync(path):
                if "/stage/" in Path(path).as_posix():
                    events.append("stage-fsync")
                return original_fsync_file(path)

            def record_journal(path, journal):
                if journal["state"] == "applying":
                    events.append("applying")
                return original_journal_write(path, journal)

            with vault_lock(root, create=True), patch("nexo.transaction.os.chmod", side_effect=record_chmod), patch("nexo.transaction._fsync_file", side_effect=record_file_sync), patch("nexo.transaction._journal_write", side_effect=record_journal):
                apply_transaction(root, {"note.md": b"after"})

            self.assertLess(events.index("stage-chmod"), events.index("stage-fsync"))
            self.assertLess(events.index("stage-fsync"), events.index("applying"))

    def test_nested_before_images_and_staged_files_are_synced_before_applying(self):
        import nexo.transaction as transaction
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "notes" / "nested" / "a.md"
            target.parent.mkdir(parents=True)
            target.write_bytes(b"before")
            events = []
            original_fsync = transaction._fsync_directory
            original_journal_write = transaction._journal_write

            def record_fsync(path):
                events.append(("fsync", Path(path)))
                return original_fsync(path)

            def record_journal(path, journal):
                if journal["state"] == "applying":
                    events.append(("applying", None))
                return original_journal_write(path, journal)

            with vault_lock(root, create=True), patch("nexo.transaction._fsync_directory", side_effect=record_fsync), patch("nexo.transaction._journal_write", side_effect=record_journal):
                apply_transaction(root, {"notes/nested/a.md": b"after"})

            applying_index = next(i for i, event in enumerate(events) if event[0] == "applying")
            synced_before_commit = {osfiles.shown(path) for kind, path in events[:applying_index] if kind == "fsync"}
            transaction_dirs = list((root / ".nexo" / "transactions").iterdir())
            self.assertEqual(len(transaction_dirs), 1)
            txn_dir = transaction_dirs[0]
            expected_dirs = {
                txn_dir / "backup",
                txn_dir / "backup" / "notes" / "nested",
                txn_dir / "stage",
                txn_dir / "stage" / "notes" / "nested",
                txn_dir,
                txn_dir.parent,
            }
            self.assertTrue({str(path) for path in expected_dirs}.issubset(synced_before_commit))

    def test_expected_snapshot_refuses_to_overwrite_a_newer_edit(self):
        import hashlib
        from nexo.errors import ConflictError
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "note.md"
            target.write_bytes(b"planned")
            expected = {"note.md": {"exists": True, "sha256": hashlib.sha256(b"planned").hexdigest(), "mode": 0o644}}
            target.write_bytes(b"new user edit")
            with vault_lock(root, create=True), self.assertRaises(ConflictError):
                apply_transaction(root, {"note.md": b"product update"}, expected=expected)
            self.assertEqual(target.read_bytes(), b"new user edit")

    def test_an_edit_made_after_staging_stops_the_write_before_any_file_changes(self):
        import nexo.transaction as tx
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("a.md", "b.md"):
                (root / name).write_bytes(b"old")
            real = tx._journal_write

            def edit_once_prepared(path, journal):
                real(path, journal)
                if journal["state"] == "prepared":
                    (root / "b.md").write_bytes(b"typed meanwhile")
            with vault_lock(root, create=True), patch("nexo.transaction._journal_write", side_effect=edit_once_prepared), \
                    self.assertRaisesRegex(ConflictError, "during transaction staging"):
                apply_transaction(root, {"a.md": b"new", "b.md": b"new"})
            self.assertEqual([(root / name).read_bytes() for name in ("a.md", "b.md")], [b"old", b"typed meanwhile"])

    def test_journals_with_a_malformed_entry_are_reported_and_preserved(self):
        good = {"path": "note.md", "existed": True}
        for entry in ("text", {}, {"path": "note.md"}, {"existed": True}, {**good, "path": 3}, {**good, "existed": "yes"}):
            with self.subTest(entry=entry), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "note.md").write_bytes(b"mine")
                journal = root / ".nexo/transactions/bad/journal.json"
                journal.parent.mkdir(parents=True)
                journal.write_text(json.dumps({"id": "bad", "state": "applying", "files": [entry]}))
                original = journal.read_bytes()
                with self.assertRaisesRegex(RecoveryError, "Invalid transaction file entry"):
                    recover_unfinished(root)
                self.assertEqual((journal.read_bytes(), (root / "note.md").read_bytes()), (original, b"mine"))

    def test_rollback_only_accepts_a_committed_update_with_its_own_journal(self):
        from nexo.transaction import rollback_committed
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "note.md").write_bytes(b"old")
            with vault_lock(root, create=True):
                txn_id = apply_transaction(root, {"note.md": b"new"})
            journal = root / ".nexo/transactions" / txn_id / "journal.json"
            good = json.loads(journal.read_text())
            for change in ({"id": "b" * 32}, {"state": "rolled_back"}, {"operation": "degree"}):
                journal.write_text(json.dumps({**good, **change}))
                with self.subTest(change=change), self.assertRaisesRegex(ConflictError, "Only a finished change"):
                    rollback_committed(root, txn_id)
            outside = root / "journal-elsewhere.json"
            outside.write_text(json.dumps(good))
            journal.unlink()
            journal.symlink_to(outside)
            with self.assertRaises((RecoveryError, ValidationError)):
                rollback_committed(root, txn_id)
            self.assertEqual((root / "note.md").read_bytes(), b"new")

    def test_a_file_edited_in_the_middle_of_a_commit_is_not_overwritten(self):
        import nexo.transaction as transaction
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("a.txt", "b.txt"):
                (root / name).write_bytes(b"before")
            original = transaction.os.replace

            def edit_the_next_file(source, destination):
                original(source, destination)
                if str(destination).endswith("a.txt"):
                    (root / "b.txt").write_bytes(b"typed just now")

            with vault_lock(root, create=True):
                with patch("nexo.transaction.os.replace", side_effect=edit_the_next_file), \
                        self.assertRaisesRegex(ConflictError, "changed during transaction commit; preserving it: b.txt"):
                    apply_transaction(root, {"a.txt": b"after", "b.txt": b"after"})
            self.assertEqual((root / "a.txt").read_bytes(), b"before", "nothing is left half done")
            self.assertEqual((root / "b.txt").read_bytes(), b"typed just now")

    def test_commit_failure_preserves_concurrent_edit_and_restores_other_files(self):
        import nexo.transaction as transaction
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.txt").write_bytes(b"before a")
            (root / "b.txt").write_bytes(b"before b")
            original_replace = transaction.os.replace

            def racing_replace(source, destination):
                if str(destination).endswith("b.txt") and "stage" in str(source):
                    Path(destination).write_bytes(b"external edit")
                    raise OSError("synthetic concurrent edit")
                return original_replace(source, destination)

            with vault_lock(root, create=True), patch("nexo.transaction.os.replace", side_effect=racing_replace), self.assertRaises(OSError):
                apply_transaction(root, {"a.txt": b"after a", "b.txt": b"after b"})
            # a.txt was written by the transaction and is restored; b.txt was
            # never written by it, so the concurrent edit stays in place.
            self.assertEqual((root / "a.txt").read_bytes(), b"before a")
            self.assertEqual((root / "b.txt").read_bytes(), b"external edit")
            journal = json.loads(next((root / ".nexo/transactions").glob("*/journal.json")).read_text())
            self.assertEqual(journal["state"], "rolled_back")
            self.assertEqual(recover_unfinished(root), [])

    def test_interruption_after_prepared_journal_rolls_back_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.txt").write_bytes(b"before")
            with vault_lock(root, create=True):
                with patch("nexo.transaction._matches_state", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
                    apply_transaction(root, {"a.txt": b"after"})
                journal = json.loads(next((root / ".nexo/transactions").glob("*/journal.json")).read_text())
                self.assertEqual(journal["state"], "rolled_back")
                self.assertEqual((root / "a.txt").read_bytes(), b"before")
                self.assertEqual(recover_unfinished(root), [])
                apply_transaction(root, {"a.txt": b"after"})
            self.assertEqual((root / "a.txt").read_bytes(), b"after")

    def test_rollback_of_pruned_update_is_reported_as_not_revertible(self):
        import shutil
        from nexo.transaction import rollback_committed
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.txt").write_bytes(b"before")
            with vault_lock(root, create=True):
                txn = apply_transaction(root, {"a.txt": b"after"})
            shutil.rmtree(root / ".nexo/transactions" / txn / "backup")
            with self.assertRaisesRegex(ValidationError, "no longer revertible"):
                rollback_committed(root, txn)
            self.assertEqual((root / "a.txt").read_bytes(), b"after")

    def test_restore_race_preserves_replacement_and_recovery_is_repeatable(self):
        import nexo.transaction as tx
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); target = root / "note.md"; target.write_bytes(b"before")
            with vault_lock(root, create=True):
                txn_id = apply_transaction(root, {"note.md": b"after"}, prune=False)
                txn_dir = root / ".nexo/transactions" / txn_id
                journal_path = txn_dir / "journal.json"
                journal = json.loads(journal_path.read_text())
                journal["state"] = "applying"
                journal_path.write_text(json.dumps(journal))
                temporary = root / "concurrent.tmp"; temporary.write_bytes(b"concurrent replacement")
                real_rename = tx.os.rename; replaced = [False]
                def replace_at_restore(src, dst, **kwargs):
                    if (Path(src).name, Path(dst).name) == ("note.md", "displaced") and not replaced[0]:
                        os.replace(temporary, target); replaced[0] = True
                    return real_rename(src, dst, **kwargs)
                with patch("nexo.transaction.os.rename", side_effect=replace_at_restore), self.assertRaises(RecoveryError):
                    recover_unfinished(root)
                self.assertTrue(replaced[0])
                self.assertEqual(target.read_bytes(), b"before")
                artifacts = list((txn_dir / "restore").glob("*/displaced"))
                self.assertEqual(len(artifacts), 1)
                self.assertEqual(artifacts[0].read_bytes(), b"concurrent replacement")
                with self.assertRaises(RecoveryError):
                    recover_unfinished(root)
                self.assertEqual(artifacts[0].read_bytes(), b"concurrent replacement")
                self.assertEqual(json.loads(journal_path.read_text())["state"], "applying")

    def test_restore_resumes_after_publication_completed_before_error(self):
        import nexo.transaction as tx
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); target = root / "note.md"; target.write_bytes(b"before")
            with vault_lock(root, create=True):
                txn_id = apply_transaction(root, {"note.md": b"after"}, prune=False)
                txn_dir = root / ".nexo/transactions" / txn_id; journal_path = txn_dir / "journal.json"
                journal = json.loads(journal_path.read_text()); journal["state"] = "applying"
                journal_path.write_text(json.dumps(journal))
                real_publish = tx.os.rename if WINDOWS else tx.os.link; raised = [False]
                def publish_then_fail(source, name, **kwargs):
                    result = real_publish(source, name, **kwargs)
                    if Path(name).name == "note.md" and not raised[0]:
                        raised[0] = True
                        raise OSError("lost acknowledgement after the publication")
                    return result
                with patch(PUBLISH, side_effect=publish_then_fail), self.assertRaises(RecoveryError):
                    recover_unfinished(root)
                self.assertEqual(target.read_bytes(), b"before")
                self.assertEqual(len(list((txn_dir / "restore").glob("*/before"))), 0 if WINDOWS else 1)
                with self.assertWarnsRegex(RuntimeWarning, "retained for inspection: note.md"):
                    self.assertEqual(recover_unfinished(root), [txn_id])
                journal = json.loads(journal_path.read_text())
                self.assertEqual((journal["state"], journal["files"][0]["preserved_displaced"]), ("rolled_back", True))
                self.assertEqual([p.name for p in (txn_dir / "restore").glob("*/*")], ["displaced"])
                self.assertEqual(next((txn_dir / "restore").glob("*/displaced")).read_bytes(), b"after")

    def _interrupted(self, root, **item):
        """A transaction that wrote note.md and then stopped before it was committed."""
        (root / "note.md").write_bytes(b"before")
        txn_id = apply_transaction(root, {"note.md": b"after"}, prune=False)
        journal_path = root / ".nexo/transactions" / txn_id / "journal.json"
        journal = json.loads(journal_path.read_text())
        journal["state"] = "applying"
        journal["files"][0].update(item)
        journal_path.write_text(json.dumps(journal))
        return journal_path

    def test_recovery_keeps_an_edit_written_into_the_same_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with vault_lock(root, create=True):
                journal_path = self._interrupted(root)
                with open(root / "note.md", "r+b") as stream:  # same inode, other content
                    stream.write(b"MINE!")
                with self.assertRaisesRegex(RecoveryError, "Concurrent replacement preserved"):
                    recover_unfinished(root)
                kept = next((journal_path.parent / "restore").glob("*/displaced"))
                self.assertEqual(kept.read_bytes(), b"MINE!")
                self.assertTrue(json.loads(journal_path.read_text())["files"][0]["restore_conflict"])
                with self.assertRaises(RecoveryError) as again:
                    recover_unfinished(root)
                self.assertIn(str(kept), str(again.exception), "the message names the file to look at")
                self.assertIn("--accept-conflicts", str(again.exception))
                self.assertEqual(len(recover_unfinished(root, accept_conflicts=True)), 1)
                self.assertEqual(json.loads(journal_path.read_text())["state"], "rolled_back")
                self.assertEqual(kept.read_bytes(), b"MINE!", "accepting deletes nothing")
                self.assertEqual(recover_unfinished(root), [])

    def test_recovery_says_which_files_it_left_as_another_program_wrote_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with vault_lock(root, create=True):
                journal_path = self._interrupted(root)
                journal = json.loads(journal_path.read_text())
                journal["files"][0]["applied"] = False  # the crash came between the rename and this record
                journal_path.write_text(json.dumps(journal))
                (root / "note.md").write_bytes(b"an edit of the user")
                with self.assertWarnsRegex(RuntimeWarning, "note.md was changed by another program"):
                    recover_unfinished(root)
            self.assertEqual((root / "note.md").read_bytes(), b"an edit of the user")

    def test_recovery_without_proof_of_ownership_does_not_move_the_file(self):
        for missing in ({"after_dev": None}, {"after_ino": None}, {"after_exists": False}):
            with self.subTest(missing=missing), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                with vault_lock(root, create=True):
                    self._interrupted(root, **missing)
                    with self.assertRaisesRegex(RecoveryError, "cannot prove ownership"):
                        recover_unfinished(root)
                    self.assertEqual((root / "note.md").read_bytes(), b"after")

    def test_restore_retry_preserves_displaced_inode_modified_after_fsync_failure(self):
        import nexo.transaction as tx
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); target = root / "note.md"; target.write_bytes(b"before")
            with vault_lock(root, create=True):
                txn_id = apply_transaction(root, {"note.md": b"after"}, prune=False)
                txn_dir = root / ".nexo/transactions" / txn_id; journal_path = txn_dir / "journal.json"
                journal = json.loads(journal_path.read_text()); journal["state"] = "applying"
                journal_path.write_text(json.dumps(journal))
                real_publish = tx.os.rename if WINDOWS else tx.os.link; real_fsync = tx._fsync_directory
                linked = [False]; failed = [False]
                def publish_then_track(source, name, **kwargs):
                    result = real_publish(source, name, **kwargs); linked[0] = linked[0] or Path(name).name == "note.md"; return result
                def fail_target_sync(path):
                    if linked[0] and osfiles.shown(path) == str(root) and not failed[0]:
                        failed[0] = True
                        raise OSError("injected sync failure after restore publication")
                    return real_fsync(path)
                with patch(PUBLISH, side_effect=publish_then_track), patch("nexo.transaction._fsync_directory", side_effect=fail_target_sync), self.assertRaises(RecoveryError):
                    recover_unfinished(root)
                self.assertTrue(target.read_bytes() == b"before")
                displaced = next((txn_dir / "restore").glob("*/displaced"))
                displaced.write_bytes(b"concurrent edit to displaced inode")
                self.assertEqual(recover_unfinished(root), [txn_id])
                self.assertEqual(displaced.read_bytes(), b"concurrent edit to displaced inode")
                self.assertEqual(target.read_bytes(), b"before")
                self.assertEqual(json.loads(journal_path.read_text())["state"], "rolled_back")

    @unittest.skipIf(WINDOWS, "a file that is open cannot be replaced there")
    def test_restore_write_failure_cleans_only_its_owned_temporary(self):
        import nexo.transaction as tx
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); target = root / "note.md"; target.write_bytes(b"before")
            with vault_lock(root, create=True):
                txn_id = apply_transaction(root, {"note.md": b"after"}, prune=False)
                txn_dir = root / ".nexo/transactions" / txn_id; journal_path = txn_dir / "journal.json"
                journal = json.loads(journal_path.read_text()); journal["state"] = "applying"
                journal_path.write_text(json.dumps(journal))
                real_write = tx.os.write; replaced = [False]
                def replace_owned_temp(fd, data):
                    if not replaced[0]:
                        real_write(fd, data[:1])
                        slot = next((txn_dir / "restore").iterdir())
                        before = slot / "before"
                        substitute = slot / "replacement"
                        substitute.write_bytes(b"concurrent artifact")
                        os.replace(substitute, before)
                        replaced[0] = True
                        raise OSError("injected restore staging failure")
                    return real_write(fd, data)
                with patch("nexo.transaction.os.write", side_effect=replace_owned_temp), self.assertRaises(RecoveryError):
                    recover_unfinished(root)
                self.assertEqual((next((txn_dir / "restore").iterdir()) / "before").read_bytes(), b"concurrent artifact")
                self.assertFalse(target.exists())
                self.assertEqual((next((txn_dir / "restore").iterdir()) / "displaced").read_bytes(), b"after")
                self.assertFalse(list(root.rglob(".nexo-restore-*")))

    def test_restore_write_failure_removes_its_partial_before_image(self):
        import nexo.transaction as tx
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); target = root / "note.md"; target.write_bytes(b"before")
            with vault_lock(root, create=True):
                txn_id = apply_transaction(root, {"note.md": b"after"}, prune=False)
                txn_dir = root / ".nexo/transactions" / txn_id; journal_path = txn_dir / "journal.json"
                journal = json.loads(journal_path.read_text()); journal["state"] = "applying"
                journal_path.write_text(json.dumps(journal))
                with patch("nexo.transaction.os.write", side_effect=OSError("injected restore staging failure")), self.assertRaises(RecoveryError):
                    recover_unfinished(root)
                self.assertFalse(target.exists())
                self.assertFalse(list((txn_dir / "restore").glob("*/before")))
                self.assertEqual(recover_unfinished(root), [txn_id])
                self.assertEqual(target.read_bytes(), b"before")

    def test_lock_serializes_two_processes_and_releases_after_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first_code = "from nexo.transaction import vault_lock; import sys;\nwith vault_lock(sys.argv[1], create=True):\n print('locked', flush=True); sys.stdin.read(1)\n"
            second_code = "from nexo.transaction import vault_lock; import sys;\nwith vault_lock(sys.argv[1], create=True): print('second', flush=True)\n"
            first = subprocess.Popen([sys.executable, "-c", first_code, str(root)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=os.environ.copy())
            second = None
            try:
                self.assertEqual(first.stdout.readline().strip(), b"locked")
                second = subprocess.Popen([sys.executable, "-c", second_code, str(root)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=os.environ.copy())
                time.sleep(0.15)
                self.assertIsNone(second.poll())
                first.stdin.write(b"x")
                first.stdin.close()
                first.wait(timeout=5)
                stdout, _ = second.communicate(timeout=5)
                self.assertEqual(stdout.strip(), b"second")
            finally:
                if first.poll() is None:
                    first.kill()
                    first.wait(timeout=5)
                if second is not None and second.poll() is None:
                    second.kill()
                    second.wait(timeout=5)
                for stream in (first.stdout, first.stderr, first.stdin):
                    if stream is not None and not stream.closed:
                        stream.close()
                if second is not None:
                    for stream in (second.stdout, second.stderr):
                        if stream is not None and not stream.closed:
                            stream.close()

    def test_validator_failure_rolls_back_all_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "old.txt").write_text("before", encoding="utf-8")

            def fail():
                raise ValueError("synthetic validation failure")

            with vault_lock(root, create=True), self.assertRaises(ValueError):
                apply_transaction(root, {"old.txt": b"after", "new.txt": b"new"}, validator=fail)
            self.assertEqual((root / "old.txt").read_text(encoding="utf-8"), "before")
            self.assertFalse((root / "new.txt").exists())
            journals = list((root / ".nexo" / "transactions").glob("*/journal.json"))
            self.assertEqual(json.loads(journals[0].read_text())['state'], "rolled_back")

    def test_recovery_restores_interrupted_transaction(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            txn = root / ".nexo" / "transactions" / "interrupted"
            backup = txn / "backup" / "notes" / "a.md"
            backup.parent.mkdir(parents=True)
            backup.write_text("original", encoding="utf-8")
            target = root / "notes" / "a.md"
            target.parent.mkdir()
            target.write_text("partial", encoding="utf-8")
            import hashlib
            before_hash = hashlib.sha256(b"original").hexdigest()
            after_hash = hashlib.sha256(b"partial").hexdigest()
            target_info = target.stat()
            (txn / "journal.json").write_text(json.dumps({"id": "interrupted", "state": "applying", "files": [{"path": "notes/a.md", "existed": True, "before_sha256": before_hash, "mode": 420, "after_exists": True, "after_sha256": after_hash, "after_mode": 420, "after_dev": target_info.st_dev, "after_ino": target_info.st_ino, "applied": False}]}), encoding="utf-8")
            with vault_lock(root):
                found = recover_unfinished(root)
            self.assertEqual(found, ["interrupted"])
            self.assertEqual(target.read_text(encoding="utf-8"), "original")

    def test_recovery_orders_multiple_applying_journals_newest_first(self):
        import warnings
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); target = root / "note.md"; target.write_bytes(b"zero")
            with vault_lock(root, create=True):
                older = apply_transaction(root, {"note.md": b"one"}, prune=False)
                newer = apply_transaction(root, {"note.md": b"two"}, prune=False)
                for transaction_id in (older, newer):
                    path = root / ".nexo/transactions" / transaction_id / "journal.json"
                    journal = json.loads(path.read_text()); journal["state"] = "applying"; path.write_text(json.dumps(journal))
                with warnings.catch_warnings(record=True) as caught:
                    warnings.simplefilter("always")
                    self.assertEqual(recover_unfinished(root), [newer, older])
                self.assertEqual(len(caught), 2)
                self.assertEqual(target.read_bytes(), b"zero")

    def test_recovery_sorts_legacy_journals_after_timestamped_journals(self):
        import warnings
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); target = root / "note.md"; target.write_bytes(b"zero")
            with vault_lock(root, create=True):
                older = apply_transaction(root, {"note.md": b"one"}, prune=False)
                newer = apply_transaction(root, {"note.md": b"two"}, prune=False)
                old_path = root / ".nexo/transactions" / older / "journal.json"
                old_journal = json.loads(old_path.read_text()); old_journal.pop("created_ns"); old_journal["state"] = "applying"
                old_path.write_text(json.dumps(old_journal))
                new_path = root / ".nexo/transactions" / newer / "journal.json"
                new_journal = json.loads(new_path.read_text()); new_journal["state"] = "applying"
                new_path.write_text(json.dumps(new_journal))
                with warnings.catch_warnings(record=True) as caught:
                    warnings.simplefilter("always")
                    self.assertEqual(recover_unfinished(root), [newer, older])
                self.assertEqual(len(caught), 2)
                self.assertEqual(target.read_bytes(), b"zero")

    def test_recovery_failure_stops_before_older_journals(self):
        import nexo.transaction as tx
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); target = root / "note.md"; target.write_bytes(b"zero")
            with vault_lock(root, create=True):
                older = apply_transaction(root, {"note.md": b"one"}, prune=False)
                newer = apply_transaction(root, {"note.md": b"two"}, prune=False)
                for transaction_id in (older, newer):
                    path = root / ".nexo/transactions" / transaction_id / "journal.json"
                    journal = json.loads(path.read_text()); journal["state"] = "applying"; path.write_text(json.dumps(journal))
                with patch("nexo.transaction._restore", side_effect=RecoveryError("injected recovery stop")), self.assertRaises(RecoveryError):
                    recover_unfinished(root)
                self.assertEqual(target.read_bytes(), b"two")
                for transaction_id in (older, newer):
                    self.assertEqual(json.loads((root / ".nexo/transactions" / transaction_id / "journal.json").read_text())["state"], "applying")

    def test_recovery_keeps_journal_when_before_image_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            txn = root / ".nexo" / "transactions" / "broken"
            txn.mkdir(parents=True)
            (txn / "journal.json").write_text(json.dumps({"id": "broken", "state": "applying", "files": [{"path": "missing", "existed": True}]}), encoding="utf-8")
            with self.assertRaises(RecoveryError):
                recover_unfinished(root)
            self.assertTrue((txn / "journal.json").is_file())


if __name__ == "__main__":
    unittest.main()
