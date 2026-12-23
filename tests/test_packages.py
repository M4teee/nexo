import contextlib
import io
import json
import os
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

from nexo import packages as pkgs
from nexo.cli import main
from nexo.errors import ConflictError, ValidationError

CATALOG = """
schema = 1
[[package]]
id = "core"
name = "Core"
category = "core"
required = true
recommended = true
components = ["cli", "setup"]

[[package]]
id = "notes"
name = "Notes"
category = "productivity"
recommended = true
requires = ["core"]
components = ["capture"]

[[package]]
id = "study"
name = "Study"
category = "academic"
requires = ["notes"]
components = ["course"]

[component.cli]
kind = "builtin"
[component.setup]
kind = "skill"
path = "skills/setup"
[component.capture]
kind = "skill"
path = "skills/capture"
[component.course]
kind = "skill"
path = "skills/course"

[agent.claude]
name = "Claude Code"
detect = []
config_dir = "~/.claude"
skills_dir = "~/.claude/skills"
verified = true
[agent.codex]
name = "Codex"
detect = []
config_dir = "~/.codex"
skills_dir = "~/.codex/skills"
env_home = "CODEX_HOME"
verified = true
[agent.gemini]
name = "Gemini CLI"
detect = []
config_dir = "~/.gemini"
skills_dir = ""
verified = false
"""


def skill(root, name, body="Body.\n", extra=None):
    folder = root / "skills" / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "SKILL.md").write_text("---\nname: {}\ndescription: test\n---\n\n{}".format(name, body), encoding="utf-8")
    for rel, text in (extra or {}).items():
        (folder / rel).write_text(text, encoding="utf-8")
    return folder


class PackagesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(__import__("shutil").rmtree, self.tmp)
        self.data = self.tmp / "data"
        (self.data).mkdir()
        (self.data / "catalog.toml").write_text(CATALOG, encoding="utf-8")
        for name in ("setup", "capture", "course"):
            skill(self.data, name, extra={"tool.py": "print('x')\n"} if name == "course" else None)
        self.home = self.tmp / "home"
        (self.home / ".claude").mkdir(parents=True)
        self.codex = self.tmp / "codex"
        self.codex.mkdir()
        env = {"HOME": str(self.home), "NEXO_HOME": str(self.tmp / "nexo"), "CODEX_HOME": str(self.codex),
               "XDG_CONFIG_HOME": str(self.tmp / "config"), "PATH": "/usr/bin:/bin"}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = mock.patch.object(pkgs, "data_dir", return_value=self.data)
        patcher.start()
        self.addCleanup(patcher.stop)

    def catalog(self):
        return pkgs.load_catalog()

    def apply(self, add="", remove="", agents=None):
        return pkgs.apply(add, remove, agents, catalog=self.catalog())

    def store(self, cid):
        return self.tmp / "nexo" / "skills" / cid

    # ---- catalog and resolution

    def test_resolution_adds_dependencies_and_required(self):
        result = pkgs.plan("study", catalog=self.catalog())
        self.assertEqual(result["packages"]["selected"], ["core", "notes", "study"])
        self.assertEqual(result["packages"]["added_by_dependency"], ["notes", "core"])
        self.assertEqual(pkgs.expand(self.catalog(), ["recommended"]), ["core", "notes"])

    def test_invalid_catalogs_are_rejected(self):
        bad = {
            "cycle": CATALOG.replace('requires = ["core"]', 'requires = ["study"]'),
            "unknown dependency": CATALOG.replace('requires = ["notes"]', 'requires = ["nope"]'),
            "unknown component": CATALOG.replace('components = ["course"]', 'components = ["nope"]'),
            "bad schema": CATALOG.replace("schema = 1", "schema = 9"),
            "name mismatch": CATALOG.replace('path = "skills/course"', 'path = "skills/capture"'),
        }
        for label, text in bad.items():
            with self.subTest(label), self.assertRaises(ValidationError):
                pkgs.load_catalog(text, root=self.data)

    def test_a_run_that_fails_halfway_can_be_repeated(self):
        real = os.symlink
        with mock.patch.object(pkgs.os, "symlink", side_effect=PermissionError("read-only")):
            with self.assertRaises(PermissionError):
                self.apply("study")
        self.assertIs(os.symlink, real)
        result = self.apply("study")
        self.assertEqual([], result["conflicts"])
        self.assertTrue((self.home / ".claude" / "skills" / "course").is_symlink())

    def test_a_copy_that_could_not_be_recorded_is_adopted_if_it_is_identical(self):
        self.apply("study")
        (self.tmp / "nexo" / "packages.json").unlink()
        (self.store("capture") / "SKILL.md").write_text("mine", encoding="utf-8")
        result = self.apply("study")
        self.assertEqual({"capture"}, {c["component"] for c in result["conflicts"]})
        self.assertIn("adopt", {a["action"] for a in result["applied"]})
        self.assertTrue(pkgs.verify(catalog=self.catalog())["skills"])

    def test_remove_rules(self):
        self.apply("study")
        with self.assertRaises(ValidationError):
            pkgs.plan("", "core", catalog=self.catalog())
        with self.assertRaises(ConflictError):
            pkgs.plan("", "notes", catalog=self.catalog())
        self.assertEqual(pkgs.plan("", "notes,study", catalog=self.catalog())["packages"]["to_remove"], ["notes", "study"])

    def test_plan_writes_nothing(self):
        pkgs.plan("recommended", catalog=self.catalog())
        self.assertFalse((self.tmp / "nexo").exists())
        self.assertFalse((self.home / ".claude" / "skills").exists())

    # ---- apply

    def test_install_links_every_verified_agent_and_is_idempotent(self):
        result = self.apply("recommended")
        self.assertEqual(result["agents"], ["claude", "codex"])
        for cid in ("setup", "capture"):
            self.assertTrue((self.store(cid) / "SKILL.md").is_file())
            for folder in (self.home / ".claude" / "skills", self.codex / "skills"):
                self.assertTrue((folder / cid).is_symlink())
                self.assertEqual((folder / cid).resolve(), self.store(cid).resolve())
        self.assertFalse(self.store("course").exists())
        state = json.loads((self.tmp / "nexo" / "packages.json").read_text())
        self.assertEqual(sorted(state["packages"]), ["core", "notes"])
        again = self.apply()
        self.assertEqual(again["applied"], [])
        self.assertFalse(again["changed"])
        self.assertTrue(pkgs.verify(self.catalog())["ok"])

    def test_existing_user_skill_and_link_are_never_replaced(self):
        own = self.home / ".claude" / "skills" / "capture"
        own.mkdir(parents=True)
        (own / "SKILL.md").write_text("mine\n")
        elsewhere = self.tmp / "other"
        elsewhere.mkdir()
        (self.codex / "skills").mkdir()
        os.symlink(elsewhere, self.codex / "skills" / "capture")
        result = self.apply("notes")
        self.assertEqual((own / "SKILL.md").read_text(), "mine\n")
        self.assertEqual(os.readlink(self.codex / "skills" / "capture"), str(elsewhere))
        self.assertEqual(len([c for c in result["conflicts"] if c["component"] == "capture"]), 2)
        self.apply("", "notes")
        self.assertTrue((own / "SKILL.md").is_file())
        self.assertTrue((self.codex / "skills" / "capture").is_symlink())

    def test_foreign_folder_in_store_is_left_alone(self):
        foreign = self.store("capture")
        foreign.mkdir(parents=True)
        (foreign / "SKILL.md").write_text("someone else's\n")
        result = self.apply("notes")
        self.assertIn("capture", [c["component"] for c in result["conflicts"]])
        self.assertEqual((foreign / "SKILL.md").read_text(), "someone else's\n")
        self.assertFalse((self.home / ".claude" / "skills" / "capture").exists())

    def test_symlinked_skills_folder_is_not_written_through(self):
        real = self.tmp / "private-skills"
        real.mkdir()
        os.symlink(real, self.home / ".claude" / "skills")
        result = self.apply("notes")
        self.assertEqual(list(real.iterdir()), [])
        self.assertTrue(any("symbolic link" in step for step in result["manual"]))
        self.assertTrue((self.codex / "skills" / "capture").is_symlink())

    def test_update_respects_user_modifications(self):
        self.apply("study")
        skill(self.data, "capture", body="New version.\n")
        skill(self.data, "course", body="New version.\n")
        (self.store("course") / "SKILL.md").write_text("---\nname: course\n---\nmy edits\n")
        result = self.apply()
        actions = {(a["component"], a["action"]) for a in result["applied"]}
        self.assertIn(("capture", "update"), actions)
        self.assertIn("New version.", (self.store("capture") / "SKILL.md").read_text())
        self.assertIn("my edits", (self.store("course") / "SKILL.md").read_text())
        self.assertTrue(any(c["component"] == "course" and "update available" in c["reason"] for c in result["conflicts"]))
        removed = self.apply("", "study")
        self.assertTrue(self.store("course").is_dir())
        self.assertFalse((self.codex / "skills" / "course").exists())
        self.assertTrue(any(c["component"] == "course" for c in removed["conflicts"]))

    def test_an_update_that_fails_keeps_the_previous_copy(self):
        self.apply("study")
        before = (self.store("capture") / "SKILL.md").read_text()
        skill(self.data, "capture", body="New version.\n")
        with mock.patch.object(pkgs, "_copy_skill", side_effect=OSError("disk full")), self.assertRaises(OSError):
            self.apply()
        self.assertEqual((self.store("capture") / "SKILL.md").read_text(), before)
        self.assertEqual([p.name for p in self.store("capture").parent.iterdir() if p.name.startswith(".")], [])
        self.apply()
        self.assertIn("New version.", (self.store("capture") / "SKILL.md").read_text())

    def test_remove_deletes_only_nexo_owned_unmodified_items(self):
        self.apply("study")
        self.apply("", "study")
        self.assertFalse(self.store("course").exists())
        self.assertFalse((self.home / ".claude" / "skills" / "course").exists())
        self.assertTrue(self.store("capture").is_dir())
        state = json.loads((self.tmp / "nexo" / "packages.json").read_text())
        self.assertNotIn("study", state["packages"])
        self.assertNotIn("course", state["skills"])

    def test_a_package_nexo_no_longer_ships_is_forgotten(self):
        self.apply("study")
        text = (self.data / "catalog.toml").read_text(encoding="utf-8")
        catalog = self.catalog()
        self.assertIn("study", catalog["packages"])
        state_file = self.tmp / "nexo" / "packages.json"
        state = json.loads(state_file.read_text())
        state["packages"]["old"] = {"installed_at": "2026-01-01T00:00:00+00:00", "version": "0.0.1"}
        state_file.write_text(json.dumps(state))
        self.assertFalse(pkgs.verify(catalog=self.catalog())["ok"])
        self.apply()
        self.assertTrue(pkgs.verify(catalog=self.catalog())["ok"])
        self.assertEqual((self.data / "catalog.toml").read_text(encoding="utf-8"), text)

    def retire_course(self):
        """The catalog of a later Nexo that no longer ships the `course` skill (its package stays, with another one)."""
        skill(self.data, "lessons")
        text = CATALOG.replace('components = ["course"]', 'components = ["lessons"]')
        text = text.replace("[component.course]", "[component.lessons]").replace("skills/course", "skills/lessons")
        (self.data / "catalog.toml").write_text(text, encoding="utf-8")

    def test_retired_skill_is_removed_on_update(self):
        self.apply("study")
        link = self.home / ".claude" / "skills" / "course"
        self.assertTrue(link.is_symlink())
        self.retire_course()
        self.assertTrue(any("course is no longer part of Nexo" in p for p in pkgs.verify(catalog=self.catalog())["problems"]))
        self.apply("study")
        self.assertFalse(link.is_symlink())
        self.assertFalse(self.store("course").exists())
        self.assertTrue((self.home / ".claude" / "skills" / "lessons").is_symlink())
        self.assertNotIn("course", pkgs.load_state()["skills"])
        self.assertTrue(pkgs.verify(catalog=self.catalog())["ok"])
        self.assertFalse(self.apply("study")["changed"])

    def test_retired_skill_the_user_modified_is_kept_and_reported(self):
        self.apply("study")
        (self.store("course") / "SKILL.md").write_text("my version", encoding="utf-8")
        self.retire_course()
        result = self.apply("study")
        self.assertTrue(any(c["component"] == "course" and "no longer ships" in c["reason"] for c in result["conflicts"]))
        self.assertEqual((self.store("course") / "SKILL.md").read_text(encoding="utf-8"), "my version")
        self.assertTrue((self.home / ".claude" / "skills" / "course").is_symlink())
        self.assertTrue(pkgs.verify(catalog=self.catalog())["ok"])

    def test_retired_skill_already_deleted_by_the_user_is_forgotten(self):
        import shutil

        self.apply("study")
        shutil.rmtree(self.store("course"))
        self.retire_course()
        self.apply("study")
        self.assertNotIn("course", pkgs.load_state()["skills"])
        self.assertFalse((self.home / ".claude" / "skills" / "course").is_symlink())

    def test_retired_skill_never_touches_what_the_user_replaced(self):
        self.apply("study")
        claude, codex = self.home / ".claude" / "skills", self.codex / "skills"
        moved = self.tmp / "my-skills"  # one agent's folder is now a link; the other has the user's own skill
        claude.rename(moved)
        claude.symlink_to(moved, target_is_directory=True)
        (codex / "course").unlink()
        skill(codex.parent, "course", body="Mine.\n")
        self.retire_course()
        result = self.apply("study")
        self.assertTrue((moved / "course").is_symlink())
        self.assertTrue(any("Remove course from it yourself" in step for step in result["manual"]))
        self.assertIn("Mine.", (codex / "course" / "SKILL.md").read_text())
        self.assertNotIn("course", pkgs.load_state()["links"])

    def test_retired_skill_replaced_by_a_link_is_kept_with_its_links(self):
        import shutil

        self.apply("study")
        mine = self.tmp / "mine"
        shutil.move(self.store("course"), mine)
        self.store("course").symlink_to(mine, target_is_directory=True)
        self.retire_course()
        self.apply("study")
        self.assertTrue(self.store("course").is_symlink())
        self.assertTrue((self.home / ".claude" / "skills" / "course").is_symlink())

    def test_the_command_verify_suggests_works(self):
        self.apply("study")
        self.retire_course()
        problem = next(p for p in pkgs.verify(catalog=self.catalog())["problems"] if "course" in p)
        self.assertIn("`nexo packages apply --yes`", problem)
        from nexo.cli import build_parser
        build_parser().parse_args(["packages", "apply", "--yes"])

    def test_interrupted_or_damaged_install_is_repaired_by_rerunning(self):
        self.apply("notes")
        (self.codex / "skills" / "capture").unlink()
        __import__("shutil").rmtree(self.store("setup"))
        report = pkgs.verify(self.catalog())
        self.assertFalse(report["ok"])
        self.assertEqual(len(report["problems"]), 2)
        self.apply()
        self.assertTrue(pkgs.verify(self.catalog())["ok"])

    def test_explicit_agents(self):
        self.apply("notes", agents="codex")
        self.assertFalse((self.home / ".claude" / "skills").exists())
        self.assertTrue((self.codex / "skills" / "capture").is_symlink())
        with self.assertRaises(ValidationError):
            pkgs.plan("notes", agents="gemini", catalog=self.catalog())

    # ---- CLI

    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = main(["packages", *args, "--json"])
        return code, json.loads(out.getvalue())

    def test_cli_changes_nothing_without_explicit_confirmation(self):
        for words in (["add", "notes"], ["apply", "--add", "notes"], ["remove", "notes"]):
            code, result = self.run_cli(*words)
            self.assertEqual((code, result["preview"]), (0, True), result)
            self.assertIn("--yes", result["next"])
            self.assertFalse((self.tmp / "nexo" / "packages.json").exists())
            self.assertFalse((self.tmp / "nexo" / "skills").exists())
        code, result = self.run_cli("add", "notes", "--yes")
        self.assertEqual(code, 0, result)
        code, result = self.run_cli("status")
        self.assertEqual([p["id"] for p in result["packages"]], ["core", "notes"])
        code, result = self.run_cli("catalog")
        self.assertEqual([p["id"] for p in result["packages"] if p["installed"]], ["core", "notes"])


