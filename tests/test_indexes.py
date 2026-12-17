import tempfile
import unittest
from pathlib import Path

from nexo.audit import audit_vault
from nexo.errors import ValidationError
from nexo.indexes import MAX_NOTE_METADATA_BYTES, rebuild_indexes, render_index
from nexo.vault import initialize_vault


class IndexTests(unittest.TestCase):
    def test_index_refuses_symlinked_notes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "vault"
            folder = root / "30-Knowledge"
            folder.mkdir(parents=True)
            outside = Path(tmp) / "outside.md"
            outside.write_text("---\ntitle: external\n---\nprivate\n", encoding="utf-8")
            link = folder / "linked.md"
            try:
                link.symlink_to(outside)
            except OSError as exc:
                self.skipTest("symlink creation unavailable: {}".format(exc))
            with self.assertRaisesRegex(ValidationError, "symlinked note"):
                render_index(root, "Knowledge")

    def test_index_reads_only_a_bounded_frontmatter_prefix(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "vault"
            folder = root / "30-Knowledge"
            folder.mkdir(parents=True)
            note = folder / "large-note.md"
            note.write_bytes(b"---\ncomment: " + b"x" * MAX_NOTE_METADATA_BYTES + b"\ntitle: hidden\n---\n")
            rendered = render_index(root, "Knowledge").decode("utf-8")
            self.assertIn("[[30-Knowledge/large-note|large-note]]", rendered)
            self.assertNotIn("hidden", rendered)

    def test_audit_and_rebuild_report_symlinked_user_notes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "vault"
            initialize_vault(root)
            outside = Path(tmp) / "outside.md"
            outside.write_text("---\ntitle: external\n---\nprivate\n", encoding="utf-8")
            link = root / "30-Knowledge" / "linked.md"
            try:
                link.symlink_to(outside)
            except OSError as exc:
                self.skipTest("symlink creation unavailable: {}".format(exc))
            audit = audit_vault(root)
            self.assertFalse(audit["ok"])
            self.assertIn("symlinked note", " ".join(item["message"] for item in audit["findings"]))
            with self.assertRaisesRegex(ValidationError, "symlinked note"):
                rebuild_indexes(root)

    def test_nested_notes_titles_and_link_labels(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "vault"
            initialize_vault(root)
            folder = root / "30-Knowledge" / "Topic"
            folder.mkdir()
            (folder / "b.md").write_text('---\ntitle: "Pipes | and [[brackets]] \\"quoted\\""\n---\n', encoding="utf-8")
            (root / "30-Knowledge" / "a.md").write_text("no frontmatter\n", encoding="utf-8")
            (root / "30-Knowledge" / ".hidden.md").write_text("x", encoding="utf-8")
            result = rebuild_indexes(root)
            self.assertEqual(result["notes"], 2)
            text = (root / "00-System" / "Indexes" / "Knowledge.md").read_text(encoding="utf-8")
            self.assertIn("- [[30-Knowledge/a|a]]\n- [[30-Knowledge/Topic/b|Pipes - and ((brackets)) \"quoted\"]]", text)
            self.assertIsNone(rebuild_indexes(root)["transaction"])
            self.assertTrue(audit_vault(root)["ok"])


if __name__ == "__main__":
    unittest.main()
