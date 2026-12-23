"""Nexo Obsidian plugins and CSS snippet: build, template, installation into adopted vaults, and JS tests."""

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from nexo import __version__
from nexo.errors import NexoError, ValidationError
from nexo.manifest import load_manifest
from nexo.obsidian import (
    APPEARANCE,
    COMMUNITY_PLUGINS,
    PLUGIN_DIR,
    PLUGIN_ID,
    SNIPPET_ID,
    SNIPPET_PATH,
    asset_files,
    install_plugin,
    packaged_plugins,
    plugin_files,
    plugin_ids,
)
from nexo.vault import adopt_vault, initial_files, initialize_vault, template_files, validate_vault

REPO = Path(__file__).resolve().parents[1]
SRC = str(REPO / "src")
JSC = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc"
# The logic tests run in JavaScriptCore (built into macOS) or in Node.js, whichever is available.
JS_RUNNER = [JSC, "-m"] if os.path.exists(JSC) else ([shutil.which("node")] if shutil.which("node") else None)
CITY_ID = "nexo-city"
CITY_DIR = ".obsidian/plugins/{}/".format(CITY_ID)


def nexo(*args):
    env = dict(os.environ, PYTHONPATH=SRC)
    return subprocess.run([sys.executable, "-m", "nexo", *map(str, args)], capture_output=True, text=True, env=env)


class PluginPackageTests(unittest.TestCase):
    def test_template_ships_both_plugins_and_snippet_enabled(self):
        files = template_files()
        for plugin_dir in (PLUGIN_DIR, CITY_DIR):
            for name in ("main.js", "manifest.json", "styles.css"):
                self.assertIn(plugin_dir + name, files)
        self.assertIn(SNIPPET_PATH, files)
        self.assertEqual(json.loads(files[COMMUNITY_PLUGINS]), [PLUGIN_ID])  # City is optional
        self.assertEqual(json.loads(files[APPEARANCE]), {"enabledCssSnippets": [SNIPPET_ID]})
        ownership = {
            path: entry["ownership"]
            for path, entry in json.loads(initial_files()[".nexo/manifest.json"])["files"].items()
        }
        self.assertEqual(ownership[PLUGIN_DIR + "main.js"], "managed")
        self.assertEqual(ownership[CITY_DIR + "main.js"], "managed")
        self.assertEqual(ownership[SNIPPET_PATH], "managed")

    def test_packaged_plugins_discovers_sorted_ids_and_matches_nexo_version(self):
        self.assertEqual(plugin_ids(), sorted([CITY_ID, PLUGIN_ID]))
        plugins = packaged_plugins()
        for pid, files in plugins.items():
            manifest = json.loads(files[".obsidian/plugins/{}/manifest.json".format(pid)])
            self.assertEqual((manifest["id"], manifest["version"]), (pid, __version__))

    def test_bundle_has_no_imports_left_and_only_requires_known_modules(self):
        code = plugin_files(PLUGIN_ID)[PLUGIN_DIR + "main.js"].decode("utf-8")
        self.assertNotRegex(code, r"(?m)^\s*(import|export)\s")
        self.assertTrue(code.endswith("\n") and not code.endswith("\n\n"), "the bundle must end with exactly one newline")
        # child_process, fs and os only find and run the nexo command for the degree plan, the study calendar and the
        # project workspace (nothing
        # else is executed): `nexo <command> api` with the command checked against a fixed list
        self.assertEqual(set(re.findall(r'require\("([^"]+)"\)', code)),
                         {"obsidian", "electron", "path", "child_process", "fs", "os"})
        self.assertEqual(re.findall(r'spawn\(([^,]+),\s*(\[[^\]]*\])', code), [("nexo", '[command, "api", "--vault", vault, "--json"]')])
        self.assertIn('const COMMANDS = ["degree", "calendar", "work"];', code)
        self.assertIn("if (!COMMANDS.includes(command))", code)

    @unittest.skipUnless(
        (REPO / "obsidian-plugin" / "src").is_dir() and (REPO / "scripts" / "build_obsidian_plugin.py").is_file(),
        "plugin sources not present",
    )
    def test_committed_build_matches_the_sources(self):
        spec = importlib.util.spec_from_file_location("build_obsidian_plugin", REPO / "scripts" / "build_obsidian_plugin.py")
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        built = builder.build()
        self.assertEqual(built, builder.build(), "the build must be deterministic")
        for name, data in built.items():
            self.assertEqual(
                plugin_files(PLUGIN_ID)[PLUGIN_DIR + name],
                data,
                "{} is out of date: run python3 scripts/build_obsidian_plugin.py".format(name),
            )

    @unittest.skipUnless(
        (REPO / "city" / "plugin" / "main.js").is_file() and (REPO / "scripts" / "build_city_plugin.py").is_file(),
        "city plugin sources not present",
    )
    def test_committed_city_build_matches_the_sources(self):
        spec = importlib.util.spec_from_file_location("build_city_plugin", REPO / "scripts" / "build_city_plugin.py")
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        built = builder.build()
        for name, data in built.items():
            self.assertEqual(
                plugin_files(CITY_ID)[CITY_DIR + name],
                data,
                "{} is out of date: run python3 scripts/build_city_plugin.py".format(name),
            )

    @unittest.skipUnless(
        JS_RUNNER and (REPO / "obsidian-plugin" / "tests").is_dir(),
        "no JavaScript engine (JavaScriptCore on macOS, or Node.js) or plugin sources not available",
    )
    def test_pages_run_in_a_frame_without_obsidians_powers(self):
        """With allow-same-origin, a script injected in a page would reach window.parent and, through it, Node."""
        source = (REPO / "obsidian-plugin" / "src" / "pages.js").read_text(encoding="utf-8")
        values = re.findall(r'setAttribute\("sandbox", "([^"]*)"\)', source)
        self.assertEqual(["allow-scripts allow-forms"], values)
        self.assertNotIn("contentDocument", source)

    def test_javascript_logic_tests_pass(self):
        result = subprocess.run(
            [*JS_RUNNER, str(REPO / "obsidian-plugin" / "tests" / "focus.test.js")],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stdout[-2000:] + result.stderr[-2000:])
        self.assertIn(" tests pass", result.stdout)


