"""End-to-end CLI tests: each command runs in a separate ``python -m nexo`` process."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from nexo.agents import install_agents
from nexo.errors import ConflictError
from nexo.persistence import write_wrapup
from nexo.vault import initialize_vault

SRC = str(Path(__file__).resolve().parents[1] / "src")


def nexo(*args, cwd=None):
    env = dict(os.environ, PYTHONPATH=SRC, PYTHONDONTWRITEBYTECODE="1")
    env.setdefault("NEXO_CONFIG", os.devnull)  # never the vault of whoever runs the tests
    result = subprocess.run([sys.executable, "-m", "nexo", *map(str, args)], cwd=cwd, env=env, capture_output=True, text=True)
    return result.returncode, result.stdout, result.stderr


def nexo_json(*args, cwd=None):
    code, stdout, stderr = nexo(*args, "--json", cwd=cwd)
    lines = stdout.splitlines()
    if len(lines) != 1:
        raise AssertionError("expected one JSON line, got {!r} (stderr {!r})".format(stdout, stderr))
    return code, json.loads(lines[0])


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=str(cwd), check=True, capture_output=True, text=True).stdout.strip()


class CliLifecycleTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()

    def tearDown(self):
        self._tmp.cleanup()

    def test_version_and_help(self):
        code, stdout, _ = nexo("--version")
        self.assertEqual((code, stdout.strip()), (0, "nexo 0.5.0"))
        code, stdout, _ = nexo("--help")
        self.assertEqual(code, 0)
        for command in ("init", "vault", "project", "agent", "doctor", "privacy", "template"):
            self.assertIn(command, stdout)

    def test_an_old_python_gets_an_explanation(self):
        code = "import sys, runpy; sys.version_info = (3, 9, 6); runpy.run_module('nexo', run_name='__main__')"
        done = subprocess.run([sys.executable, "-c", code], env=dict(os.environ, PYTHONPATH=SRC), capture_output=True, text=True)
        self.assertEqual(done.returncode, 1)
        self.assertIn("needs Python 3.11 or newer; this is 3.9", done.stderr)
        self.assertNotIn("Traceback", done.stderr)

    def test_vault_checks_use_the_configured_vault(self):
        from unittest import mock
        vault, config = self.tmp / "V", self.tmp / "config.toml"
        nexo("init", vault)
        config.write_text("vault = {}\n".format(json.dumps(str(vault))), encoding="utf-8")
        with mock.patch.dict(os.environ, NEXO_CONFIG=str(config)):
            code, result = nexo_json("vault", "validate")
        self.assertEqual((code, result["path"]), (0, str(vault)))

    def test_an_internal_error_keeps_the_json_contract(self):
        import contextlib
        import io
        from unittest import mock
        from nexo import cli
        for value, traced in (("", False), ("1", True)):
            out, err = io.StringIO(), io.StringIO()
            with mock.patch.dict(cli._COMMANDS, doctor=mock.Mock(side_effect=KeyError("boom"))), \
                    mock.patch.dict(os.environ, NEXO_DEBUG=value), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.main(["doctor", "--json"])
            answer = json.loads(out.getvalue())
            self.assertEqual((code, answer["ok"], answer["exit_code"]), (2, False, 2))
            self.assertIn("internal error (KeyError", answer["error"])
            self.assertEqual("Traceback" in err.getvalue(), traced)

    def test_vault_lifecycle(self):
        vault = self.tmp / "Notes"
        self.assertEqual(nexo_json("init", vault)[1]["status"], "initialized")
        self.assertEqual(nexo_json("init", vault)[1]["status"], "already_initialized")
        code, validated = nexo_json("vault", "validate", vault)
        self.assertEqual((code, validated["ok"], validated["layout"]), (0, True, "standard"))
        code, note = nexo_json("vault", "note", vault, "knowledge", "First idea", "--body", "Body text.")
        self.assertEqual((code, note["path"]), (0, "30-Knowledge/first-idea.md"))
        code, audit = nexo_json("vault", "audit", vault)
        self.assertEqual((code, audit["ok"]), (0, True))
        self.assertEqual(audit["findings"][0]["message"], "Generated index is stale; run `nexo vault index`.")
        self.assertEqual(nexo_json("vault", "index", vault)[1]["notes"], 1)
        self.assertEqual(nexo_json("vault", "audit", vault), (0, {"ok": True, "findings": []}))
        code, context = nexo_json("vault", "context", vault)
        self.assertIn("first-idea", context["context"])
        code, stdout, _ = nexo("vault", "context", vault)
        self.assertTrue(stdout.startswith("# Nexo vault context"))
        code, plan = nexo_json("vault", "update", vault)
        self.assertEqual((code, plan["dry_run"], plan["actions"], plan["conflicts"]), (0, True, [], []))
        self.assertEqual(nexo_json("vault", "migrate", vault)[1]["status"], "current")
        self.assertEqual(nexo_json("vault", "recover", vault), (0, {"recovered": []}))
        code, doctor = nexo_json("doctor", "--vault", vault)
        self.assertEqual((code, doctor["ok"], doctor["network_required"]), (0, True, False))
        code, conflict = nexo_json("vault", "note", vault, "knowledge", "First idea")
        self.assertEqual((code, conflict["exit_code"]), (3, 3))
        code, _ = nexo_json("vault", "resolve", vault, "Home.md")
        self.assertEqual(code, 2)
        self.assertEqual(nexo_json("vault", "rollback", vault, "0" * 32)[0], 2)

    def test_template_archive_and_extract(self):
        archive = self.tmp / "template.zip"
        self.assertEqual(nexo_json("template", "archive", archive)[0], 0)
        self.assertEqual(nexo_json("template", "archive", archive)[0], 3)
        self.assertEqual(nexo_json("template", "archive", archive, "--force")[0], 0)
        code, extracted = nexo_json("template", "extract", archive, self.tmp / "FromZip")
        self.assertEqual(code, 0)
        self.assertEqual(nexo_json("vault", "audit", extracted["path"]), (0, {"ok": True, "findings": []}))

    def test_project_workflow(self):
        repo = self.tmp / "project"
        repo.mkdir()
        git(repo, "init", "-q")
        git(repo, "config", "user.email", "test@example.invalid")
        git(repo, "config", "user.name", "Synthetic Test")
        (repo / "src").mkdir()
        (repo / "src" / "app.py").write_text("print('v1')\n", encoding="utf-8")
        git(repo, "add", ".")
        git(repo, "commit", "-qm", "initial")
        self.assertEqual(nexo_json("project", "init", "--name", "Demo", "--path", repo)[0], 0)
        git(repo, "add", ".nexo-project.toml")
        git(repo, "commit", "-qm", "profile")
        code, check = nexo_json("project", "check", cwd=repo)
        self.assertEqual((code, check["name"]), (0, "Demo"))
        contract = self.tmp / "task.json"
        code, created = nexo_json("project", "contract", "--path", repo, "--output", contract, "--objective", "Change app")
        self.assertNotIn("warning", created)
        data = json.loads(contract.read_text(encoding="utf-8"))
        data["allowed_paths"] = ["src/"]
        contract.write_text(json.dumps(data), encoding="utf-8")
        (repo / "src" / "app.py").write_text("print('v2')\n", encoding="utf-8")
        self.assertEqual(nexo_json("project", "scope", contract, "--path", repo)[1]["ok"], True)
        (repo / "README.md").write_text("out of scope\n", encoding="utf-8")
        code, scope = nexo_json("project", "scope", contract, "--path", repo)
        self.assertEqual((code, scope["violations"]), (1, [{"path": "README.md", "reason": "outside_allowed_paths"}]))
        code, review = nexo_json("project", "review-context", contract, "--path", repo)
        self.assertEqual(code, 1)
        self.assertIn("src/app.py", review["context"])
        self.assertEqual(review["contract"]["allowed_paths"], ["src/"])
        code, decision = nexo_json("project", "decision", "--public", "--path", repo, "--title", "Keep it small", "--context", "c", "--decision", "d")
        self.assertTrue((repo / decision["path"]).is_file())
        self.assertFalse((repo / ".nexo").exists())
        code, _ = nexo_json("project", "context", "--path", repo, "--base", "--output=" + str(self.tmp / "victim"))
        self.assertEqual(code, 2)
        self.assertFalse((self.tmp / "victim").exists())

    def test_privacy_scan_exit_codes(self):
        clean = self.tmp / "clean"
        clean.mkdir()
        (clean / "a.md").write_text("hello\n", encoding="utf-8")
        self.assertEqual(nexo_json("privacy", "scan", clean)[0], 0)
        (clean / "b.md").write_text("password = " + "p" * 16 + "\n", encoding="utf-8")
        code, result = nexo_json("privacy", "scan", clean)
        self.assertEqual(code, 1)
        self.assertNotIn("p" * 16, json.dumps(result))
        self.assertEqual(nexo_json("privacy", "scan", self.tmp / "missing")[0], 2)

    def test_errors_are_json_including_usage_errors(self):
        code, error = nexo_json("vault", "audit", self.tmp / "missing")
        self.assertEqual((code, error["exit_code"]), (2, 2))
        code, report = nexo_json("vault", "audit", self.tmp)
        self.assertEqual((code, report["ok"], report["findings"][0]["severity"]), (1, False, "error"))
        code, error = nexo_json("vault", "index", self.tmp / "missing")
        self.assertEqual((code, error["exit_code"]), (2, 2))
        code, error = nexo_json("vault", "note", self.tmp, "diary", "x")
        self.assertEqual((code, error["exit_code"]), (2, 2))
        self.assertIn("invalid choice", error["error"])
        repo = self.tmp / "repo"
        repo.mkdir()
        git(repo, "init", "-q")
        (repo / ".nexo-project.toml").write_bytes(b"name = \"\xff\"\n")
        code, error = nexo_json("project", "check", "--path", repo)
        self.assertEqual((code, error["exit_code"]), (2, 2))
        vault = self.tmp / "Notes"
        initialize_vault(vault)
        (vault / ".nexo/manifest.json").write_text("[]", encoding="utf-8")
        code, error = nexo_json("vault", "migrate", vault)
        self.assertEqual((code, error["exit_code"]), (2, 2))
        code, stdout, stderr = nexo("vault", "index", self.tmp / "missing")
        self.assertEqual((code, stdout), (2, ""))
        self.assertTrue(stderr.startswith("nexo: "))

    def test_wrapup_command(self):
        vault = self.tmp / "Notes"
        initialize_vault(vault)
        args = ["project", "wrapup", vault, "--task", "Ship", "--objective", "Release", "--next-action", "Tag"]
        for option in ("completed", "tests", "results", "decisions", "open-issues", "risks", "lessons", "integration-updates"):
            args += ["--" + option, "value for " + option]
        code, result = nexo_json(*args)
        self.assertEqual(code, 0)
        text = (vault / result["path"]).read_text(encoding="utf-8")
        self.assertIn("## Tests performed\n- value for tests", text)


class AgentAndWrapupTests(unittest.TestCase):
    def test_agent_install_preserves_instructions_and_refuses_skill_conflicts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "AGENTS.md").write_text("local instructions\n", encoding="utf-8")
            first = install_agents(root)
            self.assertIn("AGENTS.md (existing file preserved)", first["skipped"])
            self.assertEqual(len(first["installed"]), 5)
            self.assertTrue((root / ".nexo" / "skills" / "nexo-orchestrate" / "references" / "runtimes.md").is_file())
            self.assertEqual(install_agents(root)["installed"], [])
            self.assertEqual((root / "AGENTS.md").read_text(), "local instructions\n")
            skill = root / ".nexo" / "skills" / "nexo-review" / "SKILL.md"
            skill.write_text("local skill\n", encoding="utf-8")
            with self.assertRaises(ConflictError):
                install_agents(root)
            self.assertEqual(skill.read_text(), "local skill\n")

    def test_wrapup_flattens_multiline_items_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            initialize_vault(root)
            fields = {"task": "Small task", "objective": "Complete it", "completed": ["Done\n## injected"], "tests": ["unit"], "results": ["passed"], "decisions": ["none"], "open_issues": ["none"], "risks": ["none"], "lessons": ["none"], "next_action": "Review", "integration_updates": ["none"]}
            result = write_wrapup(root, fields)
            text = (root / result["path"]).read_text(encoding="utf-8")
            self.assertIn("- Done ## injected", text)
            self.assertNotIn("\n## injected", text)


if __name__ == "__main__":
    unittest.main()
