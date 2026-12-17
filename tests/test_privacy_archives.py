import hashlib
import io
import json
import subprocess
import tarfile
import tempfile
import unittest
import warnings
import zipfile
from pathlib import Path

from nexo.archives import build_template_archive, extract_template_archive, template_archive_bytes
from nexo.errors import ConflictError, ValidationError
from nexo.privacy import scan_tree


class PrivacyTests(unittest.TestCase):
    def test_linked_worktree_git_pointer_is_not_scanned_as_project_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            gitdir = "/Us" + "ers/synthetic/worktrees/project/.git/worktrees/project"
            (root / ".git").write_text("gitdir: {}\n".format(gitdir), encoding="utf-8")
            self.assertEqual(scan_tree(root)["findings"], [])

    def test_nested_git_named_files_are_still_scanned(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            nested = root / "examples"
            nested.mkdir()
            (nested / ".git").write_text("token=ghp_" + "A" * 36, encoding="utf-8")
            findings = scan_tree(root)["findings"]
            self.assertIn({"path": "examples/.git", "kind": "github_token"}, findings)

    def test_secret_detection_does_not_return_matching_value(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            filename = "ghp_" + "A" * 30
            (root / "sample.txt").write_text(("token" + "=" + "SYNTHETIC_CREDENTIAL_123456"), encoding="utf-8")
            result = scan_tree(root)
            self.assertFalse(result["ok"])
            self.assertEqual(result["findings"][0]["kind"], "credential_assignment")
            self.assertNotIn("SYNTHETIC_CREDENTIAL_123456", str(result))
            self.assertNotIn(filename, str(result))

    def test_local_denylist_matches_file_without_reading_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "tree"
            root.mkdir()
            (root / "private.md").write_text("synthetic", encoding="utf-8")
            denylist = Path(tmp) / "denylist.txt"
            denylist.write_text("private.md\n", encoding="utf-8")
            result = scan_tree(root, denylist)
            self.assertEqual(result["findings"][0]["kind"], "local_denylist")

    def test_personal_absolute_paths_include_posix_and_windows_forms(self):
        from nexo.privacy import PERSONAL_PATH
        posix_path = "/" + "Us" + "ers/example/project"
        separator = chr(92)
        windows_path = "C:" + separator + "Us" + "ers" + separator + "example" + separator + "project"
        self.assertIsNotNone(PERSONAL_PATH.search(posix_path))
        self.assertIsNotNone(PERSONAL_PATH.search(windows_path))

    def test_symlink_directories_are_reported_without_following(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            outside = Path(tmp) / "outside"
            root.mkdir()
            outside.mkdir()
            (outside / "secret.txt").write_text("synthetic", encoding="utf-8")
            (root / "link").symlink_to(outside, target_is_directory=True)
            result = scan_tree(root)
            self.assertEqual(result["findings"], [{"path": "link", "kind": "symlink"}])
            self.assertNotIn("secret.txt", str(result))

    def test_zip_scanner_checks_members_without_printing_secret_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "review.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("guide.txt", "token=" + "SYNTHETIC_ARCHIVE_SECRET_123456")
            result = scan_tree(root)
            self.assertFalse(result["ok"])
            self.assertTrue(any(item["path"] == "review.zip!guide.txt" and item["kind"] == "credential_assignment" for item in result["findings"]))
            self.assertNotIn("SYNTHETIC_ARCHIVE_SECRET_123456", str(result))

    def test_zip_scanner_reports_unsupported_compression_without_crashing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "unknown-compression.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("guide.txt", "synthetic")
            data = bytearray(archive.read_bytes())
            local = data.index(b"PK\x03\x04")
            central = data.index(b"PK\x01\x02")
            data[local + 8:local + 10] = (99).to_bytes(2, "little")
            data[central + 10:central + 12] = (99).to_bytes(2, "little")
            archive.write_bytes(data)
            result = scan_tree(root)
            self.assertFalse(result["ok"])
            self.assertTrue(any(item["path"] == "unknown-compression.zip" and item["kind"] == "unreadable_archive" for item in result["findings"]))

    def test_single_file_archive_and_missing_targets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            secret = root / "settings.env"
            secret.write_text("OPENAI_API_KEY=" + "S" * 24 + "\n", encoding="utf-8")
            self.assertIn({"path": "settings.env", "kind": "credential_assignment"}, scan_tree(secret)["findings"])
            with self.assertRaises(ValidationError):
                scan_tree(root / "missing")

    def test_additional_secret_forms(self):
        samples = {
            "config.json": '{"api_key": "' + "k" * 20 + '"}',
            "pat.txt": "github_" + "pat_" + "A" * 40,
            "url.txt": "https://user:" + "hunter2hunter2" + "@example.invalid/repo",
            "key.txt": "-----BEGIN ENCRYPTED " + "PRIVATE KEY-----",
            "pgp.txt": "-----BEGIN PGP " + "PRIVATE KEY BLOCK-----",
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, text in samples.items():
                (root / name).write_text(text, encoding="utf-8")
            (root / "utf16.txt").write_bytes(("token=" + "U" * 20).encode("utf-16"))
            found = {item["path"] for item in scan_tree(root)["findings"]}
            self.assertEqual(found, set(samples) | {"utf16.txt"})

    def test_sensitive_names_and_env_templates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in (".env.local", ".netrc", ".env.example", "server.pem", ".DS_Store"):
                (root / name).write_text("x", encoding="utf-8")
            kinds = {item["path"]: item["kind"] for item in scan_tree(root)["findings"]}
            self.assertEqual(kinds, {".env.local": "sensitive_path", ".netrc": "sensitive_path", "server.pem": "sensitive_path", ".DS_Store": "machine_metadata"})

    def test_tar_and_nested_archives_are_inspected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inner = io.BytesIO()
            with zipfile.ZipFile(inner, "w") as zf:
                zf.writestr("deep.txt", "token=" + "N" * 20)
            payload = inner.getvalue()
            with tarfile.open(root / "dist.tar.gz", "w:gz") as tf:
                info = tarfile.TarInfo("pkg/inner.zip")
                info.size = len(payload)
                tf.addfile(info, io.BytesIO(payload))
            findings = scan_tree(root)["findings"]
            self.assertIn({"path": "dist.tar.gz!pkg/inner.zip!deep.txt", "kind": "credential_assignment"}, findings)

    def test_git_repository_scan_skips_ignored_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            (root / ".gitignore").write_text(".venv/\n", encoding="utf-8")
            (root / ".venv").mkdir()
            (root / ".venv" / "lib.py").write_text("token=" + "V" * 20, encoding="utf-8")
            (root / "app.py").write_text("print('ok')\n", encoding="utf-8")
            result = scan_tree(root)
            self.assertEqual(result, {"ok": True, "scanned": 2, "findings": []})

    def test_scanning_an_ignored_directory_scans_its_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            (root / ".gitignore").write_text("dist/\n", encoding="utf-8")
            (root / "dist").mkdir()
            (root / "dist" / "notes.txt").write_text("token=" + "V" * 20, encoding="utf-8")
            result = scan_tree(root / "dist")
            self.assertEqual(result["scanned"], 1)
            self.assertIn({"path": "notes.txt", "kind": "credential_assignment"}, result["findings"])


class ArchiveTests(unittest.TestCase):
    def test_archive_is_deterministic_and_extracts_clean_template(self):
        with tempfile.TemporaryDirectory() as tmp:
            first, second = Path(tmp) / "one.zip", Path(tmp) / "two.zip"
            build_template_archive(first)
            build_template_archive(second)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            destination = Path(tmp) / "extracted"
            result = extract_template_archive(first, destination)
            self.assertGreater(result["files"], 5)
            self.assertTrue((destination / "Home.md").is_file())
            manifest = json.loads((destination / ".nexo" / "manifest.json").read_text(encoding="utf-8"))
            for relative, record in manifest["files"].items():
                base = (destination / ".nexo" / "base" / relative).read_bytes()
                self.assertEqual(hashlib.sha256(base).hexdigest(), record["base_sha256"])
                self.assertTrue((destination / relative).is_file())
            self.assertTrue(scan_tree(tmp)["ok"])

    def test_archive_rejects_traversal_and_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "bad.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("../outside.txt", "bad")
            with self.assertRaises(ValidationError):
                extract_template_archive(archive, Path(tmp) / "out")

    def test_archive_rejects_symlinks(self):
        import stat
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "symlink.zip"
            link = zipfile.ZipInfo("link")
            link.create_system = 3
            link.external_attr = (stat.S_IFLNK | 0o777) << 16
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr(link, "target")
            with self.assertRaises(ValidationError):
                extract_template_archive(archive, Path(tmp) / "out")

    def test_corrupt_duplicate_and_non_vault_archives_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            corrupt = tmp / "corrupt.zip"
            corrupt.write_bytes(b"not a zip")
            duplicate = tmp / "duplicate.zip"
            with warnings.catch_warnings(), zipfile.ZipFile(duplicate, "w") as zf:
                warnings.simplefilter("ignore", UserWarning)
                zf.writestr("Home.md", "a")
                zf.writestr("Home.md", "b")
            plain = tmp / "plain.zip"
            with zipfile.ZipFile(plain, "w") as zf:
                zf.writestr("notes.md", "not a vault")
            for archive in (corrupt, duplicate, plain):
                with self.subTest(archive=archive.name), self.assertRaises(ValidationError):
                    extract_template_archive(archive, tmp / "out")
                self.assertFalse((tmp / "out").exists())
            self.assertEqual(sorted(p.name for p in tmp.iterdir()), ["corrupt.zip", "duplicate.zip", "plain.zip"])

    def test_published_template_zip_matches_the_packaged_template(self):
        published = Path(__file__).resolve().parents[1] / "downloads" / "nexo-vault-template.zip"
        if not (published.parent.parent / ".git").exists() and not published.exists():
            self.skipTest("source distribution without downloads/")
        self.assertEqual(published.read_bytes(), template_archive_bytes(), "rebuild with: nexo template archive downloads/nexo-vault-template.zip --force")

    def test_archive_refuses_existing_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "template.zip"
            build_template_archive(archive)
            destination = Path(tmp) / "already"
            destination.mkdir()
            with self.assertRaises(ConflictError):
                extract_template_archive(archive, destination)


if __name__ == "__main__":
    unittest.main()