class BrowserPagesTests(unittest.TestCase):
    """The pages of obsidian-plugin/tests run by hand in a browser: at least they must be able to load the plugin."""

    def test_the_simulated_obsidian_has_what_the_plugin_calls(self):
        source = "".join(p.read_text(encoding="utf-8") for p in sorted((REPO / "obsidian-plugin" / "src").glob("*.js")))
        used = set(re.findall(r"this\.((?:add|register)[A-Z]\w*)\(", source))
        self.assertIn("addRibbonIcon", used)
        for name in ("obsidian-mock.js", "navigator.html"):
            page = (REPO / "obsidian-plugin" / "tests" / name).read_text(encoding="utf-8")
            self.assertEqual({method for method in used if method + "(" not in page}, set(), name)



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
        (self.root / ".obsidian" / "plugins" / "other" / "data.json").write_text('{"keep": true}', encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def snapshot(self, skip=()):
        return {
            p.relative_to(self.root).as_posix(): p.read_bytes()
            for p in self.root.rglob("*")
            if p.is_file() and ".nexo" not in p.parts and p.relative_to(self.root).as_posix() not in skip
        }

    def test_installs_all_plugins_and_snippet_into_adopted_vault_and_enables_them(self):
        adopt_vault(self.root)
        before = self.snapshot(skip={COMMUNITY_PLUGINS, APPEARANCE})
        result = install_plugin(self.root)
        self.assertEqual(result["status"], "installed")
        expected_written = sorted([COMMUNITY_PLUGINS, APPEARANCE] + list(asset_files()))
        self.assertEqual(result["written"], expected_written)
        for relative, data in asset_files().items():
            self.assertEqual((self.root / relative).read_bytes(), data)
        self.assertEqual(json.loads((self.root / COMMUNITY_PLUGINS).read_text()), ["other", CITY_ID, PLUGIN_ID])
        self.assertEqual(json.loads((self.root / APPEARANCE).read_text()), {"enabledCssSnippets": [SNIPPET_ID]})
        self.assertEqual(result["plugin"], PLUGIN_ID)
        self.assertEqual(result["version"], __version__)
        self.assertEqual(
            [entry["id"] for entry in result["plugins"]],
            [CITY_ID, PLUGIN_ID],
        )
        for entry in result["plugins"]:
            self.assertEqual(entry["version"], __version__)
            self.assertEqual(entry["path"], str(self.root / ".obsidian" / "plugins" / entry["id"]))
        after = self.snapshot(skip={COMMUNITY_PLUGINS, APPEARANCE})
        installed_prefixes = (PLUGIN_DIR, CITY_DIR)
        unchanged_after = {
            k: v
            for k, v in after.items()
            if not k.startswith(installed_prefixes) and k != SNIPPET_PATH
        }
        self.assertEqual(unchanged_after, before, "nothing else changes")
        self.assertEqual(load_manifest(self.root)["files"], {}, "the adopted vault still owns all its files")
        validate_vault(self.root)

    def test_second_install_is_a_no_op_and_keeps_plugin_settings(self):
        adopt_vault(self.root)
        install_plugin(self.root)
        (self.root / PLUGIN_DIR / "data.json").write_text('{"focus": "Notes"}', encoding="utf-8")
        (self.root / CITY_DIR / "data.json").write_text('{"camera": [1, 2, 3]}', encoding="utf-8")
        result = install_plugin(self.root)
        self.assertEqual((result["status"], result["written"], result["enabled"]), ("up_to_date", [], True))
        self.assertEqual((self.root / PLUGIN_DIR / "data.json").read_text(), '{"focus": "Notes"}')
        self.assertEqual((self.root / CITY_DIR / "data.json").read_text(), '{"camera": [1, 2, 3]}')

    def test_update_replaces_older_plugin_and_snippet_files(self):
        adopt_vault(self.root)
        install_plugin(self.root)
        (self.root / PLUGIN_DIR / "main.js").write_text("// old build", encoding="utf-8")
        (self.root / CITY_DIR / "styles.css").write_text("/* old city */", encoding="utf-8")
        (self.root / SNIPPET_PATH).write_text("/* old snippet */", encoding="utf-8")
        result = install_plugin(self.root)
        self.assertEqual(result["written"], sorted([PLUGIN_DIR + "main.js", CITY_DIR + "styles.css", SNIPPET_PATH]))
        for relative, data in asset_files().items():
            self.assertEqual((self.root / relative).read_bytes(), data)

    def test_no_enable_leaves_community_plugins_and_appearance_alone(self):
        adopt_vault(self.root)
        (self.root / APPEARANCE).write_text('{"theme": "obsidian"}\n', encoding="utf-8")
        result = install_plugin(self.root, enable=False)
        self.assertNotIn(COMMUNITY_PLUGINS, result["written"])
        self.assertNotIn(APPEARANCE, result["written"])
        self.assertFalse(result["enabled"])
        self.assertEqual(json.loads((self.root / COMMUNITY_PLUGINS).read_text()), ["other"])
        self.assertEqual((self.root / APPEARANCE).read_text(), '{"theme": "obsidian"}\n')

    def test_missing_community_plugins_and_appearance_are_created(self):
        (self.root / COMMUNITY_PLUGINS).unlink()
        adopt_vault(self.root)
        install_plugin(self.root)
        self.assertEqual(json.loads((self.root / COMMUNITY_PLUGINS).read_text()), [CITY_ID, PLUGIN_ID])
        self.assertEqual(json.loads((self.root / APPEARANCE).read_text()), {"enabledCssSnippets": [SNIPPET_ID]})

    def test_appearance_preserves_other_keys_and_key_order(self):
        adopt_vault(self.root)
        raw = json.dumps(
            {
                "accentColor": "#112233",
                "baseFontSize": 16,
                "enabledCssSnippets": ["custom-snippet"],
                "theme": "moonstone",
            },
            indent=2,
        )
        (self.root / APPEARANCE).write_text(raw + "\n", encoding="utf-8")
        install_plugin(self.root)
        updated = json.loads((self.root / APPEARANCE).read_text(encoding="utf-8"))
        self.assertEqual(list(updated.keys()), ["accentColor", "baseFontSize", "enabledCssSnippets", "theme"])
        self.assertEqual(updated["accentColor"], "#112233")
        self.assertEqual(updated["baseFontSize"], 16)
        self.assertEqual(updated["theme"], "moonstone")
        self.assertEqual(updated["enabledCssSnippets"], ["custom-snippet", SNIPPET_ID])

    def test_appearance_adds_enabled_css_snippets_when_key_absent(self):
        adopt_vault(self.root)
        (self.root / APPEARANCE).write_text('{\n  "theme": "obsidian",\n  "cssTheme": "Minimal"\n}\n', encoding="utf-8")
        install_plugin(self.root)
        updated = json.loads((self.root / APPEARANCE).read_text(encoding="utf-8"))
        self.assertEqual(list(updated.keys()), ["theme", "cssTheme", "enabledCssSnippets"])
        self.assertEqual(updated["enabledCssSnippets"], [SNIPPET_ID])

    def test_invalid_community_plugins_is_refused_without_writing(self):
        adopt_vault(self.root)
        (self.root / COMMUNITY_PLUGINS).write_text('{"not": "a list"}', encoding="utf-8")
        before = self.snapshot()
        with self.assertRaises(ValidationError):
            install_plugin(self.root)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(install_plugin(self.root, enable=False)["status"], "installed")

    def test_invalid_appearance_json_is_refused_without_writing(self):
        adopt_vault(self.root)
        for bad in (
            '["not", "an", "object"]',
            "{not valid json",
            '{"enabledCssSnippets": "nexo"}',
            '{"enabledCssSnippets": [1, 2]}',
            '{"enabledCssSnippets": null}',
        ):
            (self.root / APPEARANCE).write_text(bad, encoding="utf-8")
            before = self.snapshot()
            with self.assertRaises(ValidationError, msg=bad):
                install_plugin(self.root)
            self.assertEqual(self.snapshot(), before, msg=bad)
        self.assertEqual(install_plugin(self.root, enable=False)["status"], "installed")

    def test_symlinked_plugin_or_snippet_directory_is_refused(self):
        adopt_vault(self.root)
        outside = self.tmp / "outside"
        outside.mkdir()
        (self.root / ".obsidian" / "plugins" / PLUGIN_ID).symlink_to(outside, target_is_directory=True)
        with self.assertRaises(ValidationError):
            install_plugin(self.root)
        self.assertEqual(list(outside.iterdir()), [])
        (self.root / ".obsidian" / "plugins" / PLUGIN_ID).unlink()
        (self.root / ".obsidian" / "snippets").symlink_to(outside, target_is_directory=True)
        with self.assertRaises(ValidationError):
            install_plugin(self.root)
        self.assertEqual(list(outside.iterdir()), [])

    def test_requires_a_nexo_vault(self):
        with self.assertRaises(NexoError):
            install_plugin(self.root)
        self.assertFalse((self.root / PLUGIN_DIR).exists())
        self.assertFalse((self.root / CITY_DIR).exists())
        self.assertFalse((self.root / SNIPPET_PATH).exists())

    def test_standard_vault_has_all_assets_from_init_and_defers_to_update(self):
        standard = self.tmp / "standard"
        initialize_vault(standard)
        self.assertEqual(json.loads((standard / COMMUNITY_PLUGINS).read_text()), [PLUGIN_ID])  # City is optional
        self.assertEqual(json.loads((standard / APPEARANCE).read_text()), {"enabledCssSnippets": [SNIPPET_ID]})
        self.assertEqual(install_plugin(standard, plugin_ids=[PLUGIN_ID])["status"], "up_to_date")
        with self.assertRaisesRegex(ValidationError, "turned off. Turn them on in Obsidian"):
            install_plugin(standard)
        (standard / PLUGIN_DIR / "styles.css").write_text("/* edited */", encoding="utf-8")
        with self.assertRaisesRegex(ValidationError, "nexo vault update"):
            install_plugin(standard)

    def test_cli(self):
        adopt_vault(self.root)
        result = nexo("obsidian", "install", self.root, "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual((payload["status"], payload["plugin"], payload["enabled"]), ("installed", PLUGIN_ID, True))
        self.assertEqual([p["id"] for p in payload["plugins"]], [CITY_ID, PLUGIN_ID])
        self.assertEqual(
            json.loads(nexo("obsidian", "install", self.root, "--no-enable", "--json").stdout)["status"],
            "up_to_date",
        )
        missing = nexo("obsidian", "install", self.tmp / "nowhere", "--json")
        self.assertNotEqual(missing.returncode, 0)
        self.assertFalse(json.loads(missing.stdout)["ok"])


if __name__ == "__main__":
    unittest.main()
