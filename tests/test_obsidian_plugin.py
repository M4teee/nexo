"""The Nexo Navigator Obsidian plugin: build, template, installation into adopted vaults, and its JavaScript tests."""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from nexo import __version__
from nexo.errors import NexoError, ValidationError
from nexo.manifest import load_manifest
from nexo.obsidian import COMMUNITY_PLUGINS, PLUGIN_DIR, PLUGIN_ID, install_plugin, plugin_files
from nexo.vault import adopt_vault, initial_files, initialize_vault, template_files, validate_vault

REPO = Path(__file__).resolve().parents[1]
SRC = str(REPO / "src")
JSC = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc"
# The logic tests run in JavaScriptCore (built into macOS) or in Node.js, whichever is available.
JS_RUNNER = [JSC, "-m"] if os.path.exists(JSC) else ([shutil.which("node")] if shutil.which("node") else None)


def nexo(*args):
    env = dict(os.environ, PYTHONPATH=SRC)
    return subprocess.run([sys.executable, "-m", "nexo", *map(str, args)], capture_output=True, text=True, env=env)


class PluginPackageTests(unittest.TestCase):
    def test_template_ships_the_plugin_enabled(self):
        files = template_files()
        for name in ("main.js", "manifest.json", "styles.css"):
            self.assertIn(PLUGIN_DIR + name, files)
        self.assertEqual(json.loads(files[COMMUNITY_PLUGINS]), [PLUGIN_ID])
        ownership = {path: entry["ownership"] for path, entry in json.loads(initial_files()[".nexo/manifest.json"])["files"].items()}
        self.assertEqual(ownership[PLUGIN_DIR + "main.js"], "managed")

    def test_manifest_matches_the_nexo_version(self):
        manifest = json.loads(plugin_files()[PLUGIN_DIR + "manifest.json"])
        self.assertEqual((manifest["id"], manifest["version"]), (PLUGIN_ID, __version__))

    def test_bundle_has_no_imports_left_and_only_requires_known_modules(self):
        code = plugin_files()[PLUGIN_DIR + "main.js"].decode("utf-8")
        self.assertNotRegex(code, r"(?m)^\s*(import|export)\s")
        self.assertTrue(code.endswith("\n") and not code.endswith("\n\n"), "the bundle must end with exactly one newline")
        self.assertEqual(set(__import__("re").findall(r'require\("([^"]+)"\)', code)), {"obsidian", "electron", "path"})

    @unittest.skipUnless((REPO / "obsidian-plugin" / "src").is_dir() and (REPO / "scripts" / "build_obsidian_plugin.py").is_file(), "plugin sources not present")
    def test_committed_build_matches_the_sources(self):
        spec = importlib.util.spec_from_file_location("build_obsidian_plugin", REPO / "scripts" / "build_obsidian_plugin.py")
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        built = builder.build()
        self.assertEqual(built, builder.build(), "the build must be deterministic")
        for name, data in built.items():
            self.assertEqual(plugin_files()[PLUGIN_DIR + name], data, "{} is out of date: run python3 scripts/build_obsidian_plugin.py".format(name))

    @unittest.skipUnless(JS_RUNNER and (REPO / "obsidian-plugin" / "tests").is_dir(), "no JavaScript engine (JavaScriptCore on macOS, or Node.js) or plugin sources not available")
    def test_javascript_logic_tests_pass(self):
        result = subprocess.run([*JS_RUNNER, str(REPO / "obsidian-plugin" / "tests" / "focus.test.js")], capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout[-2000:] + result.stderr[-2000:])
        self.assertIn(" tests pass", result.stdout)


class InstallTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.root = self.tmp / "vault"
        (self.root / ".obsidian" / "plugins" / "other").mkdir(parents=True)
        (self.root / "Notes").mkdir()
        (self.root / "Notes" / "Idea.md").write_text("# Idea\n", encoding="utf-8")
        (self.root / ".obsidian" / "app.json").write_text('{"showRibbon": false}', encoding="utf-8")
        (self.root / ".obsidian" / "community-plugins.json").write_text('[\n  "other"\n]', encoding="utf-8")
        (self.root / ".obsidian" / "plugins" / "other" / "main.js").write_text("// other", encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def snapshot(self, skip=()):
        return {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob("*") if p.is_file() and ".nexo" not in p.parts and p.relative_to(self.root).as_posix() not in skip}

    def test_installs_into_an_adopted_vault_and_enables_it(self):
        adopt_vault(self.root)
        before = self.snapshot(skip={COMMUNITY_PLUGINS})
        result = install_plugin(self.root)
        self.assertEqual(result["status"], "installed")
        self.assertEqual(result["written"], sorted([COMMUNITY_PLUGINS] + [PLUGIN_DIR + n for n in ("main.js", "manifest.json", "styles.css")]))
        for relative, data in plugin_files().items():
            self.assertEqual((self.root / relative).read_bytes(), data)
        self.assertEqual(json.loads((self.root / COMMUNITY_PLUGINS).read_text()), ["other", PLUGIN_ID])
        after = self.snapshot(skip={COMMUNITY_PLUGINS})
        self.assertEqual({k: v for k, v in after.items() if not k.startswith(PLUGIN_DIR)}, before, "nothing else changes")
        self.assertEqual(load_manifest(self.root)["files"], {}, "the adopted vault still owns all its files")
        validate_vault(self.root)

    def test_second_install_is_a_no_op_and_keeps_plugin_settings(self):
        adopt_vault(self.root)
        install_plugin(self.root)
        (self.root / PLUGIN_DIR / "data.json").write_text('{"focus": "Notes"}', encoding="utf-8")
        result = install_plugin(self.root)
        self.assertEqual((result["status"], result["written"], result["enabled"]), ("up_to_date", [], True))
        self.assertEqual((self.root / PLUGIN_DIR / "data.json").read_text(), '{"focus": "Notes"}')

    def test_update_replaces_an_older_build(self):
        adopt_vault(self.root)
        install_plugin(self.root)
        (self.root / PLUGIN_DIR / "main.js").write_text("// old build", encoding="utf-8")
        result = install_plugin(self.root)
        self.assertEqual(result["written"], [PLUGIN_DIR + "main.js"])
        self.assertEqual((self.root / PLUGIN_DIR / "main.js").read_bytes(), plugin_files()[PLUGIN_DIR + "main.js"])

    def test_no_enable_leaves_community_plugins_alone(self):
        adopt_vault(self.root)
        result = install_plugin(self.root, enable=False)
        self.assertNotIn(COMMUNITY_PLUGINS, result["written"])
        self.assertFalse(result["enabled"])
        self.assertEqual(json.loads((self.root / COMMUNITY_PLUGINS).read_text()), ["other"])

    def test_missing_community_plugins_is_created(self):
        (self.root / COMMUNITY_PLUGINS).unlink()
        adopt_vault(self.root)
        install_plugin(self.root)
        self.assertEqual(json.loads((self.root / COMMUNITY_PLUGINS).read_text()), [PLUGIN_ID])

    def test_invalid_community_plugins_is_refused_without_writing(self):
        adopt_vault(self.root)
        (self.root / COMMUNITY_PLUGINS).write_text('{"not": "a list"}', encoding="utf-8")
        before = self.snapshot()
        with self.assertRaises(ValidationError):
            install_plugin(self.root)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(install_plugin(self.root, enable=False)["status"], "installed")

    def test_symlinked_plugin_directory_is_refused(self):
        adopt_vault(self.root)
        outside = self.tmp / "outside"
        outside.mkdir()
        (self.root / ".obsidian" / "plugins" / PLUGIN_ID).symlink_to(outside, target_is_directory=True)
        with self.assertRaises(ValidationError):
            install_plugin(self.root)
        self.assertEqual(list(outside.iterdir()), [])

    def test_requires_a_nexo_vault(self):
        with self.assertRaises(NexoError):
            install_plugin(self.root)
        self.assertFalse((self.root / PLUGIN_DIR).exists())

    def test_standard_vault_has_it_from_init_and_defers_to_update(self):
        standard = self.tmp / "standard"
        initialize_vault(standard)
        self.assertEqual(json.loads((standard / COMMUNITY_PLUGINS).read_text()), [PLUGIN_ID])
        self.assertEqual(install_plugin(standard)["status"], "up_to_date")
        (standard / PLUGIN_DIR / "styles.css").write_text("/* edited */", encoding="utf-8")
        with self.assertRaises(ValidationError):
            install_plugin(standard)

    def test_cli(self):
        adopt_vault(self.root)
        result = nexo("obsidian", "install", self.root, "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual((payload["status"], payload["plugin"], payload["enabled"]), ("installed", PLUGIN_ID, True))
        self.assertEqual(json.loads(nexo("obsidian", "install", self.root, "--no-enable", "--json").stdout)["status"], "up_to_date")
        missing = nexo("obsidian", "install", self.tmp / "nowhere", "--json")
        self.assertNotEqual(missing.returncode, 0)
        self.assertFalse(json.loads(missing.stdout)["ok"])


if __name__ == "__main__":
    unittest.main()