class RealCatalogTest(unittest.TestCase):
    def test_shipped_catalog_is_valid(self):
        catalog = pkgs.load_catalog()
        self.assertTrue(catalog["packages"]["core"]["required"])
        self.assertEqual(pkgs.expand(catalog, ["city"]), ["core", "obsidian", "city"])
        for cid, comp in catalog["components"].items():
            if comp["kind"] == "skill":
                self.assertTrue(cid.startswith("nexo-"), cid)
        self.assertEqual(catalog["agents"]["codex"].get("env_home"), "CODEX_HOME")

    def test_catalog_is_packaged(self):
        text = Path(__file__).resolve().parents[1].joinpath("pyproject.toml").read_text(encoding="utf-8")
        data = tomllib.loads(text)["tool"]["setuptools"]["package-data"]["nexo"]
        self.assertIn("data/catalog.toml", data)
        self.assertTrue(any(item.startswith("data/skills/") for item in data))


class MissingVaultTests(unittest.TestCase):
    def test_status_says_that_the_vault_is_not_there(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"NEXO_HOME": tmp}):
            result = pkgs.status(Path(tmp) / "unplugged")
        self.assertFalse(result["ok"])
        self.assertIn("unplugged is not there", " ".join(result["problems"]))


if __name__ == "__main__":
    unittest.main()
