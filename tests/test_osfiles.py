"""What is different on Windows. The rules that can be simulated run on every system; the ones of the real file system of
Windows (locks, junctions, long paths, files in use, pinned folders) only run there."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from nexo import cli, contracts, orchestration, osfiles, work, work_plan
from nexo.errors import RecoveryError, ValidationError
from nexo.paths import checked_target
from nexo.transaction import apply_transaction, quoted, recover_unfinished, rollback_committed, vault_lock

NATIVE = unittest.skipUnless(os.name == "nt", "needs the file system of Windows")
SRC = str(Path(__file__).resolve().parents[1] / "src")


class FolderCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name).resolve()

    def file(self, name, data=b"x"):
        path = self.dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path


class SimulatedTests(FolderCase):
    """The decisions that Nexo takes on Windows, on any system."""

    def setUp(self):
        super().setUp()
        for module in (osfiles, cli, contracts):
            if hasattr(module, "WINDOWS"):
                patcher = mock.patch.object(module, "WINDOWS", True)
                patcher.start()
                self.addCleanup(patcher.stop)

    def failing(self, winerror, times):
        left = [times]

        def action(*args):
            if left[0]:
                left[0] -= 1
                error = PermissionError(13, "in use")
                error.winerror = winerror
                raise error
            return "done"
        return action

    def test_a_file_in_use_for_a_moment_is_waited_for(self):
        with mock.patch.object(osfiles.time, "sleep") as sleep, mock.patch.object(osfiles, "_WAITS", (0.1, 0.2, 0.4, 0.8)):
            self.assertEqual(osfiles._patiently(self.failing(32, 3)), "done")
            self.assertEqual(sleep.call_count, 3)
            with self.assertRaises(PermissionError):
                osfiles._patiently(self.failing(32, 100))
            sleep.reset_mock()
            with self.assertRaises(PermissionError):
                osfiles._patiently(self.failing(1, 1))
            sleep.assert_not_called()

    def test_permissions_are_the_ones_that_the_disk_holds(self):
        self.assertEqual([osfiles.as_stored(mode) for mode in (None, 0o600, 0o644, 0o755, 0o444, 0o400)],
                         [None, 0o666, 0o666, 0o666, 0o444, 0o444])

    def test_a_disk_that_changes_the_identity_of_a_moved_file_is_refused(self):
        def as_fat(source, target):
            Path(target).write_bytes(Path(source).read_bytes())
            self.file("something else")  # so that the number of the old file is not given to the new one
            Path(source).unlink()
        with mock.patch.object(osfiles, "rename_new", side_effect=as_fat), self.assertRaisesRegex(ValidationError, "identity of a file"):
            osfiles.require_undo_support(self.dir)
        self.assertFalse((self.dir / "probe").exists())

    def test_a_read_only_file_is_replaced_and_deleted(self):
        old, new = self.file("old", b"old"), self.file("new", b"new")
        old.chmod(0o444)
        osfiles.replace(new, old)
        self.assertEqual(old.read_bytes(), b"new")
        old.chmod(0o444)
        osfiles.remove(old)
        self.assertFalse(old.exists())

    def test_a_read_only_file_that_cannot_be_changed_stays_read_only(self):
        old, new = self.file("old", b"old"), self.file("new", b"new")
        old.chmod(0o444)
        for action, args, name in ((osfiles.replace, (new, old), "replace"), (osfiles.remove, (old,), "unlink")):
            with self.subTest(action=name), mock.patch.object(osfiles.os, name, side_effect=PermissionError(13, "in use")), \
                    self.assertRaises(PermissionError):
                action(*args)
            self.assertFalse(old.stat().st_mode & 0o200)
        old.chmod(0o644)

    def test_deleting_a_link_does_not_change_what_it_leads_to(self):
        self.file("skill/SKILL.md")
        (self.dir / "skill").chmod(0o555)
        osfiles.link_folder(self.dir / "skill", self.dir / "link") if os.name == "nt" else os.symlink(self.dir / "skill", self.dir / "link")
        osfiles.remove(self.dir / "link")
        self.assertFalse(os.path.lexists(self.dir / "link"))
        self.assertEqual((self.dir / "skill").stat().st_mode & 0o200, 0)
        (self.dir / "skill").chmod(0o755)

    def test_a_probe_that_fails_half_way_leaves_nothing(self):
        def moved_and_failed(source, target):
            os.rename(source, target)
            raise OSError(5, "the disk failed")
        with mock.patch.object(osfiles, "rename_new", side_effect=moved_and_failed), self.assertRaises(OSError):
            osfiles.require_undo_support(self.dir)
        self.assertEqual(list(self.dir.iterdir()), [])

    def test_a_home_path_is_expanded_before_it_becomes_a_long_one(self):
        with mock.patch.dict(os.environ, HOME=str(self.dir), USERPROFILE=str(self.dir)):
            self.assertEqual(osfiles.shown(osfiles.long_path("~/vault")), str(self.dir / "vault"))

    def test_commands_that_messages_suggest_are_quoted_for_powershell_and_cmd(self):
        self.assertEqual(quoted(r"C:\People\Ana\Nexo"), r"C:\People\Ana\Nexo")
        self.assertEqual(quoted(r"C:\People\Ana María\Nexo"), r'"C:\People\Ana María\Nexo"')

    def test_messages_do_not_show_the_prefix_of_long_paths(self):
        self.assertEqual(cli._plain(r"cannot open \\?\C:\a\b and \\?\UNC\server\share\c"), r"cannot open C:\a\b and \\server\share\c")
        self.assertEqual(cli._plain(OSError(2, "No such file", r"\\?\C:\a")), r"[Errno 2] No such file: 'C:\\a'")
        self.assertEqual(osfiles.shown(r"\\?\UNC\server\share"), r"\\server\share")

    def test_links_of_a_checkout_are_judged_with_the_paths_of_windows(self):
        for target in (r"..\..\outside", r"C:\People", "C:/People", r"\Windows", r"\\server\share", "/etc", r"..\.git\hooks"):
            with self.subTest(target=target):
                self.assertTrue(contracts._link_escapes("src/link", {"src/link": target}))
        self.assertFalse(contracts._link_escapes("src/link", {"src/link": r"..\docs\a.md"}))


class EverywhereTests(FolderCase):
    def test_files_of_any_editor_are_read(self):
        for data in ("[1, \"ñ\"]".encode("utf-8"), "[1, \"ñ\"]".encode("utf-8-sig"), "[1, \"ñ\"]".encode("utf-16")):
            self.assertEqual(json.loads(cli._decoded(data)), [1, "ñ"])
        with self.assertRaisesRegex(ValidationError, "UTF-8"):
            cli._decoded(b"caf\xe9")

    def test_an_agent_file_keeps_its_line_ends(self):
        path = self.file("CLAUDE.md", b"mine\r\nmore\r\n")
        text = orchestration._text_of(path)
        self.assertEqual(text, "mine\nmore\n")
        orchestration._write_text(path, text + "nexo\n", text)
        self.assertEqual(path.read_bytes(), b"mine\r\nmore\r\nnexo\r\n")
        mixed = self.file("AGENTS.md", b"mine\nmore\r\n")
        text = orchestration._text_of(mixed)
        orchestration._write_text(mixed, text + "nexo\n", text)
        self.assertTrue(mixed.read_bytes().endswith(b"nexo\n"))

    def test_a_new_name_is_never_a_replacement(self):
        source, taken = self.file("source", b"new"), self.file("taken", b"old")
        with self.assertRaises(FileExistsError):
            osfiles.rename_new(source, taken)
        self.assertEqual((source.read_bytes(), taken.read_bytes()), (b"new", b"old"))
        osfiles.rename_new(source, self.dir / "free")
        self.assertEqual(((self.dir / "free").read_bytes(), source.exists()), (b"new", False))
        (self.dir / "folder").mkdir()
        self.file("other/full")
        with self.assertRaises(FileExistsError):
            osfiles.rename_new(self.dir / "folder", self.dir / "other")

    def test_an_empty_input_is_not_a_terminal(self):
        code = "import sys\nfrom nexo import osfiles\nprint(osfiles.is_terminal(sys.stdin))"
        done = subprocess.run([sys.executable, "-c", code], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              env=dict(os.environ, PYTHONPATH=SRC))
        self.assertEqual(done.stdout.strip(), "False", done.stderr)

    def test_a_linked_folder_leads_to_its_target_and_goes_away_alone(self):
        self.file("skill/SKILL.md")
        link = self.dir / "link"
        osfiles.link_folder(self.dir / "skill", link)
        self.assertTrue(osfiles.is_link(link) and (link / "SKILL.md").is_file())
        self.assertFalse(osfiles.is_link(self.dir / "skill") or osfiles.is_link(self.dir / "missing"))
        osfiles.remove(link)
        self.assertTrue((self.dir / "skill" / "SKILL.md").is_file())

    def test_a_script_of_cmd_never_gets_characters_that_cmd_obeys(self):
        script = str(self.file("Program Files (x86)/npm.cmd"))
        with mock.patch.dict(os.environ, PATH=os.path.dirname(script)):
            self.assertEqual(work._windows_command(["npm", "test", "--", "a b"]), [script, "test", "--", "a b"])
            for bad in ("a&calc", "%PATH%", 'a"b', "a|b", "a>b", "a^b", "a\nb", "x)"):
                with self.subTest(bad=bad), self.assertRaisesRegex(OSError, "special characters"):
                    work._windows_command(["npm", "run", bad])
            with self.assertRaises(FileNotFoundError):
                work._windows_command(["nothing"])

    def test_a_program_comes_from_path_and_not_from_the_current_folder(self):
        planted, real, own = self.file("here/tool.exe"), self.file("bin/tool.exe"), self.file("repo/scripts/check.cmd")
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(planted.parent)
        with mock.patch.dict(os.environ, PATH=os.pathsep.join(("", str(real.parent)))):
            self.assertEqual(work._windows_command(["tool", "(a)"]), [str(real), "(a)"])
            self.assertEqual(work._windows_command(["scripts/check"], cwd=str(self.dir / "repo")), [str(own)])

    @unittest.skipIf(sys.version_info >= (3, 15) and os.name != "nt", "every Python already writes UTF-8")
    def test_output_to_another_program_is_utf8_whatever_the_system_says(self):
        """On Windows a pipe has the old encoding of the system, which here is the one that the environment asks for."""
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "LC_ALL", "PYTHONIOENCODING")}
        code = ("import sys\nfrom nexo import osfiles\nosfiles.WINDOWS = True\nosfiles.prepare_output()\n"
                "print('ñ → 中'); print(sys.stdin.read())")
        done = subprocess.run([sys.executable, "-c", code], input="ü".encode("utf-8"), capture_output=True,
                              env=dict(env, PYTHONPATH=SRC, PYTHONIOENCODING="cp1252"))
        self.assertEqual(done.stdout.decode("utf-8").split(), ["ñ", "→", "中", "ü"], done.stderr)


@NATIVE
class NativeTests(FolderCase):
    def test_a_command_keeps_the_paths_it_names(self):
        self.assertEqual(work_plan._words(r'py -m pytest tests\unit "C:\My code\x"'), ["py", "-m", "pytest", r"tests\unit", r"C:\My code\x"])

    def test_reserved_names_are_refused(self):
        for name in ("aux.md", "notes/CON", "a?.md", "a:b.md", "name.", "a\tb"):
            with self.subTest(name=name), self.assertRaises(ValidationError):
                checked_target(self.dir, name)

    def test_junctions_are_links(self):
        self.file("outside/secret.md")
        (self.dir / "vault").mkdir()
        osfiles.link_folder(self.dir / "outside", self.dir / "vault" / "notes")
        self.assertFalse((self.dir / "vault" / "notes").is_symlink(), "Python does not call it one")
        self.assertTrue(osfiles.is_link(self.dir / "vault" / "notes"))
        with self.assertRaises(ValidationError):
            checked_target(self.dir / "vault", "notes/secret.md")
        with self.assertRaises(RecoveryError), osfiles.open_folder(self.dir / "vault", ["notes"]):
            pass

    def test_a_pinned_folder_cannot_be_moved_or_replaced(self):
        self.file("vault/notes/a.md")
        with osfiles.open_folder(self.dir / "vault", ["notes"]) as folder:
            self.assertEqual(folder.read("a.md")[0], b"x")
            for path in (self.dir / "vault", self.dir / "vault" / "notes"):
                with self.assertRaises(PermissionError):
                    os.rename(path, self.dir / "moved")
            self.file("vault/notes/b.md")  # its files are not locked
            os.replace(self.dir / "vault/notes/b.md", self.dir / "vault/notes/a.md")
        os.rename(self.dir / "vault" / "notes", self.dir / "vault" / "moved")

    def test_a_file_open_in_another_program_is_waited_for_and_then_nothing_changes(self):
        note = self.file("note.md", b"before")
        code = "import sys, time\nf = open(sys.argv[1], 'rb')\nprint('open', flush=True)\ntime.sleep(float(sys.argv[2]))"
        for seconds, works in (("0.5", True), ("30", False)):
            holder = subprocess.Popen([sys.executable, "-c", code, str(note), seconds], stdout=subprocess.PIPE)
            try:
                self.assertEqual(holder.stdout.readline().strip(), b"open")
                if works:
                    apply_transaction(self.dir, {"note.md": b"after"}, "test")
                else:
                    with self.assertRaises(OSError):
                        apply_transaction(self.dir, {"note.md": b"again", "other.md": b"x"}, "test")
            finally:
                holder.kill()
                holder.communicate()
            with vault_lock(self.dir):
                recover_unfinished(self.dir)
            self.assertEqual(note.read_bytes(), b"after")
            self.assertFalse((self.dir / "other.md").exists())

    def test_a_note_with_a_long_path_changes_and_comes_back(self):
        name = "/".join(["a folder with a rather long name"] * 5) + "/note.md"
        self.assertGreater(len(str(self.dir / ".nexo/transactions" / ("0" * 32) / "backup" / name)), 260)
        apply_transaction(self.dir, {name: b"one"}, "test")
        change = apply_transaction(self.dir, {name: b"two"}, "test")
        rollback_committed(self.dir, change, allowed_operations=("test",))
        with open(osfiles.long_path(self.dir / name), "rb") as stream:
            self.assertEqual(stream.read(), b"one")

    def test_a_read_only_note_changes_and_stays_read_only(self):
        note = self.file("note.md", b"before")
        note.chmod(0o444)
        change = apply_transaction(self.dir, {"note.md": b"after"}, "test")
        self.assertEqual((note.read_bytes(), os.access(note, os.W_OK)), (b"after", False))
        rollback_committed(self.dir, change, allowed_operations=("test",))
        self.assertEqual((note.read_bytes(), os.access(note, os.W_OK)), (b"before", False))
        note.chmod(0o666)

    def test_the_lock_leaves_its_file_readable_by_backups(self):
        with vault_lock(self.dir, create=True):
            for path in (self.dir / ".nexo").rglob("*"):
                if path.is_file():
                    path.read_bytes()


if __name__ == "__main__":
    unittest.main()
