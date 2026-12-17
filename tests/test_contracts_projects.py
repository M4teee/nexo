import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from nexo.contracts import check_scope, load_contract, match_rule, write_contract_template
from nexo.errors import ConflictError, ValidationError
from nexo.persistence import record_decision
from nexo.projects import discover_project, initialize_project, load_project_profile, project_check, project_context


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=str(cwd), check=True, capture_output=True, text=True).stdout.strip()


def make_repo(path):
    path.mkdir(parents=True)
    git(path, "init", "-q")
    git(path, "config", "user.email", "test@example.invalid")
    git(path, "config", "user.name", "Synthetic Test")
    (path / "README.md").write_text("initial\n", encoding="utf-8")
    (path / "Makefile").write_text("all:\n", encoding="utf-8")
    (path / "src").mkdir()
    (path / "src" / "module.py").write_text("value = 1\n", encoding="utf-8")
    git(path, "add", ".")
    git(path, "commit", "-qm", "initial")
    return git(path, "rev-parse", "HEAD")


class RepoCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.root = self.tmp / "repo"
        self.base = make_repo(self.root)
        self.contracts = self.tmp / "contracts"
        self.contracts.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def contract(self, **overrides):
        path = self.contracts / "task-{}.json".format(len(list(self.contracts.iterdir())))
        write_contract_template(self.root, path, "Synthetic task")
        data = json.loads(path.read_text(encoding="utf-8"))
        data.update(overrides)
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def reasons(self, result):
        return {(item["path"], item["reason"]) for item in result["violations"]}


class RuleMatchingTests(unittest.TestCase):
    def test_directory_rules_do_not_match_sibling_prefixes(self):
        self.assertTrue(match_rule("src/a.py", "src/"))
        self.assertTrue(match_rule("src/deep/a.py", "src"))
        self.assertTrue(match_rule("src", "src"))
        self.assertFalse(match_rule("src", "src/"))
        self.assertFalse(match_rule("src-evil.py", "src/"))
        self.assertFalse(match_rule("src.sh", "src"))
        self.assertFalse(match_rule("srcx/a.py", "src"))

    def test_single_star_stays_in_one_segment_and_double_star_crosses(self):
        self.assertTrue(match_rule("src/a.py", "src/*.py"))
        self.assertFalse(match_rule("src/a/b.py", "src/*.py"))
        self.assertTrue(match_rule("src/a/b.py", "src/**/*.py"))
        self.assertTrue(match_rule("src/b.py", "src/**/*.py"))
        self.assertTrue(match_rule("a/b/c.md", "**/*.md"))
        self.assertFalse(match_rule("docs/a.md", "*.md"))
        self.assertTrue(match_rule("src/a/b.py", "src/*"))

    def test_brackets_are_literal(self):
        self.assertTrue(match_rule("app/route[id]/page.tsx", "app/route[id]/page.tsx"))
        self.assertFalse(match_rule("app/routei/page.tsx", "app/route[id]/page.tsx"))


