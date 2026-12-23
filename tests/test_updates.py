import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from nexo import __version__
from nexo.errors import ConflictError, RecoveryError, ValidationError
from nexo.manifest import MANIFEST_PATH, base_path, load_manifest
from nexo.updates import apply_update, plan_update, resolve_conflict, rollback_change, version_key
from nexo.vault import initialize_vault, template_files, validate_vault


class UpdateCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "vault"
        initialize_vault(self.root)
        self.template = template_files()

    def tearDown(self):
        self._tmp.cleanup()

    def upstream(self, changes):
        """Simulate a newer product template; a None value removes the file."""
        template = dict(self.template)
        for path, value in changes.items():
            if value is None:
                template.pop(path)
            else:
                template[path] = value
        return patch("nexo.updates.template_files", return_value=template)

    def read(self, relative):
        return (self.root / relative).read_bytes()


class PlanAndApplyTests(UpdateCase):
    def test_no_changes_is_a_noop_without_transaction(self):
        before = sorted(p.name for p in (self.root / ".nexo" / "transactions").iterdir())
        result = apply_update(self.root)
        self.assertEqual((result["actions"], result["conflicts"], result["transaction"]), ([], [], None))
        self.assertEqual(sorted(p.name for p in (self.root / ".nexo" / "transactions").iterdir()), before)

    def test_plan_is_read_only(self):
        manifest = self.read(MANIFEST_PATH)
        with self.upstream({"Home.md": b"# New home\n"}):
            plan = plan_update(self.root)
        self.assertEqual(plan["actions"], [{"path": "Home.md", "action": "replace"}])
        self.assertTrue(plan["dry_run"])
        self.assertEqual(self.read(MANIFEST_PATH), manifest)

    def test_unchanged_file_is_replaced_and_base_advanced(self):
        with self.upstream({"Home.md": b"# New home\n"}):
            result = apply_update(self.root)
        self.assertTrue(result["ok"])
        self.assertEqual(self.read("Home.md"), b"# New home\n")
        self.assertEqual(self.read(base_path("Home.md")), b"# New home\n")
        validate_vault(self.root)

    def test_edit_made_while_planning_is_never_overwritten(self):
        import nexo.updates as updates
        original = updates.encode_manifest

        def edit_during_planning(manifest):
            (self.root / "Home.md").write_bytes(b"# My edit\n")
            return original(manifest)

        with self.upstream({"Home.md": b"# New home\n"}), patch("nexo.updates.encode_manifest", side_effect=edit_during_planning), self.assertRaises(ConflictError):
            apply_update(self.root)
        self.assertEqual(self.read("Home.md"), b"# My edit\n")
        validate_vault(self.root)

    def test_local_edit_is_kept_and_new_version_written_beside_it(self):
        (self.root / "Home.md").write_bytes(b"my home\n")
        with self.upstream({"Home.md": b"# New home\n"}):
            result = apply_update(self.root)
            self.assertFalse(result["ok"])
            self.assertEqual(result["conflicts"], [{"path": "Home.md", "reason": "local_edits", "artifact": "Home.md.nexo-new"}])
            self.assertEqual(self.read("Home.md"), b"my home\n")
            self.assertEqual(self.read("Home.md.nexo-new"), b"# New home\n")
            # Repeating the update neither fails nor rewrites the artifact.
            again = apply_update(self.root)
            self.assertEqual(again["conflicts"][0]["path"], "Home.md")
            # Deleting the artifact by hand must not break the vault.
            (self.root / "Home.md.nexo-new").unlink()
            validate_vault(self.root)

    def test_resolve_keep_local_and_take_upstream(self):
        (self.root / "Home.md").write_bytes(b"my home\n")
        (self.root / "00-System" / "README.md").write_bytes(b"my readme\n")
        with self.upstream({"Home.md": b"# New home\n", "00-System/README.md": b"new readme\n"}):
            apply_update(self.root)
            kept = resolve_conflict(self.root, "Home.md")
            self.assertEqual((kept["resolution"], kept["artifact_removed"]), ("local", True))
            self.assertEqual(self.read("Home.md"), b"my home\n")
            self.assertFalse((self.root / "Home.md.nexo-new").exists())
            taken = resolve_conflict(self.root, "00-System/README.md", take_upstream=True)
            self.assertEqual(taken["resolution"], "upstream")
            self.assertEqual(self.read("00-System/README.md"), b"new readme\n")
            self.assertTrue(plan_update(self.root)["ok"])
            with self.assertRaises(ValidationError):
                resolve_conflict(self.root, "Home.md")

    def test_edited_artifact_is_never_removed(self):
        (self.root / "Home.md").write_bytes(b"my home\n")
        with self.upstream({"Home.md": b"# New home\n"}):
            apply_update(self.root)
            (self.root / "Home.md.nexo-new").write_bytes(b"notes while merging\n")
            result = resolve_conflict(self.root, "Home.md")
        self.assertFalse(result["artifact_removed"])
        self.assertEqual(self.read("Home.md.nexo-new"), b"notes while merging\n")

    def test_mixed_file_merges_only_the_managed_block(self):
        current = self.read("AGENTS.md").decode("utf-8") + "\nMy own rule.\n"
        (self.root / "AGENTS.md").write_text("Intro.\n" + current, encoding="utf-8", newline="\n")
        new = "<!-- nexo:begin managed -->\nNew managed text.\n<!-- nexo:end managed -->\n".encode("utf-8")
        with self.upstream({"AGENTS.md": new}):
            apply_update(self.root)
        merged = self.read("AGENTS.md").decode("utf-8")
        self.assertIn("Intro.", merged)
        self.assertIn("New managed text.", merged)
        self.assertIn("My own rule.", merged)

    def test_edited_managed_block_is_a_conflict(self):
        text = self.read("AGENTS.md").decode("utf-8").replace("Treat this vault", "Treat MY vault")
        (self.root / "AGENTS.md").write_text(text, encoding="utf-8")
        with self.upstream({"AGENTS.md": b"<!-- nexo:begin managed -->\nx\n<!-- nexo:end managed -->\n"}):
            result = apply_update(self.root)
        self.assertEqual(result["conflicts"][0]["reason"], "managed_block_modified_or_missing")
        self.assertIn("MY vault", self.read("AGENTS.md").decode("utf-8"))

    def test_changed_index_template_is_regenerated_with_its_base(self):
        relative = "00-System/Indexes/Knowledge.md"
        with self.upstream({"00-System/Indexes/Knowledge.md": b"# Knowledge index v2\n"}):
            result = apply_update(self.root)
        self.assertIn({"path": relative, "action": "regenerate"}, result["actions"])
        self.assertEqual(self.read(base_path(relative)), b"# Knowledge index v2\n")
        validate_vault(self.root)

    def test_deleted_product_file_stays_deleted(self):
        (self.root / "10-Inbox" / "Inbox.md").unlink()
        validate_vault(self.root)
        with self.upstream({"10-Inbox/Inbox.md": b"# Inbox v2\n"}):
            result = apply_update(self.root)
        self.assertEqual(result["actions"], [{"path": "10-Inbox/Inbox.md", "action": "keep_deleted"}])
        self.assertFalse((self.root / "10-Inbox" / "Inbox.md").exists())
        validate_vault(self.root)

    def test_new_product_file_is_added_and_existing_user_file_is_not_replaced(self):
        (self.root / "50-Resources" / "Taken.md").write_bytes(b"mine\n")
        with self.upstream({"50-Resources/Guide.md": b"guide\n", "50-Resources/Taken.md": b"product\n"}):
            result = apply_update(self.root)
        self.assertIn({"path": "50-Resources/Guide.md", "action": "add"}, result["actions"])
        self.assertEqual(self.read("50-Resources/Guide.md"), b"guide\n")
        self.assertEqual(result["conflicts"][0]["reason"], "path_exists_but_not_managed")
        self.assertEqual(self.read("50-Resources/Taken.md"), b"mine\n")

    def test_an_update_never_turns_a_plugin_off(self):
        """0.2.0 lists fewer plugins in its template than the version before it: vaults that had both kept neither choice."""
        relative = ".obsidian/community-plugins.json"
        was = self.read(relative)
        for mine in (was, b'["nexo-navigator", "another"]\n'):
            (self.root / relative).write_bytes(mine)
            with self.upstream({relative: b'["only-this-one"]\n'}):
                result = apply_update(self.root)
                self.assertEqual(plan_update(self.root)["actions"], [], "and it is said once")
            self.assertEqual((result["conflicts"], self.read(relative)), ([], mine))
            apply_update(self.root)
        validate_vault(self.root)

    def test_file_removed_from_product_is_released_not_deleted(self):
        with self.upstream({"50-Resources/README.md": None}):
            result = apply_update(self.root)
        self.assertIn({"path": "50-Resources/README.md", "action": "release"}, result["actions"])
        self.assertTrue((self.root / "50-Resources" / "README.md").is_file())
        self.assertNotIn("50-Resources/README.md", load_manifest(self.root)["files"])
        self.assertFalse((self.root / base_path("50-Resources/README.md")).exists())

    def test_newer_vault_is_refused_and_prerelease_versions_parse(self):
        self.assertEqual(version_key("0.2.0rc1"), (0, 2, 0))
        with self.assertRaises(ValidationError):
            version_key("latest")
        for relative in (".nexo/config.toml", MANIFEST_PATH):
            path = self.root / relative
            path.write_text(path.read_text(encoding="utf-8").replace(__version__, "9.0.0"), encoding="utf-8")
        with self.assertRaises(ConflictError):
            plan_update(self.root)


