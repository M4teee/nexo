"""scripts/install.py and install.sh: installing the Obsidian plugin from a checkout into any Obsidian vault."""

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "install.py"
PLUGIN = Path(".obsidian") / "plugins" / "nexo-navigator"


def load_builder():
    spec = importlib.util.spec_from_file_location("build_obsidian_plugin", REPO / "scripts" / "build_obsidian_plugin.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@unittest.skipUnless(SCRIPT.is_file() and (REPO / "obsidian-plugin" / "src").is_dir(), "installer or plugin sources not present")
class InstallScriptTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.vault = self.tmp / "My Vault"
        (self.vault / ".obsidian" / "plugins" / "other").mkdir(parents=True)
        (self.vault / "Notes").mkdir()
        (self.vault / "Notes" / "Idea.md").write_text("# Idea\n", encoding="utf-8")
        (self.vault / ".obsidian" / "app.json").write_text('{"x": 1}', encoding="utf-8")
        (self.vault / ".obsidian" / "workspace.json").write_text('{"main": {}}', encoding="utf-8")
        (self.vault / ".obsidian" / "community-plugins.json").write_text('[\n  "other"\n]', encoding="utf-8")
        (self.vault / ".obsidian" / "plugins" / "other" / "main.js").write_text("// other", encoding="utf-8")
        self.backups = self.tmp / "backups"
        self.registry = self.tmp / "obsidian.json"
        self.running = "0"
        self.built = load_builder().build()

    def tearDown(self):
        self._tmp.cleanup()

    def run_installer(self, *args, stdin=subprocess.DEVNULL):
        env = dict(os.environ, NEXO_BACKUP_DIR=str(self.backups), NEXO_OBSIDIAN_CONFIG=str(self.registry), NEXO_OBSIDIAN_RUNNING=self.running)
        return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True, env=env, stdin=stdin, timeout=120)

    def snapshot(self, skip_plugin=True):
        out = {}
        for p in self.vault.rglob("*"):
            rel = p.relative_to(self.vault).as_posix()
            if p.is_file() and not (skip_plugin and (rel.startswith(PLUGIN.as_posix() + "/") or rel == ".obsidian/community-plugins.json")):
                out[rel] = p.read_bytes()
        return out

    def enabled(self):
        return json.loads((self.vault / ".obsidian" / "community-plugins.json").read_text(encoding="utf-8"))

    def backup_dirs(self):
        return sorted(p for p in self.backups.glob("*/*") if (p / "backup.json").is_file())

    def assert_installed(self):
        for name, data in self.built.items():
            self.assertEqual((self.vault / PLUGIN / name).read_bytes(), data, name)

    # ---------- install ----------
    def test_fresh_install_copies_enables_verifies_and_touches_nothing_else(self):
        before = self.snapshot()
        r = self.run_installer("--vault", self.vault)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assert_installed()
        self.assertEqual(self.enabled(), ["other", "nexo-navigator"])
        self.assertEqual(self.snapshot(), before, "notes, workspace, app settings and other plugins must not change")
        self.assertIn("verified     3 files match the build", r.stdout)
        self.assertIn("--uninstall", r.stdout, "undoing a first install is an uninstall")
        backups = self.backup_dirs()
        self.assertEqual(len(backups), 1)
        self.assertEqual(sorted(p.name for p in backups[0].iterdir()), ["backup.json", "community-plugins.json"], "the backup holds what was there before")
        self.assertFalse(any(self.vault.rglob(".nexo-tmp-*")), "no temporary files left")

    def test_rerun_is_idempotent(self):
        self.run_installer("--vault", self.vault)
        state = {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in self.vault.rglob("*") if p.is_file()}
        r = self.run_installer("--vault", self.vault)
        self.assertEqual(r.returncode, 0)
        self.assertIn("already up to date, nothing written", r.stdout)
        self.assertEqual({p: (p.stat().st_mtime_ns, p.read_bytes()) for p in self.vault.rglob("*") if p.is_file()}, state)
        self.assertEqual(len(self.backup_dirs()), 1, "no backup when nothing changes")

    def test_update_backs_up_the_previous_version_and_keeps_the_plugin_settings(self):
        self.run_installer("--vault", self.vault)
        styles = self.vault / PLUGIN / "styles.css"
        styles.write_bytes(b"/* older version */")
        (self.vault / PLUGIN / "data.json").write_text('{"focus": "Notes"}', encoding="utf-8")
        r = self.run_installer("--vault", self.vault)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assert_installed()
        self.assertEqual((self.vault / PLUGIN / "data.json").read_text(encoding="utf-8"), '{"focus": "Notes"}', "data.json is the user's: kept")
        backup = self.backup_dirs()[-1]
        self.assertEqual((backup / "nexo-navigator" / "styles.css").read_bytes(), b"/* older version */")
        self.assertTrue((backup / "nexo-navigator" / "data.json").is_file())
        self.assertEqual(json.loads((backup / "backup.json").read_text())["reason"], "update")
        self.assertIn("--restore", r.stdout)

    def test_restore_puts_back_the_latest_backup_and_saves_the_replaced_version(self):
        self.run_installer("--vault", self.vault)
        (self.vault / PLUGIN / "styles.css").write_bytes(b"/* older version */")
        self.run_installer("--vault", self.vault)
        r = self.run_installer("--vault", self.vault, "--restore")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual((self.vault / PLUGIN / "styles.css").read_bytes(), b"/* older version */")
        self.assertEqual(json.loads((self.backup_dirs()[-1] / "backup.json").read_text())["reason"], "before-restore")
        self.assertFalse(any((self.vault / ".obsidian" / "plugins").glob(".nexo-restore-*")))
        listing = self.run_installer("--vault", self.vault, "--list-backups")
        self.assertIn("before-restore", listing.stdout)
        self.assertEqual(self.run_installer("--vault", self.vault, "--restore", "nope").returncode, 1)

    def test_with_obsidian_running_files_are_copied_but_the_enabled_list_is_left_alone(self):
        self.running = "1"
        r = self.run_installer("--vault", self.vault)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assert_installed()
        self.assertEqual(self.enabled(), ["other"])
        self.assertIn("Obsidian is running", r.stdout)
        self.assertIn("Settings › Community plugins", r.stdout)

    def test_no_enable_never_reads_or_writes_the_enabled_list(self):
        (self.vault / ".obsidian" / "community-plugins.json").write_text("{broken", encoding="utf-8")
        r = self.run_installer("--vault", self.vault, "--no-enable")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assert_installed()
        self.assertEqual((self.vault / ".obsidian" / "community-plugins.json").read_text(encoding="utf-8"), "{broken")

    def test_missing_enabled_list_is_created(self):
        (self.vault / ".obsidian" / "community-plugins.json").unlink()
        self.assertEqual(self.run_installer("--vault", self.vault).returncode, 0)
        self.assertEqual(self.enabled(), ["nexo-navigator"])

    # ---------- refusals: nothing is written ----------
    def assert_refused(self, r, words):
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn(words, r.stdout)
        self.assertFalse((self.vault / PLUGIN).exists())
        self.assertFalse(self.backups.exists())

    def test_invalid_enabled_list_stops_before_writing(self):
        (self.vault / ".obsidian" / "community-plugins.json").write_text("{broken", encoding="utf-8")
        self.assert_refused(self.run_installer("--vault", self.vault), "not valid JSON")

    def test_a_folder_that_is_not_a_vault_is_refused(self):
        shutil.rmtree(self.vault / ".obsidian")
        self.assert_refused(self.run_installer("--vault", self.vault), "not an Obsidian vault yet")

    def test_symbolic_links_are_not_followed(self):
        outside = self.tmp / "outside"
        outside.mkdir()
        (self.vault / ".obsidian" / "plugins" / "nexo-navigator").symlink_to(outside, target_is_directory=True)
        r = self.run_installer("--vault", self.vault)
        self.assertEqual(r.returncode, 1)
        self.assertIn("symbolic link", r.stdout)
        self.assertEqual(list(outside.iterdir()), [])

    def test_a_standard_nexo_vault_is_left_to_nexo_vault_update(self):
        (self.vault / ".nexo").mkdir()
        (self.vault / ".nexo" / "config.toml").write_text('schema_version = 1\nproduct_version = "0.1.0"\n', encoding="utf-8")
        self.assert_refused(self.run_installer("--vault", self.vault), "nexo vault update")

    def test_an_adopted_nexo_vault_is_accepted(self):
        (self.vault / ".nexo").mkdir()
        (self.vault / ".nexo" / "config.toml").write_text('schema_version = 1\nlayout = "custom"\n', encoding="utf-8")
        self.assertEqual(self.run_installer("--vault", self.vault).returncode, 0)

    # ---------- finding the vault ----------
    def register(self, *paths):
        self.registry.write_text(json.dumps({"vaults": {str(i): {"path": str(p), "ts": i, "open": i == 0} for i, p in enumerate(paths)}}), encoding="utf-8")

    def test_one_known_vault_needs_confirmation_when_not_interactive(self):
        self.register(self.vault, self.tmp / "deleted vault")
        r = self.run_installer()
        self.assertEqual(r.returncode, 1)
        self.assertIn("--yes", r.stdout)
        r = self.run_installer("--yes")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assert_installed()

    def test_several_known_vaults_are_listed_instead_of_guessed(self):
        other = self.tmp / "Second"
        (other / ".obsidian").mkdir(parents=True)
        self.register(self.vault, other)
        r = self.run_installer("--yes")
        self.assertEqual(r.returncode, 1)
        self.assertIn(str(other), r.stdout)
        self.assertFalse((self.vault / PLUGIN).exists() or (other / PLUGIN).exists())

    def test_no_known_vault_explains_how_to_pass_one(self):
        r = self.run_installer("--yes")
        self.assertEqual(r.returncode, 1)
        self.assertIn("--vault", r.stdout)

    # ---------- uninstall ----------
    def test_uninstall_backs_up_removes_and_disables(self):
        self.run_installer("--vault", self.vault)
        (self.vault / PLUGIN / "data.json").write_text("{}", encoding="utf-8")
        before = self.snapshot()
        r = self.run_installer("--vault", self.vault, "--uninstall")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertFalse((self.vault / PLUGIN).exists())
        self.assertEqual(self.enabled(), ["other"])
        self.assertTrue((self.backup_dirs()[-1] / "nexo-navigator" / "data.json").is_file())
        self.assertEqual(self.snapshot(), before)
        self.assertIn("nothing to do", self.run_installer("--vault", self.vault, "--uninstall").stdout)

    def test_uninstall_waits_for_obsidian_to_be_closed(self):
        self.run_installer("--vault", self.vault)
        self.running = "1"
        r = self.run_installer("--vault", self.vault, "--uninstall")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Obsidian is running", r.stdout)
        self.assert_installed()

    # ---------- package ----------
    def test_zip_holds_only_the_runtime_files_and_installs_by_extraction(self):
        out = self.tmp / "Nexo-Obsidian-Extension.zip"
        r = subprocess.run([sys.executable, str(REPO / "scripts" / "build_obsidian_plugin.py"), "--zip", str(out)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with zipfile.ZipFile(out) as archive:
            self.assertEqual(sorted(archive.namelist()), ["nexo-navigator/", "nexo-navigator/main.js", "nexo-navigator/manifest.json", "nexo-navigator/styles.css"])
            self.assertIsNone(archive.testzip())
            archive.extractall(self.vault / ".obsidian" / "plugins")
        self.assert_installed()
        again = self.tmp / "again.zip"
        subprocess.run([sys.executable, str(REPO / "scripts" / "build_obsidian_plugin.py"), "--zip", str(again)], capture_output=True, check=True)
        self.assertEqual(hashlib.sha256(out.read_bytes()).digest(), hashlib.sha256(again.read_bytes()).digest(), "the ZIP is reproducible")

    @unittest.skipIf(sys.platform.startswith("win"), "install.sh is for macOS and Linux")
    def test_install_sh_runs_the_installer(self):
        env = dict(os.environ, NEXO_BACKUP_DIR=str(self.backups), NEXO_OBSIDIAN_CONFIG=str(self.registry), NEXO_OBSIDIAN_RUNNING="0")
        r = subprocess.run(["sh", str(REPO / "install.sh"), "--vault", str(self.vault)], capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assert_installed()


if __name__ == "__main__":
    unittest.main()
