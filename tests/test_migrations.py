import json
import tempfile
import unittest
from pathlib import Path

from nexo.errors import ConflictError, ValidationError
from nexo.manifest import digest
from nexo.migrations import migrate_config_text, migrate_manifest_data, migrate_vault
from nexo.updates import merge_mixed
from nexo.vault import initialize_vault, validate_vault


class MigrationTests(unittest.TestCase):
    def test_schema_zero_config_migration_preserves_other_settings(self):
        source = 'schema_version = 0\nproduct_version = "0.1.0"\ncustom_field = "keep"\n'
        result = migrate_config_text(source, 0)
        self.assertIn("schema_version = 1", result)
        self.assertIn('custom_field = "keep"', result)

    def test_schema_zero_manifest_renames_legacy_owner_field(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = root / ".nexo" / "base" / "Home.md"
            base.parent.mkdir(parents=True)
            base.write_text("base", encoding="utf-8")
            old = {"schema_version": 0, "product_version": "0.1.0", "files": {"Home.md": {"type": "managed", "sha256": digest(b"local"), "base_sha256": digest(b"base")}}}
            result = migrate_manifest_data(old, root)
            self.assertEqual(result["schema_version"], 1)
            self.assertEqual(result["files"]["Home.md"]["ownership"], "managed")
            self.assertNotIn("type", result["files"]["Home.md"])

    def test_config_marker_accepts_crlf_and_trailing_comment_but_not_ambiguity(self):
        self.assertEqual(migrate_config_text('schema_version = 0 # legacy\r\nproduct_version = "0.1.0"\r\n', 0), 'schema_version = 1 # legacy\r\nproduct_version = "0.1.0"\r\n')
        with self.assertRaises(ValidationError):
            migrate_config_text("schema_version = 0\nschema_version = 0\n", 0)

    def test_schema_zero_vault_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "vault"
            initialize_vault(root)
            config = root / ".nexo" / "config.toml"
            config.write_text(config.read_text(encoding="utf-8").replace("schema_version = 1", "schema_version = 0"), encoding="utf-8")
            manifest_path = root / ".nexo" / "manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["schema_version"] = 0
            for record in manifest["files"].values():
                record["type"] = record.pop("ownership")
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            plan = migrate_vault(root)
            self.assertTrue(plan["dry_run"])
            self.assertFalse(any(key.startswith("_") for key in plan))
            self.assertIn("schema_version = 0", config.read_text(encoding="utf-8"))
            applied = migrate_vault(root, apply=True)
            self.assertTrue(applied["transaction"])
            validate_vault(root)
            self.assertEqual(migrate_vault(root)["status"], "current")

    def test_migration_refuses_missing_base_and_unknown_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old = {"schema_version": 0, "files": {"Home.md": {"type": "managed", "sha256": "x", "base_sha256": "y"}}}
            with self.assertRaises(ValidationError):
                migrate_manifest_data(old, root)
            with self.assertRaises(ConflictError):
                migrate_config_text("schema_version = 5\n", 5)


class MixedFileTests(unittest.TestCase):
    def test_merges_product_block_and_preserves_user_sections(self):
        old = b"before\n<!-- nexo:begin managed -->\nold product\n<!-- nexo:end managed -->\nafter\n"
        new = b"<!-- nexo:begin managed -->\nnew product\n<!-- nexo:end managed -->\n"
        current = b"user intro\n<!-- nexo:begin managed -->\nold product\n<!-- nexo:end managed -->\nuser footer\n"
        merged = merge_mixed(current, old, new)
        self.assertIn(b"user intro", merged)
        self.assertIn(b"new product", merged)
        self.assertIn(b"user footer", merged)

    def test_does_not_merge_if_product_block_was_edited(self):
        base = b"<!-- nexo:begin managed -->\nbase\n<!-- nexo:end managed -->\n"
        current = b"<!-- nexo:begin managed -->\nlocal edit\n<!-- nexo:end managed -->\n"
        new = b"<!-- nexo:begin managed -->\nnew\n<!-- nexo:end managed -->\n"
        self.assertIsNone(merge_mixed(current, base, new))


if __name__ == "__main__":
    unittest.main()