class ContractValidationTests(unittest.TestCase):
    def test_rejects_unsafe_rules_missing_fields_and_symbolic_base(self):
        valid = {"schema_version": 1, "objective": "x", "base_revision": "a" * 40, "allowed_paths": [], "forbidden_paths": [], "shared_files": [], "owned_shared_files": [], "deliverables": [], "verification": [], "completion_criteria": [], "git_metadata_hashes": {"common_config": None, "worktree_config": None, "info_exclude": None, "hooks": None}}
        bad_values = [
            {"allowed_paths": ["../secret"]},
            {"allowed_paths": ["./src"]},
            {"allowed_paths": ["src\\a"]},
            {"base_revision": "HEAD"},
            {"base_revision": "--output=/tmp/x"},
            {"git_metadata_hashes": {}},
            {"objective": " "},
            {"schema_version": 2},
            {"schema_version": True},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "contract.json"
            path.write_text(json.dumps(valid), encoding="utf-8")
            load_contract(path)
            for change in bad_values:
                with self.subTest(change=change):
                    path.write_text(json.dumps({**valid, **change}), encoding="utf-8")
                    with self.assertRaises(ValidationError):
                        load_contract(path)
            path.write_text(json.dumps({key: value for key, value in valid.items() if key != "git_metadata_hashes"}), encoding="utf-8")
            with self.assertRaises(ValidationError):
                load_contract(path)


class ScopeTests(RepoCase):
    def test_clean_checkout_passes_and_template_fails_closed(self):
        self.assertTrue(check_scope(self.root, self.contract(allowed_paths=["src/"]))["ok"])
        (self.root / "README.md").write_text("changed\n", encoding="utf-8")
        result = check_scope(self.root, self.contract())
        self.assertIn(("README.md", "outside_allowed_paths"), self.reasons(result))

    def test_modified_added_deleted_and_renamed_paths(self):
        (self.root / "src" / "module.py").write_text("value = 2\n", encoding="utf-8")
        (self.root / "notes.txt").write_text("new\n", encoding="utf-8")
        (self.root / "Makefile").unlink()
        (self.root / "docs").mkdir()
        git(self.root, "mv", "README.md", "docs/README.md")
        result = check_scope(self.root, self.contract(allowed_paths=["docs/"]))
        self.assertEqual(result["changed_paths"], ["Makefile", "README.md", "docs/README.md", "notes.txt", "src/module.py"])
        reasons = self.reasons(result)
        for path in ("Makefile", "README.md", "notes.txt", "src/module.py"):
            self.assertIn((path, "outside_allowed_paths"), reasons)
        self.assertNotIn(("docs/README.md", "outside_allowed_paths"), reasons)

    def test_staged_change_reverted_in_worktree_is_detected(self):
        (self.root / "Makefile").write_text("evil:\n", encoding="utf-8")
        git(self.root, "add", "Makefile")
        (self.root / "Makefile").write_text("all:\n", encoding="utf-8")
        result = check_scope(self.root, self.contract(allowed_paths=["src/"]))
        self.assertIn(("Makefile", "outside_allowed_paths"), self.reasons(result))

    def test_commit_reverted_in_worktree_is_detected(self):
        contract = self.contract(allowed_paths=["src/"])
        (self.root / "Makefile").write_text("evil:\n", encoding="utf-8")
        git(self.root, "commit", "-qam", "evil")
        (self.root / "Makefile").write_text("all:\n", encoding="utf-8")
        self.assertIn(("Makefile", "outside_allowed_paths"), self.reasons(check_scope(self.root, contract)))

    def test_forbidden_shared_and_nested_git_metadata(self):
        (self.root / "src" / ".gitignore").write_text("payload.bin\n", encoding="utf-8")
        (self.root / "src" / "payload.bin").write_bytes(b"hidden")
        (self.root / "src" / "module.py").write_text("value = 2\n", encoding="utf-8")
        result = check_scope(self.root, self.contract(allowed_paths=["src/"], forbidden_paths=["src/module.py"], shared_files=["src/module.py"]))
        reasons = self.reasons(result)
        self.assertIn(("src/.gitignore", "git_metadata_change_not_declared"), reasons)
        self.assertIn(("src/module.py", "forbidden_path"), reasons)
        self.assertIn(("src/module.py", "shared_file_without_exclusive_ownership"), reasons)
        allowed = check_scope(self.root, self.contract(allowed_paths=["src/"], allowed_metadata=["src/.gitignore"]))
        self.assertNotIn(("src/.gitignore", "git_metadata_change_not_declared"), self.reasons(allowed))

    def test_git_hooks_config_and_exclude_changes_are_detected(self):
        contract = self.contract(allowed_paths=["src/"])
        hook = Path(git(self.root, "rev-parse", "--path-format=absolute", "--git-path", "hooks")) / "post-commit"
        hook.write_text("#!/bin/sh\n", encoding="utf-8")
        git(self.root, "config", "core.example", "synthetic")
        exclude = self.root / ".git" / "info" / "exclude"
        exclude.write_text(exclude.read_text(encoding="utf-8") + "secret\n", encoding="utf-8")
        reasons = self.reasons(check_scope(self.root, contract))
        for key in ("hooks", "common_config", "info_exclude"):
            self.assertIn((".git:" + key, "git_metadata_changed_from_contract"), reasons)

    def test_ignored_files_under_forbidden_paths_are_reported(self):
        (self.root / ".gitignore").write_text("secrets/\n", encoding="utf-8")
        git(self.root, "add", ".gitignore")
        git(self.root, "commit", "-qm", "ignore")
        contract = self.contract(allowed_paths=["src/"], forbidden_paths=["secrets/"])
        (self.root / "secrets").mkdir()
        (self.root / "secrets" / "token.txt").write_text("synthetic", encoding="utf-8")
        result = check_scope(self.root, contract)
        self.assertEqual(result["ignored_paths"], ["secrets/token.txt"])
        self.assertIn(("secrets/token.txt", "forbidden_path"), self.reasons(result))

    def test_symlink_escape_and_embedded_repository(self):
        (self.root / "src" / "leak.py").symlink_to(self.tmp)
        make_repo(self.root / "src" / "vendor")
        reasons = self.reasons(check_scope(self.root, self.contract(allowed_paths=["src/"])))
        self.assertIn(("src/leak.py", "symlink_outside_repository"), reasons)
        self.assertIn(("src/vendor/", "embedded_repository"), reasons)

    def test_replace_refs_cannot_hide_committed_changes(self):
        contract = self.contract(allowed_paths=["src/"])
        (self.root / "README.md").write_text("changed\n", encoding="utf-8")
        git(self.root, "commit", "-qam", "outside")
        fake = git(self.root, "commit-tree", "HEAD^{tree}", "-m", "fake")
        git(self.root, "replace", self.base, fake)
        reasons = self.reasons(check_scope(self.root, contract))
        self.assertIn(("README.md", "outside_allowed_paths"), reasons)
        self.assertIn((".git:refs/replace", "git_object_replacement"), reasons)

    def test_committed_symlink_is_checked_even_if_worktree_has_a_file(self):
        contract = self.contract(allowed_paths=["src/"])
        (self.root / "src" / "link").symlink_to("../../outside")
        git(self.root, "add", "src/link")
        git(self.root, "commit", "-qm", "link")
        (self.root / "src" / "link").unlink()
        (self.root / "src" / "link").write_text("plain\n", encoding="utf-8")
        self.assertIn(("src/link", "symlink_outside_repository"), self.reasons(check_scope(self.root, contract)))

    def test_committed_symlink_chain_escape_is_detected(self):
        contract = self.contract(allowed_paths=["src/"])
        (self.root / "src" / "d").symlink_to("..")
        (self.root / "src" / "x").symlink_to("d/../..")
        git(self.root, "add", "src/d", "src/x")
        git(self.root, "commit", "-qm", "chain")
        for name in ("d", "x"):
            (self.root / "src" / name).unlink()
            (self.root / "src" / name).write_text("plain\n", encoding="utf-8")
        reasons = self.reasons(check_scope(self.root, contract))
        self.assertIn(("src/x", "symlink_outside_repository"), reasons)
        self.assertNotIn(("src/d", "symlink_outside_repository"), reasons)

    def test_index_flags_cannot_hide_worktree_edits(self):
        contract = self.contract(allowed_paths=["src/"])
        for flag in ("--skip-worktree", "--assume-unchanged"):
            with self.subTest(flag=flag):
                git(self.root, "update-index", flag, "README.md")
                (self.root / "README.md").write_text("hidden {}\n".format(flag), encoding="utf-8")
                self.assertIn(("README.md", "outside_allowed_paths"), self.reasons(check_scope(self.root, contract)))
                git(self.root, "update-index", flag.replace("--", "--no-"), "README.md")
                git(self.root, "checkout", "--", "README.md")
        git(self.root, "update-index", "--skip-worktree", "README.md")
        os.chmod(self.root / "README.md", 0o755)
        self.assertIn(("README.md", "outside_allowed_paths"), self.reasons(check_scope(self.root, contract)))

    def test_self_ignoring_gitignore_is_reported(self):
        contract = self.contract(allowed_paths=["src/"])
        (self.root / ".gitignore").write_text("*\n", encoding="utf-8")
        (self.root / "outside.txt").write_text("x\n", encoding="utf-8")
        result = check_scope(self.root, contract)
        self.assertFalse(result["ok"])
        self.assertIn((".gitignore", "git_metadata_change_not_declared"), self.reasons(result))

    def test_contract_inside_checkout_is_not_trusted(self):
        inside = self.root / "task.json"
        write_contract_template(self.root, inside, "Inside")
        data = json.loads(inside.read_text(encoding="utf-8"))
        data["allowed_paths"] = ["**"]
        inside.write_text(json.dumps(data), encoding="utf-8")
        self.assertIn(("task.json", "contract_inside_worktree"), self.reasons(check_scope(self.root, inside)))

    def test_mapping_callers_cannot_inject_git_options(self):
        data = json.loads(self.contract(allowed_paths=["src/"]).read_text(encoding="utf-8"))
        victim = self.tmp / "victim.txt"
        victim.write_text("precious", encoding="utf-8")
        data["base_revision"] = "--output={}".format(victim)
        with self.assertRaises(ValidationError):
            check_scope(self.root, data)
        self.assertEqual(victim.read_text(encoding="utf-8"), "precious")

    def test_scope_writes_nothing_into_the_repository(self):
        contract = self.contract(allowed_paths=["src/"])
        check_scope(self.root, contract)
        self.assertEqual(git(self.root, "status", "--porcelain", "--ignored"), "")


class ProjectTests(RepoCase):
    def test_profile_init_check_and_no_nexo_state_in_repository(self):
        initialize_project(self.root, 'Example "quoted" project')
        info, path, profile = load_project_profile(self.root)
        self.assertEqual(profile["name"], 'Example "quoted" project')
        self.assertEqual(path, self.root / ".nexo-project.toml")
        with self.assertRaises(ConflictError):
            initialize_project(self.root, "Again")
        self.assertTrue(project_check(self.root)["ok"])
        self.assertFalse((self.root / ".nexo").exists())

    def test_worktree_shares_repository_identity_and_main_checkout_profile(self):
        initialize_project(self.root, "Shared")
        worktree = self.tmp / "feature"
        git(self.root, "worktree", "add", "-q", "--detach", str(worktree), "HEAD")
        main, active = discover_project(self.root), discover_project(worktree)
        self.assertEqual(main["common_dir"], active["common_dir"])
        self.assertEqual(active["canonical_root"], self.root)
        self.assertEqual(active["active_root"], worktree.resolve())
        self.assertTrue(active["is_worktree"])
        self.assertFalse(main["is_worktree"])
        self.assertEqual(load_project_profile(worktree)[2]["name"], "Shared")

    def test_bare_repository_worktrees_are_linked_worktrees(self):
        bare = self.tmp / "bare.git"
        git(self.tmp, "clone", "-q", "--bare", str(self.root), str(bare))
        worktree = self.tmp / "from-bare"
        git(bare, "worktree", "add", "-q", "--detach", str(worktree), "HEAD")
        info = discover_project(worktree)
        self.assertTrue(info["is_worktree"])
        self.assertIsNone(info["canonical_root"])
        self.assertEqual(info["common_dir"], bare.resolve())

    def test_context_rejects_option_injection_and_reports_changes(self):
        initialize_project(self.root, "Context")
        victim = self.tmp / "victim.txt"
        victim.write_text("precious", encoding="utf-8")
        with self.assertRaises(ValidationError):
            project_context(self.root, "--output={}".format(victim))
        self.assertEqual(victim.read_text(encoding="utf-8"), "precious")
        (self.root / "src" / "module.py").write_text("value = 3\n", encoding="utf-8")
        text = project_context(self.root, self.base)
        self.assertIn("src/module.py", text)
        self.assertIn("Untracked files: 1", text)

    def test_context_without_profile_and_with_symlinked_readme(self):
        (self.root / "README.md").unlink()
        (self.root / "README.md").symlink_to(self.tmp)
        text = project_context(self.root, require_profile=False)
        self.assertIn("# Project context: repo", text)
        self.assertIn("(skipped:", text)

    def test_decision_is_written_to_the_active_worktree_only(self):
        worktree = self.tmp / "feature"
        git(self.root, "worktree", "add", "-q", "--detach", str(worktree), "HEAD")
        result = record_decision(worktree, "Use plain files", "Context text", "Decision text")
        self.assertTrue((worktree / result["path"]).is_file())
        self.assertFalse((self.root / "docs").exists())
        with self.assertRaises(ConflictError):
            record_decision(worktree, "Use plain files", "Again", "Again")

    def test_outside_git_is_a_validation_error(self):
        with self.assertRaises(ValidationError):
            discover_project(self.contracts)


if __name__ == "__main__":
    unittest.main()
