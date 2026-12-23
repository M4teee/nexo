"""Tests for scripts/install.py and install.sh (canonical Nexo installer and maintenance modes)."""

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import platform
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest import mock
import zipfile
from pathlib import Path

from nexo.osfiles import WINDOWS, is_link

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "install.py"
TEMPLATE_OBSIDIAN = REPO / "src" / "nexo" / "data" / "vault-template" / ".obsidian"
NAV_PLUGIN = Path(".obsidian") / "plugins" / "nexo-navigator"
CITY_PLUGIN = Path(".obsidian") / "plugins" / "nexo-city"
SNIPPET = Path(".obsidian") / "snippets" / "nexo.css"
COMMUNITY = Path(".obsidian") / "community-plugins.json"
APPEARANCE = Path(".obsidian") / "appearance.json"
LAUNCHER = "nexo.exe" if WINDOWS else "nexo"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_builder():
    return load_module("build_obsidian_plugin", REPO / "scripts" / "build_obsidian_plugin.py")


def load_installer():
    return load_module("nexo_install_script", SCRIPT)


def write_program(path):
    """A program that runs the CLI of this checkout, like the one that pip leaves in a virtual environment."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        path.write_text("#!/bin/sh\nPYTHONPATH={} exec {} -m nexo \"$@\"\n".format(
            shlex.quote(str(REPO / "src")), shlex.quote(sys.executable)), encoding="utf-8", newline="\n")
        path.chmod(0o755)
        return
    from pip._vendor import distlib  # pip builds its programs with this: a loader, the Python to use, and a zip
    loader = "t64-arm.exe" if platform.machine() == "ARM64" else "t64.exe"
    code = "import sys\nsys.path.insert(0, {!r})\nfrom nexo.cli import main\nsys.exit(main())\n".format(str(REPO / "src"))
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as archive:
        archive.writestr("__main__.py", code)
    path.write_bytes((Path(distlib.__file__).parent / loader).read_bytes()
                     + '#!"{}"\r\n'.format(sys.executable).encode("utf-8") + packed.getvalue())


def template_assets():
    assets = {}
    for pid in ("nexo-city", "nexo-navigator"):
        for fname in ("main.js", "manifest.json", "styles.css"):
            rel = ".obsidian/plugins/{}/{}".format(pid, fname)
            assets[rel] = (TEMPLATE_OBSIDIAN / "plugins" / pid / fname).read_bytes()
    assets[".obsidian/snippets/nexo.css"] = (TEMPLATE_OBSIDIAN / "snippets" / "nexo.css").read_bytes()
    return assets


def prepare_package_data(tmp_dir):
    """Return a temp overlay data dir if any catalog skill is missing from src/nexo/data/, else None."""
    real_data = REPO / "src" / "nexo" / "data"
    catalog = tomllib.loads((real_data / "catalog.toml").read_text(encoding="utf-8"))
    missing = []
    for cid, comp in catalog.get("component", {}).items():
        if comp.get("kind") == "skill":
            if not (real_data / comp["path"] / "SKILL.md").is_file():
                missing.append((cid, comp["path"]))
    if not missing:
        return None
    overlay = tmp_dir / "pkg-data"
    overlay.mkdir(parents=True, exist_ok=True)
    shutil.copy2(real_data / "catalog.toml", overlay / "catalog.toml")
    for sub in ("skills", "agent-skills"):
        src = real_data / sub
        if src.is_dir():
            shutil.copytree(src, overlay / sub)
    for cid, rel_path in missing:
        folder = overlay / rel_path
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "SKILL.md").write_text(
            "---\nname: {}\ndescription: synthetic test skill\n---\n\n# {}\n".format(cid, cid),
            encoding="utf-8",
        )
    return overlay


@unittest.skipUnless(
    SCRIPT.is_file() and (REPO / "obsidian-plugin" / "src").is_dir(),
    "installer or plugin sources not present",
)
class InstallScriptTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.nexo_home = self.tmp / "nexo-home"
        self.bin_dir = self.tmp / "bin"
        self.codex_home = self.tmp / "codex-home"
        self.xdg_config = self.tmp / "xdg-config"
        self.backups = self.tmp / "backups"
        self.registry = self.tmp / "obsidian.json"
        self.running = "0"
        self.pkg_data = prepare_package_data(self.tmp)

        # Existing non-Nexo Obsidian vault fixture
        self.vault = self.tmp / "My Vault"
        (self.vault / ".obsidian" / "plugins" / "other").mkdir(parents=True)
        (self.vault / "Notes").mkdir()
        (self.vault / "Notes" / "Idea.md").write_text("# Idea\n", encoding="utf-8")
        (self.vault / ".obsidian" / "app.json").write_text('{"x": 1}', encoding="utf-8")
        (self.vault / ".obsidian" / "workspace.json").write_text('{"main": {}}', encoding="utf-8")
        (self.vault / ".obsidian" / "community-plugins.json").write_text('[\n  "other"\n]', encoding="utf-8")
        (self.vault / ".obsidian" / "plugins" / "other" / "main.js").write_text("// other", encoding="utf-8")
        (self.vault / ".obsidian" / "plugins" / "other" / "data.json").write_text('{"keep": 1}', encoding="utf-8")

        # an agent of our own: what the machine that runs the tests has installed must not matter
        self.agent_dir = self.tmp / "agent-bin"
        self.agent_dir.mkdir()
        (self.agent_dir / "claude").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        (self.agent_dir / "claude").chmod(0o755)
        (self.agent_dir / "claude.cmd").write_text("@exit /b 0\n", encoding="utf-8")  # the one that Windows finds
        self.assets = template_assets()
        self.built = load_builder().build()

    def tearDown(self):
        self._tmp.cleanup()

    def make_env(self, extra=None):
        env = dict(os.environ)
        env.update(
            HOME=str(self.home),
            USERPROFILE=str(self.home),
            NEXO_HOME=str(self.nexo_home),
            NEXO_BIN_DIR=str(self.bin_dir),
            CODEX_HOME=str(self.codex_home),
            XDG_CONFIG_HOME=str(self.xdg_config),
            NEXO_BACKUP_DIR=str(self.backups),
            NEXO_OBSIDIAN_CONFIG=str(self.registry),
            NEXO_OBSIDIAN_RUNNING=self.running,
            PATH=str(self.agent_dir) + os.pathsep + os.environ.get("PATH", ""),
        )
        env.pop("NEXO_CONFIG", None)
        if self.pkg_data is not None:
            env["NEXO_DATA_DIR"] = str(self.pkg_data)
        else:
            env.pop("NEXO_DATA_DIR", None)
        if extra:
            env.update(extra)
        return env

    def run_installer(self, *args, stdin=subprocess.DEVNULL, extra_env=None, timeout=120, approved=True):
        if approved and not {"--yes", "--check", "--catalog", "--status", "--list-backups", "--restore", "--uninstall"} & set(map(str, args)):
            args += ("--yes",)  # without a terminal, an installation needs the answer
        return subprocess.run(
            [sys.executable, str(SCRIPT), *map(str, args)],
            capture_output=True,
            text=True,
            env=self.make_env(extra_env),
            stdin=stdin,
            timeout=timeout,
        )

    def run_installer_json(self, *args, extra_env=None, timeout=120):
        r = self.run_installer(*args, "--json", extra_env=extra_env, timeout=timeout)
        lines = [line for line in r.stdout.splitlines() if line.strip()]
        self.assertEqual(len(lines), 1, "expected 1 JSON line, got stdout={!r} stderr={!r}".format(r.stdout, r.stderr))
        return r, json.loads(lines[0])

    def test_config_dir_is_a_folder_of_the_vault(self):
        outside = self.vault.parent / "outside"
        (outside / "plugins" / "nexo-navigator").mkdir(parents=True)
        for value in ("../outside", str(outside), "..", ""):
            with self.subTest(value=value):
                result, report = self.run_installer_json("--vault", self.vault, "--config-dir", value, "--uninstall", "--yes")
                self.assertEqual(1, result.returncode)
                self.assertIn("--config-dir", report["error"])
        self.assertTrue((outside / "plugins" / "nexo-navigator").is_dir())

    def snapshot(self, root=None, skip_nexo_assets=True):
        root = self.vault if root is None else root
        out = {}
        if not root.exists():
            return out
        for p in root.rglob("*"):
            if not p.is_file():
                continue
            rel = p.relative_to(root).as_posix()
            if skip_nexo_assets and (
                rel.startswith(".nexo/")
                or rel.startswith(NAV_PLUGIN.as_posix() + "/")
                or rel.startswith(CITY_PLUGIN.as_posix() + "/")
                or rel in (SNIPPET.as_posix(), COMMUNITY.as_posix(), APPEARANCE.as_posix())
            ):
                continue
            out[rel] = p.read_bytes()
        return out

    def enabled_plugins(self, root=None):
        root = self.vault if root is None else root
        return json.loads((root / COMMUNITY).read_text(encoding="utf-8"))

    def enabled_snippets(self, root=None):
        root = self.vault if root is None else root
        return json.loads((root / APPEARANCE).read_text(encoding="utf-8"))["enabledCssSnippets"]

    def backup_dirs(self):
        return sorted(p for p in self.backups.glob("*/*") if (p / "backup.json").is_file())

    def assert_assets_installed(self, root=None):
        root = self.vault if root is None else root
        for rel, data in self.assets.items():
            self.assertEqual((root / rel).read_bytes(), data, rel)

    def stage_by_name(self, report, name):
        for stage in report["stages"]:
            if stage["name"] == name:
                return stage
        self.fail("stage {} not found in {!r}".format(name, [s["name"] for s in report["stages"]]))

    def make_fake_venv(self):
        """Create a lightweight fake venv launcher matching the repo version to test Stage 3 quickly."""
        venv_nexo = Path(load_installer()._venv_program(str(self.nexo_home / "venv"), "nexo"))
        write_program(venv_nexo)
        # Record the checkout's source digest, as a real install does, so Stage 3 does not reinstall.
        (self.nexo_home / "cli-source.sha256").write_text(load_installer().source_digest() + "\n", encoding="utf-8")
        return venv_nexo

    # ---------- fresh standard vault installs ----------

    def test_fresh_install_into_missing_directory(self):
        target = self.tmp / "NewVault"
        r, report = self.run_installer_json("--vault", target, "--no-cli", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(report["ok"])
        self.assertEqual(report["layout"], "standard")
        self.assertEqual(len(report["stages"]), 12)
        self.assertEqual(self.stage_by_name(report, "detect")["status"], "ok")
        self.assertEqual(self.stage_by_name(report, "prerequisites")["status"], "ok")
        self.assertEqual(self.stage_by_name(report, "cli")["status"], "skipped")
        self.assertEqual(self.stage_by_name(report, "vault")["status"], "ok")
        self.assertEqual(self.stage_by_name(report, "templates")["status"], "ok")
        self.assertIn(self.stage_by_name(report, "obsidian")["status"], ("ok", "manual"))
        self.assertEqual(self.stage_by_name(report, "theme")["status"], "ok")
        self.assertIn(self.stage_by_name(report, "city")["status"], ("ok", "skipped"))
        self.assertEqual(self.stage_by_name(report, "config")["status"], "ok")
        self.assertEqual(self.stage_by_name(report, "validate")["status"], "ok")
        self.assertEqual(self.stage_by_name(report, "state")["status"], "ok")
        self.assertEqual(self.stage_by_name(report, "report")["status"], "ok")

        self.assert_assets_installed(target)
        self.assertEqual(self.enabled_plugins(target), ["nexo-navigator"])  # City comes with the vault, off
        self.assertEqual(self.enabled_snippets(target), ["nexo"])
        self.assertTrue(any("nexo demo" in step for step in report["next"]), report["next"])
        self.assertTrue((target / "AGENTS.md").is_file())
        self.assertTrue((target / "00-System" / "README.md").is_file())

        cfg = self.xdg_config / "nexo" / "config.toml"
        self.assertTrue(cfg.is_file())
        self.assertEqual(tomllib.loads(cfg.read_text(encoding="utf-8"))["vault"], str(target))

        state_file = self.nexo_home / "install-state.json"
        last_report = self.nexo_home / "last-install-report.json"
        self.assertTrue(state_file.is_file())
        self.assertTrue(last_report.is_file())
        state = json.loads(state_file.read_text(encoding="utf-8"))
        self.assertTrue(state["ok"])
        self.assertEqual(state["vault"], str(target))

    def test_fresh_install_into_empty_directory(self):
        target = self.tmp / "EmptyVault"
        target.mkdir()
        r, report = self.run_installer_json("--vault", target, "--no-cli", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(report["ok"])
        self.assertEqual(report["layout"], "standard")
        self.assert_assets_installed(target)

    def test_rerun_on_standard_vault_is_a_no_op(self):
        target = self.tmp / "RerunVault"
        r1, rep1 = self.run_installer_json("--vault", target, "--no-cli", "--yes")
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)

        vault_state = {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in target.rglob("*") if p.is_file()}
        cfg = self.xdg_config / "nexo" / "config.toml"
        cfg_state = (cfg.stat().st_mtime_ns, cfg.read_bytes())

        r2, rep2 = self.run_installer_json("--vault", target, "--no-cli", "--yes")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertEqual(
            {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in target.rglob("*") if p.is_file()},
            vault_state,
            "second run must not write any file in the vault",
        )
        self.assertEqual((cfg.stat().st_mtime_ns, cfg.read_bytes()), cfg_state, "config must not be rewritten")
        self.assertEqual(
            [(s["name"], s["status"]) for s in rep1["stages"]],
            [(s["name"], s["status"]) for s in rep2["stages"]],
        )
        self.assertEqual(rep1["manual_actions"], rep2["manual_actions"])

    # ---------- existing standard vault updates & conflicts ----------

    def test_existing_standard_vault_with_edited_managed_file_produces_conflict_and_preserves_edit(self):
        target = self.tmp / "StandardEdited"
        r1, _ = self.run_installer_json("--vault", target, "--no-cli", "--yes")
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)

        # Simulate an older template version for Home.md plus a user edit on Home.md
        old_base = b"# Old Home\n"
        user_edit = b"# My Personal Home\nCustom note.\n"
        (target / ".nexo" / "base" / "Home.md").write_bytes(old_base)
        (target / "Home.md").write_bytes(user_edit)
        manifest_path = target / ".nexo" / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["files"]["Home.md"]["base_sha256"] = hashlib.sha256(old_base).hexdigest()
        manifest["files"]["Home.md"]["sha256"] = hashlib.sha256(old_base).hexdigest()
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

        # --no-update plans without writing Home.md.nexo-new
        r_plan, rep_plan = self.run_installer_json("--vault", target, "--no-cli", "--no-update", "--yes")
        self.assertEqual(r_plan.returncode, 0, r_plan.stdout + r_plan.stderr)
        self.assertFalse((target / "Home.md.nexo-new").exists())
        self.assertEqual((target / "Home.md").read_bytes(), user_edit)
        self.assertEqual(self.stage_by_name(rep_plan, "vault")["status"], "manual")

        # Full run applies update: creates Home.md.nexo-new, preserves user edit, reports conflict as manual
        r2, rep2 = self.run_installer_json("--vault", target, "--no-cli", "--yes")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertTrue(rep2["ok"])
        self.assertEqual((target / "Home.md").read_bytes(), user_edit, "user edit must be preserved")
        self.assertTrue((target / "Home.md.nexo-new").is_file(), "upstream conflict copy must be written")
        self.assertEqual(self.stage_by_name(rep2, "vault")["status"], "manual")
        self.assertTrue(
            any("Home.md.nexo-new" in action for action in rep2["manual_actions"]),
            rep2["manual_actions"],
        )

    # ---------- adopted vaults (existing non-Nexo folder) ----------

    def test_a_vault_left_half_made_by_an_interruption_is_finished(self):
        code = ("import os, sys\nimport nexo.transaction as tx\nreal, left = os.replace, [int(sys.argv[2])]\n"
                "def crash(*a, **k):\n    left[0] -= 1\n    if not left[0]: os._exit(9)\n    return real(*a, **k)\n"
                "tx.os.replace = crash\nfrom nexo.vault import initialize_vault\ninitialize_vault(sys.argv[1])\n")
        for step in (1, 2, 3, 40):  # before the journal, prepared, and while the files are put in place
            with self.subTest(step=step):
                target = self.tmp / "half-{}".format(step)
                died = subprocess.run([sys.executable, "-c", code, str(target), str(step)], env=self.make_env(), capture_output=True, text=True)
                self.assertEqual(died.returncode, 9, died.stderr)
                self.assertFalse((target / ".nexo" / "manifest.json").exists())
                r, report = self.run_installer_json("--vault", target, "--packages", "knowledge", "--no-cli", "--yes")
                self.assertEqual((r.returncode, report["layout"]), (0, "standard"), r.stdout)
                self.assertTrue((target / "Home.md").is_file())

    def test_existing_non_nexo_folder_without_adopt_is_refused_and_writes_nothing(self):
        before = self.snapshot(skip_nexo_assets=False)
        r, report = self.run_installer_json("--vault", self.vault, "--no-cli", "--yes")
        self.assertEqual(r.returncode, 1)
        self.assertFalse(report["ok"])
        self.assertIn("--adopt", self.stage_by_name(report, "vault")["summary"])
        self.assertEqual(self.snapshot(skip_nexo_assets=False), before)
        self.assertFalse((self.vault / ".nexo").exists())
        self.assertFalse(self.backups.exists())
        self.assertFalse(self.xdg_config.exists())
        self.assertFalse(self.nexo_home.exists())

        summary = self.run_installer("--vault", self.vault, "--no-cli", "--yes").stdout.partition("Installation incomplete.")[2]
        self.assertIn("Pass --adopt", summary, "the last lines say what to do")
        self.assertNotIn("Manual actions: none", summary)

    def test_a_vault_of_a_newer_nexo_is_refused_before_anything_is_replaced(self):
        self.run_installer("--vault", self.vault, "--adopt", "--no-cli", "--yes")
        config = self.vault / ".nexo" / "config.toml"
        config.write_text(re.sub(r'product_version = ".*"', 'product_version = "99.0.0"', config.read_text(encoding="utf-8")), encoding="utf-8")
        home = lambda: sorted((p.name, p.stat().st_mtime_ns) for p in self.nexo_home.rglob("*"))  # noqa: E731
        before, installed = self.snapshot(skip_nexo_assets=False), home()
        r, report = self.run_installer_json("--vault", self.vault, "--yes")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.stage_by_name(report, "cli")["status"], "skipped")
        self.assertIn("newer", self.stage_by_name(report, "vault")["summary"])
        self.assertEqual((self.snapshot(skip_nexo_assets=False), home()), (before, installed))

    def test_adopt_installs_plugins_and_snippet_and_touches_nothing_else(self):
        before = self.snapshot(skip_nexo_assets=True)
        r, report = self.run_installer_json("--vault", self.vault, "--adopt", "--packages", "knowledge,city", "--no-cli", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(report["ok"])
        self.assertEqual(report["layout"], "custom")
        templates_stage = self.stage_by_name(report, "templates")
        self.assertEqual(templates_stage["status"], "ok")
        self.assertTrue(templates_stage["details"].get("templates_skipped"))
        self.assert_assets_installed(self.vault)
        self.assertEqual(self.enabled_plugins(), ["other", "nexo-city", "nexo-navigator"])
        self.assertEqual(self.enabled_snippets(), ["nexo"])
        self.assertEqual(
            self.snapshot(skip_nexo_assets=True),
            before,
            "notes, workspace, app settings, other plugins and their data.json must not change",
        )
        backups = self.backup_dirs()
        self.assertEqual(len(backups), 1)
        self.assertIn("community-plugins.json", [p.name for p in backups[0].iterdir()])
        self.assertFalse(any(self.vault.rglob(".nexo-tmp-*")), "no temporary files left")

        # Second run on adopted vault (even without --adopt) is a no-op
        vault_state = {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in self.vault.rglob("*") if p.is_file()}
        r2, rep2 = self.run_installer_json("--vault", self.vault, "--no-cli", "--yes")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertEqual(
            {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in self.vault.rglob("*") if p.is_file()},
            vault_state,
        )
        self.assertEqual(len(self.backup_dirs()), 1, "no backup when nothing changes")

    def test_already_adopted_nexo_vault_is_accepted_without_adopt_flag(self):
        # Adopt via nexo first, then run installer without --adopt
        r1, _ = self.run_installer_json("--vault", self.vault, "--adopt", "--no-cli", "--yes")
        self.assertEqual(r1.returncode, 0)
        r2, rep2 = self.run_installer_json("--vault", self.vault, "--no-cli", "--yes")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertEqual(rep2["layout"], "custom")

    def test_update_backs_up_previous_plugins_and_snippet_and_keeps_data_json(self):
        self.run_installer("--vault", self.vault, "--adopt", "--packages", "knowledge,city", "--no-cli", "--yes")
        (self.vault / NAV_PLUGIN / "styles.css").write_bytes(b"/* older nav */")
        (self.vault / NAV_PLUGIN / "data.json").write_text('{"focus": "Notes"}', encoding="utf-8")
        (self.vault / CITY_PLUGIN / "styles.css").write_bytes(b"/* older city */")
        (self.vault / CITY_PLUGIN / "data.json").write_text('{"zoom": 2}', encoding="utf-8")
        (self.vault / SNIPPET).write_bytes(b"/* older snippet */")

        r, report = self.run_installer_json("--vault", self.vault, "--no-cli", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assert_assets_installed(self.vault)
        self.assertEqual((self.vault / NAV_PLUGIN / "data.json").read_text(), '{"focus": "Notes"}')
        self.assertEqual((self.vault / CITY_PLUGIN / "data.json").read_text(), '{"zoom": 2}')

        backup = self.backup_dirs()[-1]
        self.assertEqual((backup / "nexo-navigator" / "styles.css").read_bytes(), b"/* older nav */")
        self.assertTrue((backup / "nexo-navigator" / "data.json").is_file())
        self.assertEqual((backup / "nexo-city" / "styles.css").read_bytes(), b"/* older city */")
        self.assertTrue((backup / "nexo-city" / "data.json").is_file())
        self.assertEqual((backup / "snippets" / "nexo.css").read_bytes(), b"/* older snippet */")
        self.assertEqual(json.loads((backup / "backup.json").read_text())["reason"], "update")
        self.assertTrue(any("--restore" in cmd for cmd in report["undo"]))

    def test_a_fresh_install_offers_only_the_undo_that_works(self):
        r, report = self.run_installer_json("--vault", self.tmp / "Fresh", "--no-cli", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        text = "\n".join(report["undo"])
        self.assertNotIn("--restore", text, "there was nothing before")
        self.assertNotIn("rollback", text, "a new vault has no update to revert")
        self.assertNotIn("<", text, "no placeholder to fill in")
        self.assertIn("--uninstall", text)

    @unittest.skipUnless(hasattr(os, "openpty"), "needs a pseudo-terminal")
    def test_in_a_terminal_it_asks_once_before_the_first_change(self):
        for answer, code in ((b"n\n", 1), (b"\n", 0)):
            vault = self.tmp / ("Asked" + str(code))
            master, slave = os.openpty()
            try:
                os.write(master, answer)
                r = self.run_installer("--vault", vault, "--no-cli", stdin=slave, approved=False)
            finally:
                os.close(master)
                os.close(slave)
            self.assertIn("Continue? [Y/n]", r.stdout)
            self.assertEqual("Cancelled. Nothing was changed." in r.stdout, code == 1)
            self.assertEqual((r.returncode, (vault / ".nexo").exists()), (code, code == 0), r.stdout + r.stderr)

    def test_without_an_agent_the_report_says_what_is_missing(self):
        env = {"PATH": str(self.tmp / "nothing") if WINDOWS else "/usr/bin:/bin", "CODEX_HOME": str(self.tmp / "none")}
        result, report = self.run_installer_json("--vault", self.tmp / "NoAgent", "--no-cli", "--yes", extra_env=env)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertTrue(any("No supported AI agent" in step for step in report["manual_actions"]), report["manual_actions"])

    # ---------- Obsidian running & --no-enable & settings edge cases ----------

    def test_with_obsidian_running_files_are_copied_but_settings_are_left_alone(self):
        self.running = "1"
        (self.vault / APPEARANCE).write_text('{"theme": "obsidian"}\n', encoding="utf-8")
        r, report = self.run_installer_json("--vault", self.vault, "--adopt", "--packages", "knowledge,city", "--no-cli", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(report["ok"])
        self.assert_assets_installed(self.vault)
        self.assertEqual(self.enabled_plugins(), ["other"])
        self.assertEqual((self.vault / APPEARANCE).read_text(encoding="utf-8"), '{"theme": "obsidian"}\n')
        self.assertEqual(self.stage_by_name(report, "obsidian")["status"], "manual")
        self.assertEqual(self.stage_by_name(report, "theme")["status"], "manual")
        combined_manual = "\n".join(report["manual_actions"])
        self.assertIn("Obsidian is running", combined_manual)
        self.assertIn("Settings › Community plugins", combined_manual)

    def test_no_enable_never_reads_or_writes_settings_files(self):
        (self.vault / COMMUNITY).write_text("{broken", encoding="utf-8")
        (self.vault / APPEARANCE).write_text("{broken", encoding="utf-8")
        r, report = self.run_installer_json("--vault", self.vault, "--adopt", "--packages", "knowledge,city", "--no-cli", "--no-enable", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assert_assets_installed(self.vault)
        self.assertEqual((self.vault / COMMUNITY).read_text(encoding="utf-8"), "{broken")
        self.assertEqual((self.vault / APPEARANCE).read_text(encoding="utf-8"), "{broken")
        self.assertTrue(report["manual_actions"])

    def test_missing_community_plugins_and_appearance_are_created(self):
        (self.vault / COMMUNITY).unlink()
        r, report = self.run_installer_json("--vault", self.vault, "--adopt", "--packages", "knowledge,city", "--no-cli", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.enabled_plugins(), ["nexo-city", "nexo-navigator"])
        self.assertEqual(self.enabled_snippets(), ["nexo"])

    # ---------- invalid paths & refusals ----------

    def test_invalid_paths_are_refused_with_nothing_written(self):
        regular_file = self.tmp / "a-file.txt"
        regular_file.write_text("hi", encoding="utf-8")
        symlink_vault = self.tmp / "symlink-vault"
        target_dir = self.tmp / "real-dir"
        target_dir.mkdir()
        symlink_vault.symlink_to(target_dir, target_is_directory=True)
        inside_checkout = REPO / "tmp-refused-vault"

        for bad_path in (regular_file, inside_checkout, self.home, Path("/"), symlink_vault):
            r, report = self.run_installer_json("--vault", bad_path, "--no-cli", "--yes")
            self.assertEqual(r.returncode, 1, "expected refusal for {}".format(bad_path))
            self.assertFalse(report["ok"])
            self.assertEqual(self.stage_by_name(report, "vault")["status"], "failed")
            self.assertFalse(inside_checkout.exists())
            self.assertFalse(self.nexo_home.exists())
            self.assertFalse(self.xdg_config.exists())

    def test_non_interactive_without_vault_flag_is_refused(self):
        r, report = self.run_installer_json("--no-cli", "--yes")
        self.assertEqual(r.returncode, 1)
        self.assertFalse(report["ok"])
        self.assertIn("--vault", self.stage_by_name(report, "vault")["summary"])

    def test_symbolic_link_inside_plugins_is_refused_without_writing_outside(self):
        outside = self.tmp / "outside"
        outside.mkdir()
        (self.vault / ".obsidian" / "plugins" / "nexo-navigator").symlink_to(outside, target_is_directory=True)
        r, report = self.run_installer_json("--vault", self.vault, "--adopt", "--no-cli", "--yes")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.stage_by_name(report, "vault")["status"], "failed")
        self.assertIn("symbolic link", self.stage_by_name(report, "vault")["summary"])
        self.assertEqual(list(outside.iterdir()), [])
        self.assertFalse((self.vault / ".nexo").exists(), "refused before the first change")

    # ---------- --check writes nothing ----------

    def test_check_mode_writes_nothing_anywhere(self):
        new_vault = self.tmp / "CheckNew"
        r1, rep1 = self.run_installer_json("--check", "--vault", new_vault, "--no-cli", "--yes")
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
        self.assertEqual(rep1["mode"], "check")
        self.assertEqual(self.stage_by_name(rep1, "state")["status"], "skipped")
        self.assertFalse(new_vault.exists())
        self.assertFalse(self.nexo_home.exists())
        self.assertFalse(self.xdg_config.exists())
        self.assertFalse(self.backups.exists())

        before = self.snapshot(skip_nexo_assets=False)
        r2, rep2 = self.run_installer_json("--check", "--vault", self.vault, "--adopt", "--no-cli", "--yes")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertEqual(self.snapshot(skip_nexo_assets=False), before)
        self.assertFalse(self.nexo_home.exists())
        self.assertFalse(self.xdg_config.exists())

    # ---------- user config preservation ----------

    def test_existing_config_pointing_to_other_vault_is_never_overwritten(self):
        cfg = self.xdg_config / "nexo" / "config.toml"
        cfg.parent.mkdir(parents=True)
        original = 'vault = "/data/OtherVault"\n\n[extension]\nflag = true\n'
        cfg.write_text(original, encoding="utf-8")

        target = self.tmp / "SecondVault"
        r, report = self.run_installer_json("--vault", target, "--no-cli", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(cfg.read_text(encoding="utf-8"), original)
        self.assertEqual(self.stage_by_name(report, "config")["status"], "manual")
        self.assertTrue(any("/data/OtherVault" in m for m in report["manual_actions"]))

    # ---------- partial failure recovery ----------

    def test_partial_failure_after_vault_stage_resumes_and_completes_on_rerun(self):
        # Corrupt community-plugins.json so Stage 4 (adopt) succeeds and Stage 6 (obsidian) fails
        (self.vault / COMMUNITY).write_text("{broken", encoding="utf-8")
        r1, rep1 = self.run_installer_json("--vault", self.vault, "--adopt", "--packages", "knowledge,city", "--no-cli", "--yes")
        self.assertEqual(r1.returncode, 1)
        self.assertFalse(rep1["ok"])
        self.assertEqual(self.stage_by_name(rep1, "vault")["status"], "ok")
        self.assertEqual(self.stage_by_name(rep1, "obsidian")["status"], "failed")
        self.assertFalse((self.vault / NAV_PLUGIN).exists(), "failed obsidian stage must not write partial plugins")
        self.assertTrue((self.nexo_home / "install-state.json").is_file())
        state1 = json.loads((self.nexo_home / "install-state.json").read_text(encoding="utf-8"))
        self.assertFalse(state1["ok"])

        # Fix the cause and rerun the exact same command: resumes cleanly
        (self.vault / COMMUNITY).write_text('[\n  "other"\n]\n', encoding="utf-8")
        r2, rep2 = self.run_installer_json("--vault", self.vault, "--adopt", "--packages", "knowledge,city", "--no-cli", "--yes")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertTrue(rep2["ok"])
        self.assert_assets_installed(self.vault)
        self.assertEqual(self.enabled_plugins(), ["other", "nexo-city", "nexo-navigator"])
        self.assertEqual(self.enabled_snippets(), ["nexo"])
        state2 = json.loads((self.nexo_home / "install-state.json").read_text(encoding="utf-8"))
        self.assertTrue(state2["ok"])

    # ---------- launcher handling & PATH warning ----------

    def test_unmanaged_launcher_is_not_overwritten_and_marks_cli_manual(self):
        self.make_fake_venv()
        self.bin_dir.mkdir(parents=True)
        launcher = self.bin_dir / LAUNCHER
        custom_body = "#!/bin/sh\necho custom-launcher\n"
        launcher.write_text(custom_body, encoding="utf-8")
        launcher.chmod(0o755)

        target = self.tmp / "LauncherVault"
        r, report = self.run_installer_json("--vault", target, "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(launcher.read_text(encoding="utf-8"), custom_body, "unmanaged launcher must not be overwritten")
        self.assertEqual(self.stage_by_name(report, "cli")["status"], "manual")
        self.assertTrue(any("not managed" in m for m in report["manual_actions"]), report["manual_actions"])

        # Symlink launcher is also untouched
        other_script = self.tmp / "other-nexo"
        other_script.write_text("#!/bin/sh\necho other\n", encoding="utf-8")
        launcher.unlink()
        launcher.symlink_to(other_script)
        r2, rep2 = self.run_installer_json("--vault", target, "--yes")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertTrue(is_link(launcher))
        self.assertEqual(self.stage_by_name(rep2, "cli")["status"], "manual")

    @unittest.skipIf(WINDOWS, "a link to a program of an environment does not find its Python there")
    def test_symlink_to_the_managed_cli_is_accepted_as_launcher(self):
        venv_nexo = self.make_fake_venv()
        self.bin_dir.mkdir(parents=True)
        launcher = self.bin_dir / LAUNCHER
        launcher.symlink_to(venv_nexo)
        r, report = self.run_installer_json("--vault", self.tmp / "LinkedVault", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(is_link(launcher))
        self.assertFalse(any("not managed" in m for m in report["manual_actions"]), report["manual_actions"])
        self.assertIn("links to the managed CLI", self.stage_by_name(report, "cli")["summary"])

    def test_same_version_with_changed_sources_plans_a_reinstall(self):
        self.make_fake_venv()
        r, report = self.run_installer_json("--check", "--vault", self.tmp / "V")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("CLI already at", self.stage_by_name(report, "cli")["summary"])
        (self.nexo_home / "cli-source.sha256").write_text("0" * 64 + "\n", encoding="utf-8")
        r, report = self.run_installer_json("--check", "--vault", self.tmp / "V")
        self.assertIn("the installed code differs from this checkout", self.stage_by_name(report, "cli")["summary"])
        mod = load_installer()
        snippet = self.tmp / "checkout" / "src" / "nexo" / "data" / "vault-template" / ".obsidian" / "snippets" / "x.css"
        snippet.parent.mkdir(parents=True)
        snippet.write_text("a {}\n", encoding="utf-8")
        mod.ROOT = str(self.tmp / "checkout")
        before = mod.source_digest()
        self.assertEqual(before, mod.source_digest())
        snippet.write_text("b {}\n", encoding="utf-8")
        self.assertNotEqual(before, mod.source_digest())

    def test_managed_launcher_is_created_with_marker_and_warns_when_not_on_path(self):
        venv_nexo = self.make_fake_venv()
        target = self.tmp / "ManagedLauncherVault"
        r, report = self.run_installer_json("--vault", target, "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        launcher = self.bin_dir / LAUNCHER
        self.assertTrue(launcher.is_file())
        if WINDOWS:
            self.assertEqual(launcher.read_bytes(), venv_nexo.read_bytes(), "the program of the environment")
        else:
            self.assertIn("# nexo launcher (managed by Nexo's installer)", launcher.read_text(encoding="utf-8"))
            self.assertTrue(bool(launcher.stat().st_mode & stat.S_IXUSR))
        # bin_dir is not on PATH, so a manual action warns about PATH without touching shell rc files
        self.assertEqual(self.stage_by_name(report, "cli")["status"], "manual")
        self.assertTrue(any(str(self.bin_dir) in m and "PATH" in m for m in report["manual_actions"]))
        shell_rc_files = {".bashrc", ".zshrc", ".profile", ".bash_profile", ".zprofile"}
        self.assertEqual(
            [p.name for p in self.home.iterdir() if p.name in shell_rc_files],
            [],
            "installer must never edit shell rc files",
        )

        # When bin_dir IS on PATH, Stage 3 status is ok
        extra_path = os.pathsep.join((str(self.bin_dir), os.environ.get("PATH", "")))
        r2, rep2 = self.run_installer_json("--vault", target, "--yes", extra_env={"PATH": extra_path})
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertEqual(self.stage_by_name(rep2, "cli")["status"], "ok")

    # ---------- other systems ----------

    def test_an_unknown_system_is_refused_at_stage_1(self):
        mod = load_installer()
        buf = io.StringIO()
        with mock.patch.object(sys, "platform", "sunos5"), mock.patch.object(mod, "WINDOWS", False), contextlib.redirect_stdout(buf):
            code = mod.main(["--vault", str(self.tmp / "Vault"), "--no-cli", "--yes", "--json"])
        self.assertEqual(code, 1)
        detect = self.stage_by_name(json.loads(buf.getvalue().strip()), "detect")
        self.assertEqual(detect["status"], "failed")
        self.assertIn("unsupported operating system", detect["summary"].lower())
        self.assertFalse((self.tmp / "Vault").exists())

    def test_the_launcher_of_windows_is_recognised_without_a_marker(self):
        mod = load_installer()
        launcher = self.tmp / "bin" / "nexo.exe"
        program = self.nexo_home / "venv" / "Scripts" / "nexo.exe"
        program.parent.mkdir(parents=True)
        program.write_bytes(b"MZ first")
        with mock.patch.dict(os.environ, NEXO_HOME=str(self.nexo_home)), mock.patch.object(mod, "WINDOWS", True):
            self.assertEqual(mod._venv_program(str(self.nexo_home / "venv"), "nexo"), str(program))
            self.assertEqual(mod._inspect_launcher(str(launcher))[0], "missing")
            mod._write_launcher(str(launcher), mod._launcher_content(str(program)))
            self.assertEqual(launcher.read_bytes(), b"MZ first")
            program.write_bytes(b"MZ second")  # an upgrade: pip writes another program
            self.assertEqual(mod._inspect_launcher(str(launcher)), ("managed", b"MZ first"))
            (self.nexo_home / "launcher.sha256").unlink()  # stopped between the launcher and its record
            launcher.write_bytes(b"MZ second")
            self.assertEqual(mod._inspect_launcher(str(launcher))[0], "managed")
            mod._record_launcher(b"MZ second")  # the next run completes it, and a later upgrade still knows the launcher
            program.write_bytes(b"MZ third")
            self.assertEqual(mod._inspect_launcher(str(launcher))[0], "managed")
            launcher.write_bytes(b"MZ of another program")
            self.assertEqual(mod._inspect_launcher(str(launcher))[0], "unmanaged")
            with mock.patch.object(mod.osfiles, "replace", side_effect=PermissionError(13, "in use")), \
                    self.assertRaisesRegex(mod.InstallError, "Close the programs that are using `nexo`"):
                mod._write_launcher(str(launcher), b"x")
            self.assertEqual(launcher.read_bytes(), b"MZ of another program")

    def test_the_path_step_of_windows_is_one_command_for_powershell(self):
        mod = load_installer()
        with mock.patch.object(mod, "WINDOWS", True):
            step = mod.path_step(r"C:\People\O'Neil\.local\bin")
        self.assertIn(r"+ ';C:\People\O''Neil\.local\bin', 'User')", step)
        self.assertNotIn("export", step)

    # ---------- restore, list-backups, uninstall, known vaults ----------

    def test_restore_puts_back_latest_backup_for_both_plugins_and_snippet(self):
        self.run_installer("--vault", self.vault, "--adopt", "--packages", "knowledge,city", "--no-cli", "--yes")
        (self.vault / NAV_PLUGIN / "styles.css").write_bytes(b"/* older nav */")
        (self.vault / CITY_PLUGIN / "styles.css").write_bytes(b"/* older city */")
        (self.vault / SNIPPET).write_bytes(b"/* older snippet */")
        self.run_installer("--vault", self.vault, "--no-cli", "--yes")

        r = self.run_installer("--vault", self.vault, "--restore")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((self.vault / NAV_PLUGIN / "styles.css").read_bytes(), b"/* older nav */")
        self.assertEqual((self.vault / CITY_PLUGIN / "styles.css").read_bytes(), b"/* older city */")
        self.assertEqual((self.vault / SNIPPET).read_bytes(), b"/* older snippet */")
        self.assertEqual(json.loads((self.backup_dirs()[-1] / "backup.json").read_text())["reason"], "before-restore")
        self.assertFalse(any((self.vault / ".obsidian" / "plugins").glob(".nexo-restore-*")))

        listing = self.run_installer("--vault", self.vault, "--list-backups")
        self.assertEqual(listing.returncode, 0)
        self.assertIn("before-restore", listing.stdout)
        self.assertIn("nexo-city", listing.stdout)
        self.assertIn("nexo-navigator", listing.stdout)
        self.assertEqual(self.run_installer("--vault", self.vault, "--restore", "nope").returncode, 1)

    def test_uninstall_backs_up_removes_and_disables_both_plugins_and_snippet(self):
        self.run_installer("--vault", self.vault, "--adopt", "--packages", "knowledge,city", "--no-cli", "--yes")
        (self.vault / NAV_PLUGIN / "data.json").write_text("{}", encoding="utf-8")
        (self.vault / CITY_PLUGIN / "data.json").write_text("{}", encoding="utf-8")
        before = self.snapshot(skip_nexo_assets=True)

        r = self.run_installer("--vault", self.vault, "--uninstall")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse((self.vault / NAV_PLUGIN).exists())
        self.assertFalse((self.vault / CITY_PLUGIN).exists())
        self.assertFalse((self.vault / SNIPPET).exists())
        self.assertEqual(self.enabled_plugins(), ["other"])
        self.assertEqual(self.enabled_snippets(), [])
        backup = self.backup_dirs()[-1]
        self.assertTrue((backup / "nexo-navigator" / "data.json").is_file())
        self.assertTrue((backup / "nexo-city" / "data.json").is_file())
        self.assertTrue((backup / "snippets" / "nexo.css").is_file())
        self.assertEqual(self.snapshot(skip_nexo_assets=True), before)
        self.assertIn("nothing to do", self.run_installer("--vault", self.vault, "--uninstall").stdout)

    def test_restore_after_uninstall_enables_what_was_enabled(self):
        self.run_installer("--vault", self.vault, "--adopt", "--packages", "knowledge,city", "--no-cli", "--yes")
        plugins, snippets = self.enabled_plugins(), self.enabled_snippets()
        r = self.run_installer("--vault", self.vault, "--uninstall")
        self.assertIn(str(self.vault), r.stdout, "it says which vault")
        self.running = "1"
        self.assertIn("were not enabled again: turn on nexo-city, nexo-navigator", self.run_installer("--vault", self.vault, "--restore").stdout)
        self.assertEqual(self.enabled_plugins(), ["other"], "Obsidian is open and would overwrite its settings")
        self.running = "0"
        uninstalled = next(b.name for b in self.backup_dirs() if json.loads((b / "backup.json").read_text())["reason"] == "uninstall")
        self.assertEqual(self.run_installer("--vault", self.vault, "--restore", uninstalled).returncode, 0)
        self.assertEqual((sorted(self.enabled_plugins()), self.enabled_snippets()), (sorted(plugins), snippets))

    def test_maintenance_never_takes_another_vault_for_the_configured_one(self):
        self.run_installer("--vault", self.vault, "--adopt", "--packages", "knowledge,city", "--no-cli", "--yes")
        self.register(self.vault)
        config = self.xdg_config / "nexo" / "config.toml"
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text("vault = {}\n".format(json.dumps(str(self.tmp / "unplugged"))), encoding="utf-8")
        before = self.snapshot()
        r = self.run_installer("--uninstall", "--yes")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("unplugged", r.stdout)
        self.assertEqual(self.snapshot(), before)

    def test_a_linked_obsidian_folder_is_refused_before_anything_is_written(self):
        outside = self.tmp / "settings"
        (self.vault / ".obsidian").rename(outside)
        (self.vault / ".obsidian").symlink_to(outside, target_is_directory=True)
        for mode in (("--check",), ("--yes",)):
            r = self.run_installer("--vault", self.vault, "--adopt", "--no-cli", *mode)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("is a symbolic link", r.stdout)
            self.assertFalse((self.vault / ".nexo").exists())

    def test_uninstall_waits_for_obsidian_to_be_closed(self):
        self.run_installer("--vault", self.vault, "--adopt", "--packages", "knowledge,city", "--no-cli", "--yes")
        self.running = "1"
        r = self.run_installer("--vault", self.vault, "--uninstall")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Obsidian is running", r.stdout)
        self.assert_assets_installed(self.vault)

    def register(self, *paths):
        self.registry.write_text(
            json.dumps({"vaults": {str(i): {"path": str(p), "ts": i, "open": i == 0} for i, p in enumerate(paths)}}),
            encoding="utf-8",
        )

    def test_maintenance_known_vaults_confirmation_and_disambiguation(self):
        self.register(self.vault, self.tmp / "deleted vault")
        r = self.run_installer("--list-backups")
        self.assertEqual(r.returncode, 1)
        self.assertIn("--yes", r.stdout)
        r = self.run_installer("--list-backups", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout)

        other = self.tmp / "Second"
        (other / ".obsidian").mkdir(parents=True)
        self.register(self.vault, other)
        r = self.run_installer("--list-backups", "--yes")
        self.assertEqual(r.returncode, 1)
        self.assertIn(str(other), r.stdout)

        config = self.xdg_config / "nexo" / "config.toml"
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text("vault = {}\n".format(json.dumps(str(self.vault))), encoding="utf-8")
        r = self.run_installer("--list-backups")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn(str(self.vault), r.stdout)
        config.unlink()

        self.registry.unlink()
        r = self.run_installer("--list-backups", "--yes")
        self.assertEqual(r.returncode, 1)
        self.assertIn("--vault", r.stdout)

    # ---------- packaging & shell bootstrap ----------

    def test_zip_holds_only_the_runtime_files_and_installs_by_extraction(self):
        out = self.tmp / "Nexo-Obsidian-Extension.zip"
        r = subprocess.run(
            [sys.executable, str(REPO / "scripts" / "build_obsidian_plugin.py"), "--zip", str(out)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with zipfile.ZipFile(out) as archive:
            self.assertEqual(
                sorted(archive.namelist()),
                [
                    "nexo-navigator/",
                    "nexo-navigator/main.js",
                    "nexo-navigator/manifest.json",
                    "nexo-navigator/styles.css",
                ],
            )
            self.assertIsNone(archive.testzip())
            archive.extractall(self.vault / ".obsidian" / "plugins")
        for name, data in self.built.items():
            self.assertEqual((self.vault / NAV_PLUGIN / name).read_bytes(), data, name)
        again = self.tmp / "again.zip"
        subprocess.run(
            [sys.executable, str(REPO / "scripts" / "build_obsidian_plugin.py"), "--zip", str(again)],
            capture_output=True,
            check=True,
        )
        self.assertEqual(
            hashlib.sha256(out.read_bytes()).digest(),
            hashlib.sha256(again.read_bytes()).digest(),
            "the ZIP is reproducible",
        )

    @unittest.skipIf(sys.platform.startswith("win"), "install.sh is for macOS and Linux")
    def test_install_sh_runs_the_canonical_installer(self):
        target = self.tmp / "ShellVault"
        r = subprocess.run(
            ["sh", str(REPO / "install.sh"), "--vault", str(target), "--no-cli", "--yes"],
            capture_output=True,
            text=True,
            env=self.make_env(),
            stdin=subprocess.DEVNULL,
            timeout=120,
        )
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("[1/12] detect", r.stdout)
        self.assertIn("[12/12] report", r.stdout)
        self.assertIn("Installation complete.", r.stdout)
        self.assert_assets_installed(target)

    @unittest.skipUnless(os.name == "nt", "install.cmd is for Windows")
    def test_install_cmd_runs_the_canonical_installer_from_both_terminals(self):
        command = [str(REPO / "install.cmd"), "--vault", None, "--no-cli", "--yes"]
        for name, shell in (("cmd & más", ["cmd", "/d", "/c"]), ("powershell", ["powershell", "-NoProfile", "-File"])):
            with self.subTest(shell=name):
                target = self.tmp / name
                args = [part or str(target) for part in command]
                if name == "powershell":
                    script = self.tmp / "run.ps1"
                    script.write_text("& '{}'\nexit $LASTEXITCODE\n".format("' '".join(args)), encoding="utf-8-sig")
                    args = ["-ExecutionPolicy", "Bypass", "-File", str(script)]
                    shell = shell[:-1]
                r = subprocess.run([*shell, *args], capture_output=True, encoding="utf-8", errors="replace", env=self.make_env(),
                                   stdin=subprocess.DEVNULL, timeout=120)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn("Installation complete.", r.stdout)
                self.assert_assets_installed(target)
        r = subprocess.run(["cmd", "/d", "/c", str(REPO / "install.cmd"), "--packages", "calender", "--vault", str(self.tmp / "No"), "--yes"],
                           capture_output=True, encoding="utf-8", errors="replace", env=self.make_env(), stdin=subprocess.DEVNULL, timeout=120)
        self.assertEqual(r.returncode, 1, "the exit code of the installer is the one of the command")

    def test_install_cmd_keeps_the_line_ends_that_windows_needs(self):
        data = (REPO / "install.cmd").read_bytes()
        self.assertEqual(data.count(b"\n"), data.count(b"\r\n"))
        self.assertTrue(data.isascii())

    # ---------- packages & conversational setup protocol ----------

    def test_without_a_terminal_it_needs_the_users_approval(self):
        target = self.tmp / "Unapproved"
        r = self.run_installer("--vault", target, "--no-cli", approved=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("Nothing was changed", r.stdout)
        self.assertIn("--check", r.stdout)
        self.assertFalse(target.exists())

    def test_a_mistyped_package_or_agent_changes_nothing(self):
        target = self.tmp / "Mistyped"
        for flag, value in (("--packages", "calender"), ("--remove", "calender"), ("--agents", "cloude")):
            with self.subTest(flag):
                r = self.run_installer("--vault", target, "--no-cli", flag, value)
                self.assertEqual(r.returncode, 1)
                self.assertIn("Nothing was changed", r.stdout)
                self.assertFalse(target.exists() or self.nexo_home.exists())

    def test_without_an_agent_it_says_what_is_missing(self):
        tools = self.tmp / "tools"
        tools.mkdir()
        for name in () if WINDOWS else ("git", "sh"):
            (tools / name).symlink_to(shutil.which(name))
        r, report = self.run_installer_json("--vault", self.tmp / "Alone", "--no-cli", extra_env={"PATH": str(tools)})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(any("No supported AI agent was found" in step for step in report["manual_actions"]), report["manual_actions"])

    def test_catalog_and_check_plan_with_packages_write_nothing(self):
        (self.home / ".claude").mkdir(parents=True, exist_ok=True)
        self.codex_home.mkdir(parents=True, exist_ok=True)

        r_cat, catalog = self.run_installer_json("--catalog")
        self.assertEqual(r_cat.returncode, 0, r_cat.stdout + r_cat.stderr)
        self.assertTrue(catalog["ok"])
        pkg_ids = [p["id"] for p in catalog["packages"]]
        self.assertEqual(pkg_ids, ["core", "knowledge", "discovery", "academic", "degree", "calendar", "development", "work", "orchestration", "obsidian", "city"])
        self.assertFalse(self.nexo_home.exists())
        self.assertFalse(self.xdg_config.exists())
        self.assertFalse((self.home / ".claude" / "skills").exists())
        self.assertFalse((self.codex_home / "skills").exists())

        r_cat_text = self.run_installer("--catalog")
        self.assertEqual(r_cat_text.returncode, 0, r_cat_text.stdout + r_cat_text.stderr)
        self.assertIn("Nexo package catalog:", r_cat_text.stdout)
        self.assertIn("academic", r_cat_text.stdout)
        for skill_id in (cid for cid, comp in catalog["components"].items() if comp["kind"] == "skill"):
            self.assertIn("- skill {}: ".format(skill_id), r_cat_text.stdout)

        r_plan, plan_report = self.run_installer_json("--check", "--packages", "academic", "--no-cli")
        self.assertEqual(r_plan.returncode, 0, r_plan.stdout + r_plan.stderr)
        self.assertTrue(plan_report["ok"])
        self.assertEqual(plan_report["mode"], "check")
        self.assertEqual(plan_report["packages"]["selected"], ["core", "knowledge", "academic"])
        self.assertEqual(plan_report["packages"]["resolved"], ["core", "knowledge", "academic"])
        self.assertEqual(set(plan_report["packages"]["added_by_dependency"]), {"core", "knowledge"})
        self.assertEqual(sorted(plan_report["agents"]), ["claude", "codex"])
        self.assertEqual(self.stage_by_name(plan_report, "obsidian")["status"], "skipped")
        self.assertEqual(self.stage_by_name(plan_report, "theme")["status"], "skipped")
        self.assertEqual(self.stage_by_name(plan_report, "city")["status"], "skipped")
        self.assertFalse(self.nexo_home.exists())
        self.assertFalse(self.xdg_config.exists())
        self.assertFalse((self.home / ".claude" / "skills").exists())
        self.assertFalse((self.codex_home / "skills").exists())

    def test_fresh_install_installs_recommended_packages_and_links_agents_idempotently(self):
        (self.home / ".claude").mkdir(parents=True, exist_ok=True)
        self.codex_home.mkdir(parents=True, exist_ok=True)
        target = self.tmp / "PkgFreshVault"

        r1, rep1 = self.run_installer_json("--vault", target, "--no-cli", "--yes")
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
        self.assertTrue(rep1["ok"])
        self.assertEqual(rep1["packages"]["selected"], ["core", "knowledge", "academic", "degree", "calendar", "obsidian"])
        self.assertEqual(sorted(rep1["agents"]), ["claude", "codex"])

        expected_skills = ("nexo-setup", "nexo-capture", "nexo-research", "nexo-audit", "nexo-resume", "nexo-close")
        for skill_id in expected_skills:
            store_skill = self.nexo_home / "skills" / skill_id
            self.assertTrue((store_skill / "SKILL.md").is_file(), skill_id)
            for agent_dir in (self.home / ".claude" / "skills", self.codex_home / "skills"):
                link = agent_dir / skill_id
                self.assertTrue(is_link(link), str(link))
                self.assertEqual(link.resolve(), store_skill.resolve())
        self.assertFalse((self.nexo_home / "skills" / "nexo-review").exists())

        state = json.loads((self.nexo_home / "install-state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["source"], str(REPO))
        self.assertEqual(state["packages"], ["core", "knowledge", "academic", "degree", "calendar", "obsidian"])

        r_status, status_payload = self.run_installer_json("--status", "--vault", target)
        self.assertEqual(r_status.returncode, 0, r_status.stdout + r_status.stderr)
        self.assertTrue(status_payload["ok"])
        self.assertEqual(status_payload["source"], str(REPO))
        self.assertEqual([p["id"] for p in status_payload["packages"]], ["core", "knowledge", "academic", "degree", "calendar", "obsidian"])
        self.assertEqual(status_payload["problems"], [])
        for sk in status_payload["skills"]:
            self.assertEqual(sk["integrity"], "ok")
            self.assertEqual(sk["links"]["claude"], "ok")
            self.assertEqual(sk["links"]["codex"], "ok")

        r_status_text = self.run_installer("--status", "--vault", target)
        self.assertEqual(r_status_text.returncode, 0, r_status_text.stdout + r_status_text.stderr)
        self.assertIn("Problems:    none", r_status_text.stdout)

        # Rerun changes nothing
        vault_state = {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in target.rglob("*") if p.is_file()}
        skills_state = {
            p: (p.stat().st_mtime_ns, p.read_bytes())
            for p in (self.nexo_home / "skills").rglob("*")
            if p.is_file()
        }
        r2, rep2 = self.run_installer_json("--vault", target, "--no-cli", "--yes")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertEqual(rep2["packages"]["applied"], [])
        self.assertEqual(
            {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in target.rglob("*") if p.is_file()},
            vault_state,
        )
        self.assertEqual(
            {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in (self.nexo_home / "skills").rglob("*") if p.is_file()},
            skills_state,
        )

    def test_adding_city_later_turns_it_on(self):
        target = self.tmp / "CityLater"
        self.running = "0"
        r1, _ = self.run_installer_json("--vault", target, "--no-cli", "--yes")
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
        self.assertEqual(self.enabled_plugins(target), ["nexo-navigator"])
        self.running = "1"
        r2, rep2 = self.run_installer_json("--vault", target, "--packages", "city", "--no-cli", "--yes")
        self.assertEqual(self.enabled_plugins(target), ["nexo-navigator"], "Obsidian is open: its settings stay as they are")
        self.assertTrue(any("Enable" in step and "Nexo City" in step for step in rep2["manual_actions"]), rep2["manual_actions"])
        self.running = "0"
        r3, rep3 = self.run_installer_json("--vault", target, "--no-cli", "--yes")
        self.assertEqual(r3.returncode, 0, r3.stdout + r3.stderr)
        self.assertEqual(self.enabled_plugins(target), ["nexo-navigator", "nexo-city"])
        self.assertTrue(rep3["backups"])

    def test_discovery_package_sets_up_the_inbox_idempotently(self):
        (self.home / ".claude").mkdir(parents=True, exist_ok=True)
        target = self.tmp / "DiscoveryVault"
        r_plan, plan = self.run_installer_json("--check", "--vault", target, "--packages", "discovery", "--no-cli")
        self.assertEqual(r_plan.returncode, 0, r_plan.stdout + r_plan.stderr)
        self.assertIn("would set up the discovery inbox in 60-Discovery", self.stage_by_name(plan, "templates")["summary"])
        self.assertFalse(target.exists())

        r1, rep1 = self.run_installer_json("--vault", target, "--packages", "recommended,discovery", "--no-cli", "--yes")
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
        self.assertIn("discovery", rep1["packages"]["selected"])
        self.assertTrue((target / "60-Discovery" / "Inbox.md").is_file())
        self.assertIn('discovery = "60-Discovery"', (target / ".nexo" / "config.toml").read_text(encoding="utf-8"))
        self.assertTrue((self.nexo_home / "skills" / "nexo-discover" / "SKILL.md").is_file())
        inbox = target / "60-Discovery" / "Inbox.md"
        inbox.write_text(inbox.read_text(encoding="utf-8") + "\nhttps://example.com/kept\n", encoding="utf-8")
        before = inbox.read_bytes()

        r2, rep2 = self.run_installer_json("--vault", target, "--no-cli", "--yes")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertIn("discovery inbox: 60-Discovery", self.stage_by_name(rep2, "templates")["summary"])
        self.assertEqual(inbox.read_bytes(), before)

    def test_discovery_on_an_adopted_vault_asks_for_a_folder(self):
        target = self.tmp / "AdoptedDiscovery"
        (target / "notes").mkdir(parents=True)
        (target / "notes" / "a.md").write_text("# A\n", encoding="utf-8")
        r1, rep1 = self.run_installer_json("--vault", target, "--adopt", "--packages", "discovery", "--no-cli", "--yes")
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
        self.assertTrue(any("--discovery-folder" in step for step in rep1["manual_actions"]), rep1["manual_actions"])
        self.assertFalse((target / "60-Discovery").exists())
        r2, _ = self.run_installer_json("--vault", target, "--discovery-folder", "notes/leads", "--no-cli", "--yes")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertTrue((target / "notes" / "leads" / "Inbox.md").is_file())
        self.assertEqual((target / "notes" / "a.md").read_text(encoding="utf-8"), "# A\n")
        r3, rep3 = self.run_installer_json("--check", "--vault", target)
        self.assertEqual(r3.returncode, 0, r3.stdout + r3.stderr)
        self.assertEqual(self.stage_by_name(rep3, "templates")["details"]["discovery"], "discovery inbox: notes/leads")
        for bad in ("../escape", "notes/other"):  # outside the vault, or a second inbox
            r4, rep4 = self.run_installer_json("--check", "--vault", target, "--discovery-folder", bad)
            self.assertNotEqual(r4.returncode, 0, bad)
            self.assertEqual(self.stage_by_name(rep4, "templates")["status"], "failed")

    def test_degree_package_sets_up_its_folder_and_keeps_student_data(self):
        (self.home / ".claude").mkdir(parents=True, exist_ok=True)
        target = self.tmp / "DegreeVault"
        r_plan, plan = self.run_installer_json("--check", "--vault", target, "--packages", "degree", "--no-cli")
        self.assertEqual(r_plan.returncode, 0, r_plan.stdout + r_plan.stderr)
        self.assertIn("would set up the degree roadmap in 25-Courses/Degree", self.stage_by_name(plan, "templates")["summary"])
        self.assertFalse(target.exists())
        r1, rep1 = self.run_installer_json("--vault", target, "--packages", "recommended,degree", "--no-cli", "--yes")
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
        self.assertIn("degree", rep1["packages"]["selected"])
        progress = target / "25-Courses/Degree" / "Progress.json"
        self.assertTrue(progress.is_file())
        self.assertIn('degree = "25-Courses/Degree"', (target / ".nexo" / "config.toml").read_text(encoding="utf-8"))
        self.assertTrue((self.nexo_home / "skills" / "nexo-degree" / "references" / "plan-format.md").is_file())
        data = json.loads(progress.read_text(encoding="utf-8"))
        data["subjects"]["X1"] = {"planning": "planned", "period": "2027-1"}
        progress.write_text(json.dumps(data), encoding="utf-8")
        before = progress.read_bytes()
        # reinstall / upgrade: the student's data stays as it is
        r2, rep2 = self.run_installer_json("--vault", target, "--no-cli", "--yes")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertIn("degree roadmap: 25-Courses/Degree", self.stage_by_name(rep2, "templates")["summary"])
        self.assertEqual(progress.read_bytes(), before)
        # removal takes the skill away and never touches the vault
        r3, rep3 = self.run_installer_json("--vault", target, "--remove", "degree", "--no-cli", "--yes")
        self.assertEqual(r3.returncode, 0, r3.stdout + r3.stderr)
        self.assertFalse((self.nexo_home / "skills" / "nexo-degree").exists())
        self.assertEqual(progress.read_bytes(), before)

    def test_degree_on_an_adopted_vault_asks_for_a_folder(self):
        target = self.tmp / "AdoptedDegree"
        (target / "uni").mkdir(parents=True)
        (target / "uni" / "a.md").write_text("# A\n", encoding="utf-8")
        r1, rep1 = self.run_installer_json("--vault", target, "--adopt", "--packages", "degree", "--no-cli", "--yes")
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
        self.assertTrue(any("--degree-folder" in step for step in rep1["manual_actions"]), rep1["manual_actions"])
        self.assertFalse((target / "25-Courses/Degree").exists())
        r2, _ = self.run_installer_json("--vault", target, "--degree-folder", "uni/degree", "--no-cli", "--yes")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertTrue((target / "uni" / "degree" / "Progress.json").is_file())
        self.assertEqual((target / "uni" / "a.md").read_text(encoding="utf-8"), "# A\n")

    def test_plugin_update_while_obsidian_is_open_asks_for_a_reload(self):
        (self.home / ".claude").mkdir(parents=True, exist_ok=True)
        target = self.vault  # adopted: the installer replaces its plugin files (standard vaults update them in stage 4)
        self.running = "0"
        r1, rep1 = self.run_installer_json("--vault", target, "--adopt", "--no-cli", "--yes")
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
        self.assertFalse(any("Reload" in m for m in rep1["manual_actions"]), rep1["manual_actions"])
        # an older plugin build is installed and Obsidian is open: the update needs a reload to show up
        main = target / ".obsidian" / "plugins" / "nexo-navigator" / "main.js"
        main.write_text("// an older Nexo Navigator\n", encoding="utf-8")
        self.running = "1"
        r2, rep2 = self.run_installer_json("--vault", target, "--no-cli", "--yes")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertNotEqual(main.read_text(encoding="utf-8"), "// an older Nexo Navigator\n")
        reload = [m for m in rep2["manual_actions"] if "Reload app without saving" in m]
        self.assertEqual(len(reload), 1, rep2["manual_actions"])
        self.assertIn("Nexo Navigator", reload[0])
        self.assertNotIn("Nexo City", reload[0])
        # nothing changed this time: no reload asked
        r3, rep3 = self.run_installer_json("--vault", target, "--no-cli", "--yes")
        self.assertFalse(any("Reload app" in m for m in rep3["manual_actions"]), rep3["manual_actions"])

    def test_calendar_package_sets_up_its_folder_and_keeps_study_data(self):
        (self.home / ".claude").mkdir(parents=True, exist_ok=True)
        target = self.tmp / "CalendarVault"
        r_plan, plan = self.run_installer_json("--check", "--vault", target, "--packages", "calendar", "--no-cli")
        self.assertEqual(r_plan.returncode, 0, r_plan.stdout + r_plan.stderr)
        self.assertIn("would set up the study calendar in 25-Courses/Calendar", self.stage_by_name(plan, "templates")["summary"])
        r1, rep1 = self.run_installer_json("--vault", target, "--packages", "recommended,calendar", "--no-cli", "--yes")
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
        self.assertIn("calendar", rep1["packages"]["selected"])
        folder = target / "25-Courses/Calendar"
        for name in ("Inputs.json", "Plan.json", "Log.json", "README.md"):
            self.assertTrue((folder / name).is_file(), name)
        self.assertIn('calendar = "25-Courses/Calendar"', (target / ".nexo" / "config.toml").read_text(encoding="utf-8"))
        self.assertTrue((self.nexo_home / "skills" / "nexo-calendar" / "references" / "changes.md").is_file())
        log = folder / "Log.json"
        log.write_text(json.dumps({"schema": 1, "records": [{"id": "l00001", "session": "x@1", "status": "completed",
                                                             "date": "2027-03-01"}]}), encoding="utf-8")
        before = log.read_bytes()
        # reinstall / upgrade keeps the study history; removal takes the skill away and never touches the vault
        r2, rep2 = self.run_installer_json("--vault", target, "--no-cli", "--yes")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertIn("study calendar: 25-Courses/Calendar", self.stage_by_name(rep2, "templates")["summary"])
        self.assertEqual(log.read_bytes(), before)
        r3, _ = self.run_installer_json("--vault", target, "--remove", "calendar", "--no-cli", "--yes")
        self.assertEqual(r3.returncode, 0, r3.stdout + r3.stderr)
        self.assertFalse((self.nexo_home / "skills" / "nexo-calendar").exists())
        self.assertEqual(log.read_bytes(), before)
        # adding it again finds the existing folder and its history
        r4, rep4 = self.run_installer_json("--vault", target, "--packages", "calendar", "--no-cli", "--yes")
        self.assertEqual(r4.returncode, 0, r4.stdout + r4.stderr)
        self.assertIn("study calendar: 25-Courses/Calendar", self.stage_by_name(rep4, "templates")["summary"])
        self.assertEqual(log.read_bytes(), before)

    def test_calendar_on_an_adopted_vault_asks_for_a_folder(self):
        target = self.tmp / "AdoptedCalendar"
        (target / "uni").mkdir(parents=True)
        r1, rep1 = self.run_installer_json("--vault", target, "--adopt", "--packages", "calendar", "--no-cli", "--yes")
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
        self.assertTrue(any("--calendar-folder" in step for step in rep1["manual_actions"]), rep1["manual_actions"])
        r2, _ = self.run_installer_json("--vault", target, "--calendar-folder", "uni/calendar", "--no-cli", "--yes")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertTrue((target / "uni" / "calendar" / "Inputs.json").is_file())

    def test_work_package_sets_up_its_workspace_and_keeps_projects(self):
        (self.home / ".claude").mkdir(parents=True, exist_ok=True)
        target = self.tmp / "WorkVault"
        r_plan, plan = self.run_installer_json("--check", "--vault", target, "--packages", "work", "--no-cli")
        self.assertEqual(r_plan.returncode, 0, r_plan.stdout + r_plan.stderr)
        self.assertIn("would set up the project workspace in 20-Projects/Workspace",
                      self.stage_by_name(plan, "templates")["summary"])
        r1, rep1 = self.run_installer_json("--vault", target, "--packages", "recommended,work", "--no-cli", "--yes")
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
        folder = target / "20-Projects/Workspace"
        self.assertTrue((folder / "Library.json").is_file())
        self.assertIn('work = "20-Projects/Workspace"', (target / ".nexo" / "config.toml").read_text(encoding="utf-8"))
        self.assertTrue((self.nexo_home / "skills" / "nexo-work" / "references" / "workflows.md").is_file())
        project = folder / "demo" / "Project.json"
        project.parent.mkdir()
        project.write_text('{"schema": 1}\n', encoding="utf-8")
        before = project.read_bytes()
        r2, rep2 = self.run_installer_json("--vault", target, "--remove", "work", "--no-cli", "--yes")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertTrue(any("Workspace/demo" in step for step in rep2["manual_actions"]), "a project that cannot be read is not a failed installation")
        self.assertFalse((self.nexo_home / "skills" / "nexo-work").exists())
        self.assertEqual(project.read_bytes(), before)
        r3, rep3 = self.run_installer_json("--vault", target, "--packages", "work", "--no-cli", "--yes")
        self.assertEqual(r3.returncode, 0, r3.stdout + r3.stderr)
        self.assertIn("project workspace: 20-Projects/Workspace", self.stage_by_name(rep3, "templates")["summary"])
        self.assertEqual(project.read_bytes(), before)

    def test_add_and_remove_development_package_leaves_vault_untouched(self):
        (self.home / ".claude").mkdir(parents=True, exist_ok=True)
        self.codex_home.mkdir(parents=True, exist_ok=True)
        target = self.tmp / "DevPkgVault"

        r1, _ = self.run_installer_json("--vault", target, "--no-cli", "--yes")
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)

        # Add development on rerun
        r2, rep2 = self.run_installer_json("--vault", target, "--packages", "development", "--no-cli", "--yes")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertTrue(rep2["ok"])
        self.assertIn("development", rep2["packages"]["selected"])
        self.assertIn("knowledge", rep2["packages"]["selected"])
        dev_skills = ("nexo-task-contract", "nexo-review")
        for skill_id in dev_skills:
            self.assertTrue((self.nexo_home / "skills" / skill_id / "SKILL.md").is_file())
            self.assertTrue(is_link(self.home / ".claude" / "skills" / skill_id))
            self.assertTrue(is_link(self.codex_home / "skills" / skill_id))

        # Remove development: skills and links removed, vault untouched byte-for-byte
        vault_before = {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in target.rglob("*") if p.is_file()}
        r3, rep3 = self.run_installer_json("--vault", target, "--remove", "development", "--no-cli", "--yes")
        self.assertEqual(r3.returncode, 0, r3.stdout + r3.stderr)
        self.assertTrue(rep3["ok"])
        self.assertNotIn("development", rep3["packages"]["selected"])
        for skill_id in dev_skills:
            self.assertFalse((self.nexo_home / "skills" / skill_id).exists())
            self.assertFalse((self.home / ".claude" / "skills" / skill_id).exists())
            self.assertFalse((self.codex_home / "skills" / skill_id).exists())
        self.assertTrue((self.nexo_home / "skills" / "nexo-capture" / "SKILL.md").is_file())
        self.assertEqual(
            {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in target.rglob("*") if p.is_file()},
            vault_before,
            "removing a package must never modify or delete vault files",
        )

    def test_existing_user_skill_folder_is_kept_byte_identical_and_reported(self):
        user_skill = self.home / ".claude" / "skills" / "nexo-capture"
        user_skill.mkdir(parents=True)
        user_bytes = b"---\nname: nexo-capture\n---\nMy personal capture skill.\n"
        (user_skill / "SKILL.md").write_bytes(user_bytes)
        self.codex_home.mkdir(parents=True, exist_ok=True)
        target = self.tmp / "ConflictSkillVault"

        r_text = self.run_installer("--vault", target, "--no-cli", "--yes")
        self.assertEqual(r_text.returncode, 0, r_text.stdout + r_text.stderr)
        self.assertEqual((user_skill / "SKILL.md").read_bytes(), user_bytes)
        self.assertFalse(is_link(user_skill))
        self.assertIn("kept:", r_text.stdout)
        self.assertIn("nexo-capture", r_text.stdout)
        # Codex still got its symlink normally
        self.assertTrue(is_link(self.codex_home / "skills" / "nexo-capture"))

        r_json, rep = self.run_installer_json("--vault", target, "--no-cli", "--yes")
        self.assertEqual(r_json.returncode, 0, r_json.stdout + r_json.stderr)
        self.assertTrue(
            any(c.get("component") == "nexo-capture" and c.get("agent") == "claude" for c in rep["packages"]["conflicts"]),
            rep["packages"]["conflicts"],
        )
        self.assertEqual((user_skill / "SKILL.md").read_bytes(), user_bytes)

    def test_a_new_vault_without_the_obsidian_package_has_nothing_to_turn_off(self):
        target = self.tmp / "plain"
        r, report = self.run_installer_json("--vault", target, "--packages", "knowledge", "--no-cli", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads((target / ".obsidian" / "community-plugins.json").read_text()), [])
        self.assertEqual(json.loads((target / ".obsidian" / "appearance.json").read_text()), {"enabledCssSnippets": []})
        self.assertFalse([m for m in report["manual_actions"] if "Disable" in m], report["manual_actions"])
        r, report = self.run_installer_json("--vault", target, "--packages", "obsidian", "--no-cli", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_core_only_and_obsidian_without_city_on_adopted_vault_respect_selection(self):
        # 1. First install with --packages core on an adopted vault: no plugins copied; stages 6-8 skipped
        r1, rep1 = self.run_installer_json("--vault", self.vault, "--adopt", "--packages", "core", "--no-cli", "--yes")
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
        self.assertTrue(rep1["ok"])
        self.assertEqual(rep1["packages"]["selected"], ["core"])
        self.assertFalse((self.vault / NAV_PLUGIN).exists())
        self.assertFalse((self.vault / CITY_PLUGIN).exists())
        self.assertFalse((self.vault / SNIPPET).exists())
        self.assertEqual(self.enabled_plugins(), ["other"])
        for stage_name in ("obsidian", "theme", "city"):
            stage = self.stage_by_name(rep1, stage_name)
            self.assertEqual(stage["status"], "skipped", stage_name)
            self.assertEqual(stage["summary"], "package not selected", stage_name)
        self.assertEqual(self.stage_by_name(rep1, "validate")["status"], "ok")

        # 2. Add obsidian (without city): copies/enables only nexo-navigator + snippet; nexo-city untouched, stage 8 skipped
        r2, rep2 = self.run_installer_json("--vault", self.vault, "--packages", "obsidian", "--no-cli", "--yes")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertTrue(rep2["ok"])
        self.assertEqual(rep2["packages"]["selected"], ["core", "obsidian"])
        self.assertTrue((self.vault / NAV_PLUGIN / "main.js").is_file())
        self.assertTrue((self.vault / SNIPPET).is_file())
        self.assertFalse((self.vault / CITY_PLUGIN).exists())
        self.assertEqual(self.enabled_plugins(), ["other", "nexo-navigator"])
        self.assertEqual(self.enabled_snippets(), ["nexo"])
        self.assertEqual(self.stage_by_name(rep2, "city")["status"], "skipped")
        self.assertEqual(self.stage_by_name(rep2, "city")["summary"], "package not selected")

        # 3. Remove obsidian: vault files remain intact, manual disable steps reported, stages 6-8 skipped
        r3, rep3 = self.run_installer_json("--vault", self.vault, "--remove", "obsidian", "--no-cli", "--yes")
        self.assertEqual(r3.returncode, 0, r3.stdout + r3.stderr)
        self.assertTrue(rep3["ok"])
        self.assertTrue((self.vault / NAV_PLUGIN / "main.js").is_file(), "removing package must never delete vault files")
        self.assertTrue((self.vault / SNIPPET).is_file())
        for stage_name in ("obsidian", "theme", "city"):
            self.assertEqual(self.stage_by_name(rep3, stage_name)["status"], "skipped", stage_name)
        self.assertTrue(any("Disable" in m for m in rep3["manual_actions"]), rep3["manual_actions"])

    def test_a_half_made_environment_is_made_again(self):
        installer = load_installer()
        venv = self.nexo_home / "venv"
        python = installer._venv_program(str(venv), "python")
        self.assertFalse(installer._venv_works(python))
        subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(venv)], check=True)  # what Ctrl-C leaves
        self.assertTrue(os.path.exists(python))
        self.assertFalse(installer._venv_works(python))
        (venv / "left-over").write_text("x", encoding="utf-8")
        installer._create_venv(str(venv))
        self.assertTrue(installer._venv_works(python))
        self.assertFalse((venv / "left-over").exists())

    def test_the_package_is_built_only_from_what_the_checkout_has_now(self):
        folder = self.tmp / "sources"
        folder.mkdir()
        load_installer()._sources_for_pip(str(folder))
        copied = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}
        package = {"src/nexo/" + p.relative_to(REPO / "src" / "nexo").as_posix() for p in (REPO / "src" / "nexo").rglob("*")
                   if p.is_file() and "__pycache__" not in p.parts and p.name != ".DS_Store"}
        project = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]
        self.assertEqual(copied, package | {"pyproject.toml", project["readme"], *project["license-files"]}, "nothing of an earlier build")

    def test_a_folder_that_is_not_an_environment_is_not_emptied(self):
        installer = load_installer()
        mine = self.tmp / "mine"
        mine.mkdir()
        (mine / "thesis.txt").write_text("x", encoding="utf-8")
        (mine / "pyvenv.cfg").write_text("", encoding="utf-8")
        link = self.tmp / "link"
        link.symlink_to(mine)
        with self.assertRaisesRegex(installer.InstallError, "not a virtual environment made by this installer"):
            installer._create_venv(str(link))
        (mine / "pyvenv.cfg").unlink()
        with self.assertRaisesRegex(installer.InstallError, "nothing in it was changed"):
            installer._create_venv(str(mine))
        self.assertTrue((mine / "thesis.txt").exists())

    # ---------- opt-in slow test: real venv + pip install ----------

    @unittest.skipUnless(os.environ.get("NEXO_SLOW_TESTS") == "1", "set NEXO_SLOW_TESTS=1 to run real venv + pip install")
    def test_real_venv_and_pip_install_into_temp_nexo_home(self):
        target = self.tmp / "SlowVenvVault"
        extra_path = os.pathsep.join((str(self.bin_dir), os.environ.get("PATH", "")))
        subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(self.nexo_home / "venv")], check=True)  # an interrupted attempt
        r, report = self.run_installer_json(
            "--vault", target, "--yes", extra_env={"PATH": extra_path}, timeout=300
        )
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(report["ok"])
        self.assertEqual(self.stage_by_name(report, "cli")["status"], "ok")
        self.assertTrue(self.stage_by_name(report, "cli")["details"].get("pip_installed"))

        launcher = self.bin_dir / LAUNCHER
        self.assertTrue(launcher.is_file())
        if not WINDOWS:
            self.assertIn("# nexo launcher (managed by Nexo's installer)", launcher.read_text(encoding="utf-8"))
        ver = subprocess.run([str(launcher), "--version"], capture_output=True, text=True, check=True)
        self.assertEqual(ver.stdout.strip(), "nexo {}".format(report["version"]))

        # Rerun skips pip install when version matches
        r2, rep2 = self.run_installer_json(
            "--vault", target, "--yes", extra_env={"PATH": extra_path}, timeout=120
        )
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertFalse(self.stage_by_name(rep2, "cli")["details"].get("pip_installed"))


if __name__ == "__main__":
    unittest.main()
