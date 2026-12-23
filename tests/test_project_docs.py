"""Public documents of a repository and the private notebook of its project (`nexo project docs`).

Synthetic vaults and repositories in temporary folders only.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from nexo import notebook, privacy, project_docs, prompts, work
from nexo.errors import ConflictError, ValidationError
from nexo.projects import initialize_project
from nexo.updates import rollback_change
from nexo.vault import adopt_vault, initialize_vault, validate_vault
from nexo.work_model import Workspace

REPO = Path(__file__).resolve().parents[1]
SRC = str(REPO / "src")


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=str(cwd), check=True, capture_output=True, text=True, encoding="utf-8").stdout.strip()


def cli(*args, cwd=None):
    env = dict(os.environ, PYTHONPATH=SRC, PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, "-m", "nexo", *map(str, args)], capture_output=True, text=True, encoding="utf-8",
                          env=env, cwd=cwd)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def tree(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file() and ".nexo" not in p.parts}


class Classify(unittest.TestCase):
    def audience(self, path, text="# Title\n", rules=()):
        return project_docs.classify(path, text, rules)["audience"]

    def test_the_document_itself_decides_first(self):
        self.assertEqual(self.audience("README.md", "---\naudience: private\n---\n"), "private")
        self.assertEqual(self.audience("notes/ideas.md", "---\naudience: Public\n---\n"), "public")
        self.assertEqual(self.audience("docs/a.md", "---\r\ntitle: x\r\naudience: \"private\"  # mine\r\n---\r\n", ["docs/"]), "private")

    def test_an_invalid_audience_is_never_public(self):
        for value in ("internal", "", "publik"):
            row = project_docs.classify("README.md", "---\naudience: {}\n---\n".format(value))
            self.assertEqual(row, {"audience": None, "reason": "invalid"}, value)

    def test_only_the_properties_at_the_top_count(self):
        self.assertIsNone(self.audience("docs/a.md", "# T\n\n---\naudience: public\n---\n"))

    def test_well_known_names(self):
        for path in ("README.md", "sub/readme.MD", "CONTRIBUTING.md", "CHANGELOG.md", "SECURITY.md", "AGENTS.md", ".github/x.md"):
            self.assertEqual(self.audience(path), "public", path)

    def test_nothing_is_assumed_public(self):
        self.assertIsNone(self.audience("docs/guide.md"))
        self.assertIsNone(self.audience("thoughts.md"))

    def test_the_list_of_the_project(self):
        self.assertEqual(self.audience("docs/a/guide.md", rules=["docs/"]), "public")
        self.assertIsNone(self.audience("other/guide.md", rules=["docs/"]))

    def test_the_name_of_an_owners_note_needs_a_rule_that_names_it(self):
        for path in ("docs/roadmap.md", "docs/STATUS.md", "docs/ideas/one.md", "docs/plans/q1.md"):
            row = project_docs.classify(path, "# T\n", ["docs/", "docs/*.md"])
            self.assertEqual(row, {"audience": None, "reason": "owner_name"}, path)
            self.assertEqual(self.audience(path, rules=["docs/", path]), "public", path)
        self.assertEqual(self.audience("docs/ideas/one.md", rules=["docs/ideas/"]), "public")


    def test_a_well_known_name_in_the_owners_folder(self):
        for path in ("private/README.md", "plans/CONTRIBUTING.md", "internal/AGENTS.md", ".github/private-notes.md"):
            self.assertEqual(project_docs.classify(path, "# T\n")["reason"], "owner_name", path)

    def test_a_folder_with_a_dot_in_its_name(self):
        self.assertEqual(self.audience("docs/v1.private/a.md", rules=["docs/v1.private/"]), "public")
        self.assertIsNone(self.audience("docs/v1.private/a.md", rules=["docs/"]))


class Repository(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name).resolve()
        self.repo = self.dir / "demo"
        self.make_repo(self.repo)

    def make_repo(self, path):
        write(path / "README.md", "# Demo\n")
        git(path, "init", "-q", "-b", "main")
        git(path, "config", "user.email", "test@example.invalid")
        git(path, "config", "user.name", "Synthetic Test")
        self.commit(path)

    def commit(self, path=None):
        path = path or self.repo
        git(path, "add", "-A")
        git(path, "commit", "-qm", "synthetic", "--allow-empty")

    def rules(self, **kwargs):
        result = project_docs.check(self.repo, **kwargs)
        return [(f["severity"], f["rule"], f["path"], f.get("line")) for f in result["findings"]], result


class Check(Repository):
    def test_a_clean_repository(self):
        found, result = self.rules(strict=True)
        self.assertEqual(found, [])
        self.assertTrue(result["ok"])
        self.assertEqual(result["counts"], {"public": 1, "private": 0, "unclassified": 0})

    def test_a_private_document_stops_even_before_it_is_committed(self):
        write(self.repo / "PLAN.md", "---\naudience: private\n---\nsecret plan of launch\n")
        found, result = self.rules()
        self.assertEqual(found, [("error", "private_in_repository", "PLAN.md", None)])
        self.assertFalse(result["ok"])
        self.assertNotIn("secret plan", json.dumps(result), "findings never quote the document")

    def test_the_staged_version_counts(self):
        note = self.repo / "PLAN.md"
        write(note, "---\naudience: private\n---\n")
        git(self.repo, "add", "PLAN.md")
        for hide in (lambda: write(note, "---\naudience: public\n---\n"), note.unlink):
            hide()
            self.assertEqual([f[1] for f in self.rules()[0]], ["private_in_repository"])
            self.assertEqual([f["kind"] for f in privacy.scan_tree(self.repo)["findings"]], ["private_document"])

    def test_other_encodings(self):
        text = "---\naudience: private\n---\n"
        (self.repo / "SUPPORT.md").write_bytes(text.encode("utf-16"))
        self.assertEqual([f[1] for f in self.rules()[0]], ["private_in_repository"])

    @unittest.skipIf(os.name == "nt" or getattr(os, "geteuid", lambda: 1)() == 0, "needs permissions that bind")
    def test_a_file_that_cannot_be_read_is_a_warning(self):
        write(self.repo / "SUPPORT.md", "x\n")
        os.chmod(self.repo / "SUPPORT.md", 0)
        self.addCleanup(os.chmod, self.repo / "SUPPORT.md", 0o644)
        self.assertEqual(self.rules()[0], [("warning", "unread", "SUPPORT.md", None)])

    def test_code_in_a_line_does_not_hide_the_rest(self):
        write(self.repo / "README.md", "# Demo\n\n```inline```\n\n[plan](obsidian://open?vault=Mine)\n")
        self.assertEqual(self.rules()[0], [("error", "vault_link", "README.md", 5)])

    def test_a_link_to_a_file_that_is_not_published(self):
        write(self.repo / ".gitignore", "local.txt\n")
        write(self.repo / "local.txt", "x\n")
        write(self.repo / "img" / "ñ.txt", "x\n")
        write(self.repo / "README.md", "[a](local.txt) [b](img) [c](img/%C3%B1.txt) [d](.)\n")
        self.assertEqual(self.rules()[0], [("warning", "broken_link", "README.md", 1)])

    def test_what_git_ignores_is_not_published(self):
        write(self.repo / ".gitignore", "local/\n")
        write(self.repo / "local" / "plan.md", "---\naudience: private\n---\n")
        self.assertEqual(self.rules()[0], [])

    def test_doubts_are_warnings_and_strict_fails_with_them(self):
        write(self.repo / "docs" / "guide.md", "# Guide\n")
        write(self.repo / "docs" / "roadmap.md", "# Roadmap\n")
        found, result = self.rules()
        self.assertEqual(found, [("warning", "unclassified", "docs/guide.md", None), ("warning", "looks_private", "docs/roadmap.md", None)])
        self.assertTrue(result["ok"])
        self.assertFalse(self.rules(strict=True)[1]["ok"])

    def test_an_invalid_audience_is_an_error(self):
        write(self.repo / "README.md", "---\naudience: internal\n---\n# Demo\n")
        self.assertIn(("error", "invalid_audience", "README.md", None), self.rules()[0])

    def test_links_to_a_vault_and_lines_for_the_owner(self):
        write(self.repo / "README.md", "# Demo\n\n[plan](obsidian://open?vault=Mine&file=Plan)\n\nYou still need to implement the parser.\n"
                                       "Note to self: rename this.\n")
        self.assertEqual(self.rules()[0], [("error", "vault_link", "README.md", 3), ("warning", "speaks_to_the_owner", "README.md", 5),
                                           ("warning", "speaks_to_the_owner", "README.md", 6)])

    def test_examples_and_quotes_are_not_statements(self):
        write(self.repo / "README.md", "# Demo\n\n```\nnote to self\n[a](missing.md)\n```\n\n`obsidian://open?vault=x`\n\n"
                                       "Ask for \"where are my private notes?\". You need to install Git.\n")
        self.assertEqual(self.rules()[0], [])

    def test_broken_links(self):
        write(self.repo / "a b.md", "---\naudience: public\n---\n")
        write(self.repo / "README.md", "[ok](a%20b.md#x) [web](https://example.com) [here](#top) [no](gone.md) [out](../other.md)\n")
        self.assertEqual(self.rules()[0], [("warning", "broken_link", "README.md", 1)] * 2)

    def test_a_rule_that_names_nothing_and_a_missing_readme(self):
        write(self.repo / ".nexo-project.toml", 'schema_version = 1\nname = "demo"\n[docs]\npublic = ["dcos/"]\n')
        (self.repo / "README.md").unlink()
        self.assertEqual({f[1] for f in self.rules()[0]}, {"unused_pattern", "missing_readme"})

    def test_a_bad_list_says_so(self):
        for value in ('"docs/"', '["../x"]', "[1]", '["/abs"]', '["./docs/"]', "['docs\\a.md']"):
            write(self.repo / ".nexo-project.toml", 'schema_version = 1\nname = "demo"\n[docs]\npublic = {}\n'.format(value))
            with self.assertRaises(ValidationError, msg=value):
                project_docs.check(self.repo)

    def test_it_needs_no_vault_and_says_it_with_the_exit_code(self):
        write(self.repo / "docs" / "guide.md", "# Guide\n")
        with mock.patch.dict(os.environ, {"NEXO_CONFIG": str(self.dir / "none.toml")}):
            plain, strict = cli("project", "docs", "check", cwd=self.repo), cli("project", "docs", "check", "--strict", "--json", cwd=self.repo)
        self.assertEqual((plain.returncode, strict.returncode), (0, 1), plain.stderr + strict.stderr)
        self.assertIn("docs/guide.md", plain.stdout)
        self.assertEqual(json.loads(strict.stdout)["warnings"], 1)

    def test_a_folder_that_is_not_a_repository(self):
        with self.assertRaises(ValidationError):
            project_docs.check(self.dir)


class WithVault(Repository):
    def setUp(self):
        super().setUp()
        self.vault = self.dir / "vault"
        initialize_vault(self.vault)
        work.init(self.vault, yes=True)

    def init(self, **kwargs):
        return project_docs.init(kwargs.pop("path", self.repo), vault=self.vault, yes=kwargs.pop("yes", True), **kwargs)

    def book(self, name="demo"):
        return self.vault / "20-Projects" / name

    def recorded(self, project="demo"):
        return Workspace(self.vault).load(project).project["project"]


class Notebook(WithVault):
    def test_the_preview_writes_nothing(self):
        before = tree(self.vault)
        result = self.init(yes=False)
        self.assertFalse(result["applied"])
        self.assertEqual(len(result["notebook"]["create"]), len(notebook.NOTES))
        self.assertEqual(tree(self.vault), before)

    def test_a_new_project_gets_every_note_and_the_repository_none(self):
        before, state = tree(self.repo), git(self.repo, "status", "--porcelain")
        result = self.init()
        self.assertTrue(result["registered"])
        self.assertEqual(self.recorded()["notebook"], "20-Projects/demo")
        for note in notebook.NOTES:
            text = (self.book() / note).read_text(encoding="utf-8")
            self.assertEqual(notebook.properties(text), {"audience": "private", "project": "demo"}, note)
            self.assertNotIn("{{", text)
        self.assertEqual(tree(self.repo), before)
        self.assertEqual(git(self.repo, "status", "--porcelain"), state)
        validate_vault(self.vault)

    def test_the_links_of_the_notes_lead_somewhere(self):
        self.init(name="Notes & API (v2)")
        folder = self.vault / self.recorded("notes-api-v2")["notebook"]
        links = 0
        for note in notebook.NOTES:
            text = (folder / note).read_text(encoding="utf-8")
            for target in re.findall(r"\]\(([^)#]+)[^)]*\)", text):
                links += 1
                self.assertTrue(((folder / note).parent / target.replace("%20", " ")).exists(), "{}: {}".format(note, target))
            for target in re.findall(r"\[\[([^]|#]+)", text):
                links += 1
                self.assertTrue((folder / (target + ".md")).exists() or (self.vault / (target + ".md")).exists(), target)
        self.assertGreater(links, 5)

    def test_again_it_changes_nothing(self):
        self.init()
        before = tree(self.vault)
        result = self.init()
        self.assertEqual((result["registered"], result["status"]), (False, "already_set_up"))
        self.assertEqual(tree(self.vault), before)

    def test_it_completes_a_notebook_and_respects_what_is_written(self):
        self.init()
        write(self.book() / "STATUS.md", "mine\n")
        (self.book() / "RISKS.md").unlink()
        write(self.book() / "Extra.md", "also mine\n")
        self.assertEqual(self.init()["notebook"]["create"], ["20-Projects/demo/RISKS.md"])
        self.assertEqual((self.book() / "STATUS.md").read_text(encoding="utf-8"), "mine\n")
        self.assertEqual((self.book() / "Extra.md").read_text(encoding="utf-8"), "also mine\n")

    def test_a_project_that_existed_without_notes(self):
        work.change({"action": "project.create", "id": "old", "name": "Old", "repository": str(self.repo), "notebook": False},
                    None, self.vault, True)
        self.assertIsNone(self.recorded("old").get("notebook"))
        self.assertIn("no notebook", project_docs.status(self.repo, vault=self.vault)["attention"][0])
        self.assertEqual((self.init()["project"], self.recorded("old")["notebook"]), ("old", "20-Projects/Old"))

    def test_any_worktree_is_the_same_project(self):
        self.init()
        git(self.repo, "worktree", "add", "-q", str(self.dir / "other"), "-b", "other")
        self.assertFalse(self.init(path=self.dir / "other")["registered"])
        self.assertEqual(notebook.find_project(self.vault, self.dir / "other"), "demo")

    def test_two_projects_in_one_repository_ask_which(self):
        self.init()
        work.change({"action": "project.create", "id": "two", "name": "Two", "repository": str(self.repo)}, None, self.vault, True)
        with self.assertRaisesRegex(ValidationError, "--project"):
            project_docs.status(self.repo, vault=self.vault)
        self.assertEqual(project_docs.status(self.repo, "two", self.vault)["folder"], "20-Projects/Two")

    def test_moving_the_folder_or_renaming_the_project_loses_nothing(self):
        self.init()
        write(self.book() / "IDEAS.md", "mine\n")
        target = self.vault / "20-Projects" / "Apps" / "Demo app"
        target.parent.mkdir()
        shutil.move(self.book(), target)
        work.change({"action": "project.update", "name": "Another"}, "demo", self.vault, True)
        state = project_docs.status(self.repo, vault=self.vault)
        self.assertEqual(state["folder"], "20-Projects/Apps/Demo app")
        self.assertTrue(any("is now in" in text for text in state["attention"]))
        result = self.init()
        self.assertEqual((result["notebook"]["create"], self.recorded()["notebook"]), ([], "20-Projects/Apps/Demo app"))
        self.assertFalse(self.book().exists())
        self.assertEqual((target / "IDEAS.md").read_text(encoding="utf-8"), "mine\n")

    def test_a_notebook_moved_anywhere_in_the_vault(self):
        self.init()
        target = self.vault / "30-Knowledge" / "a" / "b" / "c" / "d" / "e" / "Mine"
        target.parent.mkdir(parents=True)
        shutil.move(self.book(), target)
        self.assertEqual(self.init()["notebook"]["create"], [])
        self.assertEqual(self.recorded()["notebook"], target.relative_to(self.vault).as_posix())
        self.assertFalse(self.book().exists())

    def test_without_its_readme_it_is_still_the_same_notebook(self):
        self.init()
        write(self.book() / "STATUS.md", "mine\n")
        for change in ((self.book() / "README.md").unlink, lambda: write(self.book() / "README.md", "rewritten\n")):
            change()
            self.assertEqual(project_docs.status(self.repo, vault=self.vault)["folder"], "20-Projects/demo")
            self.init()
            self.assertEqual(self.recorded()["notebook"], "20-Projects/demo")
            self.assertFalse((self.book() / "references" / "STATUS.md").exists())

    def test_names_that_make_no_id(self):
        self.assertEqual(self.init(name="!!!", yes=False)["project"], "project")
        self.assertEqual(self.init(name="Á" * 150, yes=False)["project"], "a" * 40)

    def test_a_damaged_record(self):
        self.init()
        path = self.vault / "20-Projects" / "Workspace" / "demo" / "Project.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["project"]["notebook"] = 5
        write(path, json.dumps(data))
        with self.assertRaisesRegex(ValidationError, "damaged"):
            project_docs.status(self.repo, vault=self.vault)

    def test_a_name_that_is_taken_does_not_mix_with_what_is_there(self):
        write(self.vault / "20-Projects" / "DEMO" / "README.md", "somebody else's\n")
        self.init()
        self.assertEqual(self.recorded()["notebook"], "20-Projects/demo (demo)")
        self.assertEqual((self.vault / "20-Projects" / "DEMO" / "README.md").read_text(encoding="utf-8"), "somebody else's\n")

    def test_names_that_a_system_refuses(self):
        for name, wanted in (("a/b: c?", "a b c"), ("con", "con project"), ("...", "Project"), ("[x]#y", "x y"), ("Física", "Física")):
            self.assertEqual(notebook.folder_name(name), wanted)

    def test_the_folder_can_be_chosen_once(self):
        self.init(folder="30-Knowledge/Demo")
        self.assertEqual(self.recorded()["notebook"], "30-Knowledge/Demo")
        with self.assertRaises(ConflictError):
            self.init(folder="20-Projects/Else")

    def test_folders_that_are_refused(self):
        self.init()
        other = self.dir / "second"
        self.make_repo(other)
        for folder in ("../out", ".hidden/x", "20-Projects/a:b", "20-Projects/[x]", "con/notes", "",
                       "20-Projects/Workspace", "20-Projects/WORKSPACE",
                       "20-Projects/Workspace/demo/notes", "20-Projects/Workspace/DEMO", "20-Projects/Workspace/second", "20-Projects/demo"):
            with self.assertRaises((ValidationError, ConflictError), msg=folder):
                self.init(path=other, folder=folder)

    def test_a_vault_with_its_own_layout(self):
        self.vault = self.dir / "own"
        write(self.vault / "Notes.md", "mine\n")
        adopt_vault(self.vault)
        work.init(self.vault, folder="Work", yes=True)
        self.init()
        self.assertEqual(self.recorded()["notebook"], "Work/demo (demo)")
        self.assertTrue((self.vault / "Work" / "demo (demo)" / "README.md").is_file())

    def test_a_vault_inside_the_repository_would_publish_the_notes(self):
        self.vault = self.repo / "vault"
        initialize_vault(self.vault)
        work.init(self.vault, yes=True)
        with self.assertRaises(ValidationError):
            self.init()
            self.init(project="demo")  # the project may be registered with a warning, but never the notes
        self.assertEqual([p for p in (self.vault / "20-Projects").rglob("DECISIONS.md")], [])

    def test_a_vault_inside_another_worktree_of_the_repository(self):
        git(self.repo, "worktree", "add", "-q", str(self.dir / "other"), "-b", "other")
        self.vault = self.dir / "other" / "vault"
        initialize_vault(self.vault)
        work.init(self.vault, yes=True)
        self.init()
        self.assertIsNone(self.recorded().get("notebook"))
        self.assertEqual(list(self.vault.rglob("DECISIONS.md")), [])

    def test_undoing_after_editing_a_note_undoes_nothing(self):
        result = self.init()
        write(self.book() / "STATUS.md", "mine\n")
        before = tree(self.vault)
        with self.assertRaisesRegex(ConflictError, "STATUS.md"):
            rollback_change(self.vault, result["transaction"])
        self.assertEqual(tree(self.vault), before)

    def test_undoing_the_creation(self):
        result = self.init()
        rollback_change(self.vault, result["transaction"])
        self.assertFalse((self.book() / "README.md").exists())
        self.assertEqual(Workspace(self.vault).projects(), [])

    def test_without_a_workspace_it_says_what_to_do(self):
        plain = self.dir / "plain"
        initialize_vault(plain)
        with self.assertRaisesRegex(ValidationError, "work init"):
            project_docs.init(self.repo, vault=plain, yes=True)


class Status(WithVault):
    def states(self, **kwargs):
        result = project_docs.status(self.repo, vault=self.vault)
        return {n["note"]: n["state"] for n in result["notes"]}, result

    def test_what_is_empty_written_and_missing(self):
        self.init()
        write(self.book() / "PROJECT.md", "---\naudience: private\nproject: demo\n---\n# Demo\n\nFor students. private words\n")
        (self.book() / "HISTORY.md").unlink()
        states, result = self.states()
        self.assertEqual((states["README.md"], states["PROJECT.md"], states["IDEAS.md"], states["HISTORY.md"]),
                         ("written", "written", "empty", "missing"))
        self.assertIn("HISTORY.md", " ".join(result["attention"]))
        self.assertNotIn("private words", json.dumps(result))

    def test_a_status_older_than_the_work(self):
        self.init()
        note = self.book() / "STATUS.md"
        write(note, "Going well\n")
        now = datetime.now(timezone.utc)
        self.assertEqual(self.states()[1]["attention"], [])
        old = (now - timedelta(days=notebook.STALE_DAYS + 5)).timestamp()
        os.utime(note, (old, old))
        self.assertIn("STATUS.md", self.states()[1]["attention"][0])

    def test_a_note_marked_for_the_public(self):
        self.init()
        write(self.book() / "IDEAS.md", "---\naudience: public\n---\n")
        self.assertIn("IDEAS.md", self.states()[1]["attention"][0])


class Decisions(WithVault):
    def decide(self, title="Use SQLite", **kwargs):
        return project_docs.record_private_decision(self.repo, title, "Local data", "SQLite", vault=self.vault, **kwargs)

    def test_the_newest_goes_first_and_the_repository_is_untouched(self):
        self.init()
        before = tree(self.repo)
        self.decide(alternatives="JSON\nfiles", consequences="One file")
        self.decide("Drop Redis")
        text = (self.book() / "DECISIONS.md").read_text(encoding="utf-8")
        self.assertLess(text.index("Drop Redis"), text.index("Use SQLite"))
        self.assertIn("- **Alternatives:** JSON files\n", text)
        self.assertNotIn(notebook.PLACEHOLDER, text)
        self.assertEqual(notebook.properties(text)["project"], "demo")
        self.assertEqual(tree(self.repo), before)

    def test_an_empty_one(self):
        self.init()
        with self.assertRaises(ValidationError):
            project_docs.record_private_decision(self.repo, "Title", "  ", "d", vault=self.vault)

    def test_the_same_one_twice(self):
        self.init()
        self.decide()
        before = tree(self.vault)
        with self.assertRaises(ConflictError):
            self.decide()
        self.assertEqual(tree(self.vault), before)

    def test_a_note_with_another_shape_keeps_everything(self):
        self.init()
        note = self.book() / "DECISIONS.md"
        note.write_bytes("# Mías\r\n\r\nUna vieja\r\n".encode("utf-8"))
        self.decide()
        raw = note.read_bytes()
        self.assertTrue(raw.startswith("# Mías\r\n\r\nUna vieja\r\n".encode("utf-8")))
        self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"))
        note.write_bytes(b"\xff\xfe\x00bad")
        with self.assertRaises(ValidationError):
            self.decide("Other")
        self.assertEqual(note.read_bytes(), b"\xff\xfe\x00bad")

    def test_from_the_command_line_private_is_the_default(self):
        self.init()
        words = ("--title", "Use TOML", "--context", "c", "--decision", "d")
        private = json.loads(cli("project", "decision", *words, "--path", self.repo, "--vault", self.vault, "--json").stdout)
        self.assertEqual((private["audience"], (self.repo / "docs").exists()), ("private", False))
        public = json.loads(cli("project", "decision", *words, "--public", "--path", self.repo, "--json").stdout)
        self.assertEqual(public["audience"], "public")
        self.assertEqual(project_docs.check(self.repo)["counts"]["public"], 2)

    def test_without_a_notebook_nothing_is_written(self):
        before = tree(self.repo)
        done = cli("project", "decision", "--title", "t", "--context", "c", "--decision", "d", "--path", self.repo, "--vault", self.vault)
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertIn("docs init", done.stderr)
        self.assertEqual(tree(self.repo), before)


class Migrate(WithVault):
    def setUp(self):
        super().setUp()
        self.text = "# Plan\r\n\r\nprivado ñ\r\n"
        write(self.repo / "docs" / "plan.md", self.text)
        write(self.repo / "PRIVATE.md", "---\naudience: private\n---\n")
        write(self.repo / "CONTRIBUTING.md", "# Contributing\n\nNote to self: rewrite.\n")
        self.commit()
        self.init()

    def migrate(self, *files, yes=True, **kwargs):
        return project_docs.migrate(files or ("docs/plan.md",), self.repo, vault=self.vault, yes=yes, **kwargs)

    def copy(self, name="docs/plan.md"):
        return self.book() / notebook.IMPORTED / name

    def test_the_plan_groups_and_decides_nothing(self):
        before = tree(self.repo)
        plan = project_docs.migration_plan(self.repo)
        self.assertEqual((plan["move"], plan["review"], plan["split"], plan["keep"]),
                         (["PRIVATE.md"], ["docs/plan.md"], ["CONTRIBUTING.md"], ["README.md"]))
        self.assertEqual(tree(self.repo), before)

    def test_the_preview_and_the_copy(self):
        self.assertFalse(self.migrate(yes=False)["applied"])
        self.assertFalse(self.copy().exists())
        self.migrate()
        self.assertEqual(self.copy().read_bytes(), self.text.encode("utf-8"))
        self.assertTrue((self.repo / "docs" / "plan.md").exists())
        self.assertEqual(project_docs.status(self.repo, vault=self.vault)["imported"], ["docs/plan.md"])

    def test_removing_and_running_again(self):
        self.migrate("docs/plan.md", "PRIVATE.md", remove_originals=True)
        self.assertFalse((self.repo / "docs" / "plan.md").exists())
        self.assertEqual(git(self.repo, "diff", "--cached", "--name-only"), "", "it stages nothing")
        before = tree(self.vault)
        again = self.migrate("docs/plan.md", "PRIVATE.md", remove_originals=True)
        self.assertEqual((again["copy"], len(again["already_there"])), ([], 2))
        self.assertEqual(tree(self.vault), before)

    def test_it_finishes_what_was_interrupted(self):
        with mock.patch.object(project_docs, "remove", side_effect=OSError("power cut")), self.assertRaises(OSError):
            self.migrate("docs/plan.md", "PRIVATE.md", remove_originals=True)
        (self.repo / "PRIVATE.md").unlink()  # one was removed before the cut
        self.migrate("docs/plan.md", "PRIVATE.md", remove_originals=True)
        self.assertFalse((self.repo / "docs" / "plan.md").exists())
        self.assertEqual(self.copy().read_bytes(), self.text.encode("utf-8"))

    def test_what_git_cannot_give_back_is_not_removed(self):
        plan = self.repo / "docs" / "plan.md"
        for prepare in (lambda: write(plan, "edited\n"), lambda: git(self.repo, "add", "-A")):
            prepare()
            with self.assertRaisesRegex(ConflictError, "last commit"):
                self.migrate(remove_originals=True)
        write(self.repo / "docs" / "new.md", "x\n")
        with self.assertRaises(ConflictError):
            self.migrate("docs/new.md", remove_originals=True)
        self.assertTrue(plan.exists())
        self.assertFalse(self.copy().exists())

    def test_edits_that_git_was_told_not_to_see(self):
        git(self.repo, "update-index", "--assume-unchanged", "docs/plan.md")
        write(self.repo / "docs" / "plan.md", "edited\n")
        with self.assertRaises(ConflictError):
            self.migrate(remove_originals=True)
        self.assertTrue((self.repo / "docs" / "plan.md").exists())

    def test_a_link_never_stands_for_its_target(self):
        try:
            os.symlink("README.md", self.repo / "link.md")
            os.symlink("docs", self.repo / "dirlink", target_is_directory=True)
        except OSError:
            self.skipTest("this system does not allow symbolic links")
        self.commit()
        for name in ("link.md", "dirlink/plan.md"):
            with self.assertRaises((ValidationError, ConflictError), msg=name):
                self.migrate(name, remove_originals=True)
        self.assertTrue((self.repo / "README.md").exists() and (self.repo / "docs" / "plan.md").exists())

    def test_another_file_in_the_vault_with_that_name(self):
        write(self.copy(), "different\n")
        with self.assertRaises(ConflictError):
            self.migrate(remove_originals=True)
        self.assertEqual(self.copy().read_text(encoding="utf-8"), "different\n")
        self.assertTrue((self.repo / "docs" / "plan.md").exists())

    def test_files_that_are_refused(self):
        write(self.repo / ".gitignore", "local.md\n")
        write(self.repo / "local.md", "x\n")
        write(self.repo / "code.py", "x\n")
        write(self.dir / "outside.md", "x\n")
        for name in ("local.md", "code.py", "gone.md", "docs", str(self.dir / "outside.md"), "../outside.md"):
            for remove in (False, True):
                with self.assertRaises((ValidationError, ConflictError), msg=name):
                    self.migrate(name, remove_originals=remove)
        self.assertTrue((self.repo / "local.md").exists())


class Boundary(WithVault):
    def test_a_note_that_reaches_a_repository_is_noticed_twice(self):
        self.init()
        shutil.copy(self.book() / "IDEAS.md", self.repo / "IDEAS.md")
        self.assertIn({"path": "IDEAS.md", "kind": "private_document"}, privacy.scan_tree(self.repo)["findings"])
        self.assertEqual(project_docs.check(self.repo)["errors"], 1)

    def test_in_the_vault_they_are_at_home(self):
        self.init()
        self.assertNotIn("private_document", {f["kind"] for f in privacy.scan_tree(self.vault)["findings"]})

    def test_prompts_and_briefs_say_where_things_go(self):
        self.init()
        work.change({"action": "task.add", "title": "Parser", "acceptance": ["It parses"]}, "demo", self.vault, True)
        work.change({"action": "prompt.generate", "type": "feature", "task": "T-1"}, "demo", self.vault, True)
        prompt = Workspace(self.vault).load("demo").project["prompts"][0]
        self.assertIn(prompts.WHERE_DOCUMENTS_GO, json.dumps(prompt, ensure_ascii=False))

    def test_the_profile_command_creates_both(self):
        done = cli("project", "init", "--name", "Demo", "--path", self.repo, "--vault", self.vault, "--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["project"], "demo")
        self.assertTrue((self.vault / "20-Projects" / "Demo" / "README.md").is_file())
        self.assertEqual(git(self.repo, "status", "--porcelain"), "?? .nexo-project.toml")

    def test_the_profile_command_can_leave_the_vault_alone(self):
        before = tree(self.vault)
        done = cli("project", "init", "--name", "Demo", "--path", self.repo, "--no-notebook")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(tree(self.vault), before)


class Shipped(unittest.TestCase):
    def test_the_templates(self):
        folder = REPO / "src" / "nexo" / "data" / "project-notebook"
        self.assertEqual({p.relative_to(folder).as_posix() for p in folder.rglob("*.md")}, set(notebook.NOTES))
        for note in notebook.NOTES[1:]:
            text = (folder / note).read_text(encoding="utf-8")
            self.assertIn(notebook.PLACEHOLDER, text, note)
            self.assertRegex(text, r"\A# ", note)
            self.assertLess(len(text), 1500, "{}: a note starts with what it is for, not with a form".format(note))
        self.assertIn(notebook.ENTRIES, (folder / "DECISIONS.md").read_text(encoding="utf-8"))

    @unittest.skipUnless((REPO / ".git").exists() and (REPO / "docs").is_dir(), "needs the repository")
    def test_the_documents_of_nexo(self):
        result = project_docs.check(REPO, strict=True)
        self.assertTrue(result["ok"], result["findings"])


if __name__ == "__main__":
    unittest.main()
