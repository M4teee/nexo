import tempfile
import unittest
from pathlib import Path

from nexo.config import load_project_config, validate_project_config, validate_vault_config
from nexo.errors import ValidationError


class CoreConfigTests(unittest.TestCase):
    def test_strict_vault_and_project_schema_types(self):
        for data, validator in (({"schema_version": True, "product_version": "0.1"}, validate_vault_config), ({"schema_version": True, "name": "x"}, validate_project_config)):
            with self.assertRaises(ValidationError): validator(data)

    def test_project_name_boundaries_and_unknown_keys(self):
        self.assertIs(validate_project_config({"schema_version": 1, "name": "Nexo", "future": 1})["name"], "Nexo")
        for name in ("", "\n", "\r", "\x85", "\u2028", "\u2029", "x" * 201):
            with self.subTest(name=repr(name)), self.assertRaises(ValidationError): validate_project_config({"schema_version": 1, "name": name})

    def test_project_loader_rejects_missing_symlink_and_nonregular(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); missing = root / "missing.toml"
            with self.assertRaises(ValidationError): load_project_config(missing)
            target = root / "config.toml"; target.write_text('schema_version=1\nname="x"\n', encoding="utf-8")
            self.assertEqual(load_project_config(target)["name"], "x")
            link = root / "link.toml"
            link.symlink_to(target)
            with self.assertRaises(ValidationError): load_project_config(link)
            with self.assertRaises(ValidationError): load_project_config(root)

    def test_project_loader_preserves_toml_parse_cause(self):
        with tempfile.TemporaryDirectory() as tmp:
            malformed = Path(tmp) / "broken.toml"
            malformed.write_text("schema_version = [\n", encoding="utf-8")
            with self.assertRaises(ValidationError) as caught:
                load_project_config(malformed)
            self.assertIsNotNone(caught.exception.__cause__)


if __name__ == "__main__":
    unittest.main()
