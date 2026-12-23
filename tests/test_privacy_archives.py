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

from nexo.archives import build_template_archive, extract_template_archive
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

    def test_places_where_a_secret_used_to_hide(self):
        key = "AKIA" + "IOSFODNN7EXAMPLE"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "data.bin").write_bytes(b"\x00\x01" + key.encode())
            with zipfile.ZipFile(root / "slides.docx", "w") as office:
                office.writestr("word/document.xml", key)
                office.writestr(".env", "x")
            found = {(f["path"], f["kind"]) for f in scan_tree(root)["findings"]}
        self.assertEqual({("data.bin", "aws_access_key"), ("slides.docx!word/document.xml", "aws_access_key"),
                          ("slides.docx!.env", "sensitive_path")}, found)

    def test_the_version_in_the_index_is_scanned_too(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init", "-q"], cwd=tmp, check=True)
            for name in ("deleted.txt", "cleaned.txt"):
                (root / name).write_text("ghp_" + "A" * 36, encoding="utf-8")
            (root / ".env").write_text("x", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=tmp, check=True)
            (root / "deleted.txt").unlink()
            (root / ".env").unlink()
            (root / "cleaned.txt").write_text("clean", encoding="utf-8")
            found = {(f["path"], f["kind"]) for f in scan_tree(root)["findings"]}
        self.assertEqual({("deleted.txt (version in Git's index)", "github_token"), (".env", "sensitive_path"),
                          ("cleaned.txt (version in Git's index)", "github_token")}, found)

    def test_more_token_forms_and_passwords_with_symbols(self):
        secrets = {"gitlab_token": "glpat-" + "a1" * 10, "stripe_key": "sk_live_" + "a1" * 12, "npm_token": "npm_" + "a1" * 18,
                   "json_web_token": ".".join(("eyJ" + "a" * 12, "eyJ" + "b" * 12, "c" * 12)),
                   "credential_assignment": 'pass' + 'word = "My$ecr3t!Pass@1"'}
        harmless = ['password = "$PASSWORD_1!"', 'password = "<your password 1!>"', 'secret = "{secret_1!}"', 'password = input("x")']
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for kind, text in secrets.items():
                (root / kind).write_text(text, encoding="utf-8")
            (root / "harmless").write_text("\n".join(harmless), encoding="utf-8")
            found = {(f["path"], f["kind"]) for f in scan_tree(root)["findings"]}
        self.assertEqual({(kind, kind) for kind in secrets}, found)

    def test_what_a_student_keeps_around(self):
        import gzip
        secrets = {"env": ("credential_assignment", "DB_PASS" + "=hunter2hunter2"), "yaml": ("credential_assignment", "pass" + "word: abc123defg"),
                   "hex": ("credential_assignment", "PRIVATE" + "_KEY=0x" + "a1" * 32), "oauth": ("google_client_secret", "GOCSPX" + "-" + "aB3" * 9),
                   "ics": ("private_calendar_address", "https://calendar.google" + ".com/calendar/ical/ana%40example.com/private-" + "a1" * 16 + "/basic.ics")}
        harmless = ("token: authentication", "token = get_token_from_request(req)", ".sk-fading-circle-container-wrap { }", "password: required",
                    "password = read_password1()")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, (_, text) in secrets.items():
                (root / name).write_text(text, encoding="utf-8")
            (root / "log.gz").write_bytes(gzip.compress(("AKIA" + "ABCDEFGH23456789").encode()))
            (root / "cut.gz").write_bytes(gzip.compress(b"x" * 500)[:20])
            (root / "harmless").write_text("\n".join(harmless), encoding="utf-8")
            found = {(f["path"], f["kind"]) for f in scan_tree(root)["findings"]}
        self.assertEqual({(name, kind) for name, (kind, _) in secrets.items()} | {("log.gz", "aws_access_key"), ("cut.gz", "unreadable_archive")}, found)

    def test_forms_of_secrets_and_code_that_looks_like_them(self):
        from nexo.privacy import redact
        for secret in ("clave" + ": Gatito1234!", "pass" + "word: P@ssw0rd!", "contrase\u00f1a" + ": gato1234", "xapp" + "-1-A0123456789-abcdefghijk",
                       "ntn" + "_" + "a1B2" * 11, "gsk" + "_" + "a1B2" * 12, "MTIzNDU2Nzg5MDEyMzQ1Njc4" + ".GabcdE." + "aB3-" * 8,
                       "token" + "=abcDEF123456.xyz789", "pass" + "word: hunter2", "dop" + "_v1_" + "0a" * 32, "sbp" + "_" + "0a" * 20,
                       "lin" + "_api_" + "a1B2" * 10, "ATATT" + "3xFfGF0" + "a1B2" * 12, "r8" + "_" + "a1B2" * 9 + "x",
                       "https://outlook." + "office365.com/owa/calendar/" + "0a" * 16 + "@example.com/" + "0a" * 20 + "/calendar.ics",
                       "**Pass" + "word:** hunter22", "pass" + "word: `hunter22`", "- **Contrase\u00f1a**: gato1234", "pass" + "word:: hunter22",
                       "dapi" + "0a" * 16, "xai" + "-" + "a1B2" * 20, "pplx" + "-" + "a1B2" * 12,
                       "AGE-SECRET" + "-KEY-1" + "Q3Z7" * 14 + "QQ", "key" + "-" + "0a" * 16,
                       "clave" + " del campus: Perro2024", "contrase\u00f1a" + " de la facultad: `gato1234`", "Pass" + "word for the lab: Zorro-77", "pass" + ": hunter22",
                       "| Pass" + "word | hunter22 |", "| **Cla" + "ve** | `Gatito12` | x |", "dckr" + "_pat_" + "a1B2" * 7, "shpat" + "_" + "0a" * 16,
                       "hvs" + "." + "a1B2" * 8, "1234" + "~" + "a1B2" * 16,
                       "la contrase\u00f1a" + " es Perro2024!", "Contrase\u00f1a" + " SIU Guaran\u00ed: Perro2024", "clave" + " wifi: Perro2024!", "the pass" + "word is Zorro-2024",
                       "API" + " key: " + "a1b2" * 8, "xoxe" + "-1-" + "a1B2" * 8, "xoxe" + ".xoxp-1-" + "a1B2" * 8, "glrt" + "-" + "a1B2" * 5,
                       "whsec" + "_" + "a1B2" * 8, "figd" + "_" + "a1B2" * 10, "pat" + "a1B2c3D4e5F6g7" + "." + "0a" * 32):
            self.assertTrue(redact("a line\n" + secret + "\nafter")[1], secret)
        for code in ("api_key=settings.OPENAI_API_KEY", "GET /users/profile", "password = form.password", "palabra clave: 1.2", "clave: $CLAVE_1!",
                     "password = values[1] * 2", "clave: matem\u00e1tica", "clave: tema12", "password: see 2", "clave de la unidad: capitulo", "| Password | Meaning |", "clave del tema: tema-12", "password for the user: see section",
                     "Clave de lectura: Foucault1975", "| Clave | Tabla1 |", "secret: diffie-hellman-exchange", "secret: chapter-12-the-treasure-island",
                     "la clave es entender el Teorema 12", "API key: see the documentation", "clave primaria: id_alumno", "about 1~2 hours", "| Clave | valor |",
                     'api_key="YOUR_API_KEY_HERE"'):
            with tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / "x").write_text(code, encoding="utf-8")
                self.assertEqual(scan_tree(tmp)["findings"], [], code)

    def test_text_of_two_bytes_without_its_mark(self):
        text = "notes\npass" + "word: hunter22\n"
        with tempfile.TemporaryDirectory() as tmp:
            for encoding in ("utf-16-le", "utf-16-be"):
                (Path(tmp) / encoding).write_bytes(text.encode(encoding))
            self.assertEqual([f["kind"] for f in scan_tree(tmp)["findings"]], ["credential_assignment"] * 2)

    def test_archives_are_opened_two_deep(self):
        inner = b"token=ghp_" + b"A" * 36
        for depth, kinds in ((1, {"github_token", "credential_assignment"}), (2, {"github_token", "credential_assignment"}), (3, {"archive_too_deep"})):
            data = inner
            for n in range(depth):
                out = io.BytesIO()
                with zipfile.ZipFile(out, "w") as archive:
                    archive.writestr("x.zip" if n else "x.txt", data)
                data = out.getvalue()
            with self.subTest(depth=depth), tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / "a.zip").write_bytes(data)
                self.assertEqual({f["kind"] for f in scan_tree(tmp)["findings"]}, kinds)

    def test_an_archive_with_too_many_files(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp, mock.patch("nexo.privacy.MAX_ARCHIVE_MEMBERS", 2):
            for name, count in (("two.zip", 2), ("three.zip", 3)):
                with zipfile.ZipFile(Path(tmp) / name, "w") as archive:
                    for n in range(count):
                        archive.writestr("{}.txt".format(n), "x")
            self.assertEqual(scan_tree(tmp)["findings"], [{"path": "three.zip", "kind": "archive_too_many_files"}])

    def test_another_repository_inside_is_named_as_not_scanned(self):
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            for folder in ("", "inner"):
                subprocess.run(["git", "init", "-q", str(Path(tmp) / folder)], check=True)
                (Path(tmp) / folder / "notes.txt").write_text("text", encoding="utf-8")
            subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-qm", "x", "--allow-empty"],
                           cwd=str(Path(tmp) / "inner"), check=True)
            result = scan_tree(tmp)
        self.assertEqual((result["ok"], result["scanned"], result["not_scanned"]), (True, 1, ["inner"]))

    def test_spanish_labels_count_and_code_that_reads_a_token_does_not(self):
        from nexo.privacy import redact
        self.assertNotIn("Tr0ub4dor3xyz", redact("contrase\u00f1a" + ": Tr0ub4dor3xyz")[0])
        for code in ("token = self.server.pairing", "password = os.environ.get('X')"):
            self.assertEqual(redact(code)[0], code)

    def test_redaction_removes_the_secret_itself(self):
        from nexo.privacy import redact
        body = "\n".join("MIIEpAIBAAKCAQEA" + str(i) * 40 for i in range(6))
        begin, end = "-----BEGIN RSA PRIVATE" + " KEY-----\n", "\n-----END RSA PRIVATE" + " KEY-----"
        cases = {
            "whole key": (begin + body + end, "MIIEp"),
            "cut key": (begin + "Proc-Type: 4,ENCRYPTED\n\n" + body, "MIIEp"),
            "key in JSON": ((begin + body + end).replace("\n", "\\n"), "MIIEp"),
            "two keys, the first cut": (begin + body + "\n" + begin + body + end, "MIIEp"),
            "password with symbols": ("A=1\nDB_PASSWORD" + "=Tr0ub4dor&3xyz\nB=2", "Tr0ub4dor"),
            "bearer": ("Authorization: " + "Bearer abcdef0123456789abcdef", "abcdef0123"),
            "test key": ("sk_test" + "_4eC39HqLyjWDarjtT1zdp7dc", "4eC39"),
            "hugging face": ("hf_" + "abcdefghijklmnopqrstuvwxyzABCDEFGH", "abcdefghijkl"),
            "sendgrid": ("SG." + "abcdefghijklmnopqrst.abcdefghijklmnopqrstuv", "abcdefghijkl"),
            "slack webhook": ("https://hooks.slack" + ".com/services/T00000000/B00000000/abcdefghijklmnop", "abcdefghijkl"),
            "pypi": ("pypi" + "-" + "AgEIcHlwaS5vcmc" * 5, "AgEIcHlwaS5vcmc"),
            "telegram": ("bot 123456789" + ":AA" + "abcdefghijklmnopqrstuvwxyz1234567", "abcdefghijkl"),
            "google access": ("ya29" + ".a0AfH6SMBabcdefghijklmnop", "a0AfH6SMB"),
            "azure": ("AccountKey" + "=" + "abcdEFGH1234" * 7 + "==", "abcdEFGH"),
            "url without a user": ("redis://" + ":hunter2pass@cache:6379/0", "hunter2"),
            "token as the user of a URL": ("https://" + "abcdefghij0123456789abcd@example.com/x.git", "abcdefghij"),
            "option": ("deploy --token" + " hunter2pass --fast", "hunter2"),
            "option with =": ("deploy --db-password" + "=hunter2pass", "hunter2"),
            "curl": ("curl -u" + " ana:hunter2pass https://example.com", "hunter2"),
            "cookie": ("Cookie" + ": session=abcdef0123456789; theme=dark", "abcdef012"),
            "short JSON password": ('{"password"' + ': "hunt3r"}', "hunt3r"),
        }
        for name, (text, secret) in cases.items():
            with self.subTest(name):
                clean, kinds = redact("before\n" + text + "\nafter it all\n")
                self.assertTrue(kinds)
                self.assertNotIn(secret, clean)
                self.assertTrue(clean.startswith("before\n") and clean.endswith("after it all\n"), clean)
        code = ("password = get(1)\nPASSWORD=$HOME1234\nTOKEN_LIMIT=4096\nif secret == x: pass\n"
                "docker run -u 1000:1000 app\nlogin --token <your token>\nlogin --token $TOKEN1\n--token-limit 40960000\n"
                "cookie: string\n{\"password\": \"string\", \"token\": \"${TOKEN1}\"}\nhttps://example.com/a@b\n")
        self.assertEqual(redact(code), (code, []))

    def test_patterns_stay_fast_on_long_lines(self):
        """A quadratic pattern takes minutes on a minified file, or on the output of a check."""
        import time
        from nexo.privacy import redact
        started = time.process_time()  # of this process: a busy machine does not count
        for piece in ("a.", "a-", "token", "eyJ-", "eyJaaaaaaaaaa.", "http://a:", "password=", "sk-", "-----BEGIN ",
                      "-----BEGIN PRIVATE" + " KEY-----", "-----BEGIN PRIVATE" + " KEY-----\nA: b\n", "A_TOKEN", "\n", "Authorization: ",
                      "cookie:", "cookie: a", "--token ", "--token", "-u a:", "-ua", "'password':", "https://a", "00000000:AA", "-"):
            redact(piece * (100_000 // len(piece)))
        self.assertLess(time.process_time() - started, 10)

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
            self.assertEqual(result, {"ok": True, "scanned": 2, "not_scanned": [], "findings": []})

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
