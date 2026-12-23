import tempfile
import unittest
from pathlib import Path

from nexo.context import bounded_file_text, vault_context
from nexo.errors import ValidationError
from nexo.vault import initialize_vault


class ContextTests(unittest.TestCase):
    def test_context_rejects_symlinked_vault_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "vault"
            outside = Path(tmp) / "private.md"
            root.mkdir()
            outside.write_text("synthetic private content", encoding="utf-8")
            (root / "Home.md").symlink_to(outside)
            with self.assertRaises(ValidationError):
                vault_context(root)

    def test_the_vault_context_hides_credentials(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "vault"
            initialize_vault(root)
            home = root / "Home.md"
            home.write_text(home.read_text(encoding="utf-8") + "\npass" + "word: Tr0ub4dor3xyz\n", encoding="utf-8")
            text = vault_context(root)
        self.assertNotIn("Tr0ub4dor", text)
        self.assertIn("Nexo redacted", text)

    def test_context_file_output_is_bounded(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text("a" * 100_000, encoding="utf-8")
            result = bounded_file_text(root, "README.md")
            self.assertLess(len(result.encode("utf-8")), 33_000)
            self.assertIn("truncated by Nexo", result)


if __name__ == "__main__":
    unittest.main()
