"""Existing vaults with their own layout, user configuration, and extensions."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from nexo.audit import audit_vault
from nexo.config import validate_vault_config
from nexo.errors import ConflictError, ValidationError
from nexo.extensions import load_extension, load_user_config, user_config_path
from nexo.indexes import rebuild_indexes
from nexo.manifest import MANIFEST_PATH
from nexo.notes import create_note
from nexo.updates import apply_update, plan_update
from nexo.vault import CONFIG_PATH, adopt_vault, initialize_vault, validate_vault

SRC = str(Path(__file__).resolve().parents[1] / "src")

EXTENSION = '''
import json, sys
def main(context, argv):
    print(json.dumps({"vault": str(context.vault), "settings": context.settings, "argv": argv}))
    return 3 if argv[:1] == ["fail"] else 0
'''


class CustomVaultTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.root = self.tmp / "vault"
        (self.root / "notes" / "sub").mkdir(parents=True)
        (self.root / "notes" / "sub" / "Idea.md").write_text("---\ntags: [a]\n---\n# Idea\n[[Other]]\n", encoding="utf-8")
        (self.root / "README.md").write_text("# Personal vault\n", encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def snapshot(self):
        return {path.relative_to(self.root).as_posix(): path.read_bytes() for path in self.root.rglob("*") if path.is_file() and ".nexo" not in path.parts}

    def test_adopt_writes_only_nexo_state_and_is_idempotent(self):
        before = self.snapshot()
        result = adopt_vault(self.root, "system/extension.py")
        self.assertEqual(result["status"], "adopted")
        self.assertEqual(self.snapshot(), before)
        config = validate_vault(self.root)["config"]
        self.assertEqual((config["layout"], config["extension"]), ("custom", "system/extension.py"))
        self.assertEqual(adopt_vault(self.root, "system/extension.py")["status"], "already_adopted")
        with self.assertRaises(ConflictError):
            adopt_vault(self.root, "other.py")

    def test_adopt_refuses_standard_vault_and_missing_directory(self):
        standard = self.tmp / "standard"
        initialize_vault(standard)
        with self.assertRaises(ConflictError):
            adopt_vault(standard)
        with self.assertRaises(ValidationError):
            adopt_vault(self.tmp / "missing")

    def test_audit_accepts_custom_layout_and_template_commands_refuse(self):
        adopt_vault(self.root)
        self.assertEqual(audit_vault(self.root), {"ok": True, "findings": []})
        with self.assertRaises(ValidationError):
            rebuild_indexes(self.root)
        with self.assertRaises(ValidationError):
            create_note(self.root, "inbox", "Title")
        self.assertFalse((self.root / "10-Inbox").exists())

    def test_update_never_adds_template_files_and_keeps_layout(self):
        adopt_vault(self.root, "ext.py")
        current = validate_vault(self.root)["config"]["product_version"]
        for relative in (CONFIG_PATH, MANIFEST_PATH):
            path = self.root / relative
            path.write_text(path.read_text(encoding="utf-8").replace(current, "0.0.1"), encoding="utf-8")
        plan = plan_update(self.root)
        self.assertEqual((plan["actions"], plan["conflicts"]), ([], []))
        before = self.snapshot()
        apply_update(self.root)
        self.assertEqual(self.snapshot(), before)
        config = validate_vault(self.root)["config"]
        self.assertEqual((config["layout"], config["extension"]), ("custom", "ext.py"))
        self.assertNotEqual(config["product_version"], "0.0.1")

    def test_config_validation(self):
        base = {"schema_version": 1, "product_version": "0.1.0"}
        for extra in ({"layout": "other"}, {"extension": "x.py"}, {"layout": "custom", "extension": "../x.py"}, {"layout": "custom", "extension": "x.txt"}, {"layout": "custom", "extension": 3}):
            with self.subTest(extra=extra), self.assertRaises(ValidationError):
                validate_vault_config(dict(base, **extra))
        self.assertEqual(validate_vault_config(dict(base, layout="custom", extension="a/b.py"))["extension"], "a/b.py")


class UserConfigAndExtensionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.root = self.tmp / "vault"
        self.root.mkdir()
        (self.root / "ext.py").write_text(EXTENSION, encoding="utf-8")
        adopt_vault(self.root, "ext.py")
        self.config = self.tmp / "config.toml"
        self.config.write_text('vault = {}\n[extension]\nprojects = "~/code"\n'.format(json.dumps(str(self.root))), encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def run_cli(self, *args):
        env = dict(os.environ, PYTHONPATH=SRC, NEXO_CONFIG=str(self.config))
        return subprocess.run([sys.executable, "-m", "nexo", *args], cwd=str(self.tmp), env=env, capture_output=True, text=True)

    def test_config_path_resolution(self):
        with patch.dict(os.environ, {"NEXO_CONFIG": "", "XDG_CONFIG_HOME": str(self.tmp / "xdg")}):
            self.assertEqual(user_config_path(), self.tmp / "xdg" / "nexo" / "config.toml")
        with patch.dict(os.environ, {"NEXO_CONFIG": str(self.config)}):
            self.assertEqual(user_config_path(), self.config)

    def test_user_config_validation(self):
        with self.assertRaises(ValidationError):
            load_user_config(self.tmp / "missing.toml")
        for text in ("", "vault = 3\n", 'vault = "x"\nextension = 1\n', "vault = [\n"):
            self.config.write_text(text, encoding="utf-8")
            with self.subTest(text=text), self.assertRaises(ValidationError):
                load_user_config(self.config)

    def test_run_passes_arguments_untouched_and_returns_exit_code(self):
        result = self.run_cli("run", "status", "--json", "-x")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload, {"vault": str(self.root), "settings": {"projects": "~/code"}, "argv": ["status", "--json", "-x"]})
        self.assertEqual(self.run_cli("run", "fail").returncode, 3)
        self.assertEqual(json.loads(self.run_cli("run", "--help").stdout)["argv"], ["--help"])
        self.assertEqual(list(self.root.rglob("__pycache__")), [])

    def test_run_requires_a_declared_regular_extension(self):
        (self.root / "ext.py").unlink()
        (self.tmp / "outside.py").write_text(EXTENSION, encoding="utf-8")
        (self.root / "ext.py").symlink_to(self.tmp / "outside.py")
        result = self.run_cli("run", "status")
        self.assertEqual(result.returncode, 2)
        self.assertIn("ext.py", result.stderr)
        plain = self.tmp / "plain"
        plain.mkdir()
        adopt_vault(plain)
        self.config.write_text('vault = {}\n'.format(json.dumps(str(plain))), encoding="utf-8")
        with self.assertRaisesRegex(ValidationError, "no extension"):
            load_extension(load_user_config(self.config))

    def test_a_linked_vault_runs_no_extension(self):
        link = self.tmp / "link"
        link.symlink_to(self.root, target_is_directory=True)
        self.config.write_text('vault = {}\n'.format(json.dumps(str(link))), encoding="utf-8")
        with self.assertRaisesRegex(ValidationError, "not a symlink"):
            load_extension(load_user_config(self.config))

    def test_extension_must_define_main(self):
        (self.root / "ext.py").write_text("VALUE = 1\n", encoding="utf-8")
        with self.assertRaisesRegex(ValidationError, "main"):
            load_extension(load_user_config(self.config))

    def test_cli_adopt_reports_json(self):
        other = self.tmp / "other"
        other.mkdir()
        result = self.run_cli("vault", "adopt", str(other), "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "adopted")


if __name__ == "__main__":
    unittest.main()
