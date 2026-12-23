import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

from nexo import orchestration as orch
from nexo.cli import main
from nexo.errors import ConflictError, ValidationError


class OrchestrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.env = {key: os.environ.get(key) for key in ("NEXO_ORCHESTRATION_CONFIG", "XDG_CONFIG_HOME", "HOME", "USERPROFILE", "CODEX_HOME")}
        os.environ.pop("CODEX_HOME", None)
        os.environ["NEXO_ORCHESTRATION_CONFIG"] = str(self.root / "global.toml")
        os.environ["XDG_CONFIG_HOME"] = str(self.root / "xdg")
        os.environ["HOME"] = os.environ["USERPROFILE"] = str(self.root / "home")

    def tearDown(self):
        for key, value in self.env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.tmp.cleanup()

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def set_global(self, text):
        return self.write(self.root / "global.toml", text)

    def add_worker_config(self, name, runtime="manual", tier="low", **fields):
        path = self.root / "global.toml"
        current = path.read_text(encoding="utf-8") if path.exists() else 'profile = "balanced"\n'
        lines = ["", f"[workers.{name}]", f'runtime = "{runtime}"', f'tier = "{tier}"']
        lines.extend(f"{key} = {json.dumps(value)}" for key, value in fields.items())
        self.write(path, current + "\n".join(lines) + "\n")

    def test_a_repository_cannot_put_shell_code_in_a_worker(self):
        for field in ("agent", "model", "effort", "family"):
            for value in ("$(touch${IFS}/tmp/x)", "a;b", "`x`", "a|b", "a&b", "a>b", "-x", "a'b", "a\nb"):
                with self.subTest(field=field, value=value):
                    worker = {"runtime": "orca", "tier": "low", "agent": "x", "model": "m", field: value}
                    text = "[workers.w]\n" + "\n".join("{} = {}".format(k, json.dumps(v)) for k, v in worker.items())
                    self.write(self.root / "repo" / ".nexo" / "orchestration.toml", text)
                    with self.assertRaises(ValidationError):
                        orch.route("explore", "low", "large", start=self.root / "repo")

    def test_a_worker_from_the_repository_is_announced(self):
        self.write(self.root / "repo" / ".nexo" / "orchestration.toml",
                   '[workers.w]\nruntime = "manual"\ntier = "low"\nmodel = "org/model-1.5:latest[1m]"\n')
        result = orch.route("explore", "low", "large", start=self.root / "repo")
        self.assertEqual("project", result["worker"]["source"])
        self.assertTrue(any("repository's own file" in note for note in result["notes"]))

    def test_the_instruction_is_not_written_through_a_link_out_of_the_project(self):
        victim = self.write(self.root / "victim.md", "untouched")
        repo = self.root / "repo"
        repo.mkdir()
        (repo / "AGENTS.md").symlink_to(victim)
        with self.assertRaises(ConflictError):
            orch.enable(project=repo, yes=True)
        self.assertEqual("untouched", victim.read_text(encoding="utf-8"))

    def route_with(self, profile, workers, category="explore", **kwargs):
        text = f'profile = "{profile}"\n'
        for worker in workers:
            text += f'\n[workers.{worker["name"]}]\nruntime = "{worker["runtime"]}"\ntier = "{worker["tier"]}"\n'
            for key, value in worker.items():
                if key not in {"name", "runtime", "tier"}:
                    text += f"{key} = {json.dumps(value)}\n"
        self.set_global(text)
        return orch.route(category, size="large", runtimes=kwargs.pop("runtimes", [{"id": "manual", "name": "Manual", "available": True}]), **kwargs)

    def test_builtin_profiles_are_present_and_model_free(self):
        base = orch.builtin()
        self.assertEqual(base["default_profile"], "balanced")
        self.assertEqual(set(base["profile"]), {"economy", "balanced", "quality"})
        self.assertFalse(any("model" in str(profile).lower() for profile in base["profile"].values()))

    def test_global_project_and_worktree_policy_layers(self):
        self.set_global('profile = "economy"\n')
        project = self.root / "project"
        project.mkdir()
        self.write(project / ".nexo/orchestration.toml", 'profile = "quality"\n')
        policy = orch.effective(project)
        self.assertEqual(policy["profile"], "quality")
        self.assertIn("project", policy["profile_source"])
        self.assertEqual(orch.effective()["profile"], "economy")

    @unittest.skipUnless(shutil.which("git"), "git required")
    def test_worktree_reads_main_checkout_policy(self):
        checkout = self.root / "checkout"
        checkout.mkdir()
        subprocess.run(["git", "init", str(checkout)], check=True, capture_output=True)
        (checkout / "tracked").write_text("fixture", encoding="utf-8")
        subprocess.run(["git", "-C", str(checkout), "add", "tracked"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(checkout), "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-m", "init"], check=True, capture_output=True)
        worktree = self.root / "worktree"
        subprocess.run(["git", "-C", str(checkout), "worktree", "add", "-b", "linked", str(worktree)], check=True, capture_output=True)
        self.write(checkout / ".nexo/orchestration.toml", 'profile = "economy"\n')
        self.assertEqual(orch.effective(worktree)["profile"], "economy")

    def test_custom_profile_activation_and_builtin_override(self):
        self.set_global('profile = "mine"\n[profiles.mine]\nbase = "economy"\nmax_parallel = 1\n')
        self.assertEqual(orch.effective()["policy"]["max_parallel"], 1)
        self.assertIn("mine", [item["id"] for item in orch.profiles_report()["profiles"]])
        self.add_worker_config("worker")
        self.assertEqual(orch.route("explore", size="large", runtimes=[{"id": "manual", "available": True}])["limits"]["max_parallel"], 1)
        self.set_global('[profiles.balanced]\nmax_parallel = 1\n')
        self.assertEqual(orch.effective()["policy"]["max_parallel"], 1)

    def test_invalid_profile_definitions_raise_validation_error(self):
        for content in ('[profiles.x]\nunknown = 1\n', '[profiles.x]\nbase = "missing"\n', '[profiles.x]\nverification = { low = "targeted" }\n'):
            with self.subTest(content=content):
                self.set_global(content)
                with self.assertRaises(ValidationError):
                    orch.effective()

    def test_invalid_workers_raise_validation_error(self):
        invalid = (
            'runtime = "orca"\ntier = "low"',
            'runtime = "manual"\ntier = "low"\neffort = "high"',
            'runtime = "unknown"\ntier = "low"',
            'runtime = "manual"\ntier = "low"\nagent = "bad name"',
            'runtime = "manual"\ntier = "low"\nmodel = "-bad"',
        )
        for fields in invalid:
            with self.subTest(fields=fields):
                self.set_global(f"[workers.invalid]\n{fields}\n")
                with self.assertRaises(ValidationError):
                    orch.effective()

    def test_routing_primary_only_size_and_fallback_decisions(self):
        result = orch.route("security", size="large", runtimes=[])
        self.assertEqual(result["decision"], "primary")
        self.assertEqual(orch.route("explore", size="trivial", runtimes=[])["decision"], "primary")
        self.assertEqual(orch.route("explore", size="small", runtimes=[])["decision"], "primary")
        self.assertEqual(orch.route("explore", size="large", runtimes=[])["decision"], "primary")
        self.set_global('profile = "economy"\n')
        self.assertEqual(orch.route("explore", size="large", runtimes=[])["decision"], "ask")

    def test_no_delegate_decision_claims_automation_or_worker(self):
        for category, size in (("security", "large"), ("explore", "trivial"), ("explore", "large")):
            result = orch.route(category, size=size, runtimes=[])
            if result["decision"] != "delegate":
                self.assertEqual(result["automation"], "none")
                self.assertIsNone(result["worker"])

    def test_tier_order_and_excluded_tiers(self):
        workers = [
            {"name": "low", "runtime": "manual", "tier": "low"},
            {"name": "free", "runtime": "manual", "tier": "free"},
        ]
        self.assertEqual(self.route_with("economy", workers)["worker"]["name"], "free")
        workers = [
            {"name": "standard", "runtime": "manual", "tier": "standard"},
            {"name": "strong", "runtime": "manual", "tier": "strong"},
        ]
        self.assertEqual(self.route_with("quality", workers)["worker"]["name"], "strong")
        self.assertEqual(self.route_with("economy", [{"name": "strong", "runtime": "manual", "tier": "strong"}])["decision"], "ask")

    def test_worker_category_filter(self):
        result = self.route_with("balanced", [{"name": "docs", "runtime": "manual", "tier": "low", "categories": ["docs"]}])
        self.assertNotEqual(result["decision"], "delegate")
        self.assertEqual(result["alternatives"], [])

    def test_unavailable_runtime_is_reported_as_alternative(self):
        self.add_worker_config("remote")
        result = orch.route("explore", size="large", runtimes=[{"id": "manual", "name": "Manual", "available": False}])
        alternative = result["alternatives"][0]
        self.assertFalse(alternative["usable"])
        self.assertIn("problem", alternative)

    def test_probed_orca_agents_and_models_filter_workers(self):
        with self.subTest(reason="agent not installed"):
            self.add_worker_config("orca-worker", "orca", "low", agent="codex")
            result = orch.route("explore", size="large", runtimes=[{"id": "orca", "available": True, "agents": ["other"]}])
            self.assertNotEqual(result["decision"], "delegate")
            self.assertFalse(result["alternatives"][0]["usable"])
        with self.subTest(reason="model not offered"):
            self.set_global('profile = "balanced"\n')
            self.add_worker_config("orca-worker", "orca", "low", agent="codex", model="missing")
            result = orch.route("explore", size="large", runtimes=[{"id": "orca", "available": True, "agents": ["codex"], "models": {"codex": ["listed"]}}])
            self.assertNotEqual(result["decision"], "delegate")
            self.assertFalse(result["alternatives"][0]["usable"])

    def test_orca_runtime_arguments_and_default_model_note(self):
        self.add_worker_config("orca-worker", "orca", "low", agent="codex", model="model-x", effort="high")
        result = orch.route("explore", size="large", runtimes=[{"id": "orca", "available": True}])
        self.assertEqual(result["automation"], "orca")
        self.assertEqual(result["runtime_args"][2:], ["--agent", "codex", "--model", "model-x", "--effort", "high"])
        self.set_global('profile = "balanced"\n[workers.orca-worker]\nruntime = "orca"\ntier = "low"\nagent = "codex"\n')
        result = orch.route("explore", size="large", runtimes=[{"id": "orca", "available": True}])
        self.assertEqual(result["runtime_args"][2:], ["--agent", "codex"])
        self.assertTrue(any("default model" in note for note in result["notes"]))

    @unittest.skipUnless(shutil.which("git"), "git is required")
    def test_orca_worktree_child_by_default_and_shared_on_request(self):
        project = self.root / "project"
        project.mkdir()
        subprocess.run(["git", "init", "-q", str(project)], check=True)
        folder = self.root / "folder"
        folder.mkdir()
        self.set_global('profile = "balanced"\n[workers.w]\nruntime = "orca"\ntier = "low"\nagent = "codex"\n')
        orca = [{"id": "orca", "available": True}]

        def worktree(category, start):
            result = orch.route(category, size="large", start=start, runtimes=orca)
            return result["runtime_args"][:2]

        self.assertEqual(orch.show(project)["orca_worktree"], "child")
        self.assertEqual(worktree("explore", project), ["--worktree", "new-child"])
        self.assertEqual(worktree("implement", project), ["--worktree", "new-child"])
        self.assertEqual(worktree("explore", folder), ["--worktree", "current"])

        preview = orch.set_primary(orca_worktree="shared")
        self.assertFalse(preview["applied"])
        self.assertEqual(worktree("explore", project), ["--worktree", "new-child"])
        orch.set_primary(orca_worktree="shared", yes=True)
        self.assertIn('orca_worktree = "shared"', (self.root / "global.toml").read_text())
        self.assertIn("[workers.w]", (self.root / "global.toml").read_text())
        self.assertEqual(worktree("explore", project), ["--worktree", "current"])
        self.assertEqual(worktree("implement", project), ["--worktree", "new-child"])
        with self.assertRaises(ValidationError):
            orch.set_primary(orca_worktree="sideways")

    def test_enable_adds_updates_and_removes_only_its_block(self):
        home = self.root / "home"
        (home / ".claude").mkdir(parents=True)
        (home / ".codex").mkdir()
        claude = home / ".claude" / "CLAUDE.md"
        original = "# My rules\n\nkeep me\n"
        claude.write_text(original)

        preview = orch.enable()
        self.assertFalse(preview["applied"])
        self.assertEqual({c["agent"]: c["action"] for c in preview["changes"]}, {"claude": "add", "codex": "add"})
        self.assertEqual(claude.read_text(), original)
        self.assertFalse((home / ".codex" / "AGENTS.md").exists())

        orch.enable(yes=True)
        text = claude.read_text()
        self.assertTrue(text.startswith(original))
        self.assertEqual(text.count(orch.BLOCK_BEGIN), 1)
        self.assertIn("nexo-orchestrate", text)
        self.assertEqual((home / ".codex" / "AGENTS.md").read_text(), orch.BLOCK)
        self.assertTrue(all(c["action"] == "unchanged" for c in orch.enable(yes=True)["changes"]))

        stale = text.replace("standing, explicit request", "old wording")
        claude.write_text(stale + "after\n")
        self.assertEqual(orch.enable(agents="claude", yes=True)["changes"][0]["action"], "update")
        self.assertEqual(claude.read_text(), text + "after\n")

        orch.enable(agents="claude", disable=True, yes=True)
        self.assertEqual(claude.read_text(), original + "after\n")
        self.assertEqual(orch.enable(agents="claude", disable=True)["changes"][0]["action"], "unchanged")

    def test_enable_writes_through_a_symlinked_instruction_file(self):
        home = self.root / "home"
        (home / ".claude").mkdir(parents=True)
        shared = self.root / "shared.md"
        shared.write_text("shared\n")
        link = home / ".claude" / "CLAUDE.md"
        link.symlink_to(shared)
        change = orch.enable(agents="claude", yes=True)["changes"][0]
        self.assertEqual(Path(change["writes_to"]), shared.resolve())
        self.assertTrue(link.is_symlink())
        self.assertIn(orch.BLOCK_BEGIN, shared.read_text())

        (home / ".codex").mkdir()
        (home / ".codex" / "AGENTS.md").symlink_to(shared)
        orch.enable(disable=True, yes=True)
        result = orch.enable(yes=True)
        self.assertEqual([c["agent"] for c in result["changes"]], ["claude,codex"])
        self.assertEqual(shared.read_text().count(orch.BLOCK_BEGIN), 1)

    def test_enable_refuses_damaged_markers_and_unknown_agents(self):
        home = self.root / "home"
        (home / ".claude").mkdir(parents=True)
        claude = home / ".claude" / "CLAUDE.md"
        claude.write_text("x\n" + orch.BLOCK_BEGIN + "\nno end\n")
        before = claude.read_text()
        with self.assertRaises(ConflictError):
            orch.enable(agents="claude", yes=True)
        self.assertEqual(claude.read_text(), before)
        with self.assertRaises(ValidationError):
            orch.enable(agents="nobody")

    def test_enable_for_a_project_uses_its_agents_md(self):
        project = self.root / "project"
        project.mkdir()
        (project / "AGENTS.md").write_text("# Project\n")
        change = orch.enable(project=project, yes=True)["changes"][0]
        self.assertEqual(change["agent"], "project")
        self.assertIn(orch.BLOCK_BEGIN, (project / "AGENTS.md").read_text())
        self.assertFalse((self.root / "home" / ".claude").exists())

    def test_claude_and_manual_automation_labels(self):
        self.add_worker_config("claude", "claude-code", "low")
        result = orch.route("explore", size="large", runtimes=[{"id": "claude-code", "available": True}])
        self.assertEqual(result["automation"], "subagent")
        self.add_worker_config("manual", "manual", "low")
        result = orch.route("explore", size="large", runtimes=[{"id": "manual", "available": True}])
        self.assertEqual(result["automation"], "manual")

    def test_review_prefers_different_family_under_quality(self):
        self.set_global('profile = "quality"\nprimary_family = "x"\n[workers.same]\nruntime = "manual"\ntier = "strong"\nfamily = "x"\n[workers.other]\nruntime = "manual"\ntier = "low"\nfamily = "y"\n')
        result = orch.route("review", size="large", runtimes=[{"id": "manual", "available": True}])
        self.assertEqual(result["worker"]["name"], "other")

    def test_verification_and_independent_review_match_profiles(self):
        for profile, expected_levels, expected_independent in (
            ("economy", {"low": "targeted", "medium": "targeted", "high": "standard"}, {"high"}),
            ("balanced", {"low": "targeted", "medium": "standard", "high": "thorough"}, {"high"}),
            ("quality", {"low": "standard", "medium": "thorough", "high": "thorough"}, {"medium", "high"}),
        ):
            self.set_global(f'profile = "{profile}"\n')
            for risk, level in expected_levels.items():
                result = orch.route("explore", risk=risk, size="large", runtimes=[])
                self.assertEqual(result["verification"]["level"], level)
                self.assertEqual(result["verification"]["independent_review"], risk in expected_independent)
        self.assertFalse(orch.route("review", risk="medium", size="large", runtimes=[])["verification"]["independent_review"])

    def test_set_profile_dry_run_and_template_creation(self):
        path = self.root / "global.toml"
        result = orch.set_profile("economy")
        self.assertEqual(result["action"], "create")
        self.assertFalse(path.exists())
        orch.set_profile("economy", yes=True)
        self.assertTrue(path.is_file())
        original = path.read_bytes()
        orch.set_profile("quality")
        self.assertEqual(path.read_bytes(), original)

    def test_set_profile_preserves_all_other_bytes_and_becomes_unchanged(self):
        path = self.set_global(
            '# leading comment\nprofile = "economy"  # note\n# immediately after\n'
            '\n[workers.a]\nruntime = "manual"\ntier = "low"\n'
            '\n[profiles.mine]\nbase = "economy"\nmax_parallel = 1\n'
        )
        original = path.read_bytes()
        expected = original.replace(b'profile = "economy"  # note', b'profile = "quality"  # note', 1)
        result = orch.set_profile("quality", yes=True)
        self.assertEqual(result["action"], "update")
        self.assertEqual(path.read_bytes(), expected)
        after_update = path.read_bytes()
        result = orch.set_profile("quality", yes=True)
        self.assertEqual(result["action"], "unchanged")
        self.assertEqual(path.read_bytes(), after_update)

    def test_set_profile_unknown_profile_is_rejected(self):
        with self.assertRaises(ValidationError):
            orch.set_profile("unknown")

    def test_enable_skips_agents_that_cannot_have_the_skill(self):
        for name in (".claude", ".gemini"):
            (self.root / "home" / name).mkdir(parents=True)
        self.assertEqual([c["agent"] for c in orch.enable()["changes"]], ["claude"])
        with self.assertRaisesRegex(ValidationError, "cannot install skills for gemini"):
            orch.enable(agents="gemini")
        self.assertEqual([c["agent"] for c in orch.enable(agents="gemini", disable=True)["changes"]], ["gemini"])

    def test_add_worker_appends_valid_table_and_refuses_duplicate(self):
        path = self.set_global('# keep this\nprofile = "balanced"\n')
        original = path.read_bytes()
        orch.add_worker("sample", "manual", "low", yes=True)
        updated = path.read_bytes()
        self.assertTrue(updated.startswith(original))
        self.assertEqual(tomllib.loads(updated.decode())["workers"]["sample"]["runtime"], "manual")
        with self.assertRaises(ConflictError):
            orch.add_worker("sample", "manual", "low", yes=True)
        self.assertEqual(path.read_bytes(), updated)

    def test_runtime_probe_records_agents_models_and_errors(self):
        with mock.patch.object(orch, "orca_command", return_value="orca"):
            def runner(argv, timeout):
                if "installed" in argv:
                    return {"agents": [{"id": "codex"}]}, None
                return {"models": [{"id": "model-x"}]}, None

            runtimes = orch.detect_runtimes(probe=True, agents=["codex"], runner=runner)
            orca_runtime = next(runtime for runtime in runtimes if runtime["id"] == "orca")
            self.assertEqual(orca_runtime["agents"], ["codex"])
            self.assertEqual(orca_runtime["models"]["codex"], ["model-x"])
            errored = orch.detect_runtimes(probe=True, runner=lambda argv, timeout: (None, "probe failed"))
            orca_runtime = next(runtime for runtime in errored if runtime["id"] == "orca")
            self.assertEqual(orca_runtime["probe_error"], "probe failed")

    def test_cli_route_json_and_set_requires_action(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = main(["orchestrate", "route", "explore", "--json"])
        self.assertEqual(code, 0)
        decoded = json.loads(output.getvalue())
        self.assertEqual(decoded["category"], "explore")
        with contextlib.redirect_stderr(io.StringIO()):
            code = main(["orchestrate", "set"])
        self.assertEqual(code, 2)


    def test_set_primary_records_model_and_family_and_preserves_the_file(self):
        path = self.set_global('# mine\nprofile = "quality"  # keep\n\n[workers.w]\nruntime = "manual"\ntier = "low"\n')
        preview = orch.set_primary("claude-opus-5-5", "anthropic")
        self.assertFalse(preview["applied"])
        self.assertNotIn("primary", path.read_text())
        orch.set_primary("claude-opus-5-5", "anthropic", yes=True)
        text = path.read_text()
        self.assertTrue(text.startswith('# mine\nprofile = "quality"  # keep\nprimary = "claude-opus-5-5"\nprimary_family = "anthropic"\n'))
        self.assertTrue(text.endswith('[workers.w]\nruntime = "manual"\ntier = "low"\n'))
        policy = orch.effective()
        self.assertEqual((policy["primary"], policy["primary_family"]), ("claude-opus-5-5", "anthropic"))
        orch.set_primary(family="anthropic-2", yes=True)
        self.assertIn('primary_family = "anthropic-2"', path.read_text())
        self.assertEqual(orch.set_primary("claude-opus-5-5", "anthropic-2")["action"], "unchanged")
        with self.assertRaises(ValidationError):
            orch.set_primary("--bad")
        with self.assertRaises(ValidationError):
            orch.set_primary()

    def test_edits_that_cannot_be_made_safely_leave_the_file_untouched(self):
        cases = [("primary = 'old-model'\n", lambda: orch.set_primary("new-model", yes=True)),
                 ('  primary = "old-model"\n', lambda: orch.set_primary("new-model", yes=True)),
                 ("profile = 'economy'\n", lambda: orch.set_profile("quality", yes=True))]
        for text, edit in cases:
            path = self.set_global(text)
            with self.assertRaises(ConflictError):
                edit()
            self.assertEqual(path.read_text(), text)
        with self.assertRaises(ValidationError):
            orch.set_primary("bad\x07model")

    def test_set_primary_in_a_new_file_sits_next_to_the_profile(self):
        orch.set_primary("claude-opus-5-5", "anthropic", yes=True)
        lines = (self.root / "global.toml").read_text().splitlines()
        index = lines.index('profile = "balanced"')
        self.assertEqual(lines[index + 1:index + 3], ['primary = "claude-opus-5-5"', 'primary_family = "anthropic"'])
        orch.load_user_file(self.root / "global.toml", orch.builtin())

    def test_cli_set_accepts_exactly_one_action(self):
        env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1] / "src"))
        run = lambda *args: subprocess.run([sys.executable, "-m", "nexo", "orchestrate", "set", *args, "--json"],
                                           env=env, capture_output=True, text=True)
        self.assertEqual(run("--profile", "economy", "--primary", "x").returncode, 2)
        result = run("--primary", "claude-opus-5-5", "--primary-family", "anthropic", "--yes")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)["applied"])


if __name__ == "__main__":
    unittest.main()