class RollbackTests(UpdateCase):
    def test_rollback_restores_previous_files_and_bases(self):
        with self.upstream({"Home.md": b"# New home\n"}):
            result = apply_update(self.root)
        old = self.template["Home.md"]
        rollback_change(self.root, result["transaction"])
        self.assertEqual(self.read("Home.md"), old)
        self.assertEqual(self.read(base_path("Home.md")), old)
        validate_vault(self.root)

    def test_rollback_refuses_after_later_edits_and_corrupt_backups(self):
        with self.upstream({"Home.md": b"# New home\n"}):
            result = apply_update(self.root)
        (self.root / "Home.md").write_bytes(b"edited after update\n")
        with self.assertRaises(ConflictError):
            rollback_change(self.root, result["transaction"])
        (self.root / "Home.md").write_bytes(b"# New home\n")
        backup = self.root / ".nexo" / "transactions" / result["transaction"] / "backup" / "Home.md"
        backup.write_bytes(b"corrupt\n")
        with self.assertRaisesRegex(RecoveryError, "corrupt"):
            rollback_change(self.root, result["transaction"])
        self.assertEqual(self.read("Home.md"), b"# New home\n")

    def test_only_updates_can_be_rolled_back(self):
        journal_ids = [p.name for p in (self.root / ".nexo" / "transactions").iterdir()]
        with self.assertRaises(ConflictError):
            rollback_change(self.root, journal_ids[0])
        with self.assertRaises(ValidationError):
            rollback_change(self.root, "../../etc")


if __name__ == "__main__":
    unittest.main()
