"""Nexo City: build, adapter (JavaScript tests), demo vault, snapshot and preview tools. Synthetic data only."""
import contextlib
import hashlib
import io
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

REPO = Path(__file__).resolve().parents[1]
CITY = REPO / "city"
BUNDLE = REPO / "src" / "nexo" / "data" / "vault-template" / ".obsidian" / "plugins" / "nexo-city"
JSC = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc"
JS = [JSC, "-m"] if os.path.exists(JSC) else ([shutil.which("node")] if shutil.which("node") else None)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sys.path.insert(0, str(CITY / "tools"))
demo = load("demo_vault", CITY / "tools" / "demo_vault.py")
snapshot = load("snapshot", CITY / "tools" / "snapshot.py")
preview = load("preview", CITY / "tools" / "preview.py")


def tree_hash(root):
    digest = hashlib.sha256()
    for path in sorted(Path(root).rglob("*")):
        digest.update(str(path.relative_to(root)).encode())
        if path.is_file() and not path.is_symlink():
            digest.update(path.read_bytes())
    return digest.hexdigest()


class BuildTests(unittest.TestCase):
    def test_committed_bundle_is_up_to_date(self):
        result = subprocess.run([sys.executable, "scripts/build_city_plugin.py", "--check"], cwd=REPO, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_manifest_matches_the_nexo_version(self):
        manifest = json.loads((CITY / "manifest.json").read_text())
        self.assertEqual((manifest["id"], manifest["version"]), ("nexo-city", __version__))
        self.assertTrue(manifest["isDesktopOnly"])

    def test_bundle_has_no_module_syntax_left_and_no_private_paths(self):
        bundle = (BUNDLE / "main.js").read_text(encoding="utf-8")
        self.assertNotRegex(bundle, r"(?m)^\s*(import|export)\s")
        self.assertEqual(sorted(set(__import__("re").findall(r'require\("([^"]+)"\)', bundle))), ["obsidian"])
        for private in ("Organization", "Facultad", "99-sistema/", "modelos.json", "/Users/"):
            self.assertFalse(private in bundle, "private string in the bundle: " + private)

    def test_privacy_scan_and_no_snapshots_in_the_source(self):
        scan = subprocess.run([sys.executable, "-m", "nexo", "privacy", "scan", "city"], cwd=REPO, capture_output=True, text=True,
                              env=dict(os.environ, PYTHONPATH=str(REPO / "src")))
        self.assertEqual(scan.returncode, 0, scan.stdout + scan.stderr)
        tracked = subprocess.run(["git", "ls-files", "city"], cwd=REPO, capture_output=True, text=True)
        files = tracked.stdout.split() if tracked.returncode == 0 else [str(p.relative_to(REPO)) for p in CITY.rglob("*")]
        self.assertEqual([p for p in files if p.endswith(".json") and not p.endswith(("manifest.json", "package.json"))], [])


@unittest.skipUnless(JS, "no JavaScript runtime (jsc or node)")
class EngineTests(unittest.TestCase):
    def test_the_building_of_a_project_has_a_lit_floor_for_each_finished_task(self):
        """city/src/tower.js as the projects page loads it: the city's tower, divided by deliveries and lit by tasks."""
        script = (REPO / "src" / "nexo" / "data" / "work-app" / "towers.js").read_text(encoding="utf-8") + """
        const say = globalThis.print || console.log, top = (p) => p.c[1] + p.s[1] / 2, low = (p) => p.c[1] - p.s[1] / 2;
        const states = (done, doing, todo) => [...Array(done).fill("done"), ...Array(doing).fill("doing"), ...Array(todo).fill("todo")];
        const seen = [0, 1, 2].map((shape) => {
          const { buildings, ranges, base, top: roof } = nexoTowers.towerBuildings({ shape, name: "Beta", sections: [{ tasks: states(4, 0, 0) }, { tasks: states(1, 1, 2) }, { tasks: [] }, { tasks: states(20, 0, 20) }], base: states(0, 0, 1) });
          const levels = (n) => buildings.filter((e) => e.section === n).map((e) => e.level);
          return { ranges, base, roof, levels: [0, 1, 2, -1].map(levels), many: levels(3), inside: buildings.every((e) => e.section === null || e.section < 0 || e.parts.every((p) => p.rx || p.rz || p.g === "wedge" || low(p) > ranges[e.section][0] - 1 && top(p) < ranges[e.section][1] + 1)) };
        });
        say(JSON.stringify(seen));
        """
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tower.js"
            path.write_text(script, encoding="utf-8")
            result = subprocess.run([JS[0], str(path)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for seen in json.loads(result.stdout.strip().splitlines()[-1]):
            self.assertEqual(seen["levels"], [[1, 1, 1, 1], [1, 0.3, 0, 0], [0], [0]], "a band for each task, from the ground up")
            self.assertEqual(seen["many"], [1] * 6 + [0] * 6, "more tasks than bands keep the proportion")
            self.assertTrue(seen["inside"], "the floors of a delivery stay between its joints")
            edges = [seen["base"], *seen["ranges"]]
            self.assertTrue(all(a[1] <= b[0] < b[1] <= seen["roof"] for a, b in zip(edges, edges[1:])), edges)

    def test_text_from_the_vault_is_escaped_in_markup(self):
        """Ids, names and paths come from notes and SKILL.md files, so they may contain HTML."""
        text = (CITY / "src" / "interaction.js").read_text(encoding="utf-8")
        safe = re.compile(r"\$\{(?:esc\(|countDocs\(|[^{}]*\? \"[a-z]+\" : \"[a-z]*\"\}|[^{}]*&& a\.id === sel\.id\})")
        for number, line in enumerate(text.split("\n"), 1):
            if "<" in line:
                for found in re.finditer(r"\$\{[^{}]*\.(?:id|name|path|title|folder|state|task|vault)\b[^{}]*\}", line):
                    self.assertRegex(found[0], safe, "interaction.js:{}".format(number))

    def test_javascript_tests_pass(self):
        files = sorted((CITY / "tests").glob("*.test.mjs"))
        self.assertTrue(files, "no city/tests/*.test.mjs found")
        for path in files:
            result = subprocess.run(JS + [str(path)], cwd=REPO, capture_output=True, text=True, timeout=120)
            self.assertEqual(result.returncode, 0, "{}:\n{}{}".format(path.name, result.stdout, result.stderr))
            self.assertIn("ok", result.stdout)

    def test_medium_demo_vault_generates_a_city(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = demo.create(Path(tmp) / "demo", "medium")
            before = tree_hash(vault)
            result = preview.generate(str(vault))
            self.assertTrue(result["ok"], result)
            self.assertEqual({i["id"] for i in result["islands"]}, {"knowledge", "projects", "references", "inbox", "resources", "archive", "home"})
            self.assertTrue(result["workshop"]["available"])
            self.assertGreater(result["buildings"], 0)
            self.assertGreater(result["relations"], 0)
            self.assertEqual(result["vehicles"], 3)
            self.assertEqual(tree_hash(vault), before, "preview never writes into the vault")

    def test_preview_cli_json_and_temporary_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = demo.create(Path(tmp) / "demo")
            private = Path(tmp) / "temporary"
            private.mkdir()
            out = subprocess.run([sys.executable, str(CITY / "tools" / "preview.py"), str(vault), "--json"], capture_output=True, text=True,
                                 env={**os.environ, "TMPDIR": str(private), "TEMP": str(private), "TMP": str(private)})
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            data = json.loads(out.stdout)
            self.assertTrue({"ok", "islands", "workshop", "buildings", "warnings"} <= set(data))
            self.assertEqual(list(private.iterdir()), [], "nothing is left behind")

    def test_empty_vault(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = preview.generate(tmp)
            self.assertTrue(result["ok"], result)
            self.assertEqual(result["islands"], [])
            self.assertTrue(result["warnings"])


class ToolTests(unittest.TestCase):
    def test_demo_vault_is_deterministic_and_refuses_an_existing_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = demo.create(Path(tmp) / "a", "medium"), demo.create(Path(tmp) / "b", "medium")
            self.assertEqual(tree_hash(a), tree_hash(b))
            self.assertGreater(sum(1 for p in a.rglob("*.md")), 60)
            with self.assertRaises(FileExistsError):
                demo.create(a)

    def test_snapshot_reads_properties_and_links_and_never_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "A").mkdir()
            (root / "A" / "One.md").write_text("---\ntags:\n  - sky\n  - stars\nstatus: active\n---\n[[Two]] [[B/Three|alias]] [[Missing]]\n")
            (root / "A" / "Two.md").write_text("# Two")
            (root / "B").mkdir()
            (root / "B" / "Three.md").write_text("# Three")
            (root / ".hidden").mkdir()
            (root / ".hidden" / "x.md").write_text("hidden")
            outside = Path(tempfile.mkdtemp())
            (outside / "secret.md").write_text("outside")
            os.symlink(outside / "secret.md", root / "A" / "link.md")
            before = tree_hash(root)
            data = snapshot.snapshot(root)
            paths = [f["ruta"] for f in data["archivos"]]
            one = next(f for f in data["archivos"] if f["ruta"] == "A/One.md")
            self.assertEqual(one["props"]["tags"], ["sky", "stars"])
            self.assertEqual(one["props"]["status"], "active")
            self.assertEqual(one["enlaces"], ["A/Two.md", "B/Three.md"])
            self.assertNotIn(".hidden/x.md", paths)
            self.assertNotIn("A/link.md", paths)
            self.assertEqual(tree_hash(root), before)
            shutil.rmtree(outside)

    def test_preview_exit_codes(self):
        missing = subprocess.run([sys.executable, str(CITY / "tools" / "preview.py"), "/nonexistent/nexo-vault", "--json"], capture_output=True, text=True)
        self.assertEqual(missing.returncode, 2)
        original = preview.runtime
        preview.runtime = lambda: None
        try:
            with tempfile.TemporaryDirectory() as tmp:
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(preview.main([tmp, "--json"]), 3)
        finally:
            preview.runtime = original


if __name__ == "__main__":
    unittest.main()
