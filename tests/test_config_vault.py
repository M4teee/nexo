import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest.mock import patch

from nexo import academic_calendar, calendar_model, demo, work
from nexo.audit import audit_vault
from nexo.config import validate_vault_config
from nexo.errors import ConflictError, ValidationError
from nexo.manifest import MANIFEST_PATH
from nexo.notes import create_note, slugify
from nexo.transaction import recover_unfinished, vault_lock
from nexo.vault import initialize_vault, validate_vault


class ConfigTests(unittest.TestCase):
    def test_validates_schema_and_rejects_unknown_version(self):
        self.assertEqual(validate_vault_config({"schema_version": 1, "product_version": "0.1.0"})["schema_version"], 1)
        for data in ({"schema_version": 99, "product_version": "0.1.0"}, {"schema_version": True, "product_version": "0.1.0"}, {"schema_version": 1}):
            with self.subTest(data=data), self.assertRaises(ValidationError):
                validate_vault_config(data)


class VaultTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.root = self.tmp / "vault"

    def tearDown(self):
        self._tmp.cleanup()

    def test_init_and_repeated_init_are_idempotent(self):
        first = initialize_vault(self.root)
        home = (self.root / "Home.md").read_bytes()
        second = initialize_vault(self.root)
        self.assertEqual((first["status"], second["status"]), ("initialized", "already_initialized"))
        self.assertEqual(audit_vault(self.root), {"ok": True, "findings": []})
        self.assertEqual((self.root / "Home.md").read_bytes(), home)

    def test_init_refuses_nonempty_target_without_creating_state(self):
        self.root.mkdir()
        (self.root / "keep.md").write_text("keep", encoding="utf-8")
        with self.assertRaises(ConflictError):
            initialize_vault(self.root)
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ["keep.md"])

    def test_init_killed_mid_commit_is_recovered_on_retry(self):
        code = (
            "import os, sys\n"
            "import nexo.transaction as tx\n"
            "real = os.replace\n"
            "def crash(src, dst, *a, **k):\n"
            "    if str(dst).replace(os.sep, '/').endswith('/vault/00-System/README.md'): os._exit(9)\n"
            "    return real(src, dst, *a, **k)\n"
            "tx.os.replace = crash\n"
            "from nexo.vault import initialize_vault\n"
            "initialize_vault(sys.argv[1])\n"
        )
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(sys.path))
        result = subprocess.run([sys.executable, "-c", code, str(self.root)], env=env, capture_output=True)
        self.assertEqual(result.returncode, 9)
        self.assertTrue(any(path.name != ".nexo" for path in self.root.iterdir()))
        self.assertFalse((self.root / MANIFEST_PATH).exists())
        self.assertEqual(initialize_vault(self.root)["status"], "initialized")
        self.assertTrue(audit_vault(self.root)["ok"])

    def test_interrupted_init_is_rolled_back_immediately(self):
        real_replace = os.replace
        calls = []

        def interrupt(source, target, *args, **kwargs):
            calls.append(target)
            if len(calls) == 5:
                raise KeyboardInterrupt
            return real_replace(source, target, *args, **kwargs)

        with patch("nexo.transaction.os.replace", side_effect=interrupt), self.assertRaises(KeyboardInterrupt), warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            initialize_vault(self.root)
        self.assertEqual([path.name for path in self.root.iterdir()], [".nexo"])
        self.assertEqual(initialize_vault(self.root)["status"], "initialized")

    def test_user_notes_and_product_files_can_be_moved_or_deleted(self):
        initialize_vault(self.root)
        created = create_note(self.root, "inbox", "Temporary thought")
        (self.root / created["path"]).unlink()
        (self.root / "10-Inbox" / "Inbox.md").unlink()
        validate_vault(self.root)
        create_note(self.root, "inbox", "Still works")
        audit = audit_vault(self.root)
        self.assertTrue(audit["ok"])
        self.assertEqual([item["path"] for item in audit["findings"]], ["10-Inbox/Inbox.md"])
        self.assertNotIn(created["path"], json.loads((self.root / MANIFEST_PATH).read_text())["files"])

    def test_product_path_replaced_by_directory_or_symlink_is_invalid(self):
        initialize_vault(self.root)
        inbox = self.root / "10-Inbox" / "Inbox.md"
        inbox.unlink()
        inbox.mkdir()
        with self.assertRaisesRegex(ValidationError, "not a regular file"):
            validate_vault(self.root)
        inbox.rmdir()
        outside = self.tmp / "outside.md"
        outside.write_text("synthetic external content", encoding="utf-8")
        inbox.symlink_to(outside)
        with self.assertRaises(ValidationError):
            validate_vault(self.root)
        self.assertFalse(audit_vault(self.root)["ok"])

    def test_manifest_must_register_home_and_use_canonical_paths(self):
        initialize_vault(self.root)
        manifest_path = self.root / MANIFEST_PATH
        original = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest = json.loads(json.dumps(original))
        del manifest["files"]["Home.md"]
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(ValidationError, "does not register Home.md"):
            validate_vault(self.root)
        manifest = json.loads(json.dumps(original))
        manifest["files"]["./Home.md"] = manifest["files"]["Home.md"]
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(ValidationError, "not canonical"):
            validate_vault(self.root)

    def test_audit_opens_the_calendar_the_projects_and_the_degree(self):
        vault = self.root.parent / "demo"
        demo.build(vault)
        work.init(vault, yes=True)
        work.change({"action": "project.create", "id": "p", "name": "P"}, "p", vault, True)
        self.assertEqual(audit_vault(vault)["findings"], [])
        broken = {}
        for path in [*vault.rglob("Inputs.json"), *vault.rglob("Project.json"), *vault.rglob("Progress.json"), *vault.rglob("Plans/*.json")]:
            broken[path] = path.read_bytes()
        self.assertGreaterEqual(len(broken), 4)
        for path, good in broken.items():
            for bad in (b"", good[:len(good) // 2]):
                with self.subTest(path=path.name, size=len(bad)):
                    path.write_bytes(bad)
                    found = [item for item in audit_vault(vault)["findings"] if item["severity"] == "error"]
                    self.assertTrue(found and all(path.name in item["message"] for item in found), found)
            path.write_bytes(good)
        self.assertTrue(audit_vault(vault)["ok"])

    def test_a_damaged_file_says_where_its_previous_version_is(self):
        vault = self.root.parent / "demo"
        demo.build(vault)
        path = next(vault.rglob("Inputs.json"))
        academic_calendar.change({"action": "exception", "id": "w", "from": "2027-02-01", "to": "2027-02-01", "windows": []}, vault, yes=True)
        before = path.read_bytes()
        academic_calendar.change({"action": "exception", "id": "x", "from": "2027-01-01", "to": "2027-01-01", "windows": []}, vault, yes=True)
        path.write_text("{", encoding="utf-8")
        with self.assertRaises(ValidationError) as caught:
            calendar_model.Workspace(vault).load()
        copy = re.search(r"is in (\.nexo/transactions/\w+/backup/\S+Inputs\.json)", str(caught.exception))
        self.assertEqual((vault / copy.group(1)).read_bytes(), before, "the newest one, not any")
        path.chmod(0)
        if not os.access(path, os.R_OK):
            findings = audit_vault(vault)["findings"]
            self.assertEqual([item["severity"] for item in findings], ["error"], findings)
        path.chmod(0o600)

    def test_audit_counts_a_journal_that_cannot_be_read(self):
        initialize_vault(self.root)
        folder = self.root / ".nexo" / "transactions" / ("a" * 32)
        folder.mkdir(parents=True)
        (folder / "journal.json").write_text("{", encoding="utf-8")
        self.assertIn("unreadable", audit_vault(self.root)["findings"][0]["message"])

    def test_audit_reports_unfinished_transactions_and_conflict_artifacts(self):
        initialize_vault(self.root)
        (self.root / "Home.md.nexo-new").write_text("new", encoding="utf-8")
        txn = self.root / ".nexo" / "transactions" / ("a" * 32)
        txn.mkdir()
        (txn / "journal.json").write_text(json.dumps({"id": "a" * 32, "state": "applying", "files": []}), encoding="utf-8")
        findings = {item["path"]: item["severity"] for item in audit_vault(self.root)["findings"]}
        self.assertEqual(findings, {".nexo/transactions/" + "a" * 32: "error", "Home.md.nexo-new": "warning"})
        with vault_lock(self.root):
            self.assertEqual(recover_unfinished(self.root), ["a" * 32])

    def test_operations_on_non_vault_paths_create_nothing(self):
        plain = self.tmp / "plain"
        plain.mkdir()
        with self.assertRaises(ValidationError):
            create_note(plain, "inbox", "Nope")
        with self.assertRaises(ValidationError):
            with vault_lock(self.tmp / "missing"):
                pass
        self.assertEqual(list(plain.iterdir()), [])
        self.assertFalse((self.tmp / "missing").exists())


class NoteTests(unittest.TestCase):
    def test_slugify_keeps_letters_from_any_script_and_avoids_reserved_names(self):
        self.assertEqual(slugify("Análisis de Señales"), "analisis-de-senales")
        self.assertEqual(slugify("日本語 ノート"), "日本語-ノート")
        self.assertEqual(slugify("CON"), "con-note")
        for title in ("!!!", "x" * 101):
            with self.assertRaises(ValidationError):
                slugify(title)

    def test_notes_are_created_once_and_references_need_a_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            initialize_vault(root)
            created = create_note(root, "knowledge", "Useful idea", "A reusable note.")
            text = (root / created["path"]).read_text(encoding="utf-8")
            self.assertIn('title: "Useful idea"', text)
            with self.assertRaises(ConflictError):
                create_note(root, "knowledge", "Useful idea", "Replacement.")
            with self.assertRaises(ValidationError):
                create_note(root, "reference", "Article")
            with self.assertRaises(ValidationError):
                create_note(root, "inbox", "two\nlines")


if __name__ == "__main__":
    unittest.main()
