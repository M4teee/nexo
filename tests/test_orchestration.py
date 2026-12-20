import contextlib
import io
import json
import os
import shutil
import subprocess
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
        self.old = {k: os.environ.get(k) for k in ("NEXO_ORCHESTRATION_CONFIG", "XDG_CONFIG_HOME", "HOME")}
        os.environ["NEXO_ORCHESTRATION_CONFIG"] = str(self.root / "global.toml")
        os.environ["XDG_CONFIG_HOME"] = str(self.root / "xdg")
        os.environ["HOME"] = str(self.root / "home")

    def tearDown(self):
        for k, v in self.old.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v
        self.tmp.cleanup()

    def put(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def project(self):
        p = self.root / "project"; p.mkdir(); return p

    def worker(self, name="w", runtime="manual", tier="low", **kw):
        path = self.root / "global.toml"
        existing = path.read_text() if path.exists() else 'schema = 1\nprofile = "balanced"\n'
        table = f'\n[workers.{name}]\nruntime = "{runtime}"\ntier = "{tier}"\n'
        for k, v in kw.items(): table += f'{k} = {json.dumps(v)}\n'
        self.put(path, existing + table)

    def test_builtin_policy(self):
        b = orch.builtin()
        self.assertEqual(b["default_profile"], "balanced")
        self.assertEqual(set(b["profile"]), {"economy", "balanced", "quality"})
        self.assertFalse(any("model" in str(p).lower() for p in b["profile"].values()))

    def test_layering_and_worktree(self):
        self.put(self.root / "global.toml", 'schema=1\nprofile="economy"\n')
        p = self.project(); self.put(p / ".nexo/orchestration.toml", 'schema=1\nprofile="quality"\n')
        e = orch.effective(p); self.assertEqual(e["profile"], "quality"); self.assertIn("project", e["profile_source"])

    @unittest.skipUnless(shutil.which("git"), "git required")
    def test_main_checkout_config_from_worktree(self):
        mainroot = self.root / "repo"; mainroot.mkdir()
        subprocess.run(["git", "init", str(mainroot)], check=True, capture_output=True)
        (mainroot / "file").write_text("x")
        subprocess.run(["git", "-C", str(mainroot), "-c", "user.name=T", "-c", "user.email=t@t", "add", "file"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(mainroot), "-c", "user.name=T", "-c", "user.email=t@t", "commit", "-m", "init"], check=True, capture_output=True)
        wt = self.root / "linked"
        subprocess.run(["git", "-C", str(mainroot), "worktree", "add", "-b", "linked", str(wt)], check=True, capture_output=True)
        self.put(mainroot / ".nexo/orchestration.toml", 'profile="economy"\n')
        self.assertEqual(orch.effective(wt)["profile"], "economy")

    def test_profiles_and_validation(self):
        self.put(self.root / "global.toml", '[profiles.mine]\nbase="economy"\nmax_parallel=1\nprofile="mine"\n')
        # profile belongs at top level; custom profile remains visible.
        self.put(self.root / "global.toml", 'profile="mine"\n[profiles.mine]\nbase="economy"\nmax_parallel=1\n')
        e = orch.effective(); self.assertEqual(e["policy"]["max_parallel"], 1)
        self.assertIn("mine", [x["id"] for x in orch.profiles_report()["profiles"]])
        for text in ('[profiles.x]\nwat=1\n', '[profiles.x]\nbase="bogus"\n', '[profiles.x]\nverification={low="targeted"}\n'):
            self.put(self.root / "global.toml", text)
            with self.assertRaises(ValidationError): orch.effective()

    def test_worker_validation(self):
        for text in ('runtime="orca"\ntier="low"', 'runtime="manual"\ntier="low"\neffort="high"', 'runtime="nope"\ntier="low"', 'runtime="manual"\ntier="low"\nagent="bad name"'):
            self.put(self.root / "global.toml", '[workers.x]\n'+text+'\n')
            with self.assertRaises(ValidationError): orch.effective()

    def test_routes_and_no_false_automation(self):
        self.worker("free", tier="free")
        self.worker("strong", tier="strong")
        runtimes=[{"id":"manual","available":True,"name":"Manual"}]
        r=orch.route("explore", size="medium", runtimes=runtimes)
        self.assertEqual(r["decision"], "delegate"); self.assertFalse(r["writes"])
        for category,size in (("security","large"),("explore","trivial")):
            r=orch.route(category,size=size,runtimes=runtimes); self.assertNotEqual(r["decision"],"delegate"); self.assertEqual(r["automation"],"none"); self.assertIsNone(r["worker"])
        p=self.root/"global.toml"; self.put(p,'profile="economy"\n')
        r=orch.route("explore",size="large",runtimes=[]); self.assertEqual(r["decision"],"ask")
        self.put(p,'profile="balanced"\n')
        self.assertEqual(orch.route("explore",size="large",runtimes=[])["decision"],"primary")

    def test_writes_and_set_add(self):
        path=self.root/"global.toml"
        result=orch.set_profile("economy"); self.assertFalse(path.exists())
        orch.set_profile("economy",yes=True); orch.set_profile("economy",yes=True); orch.set_profile("economy",yes=True); before=path.read_text(); self.assertEqual(orch.set_profile("economy",yes=True)["action"],"unchanged")
        with self.assertRaises(ValidationError): orch.set_profile("missing")
        orch.add_worker("sample","manual","low",yes=True); valid=path.read_text(); tomllib.loads(valid)
        with self.assertRaises(ConflictError): orch.add_worker("sample","manual","low",yes=True)
        self.assertEqual(path.read_text(),valid); self.assertTrue(valid.startswith(before))

    def test_probe_fake_runner(self):
        with mock.patch.object(orch,"orca_command",return_value="orca"):
            calls=[]
            def runner(argv,timeout):
                calls.append(argv)
                return ({"agents":[{"id":"a"}]} if "installed" in argv else {"models":[{"id":"m"}]}),None
            entries=orch.detect_runtimes(True,["a"],runner=runner)
            o=next(x for x in entries if x["id"]=="orca"); self.assertEqual(o["models"]["a"],["m"])
            bad=orch.detect_runtimes(True,runner=lambda *_:(None,"broken")); self.assertEqual(next(x for x in bad if x["id"]=="orca")["probe_error"],"broken")

    def test_cli(self):
        out=io.StringIO()
        with contextlib.redirect_stdout(out): code=main(["orchestrate","route","explore","--json"])
        self.assertEqual(code,0); json.loads(out.getvalue())
        with contextlib.redirect_stderr(io.StringIO()): code=main(["orchestrate","set"])
        self.assertEqual(code,2)


if __name__ == "__main__": unittest.main()
