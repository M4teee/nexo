"""Discovery inbox, research records and research plans (`nexo discover`).

Deterministic tests only, with synthetic links: nothing here fetches a URL or runs a model. Whether an agent
researches well is outside what a unit test can show (see docs/discovery.md, "What is tested").
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest
import unittest.mock
from pathlib import Path

from nexo import discovery as d
from nexo.config import validate_vault_config
from nexo.errors import ConflictError, ValidationError
from nexo.vault import CONFIG_PATH, adopt_vault, config_bytes, initialize_vault, validate_vault

REPO = Path(__file__).resolve().parents[1]
SRC = str(REPO / "src")


class DiscoveryCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.env = {key: os.environ.get(key) for key in ("NEXO_CONFIG", "NEXO_ORCHESTRATION_CONFIG", "XDG_CONFIG_HOME")}
        os.environ["NEXO_CONFIG"] = str(self.tmp / "config.toml")
        os.environ["NEXO_ORCHESTRATION_CONFIG"] = str(self.tmp / "orchestration.toml")
        os.environ["XDG_CONFIG_HOME"] = str(self.tmp / "xdg")
        self.root = self.tmp / "vault"
        initialize_vault(self.root)
        d.init(self.root, yes=True)
        self.folder = self.root / d.DEFAULT_FOLDER
        self.inbox = self.folder / "Inbox.md"

    def tearDown(self):
        for key, value in self.env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self._tmp.cleanup()

    def paste(self, text):
        with self.inbox.open("a", encoding="utf-8") as stream:
            stream.write("\n" + text + "\n")

    def entries(self):
        return d.status(self.root)["entries"]


class ParsingTests(unittest.TestCase):
    def parse(self, text):
        return d.parse_inbox(text)

    def test_minimal_bare_url(self):
        result = self.parse("https://example.com/tool\n")
        self.assertEqual(len(result["entries"]), 1)
        entry = result["entries"][0]
        self.assertEqual((entry["kind"], entry["url"], entry["key"], entry["title"], entry["note"]),
                         ("link", "https://example.com/tool", "example.com/tool", "", ""))
        self.assertEqual(entry["id"], "example-com-tool")

    def test_rich_entries(self):
        text = ("## 2026-03-01\n\n"
                "- [A tool](https://example.com/a) - saw it in a newsletter\n"
                "- Title before https://example.com/b: why it matters\n"
                "  continues on the next line\n"
                "1. [ ] https://example.com/c\n"
                "- idea: a weekly digest of stale projects\n"
                "- plain list item without link\n")
        entries = self.parse(text)["entries"]
        self.assertEqual([e["kind"] for e in entries], ["link", "link", "link", "idea", "idea"])
        self.assertEqual((entries[0]["title"], entries[0]["note"]), ("A tool", "saw it in a newsletter"))
        self.assertEqual((entries[1]["title"], entries[1]["note"]), ("Title before", "why it matters continues on the next line"))
        self.assertEqual(entries[2]["url"], "https://example.com/c")
        self.assertEqual(entries[3]["title"], "a weekly digest of stale projects")
        self.assertTrue(all(e["captured"] == "2026-03-01" for e in entries))

    def test_prose_comments_fences_quotes_and_front_matter_are_not_entries(self):
        text = ("---\nsource: https://example.com/meta\n---\n# Inbox\n\nSome prose without links.\n"
                "<!-- https://example.com/hidden\n- also hidden -->\n"
                "```\nhttps://example.com/code\n```\n> https://example.com/quoted\n"
                "Visible <!-- inline https://example.com/x --> https://example.com/visible\n")
        entries = self.parse(text)["entries"]
        self.assertEqual([e["url"] for e in entries], ["https://example.com/visible"])

    def test_several_links_on_one_line_become_entries_unless_annotated(self):
        self.assertEqual(len(self.parse("https://example.com/a https://example.com/b\n")["entries"]), 2)
        entries = self.parse("- https://example.com/a compare with https://example.com/b\n")["entries"]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["related"], ["https://example.com/b"])
        self.assertEqual(entries[0]["note"], "compare with")

    def test_invalid_and_malformed_links(self):
        text = ("- htp://broken.example\n- https://\n- https://localhost:8080/x\n- http://192.168.1.4/admin\n"
                "- https://user:" + "secret@example.com/x\n"
                "- ftp://example.com/file\n- https://example.com:99999/\n")
        result = self.parse(text)
        self.assertEqual(result["entries"], [])
        reasons = [item["reason"] for item in result["invalid"]]
        self.assertEqual(len(reasons), 7)
        self.assertIn("unsupported scheme 'htp' (only http and https)", reasons)
        self.assertIn("private or local address", reasons)
        self.assertIn("host is not a public domain name", reasons)
        hidden = [item for item in result["invalid"] if item["reason"] == "contains credentials"][0]
        self.assertNotIn("secret", hidden["text"])

    def test_trailing_punctuation_and_www(self):
        entries = self.parse("Look at www.example.com/tool. And (https://example.org/x).\n")["entries"]
        self.assertEqual([e["url"] for e in entries], ["https://www.example.com/tool"])
        self.assertEqual(entries[0]["related"], ["https://example.org/x"])
        entries = self.parse("- backup_www.tar.gz next to https://example.com/a\n")["entries"]
        self.assertEqual([e["url"] for e in entries], ["https://example.com/a"])

    def test_credentials_stay_hidden_next_to_another_invalid_link(self):
        result = self.parse("- https://user:" + "TOPSECRET@example.com/a ftp://bad.example/b\n")
        self.assertEqual(len(result["invalid"]), 2)
        self.assertFalse(any("TOPSECRET" in item["text"] for item in result["invalid"]))

    def test_quoted_list_items_keep_their_commas(self):
        self.assertEqual(d._scalar('["a, b", "c, d", e]'), ["a, b", "c, d", "e"])

    def test_url_keys_collapse_equivalent_links(self):
        same = ["https://github.com/Example/Tool.git", "http://www.github.com/example/tool/", "https://github.com/example/tool#readme"]
        self.assertEqual({d.url_key(u) for u in same}, {"github.com/example/tool"})
        self.assertEqual(d.url_key("https://youtu.be/abc?si=x"), d.url_key("https://m.youtube.com/watch?v=abc&feature=share"))
        self.assertEqual(d.url_key("https://example.com/p?utm_source=a&b=2&a=1"), "example.com/p?a=1&b=2")
        self.assertNotEqual(d.url_key("https://example.com/Docs"), d.url_key("https://example.com/docs"))

    def test_ids_are_file_safe_and_bounded(self):
        long_id = d.make_id("example.com/" + "segment/" * 40)
        self.assertLessEqual(len(long_id), 80)
        self.assertRegex(long_id, r"^[a-z0-9-]+$")
        self.assertRegex(d.make_id("ñandú ☃"), r"^[a-z0-9-]+$")


class CaptureTests(DiscoveryCase):
    def test_init_plans_then_writes_and_is_idempotent(self):
        other = self.tmp / "other"
        initialize_vault(other)
        before = (other / CONFIG_PATH).read_bytes()
        planned = d.init(other)
        self.assertEqual(planned["status"], "planned")
        self.assertFalse((other / d.DEFAULT_FOLDER).exists())
        self.assertEqual((other / CONFIG_PATH).read_bytes(), before)
        d.init(other, yes=True)
        self.assertEqual(tomllib.loads((other / CONFIG_PATH).read_text())["discovery"], d.DEFAULT_FOLDER)
        self.assertEqual(d.init(other, yes=True)["status"], "already_set_up")
        with self.assertRaises(ConflictError):
            d.init(other, folder="Elsewhere", yes=True)

    def test_init_keeps_existing_user_files(self):
        other = self.tmp / "own"
        initialize_vault(other)
        (other / "Leads").mkdir()
        (other / "Leads" / "Inbox.md").write_text("my own inbox\nhttps://example.com/kept\n", encoding="utf-8")
        result = d.init(other, folder="Leads", yes=True)
        self.assertIn("Leads/Inbox.md", result["keep"])
        self.assertEqual((other / "Leads" / "Inbox.md").read_text(), "my own inbox\nhttps://example.com/kept\n")
        self.assertEqual([e["url"] for e in d.status(other)["entries"]], ["https://example.com/kept"])

    def test_custom_vault_needs_a_folder(self):
        custom = self.tmp / "custom"
        custom.mkdir()
        adopt_vault(custom)
        with self.assertRaises(ValidationError):
            d.init(custom, yes=True)
        d.init(custom, folder="inbox/leads", yes=True)
        self.assertTrue((custom / "inbox" / "leads" / "Inbox.md").is_file())
        self.assertEqual(validate_vault(custom)["config"]["layout"], "custom")

    def test_commands_need_setup(self):
        other = self.tmp / "plain"
        initialize_vault(other)
        with self.assertRaises(ValidationError):
            d.status(other)
        with self.assertRaises(ValidationError):
            d.add("https://example.com/x", vault=other)

    def test_add_appends_under_a_date_heading_and_preserves_content(self):
        before = self.inbox.read_text()
        d.add("https://example.com/one", vault=self.root, today="2026-04-01")
        d.add("https://example.com/two", title="Two", note="for the projects workflow", vault=self.root, today="2026-04-01")
        d.add("a digest of stale notes", vault=self.root, today="2026-04-02")
        text = self.inbox.read_text()
        self.assertTrue(text.startswith(before))
        self.assertEqual(text[len(before):], "\n## 2026-04-01\n\n- https://example.com/one\n"
                                             "- [Two](https://example.com/two) - for the projects workflow\n"
                                             "\n## 2026-04-02\n\n- idea: a digest of stale notes\n")
        entries = self.entries()
        self.assertEqual([e["captured"] for e in entries], ["2026-04-01", "2026-04-01", "2026-04-02"])
        self.assertEqual(entries[1]["title"], "Two")

    def test_add_reports_duplicates_instead_of_adding(self):
        d.add("https://example.com/tool?utm_source=feed", vault=self.root)
        size = self.inbox.stat().st_size
        again = d.add("https://www.example.com/tool/", vault=self.root)
        self.assertFalse(again["added"])
        self.assertEqual(again["duplicate_of"]["id"], "example-com-tool")
        self.assertEqual(self.inbox.stat().st_size, size)

    def test_add_rejects_unusable_links_and_multiline_text(self):
        for bad in ("htp://example.com", "https://localhost/x"):
            with self.assertRaises(ValidationError):
                d.add(bad, vault=self.root)
        with self.assertRaises(ValidationError):
            d.add("https://example.com/x", note="two\nlines", vault=self.root)

    def test_duplicates_in_the_inbox_are_flagged_once(self):
        self.paste("https://github.com/Example/Tool\nhttps://github.com/example/tool.git\nhttps://example.com/other")
        result = d.status(self.root)
        dupes = [e for e in result["entries"] if e["duplicate_of"]]
        self.assertEqual(len(dupes), 1)
        self.assertEqual(result["counts"]["pending"], 2)


class RecordTests(DiscoveryCase):
    def setUp(self):
        super().setUp()
        self.paste("## 2026-05-02\n\n- [Example tool](https://github.com/example/tool) - might replace my notes script")

    def test_record_from_inbox_entry_has_every_research_section(self):
        made = d.record("github-com-example-tool", vault=self.root, resource="repository", today="2026-05-10")
        text = (self.root / made["path"]).read_text()
        props, _ = d.front_matter(text)
        self.assertEqual(props["status"], "researching")
        self.assertEqual(props["url"], "https://github.com/example/tool")
        self.assertEqual((props["captured"], props["researched"], props["origin"]), ("2026-05-02", "2026-05-10", "inbox"))
        self.assertIn("might replace my notes script", text)
        for heading, _ in d.RECORD_SECTIONS:
            self.assertIn("## " + heading, text)
        self.assertIn("## History", text)
        entry = self.entries()[0]
        self.assertEqual((entry["state"], entry["record"]), ("researching", made["path"]))

    def test_existing_record_is_detected_and_never_overwritten(self):
        made = d.record("https://github.com/example/tool", vault=self.root)
        path = self.root / made["path"]
        path.write_text(path.read_text() + "\nUser text.\n")
        with self.assertRaises(ConflictError):
            d.record("https://github.com/Example/Tool.git", vault=self.root)
        self.assertTrue(path.read_text().endswith("User text.\n"))
        self.assertFalse(d.add("https://github.com/example/tool/", vault=self.root)["added"])

    def test_agent_discoveries_and_ideas_get_records_with_their_origin(self):
        found = d.record("https://example.org/new-approach", vault=self.root, origin="agent", title="New approach")
        idea = d.record("idea: a calendar view of deadlines", vault=self.root)
        status = d.status(self.root)
        records = {r["id"]: r for r in status["records"]}
        self.assertEqual(records[found["id"]]["origin"], "agent")
        self.assertFalse(records[found["id"]]["in_inbox"])
        self.assertEqual(records[idea["id"]]["resource"], "idea")
        self.assertTrue(d.lookup("https://www.example.org/new-approach/", vault=self.root)["known"])
        self.assertFalse(d.lookup("https://example.org/unseen", vault=self.root)["known"])

    def test_user_notes_in_the_records_folder_are_ignored(self):
        (self.folder / "Records" / "my-notes.md").write_text("# Just notes\n")
        self.assertEqual(d.status(self.root)["records"], [])

    def test_invalid_record_inputs(self):
        with self.assertRaises(ValidationError):
            d.record("github-com-example-tool", vault=self.root, resource="spaceship")
        with self.assertRaises(ValidationError):
            d.record("ftp://example.com/x", vault=self.root)


class TransitionTests(DiscoveryCase):
    def setUp(self):
        super().setUp()
        self.paste("https://example.com/tool")
        self.path = self.root / d.record("example-com-tool", vault=self.root)["path"]

    def mark(self, state, **kwargs):
        kwargs.setdefault("reason", "because")
        return d.mark("example-com-tool", state, vault=self.root, today="2026-06-01", **kwargs)

    def props(self):
        return d.front_matter(self.path.read_text())[0]

    def test_transition_table_is_closed_and_consistent(self):
        for state, targets in d.TRANSITIONS.items():
            self.assertIn(state, d.STATES)
            self.assertTrue(set(targets) <= set(d.STATES))
            self.assertNotIn(state, targets)
        self.assertEqual(d.TRANSITIONS["implemented"], ())
        self.assertEqual(d.TRANSITIONS["rejected"], ("researching",))

    def test_evaluation_needs_recommendation_confidence_and_reason(self):
        with self.assertRaises(ValidationError):
            self.mark("evaluated")
        with self.assertRaises(ValidationError):
            self.mark("evaluated", recommendation="adopt")
        with self.assertRaises(ValidationError):
            self.mark("evaluated", recommendation="adopt", confidence="high", reason="  ")
        with self.assertRaises(ValidationError):
            self.mark("evaluated", recommendation="install-everything", confidence="high")
        self.mark("evaluated", recommendation="adopt-subset", confidence="medium")
        props = self.props()
        self.assertEqual((props["status"], props["recommendation"], props["confidence"]), ("evaluated", "adopt-subset", "medium"))

    def test_accept_then_implement_records_history_and_keeps_user_edits(self):
        self.path.write_text(self.path.read_text().replace("## Benefits\n", "## Benefits\n\nMy own analysis.\n"))
        self.mark("evaluated", recommendation="adopt", confidence="high")
        accepted = self.mark("accepted", reason="user accepted; integrate into the projects workflow")
        self.assertTrue(accepted["decision"])
        self.mark("implemented", reason="shipped as a skill")
        text = self.path.read_text()
        self.assertIn("My own analysis.", text)
        history = d._section(text, 0, "History").splitlines()
        self.assertEqual(len(history), 4)
        self.assertEqual(history[2], "- 2026-06-01 · evaluated → accepted · user accepted; integrate into the projects workflow")
        self.assertEqual(self.props()["decided"], "2026-06-01")
        with self.assertRaises(ValidationError):
            self.mark("researching")

    def test_rejection_and_reconsideration_keep_the_earlier_reasoning(self):
        self.mark("evaluated", recommendation="not-worth-it", confidence="medium", reason="needs a hosted service")
        self.mark("rejected", reason="user: no hosted services")
        with self.assertRaises(ValidationError):
            self.mark("accepted")
        reopened = self.mark("researching", reason="version 2 runs locally")
        self.assertTrue(reopened["reconsidered"])
        props = self.props()
        self.assertEqual((props["status"], props["recommendation"], props["confidence"]), ("researching", "", ""))
        history = d._section(self.path.read_text(), 0, "History")
        self.assertIn("needs a hosted service", history)
        self.assertIn("user: no hosted services", history)
        self.assertIn("rejected → researching · version 2 runs locally", history)
        with self.assertRaises(ValidationError):
            self.mark("evaluated", reason="old recommendation is not reused")

    def test_deferred_candidates_stay_out_of_the_plan_and_can_be_decided_later(self):
        self.mark("deferred", reason="blocked until the API is stable")
        plan = d.plan(self.root, runtimes=[])
        self.assertEqual(plan["candidates"], [])
        self.mark("accepted", reason="API is stable now")
        self.assertEqual(self.props()["status"], "accepted")

    def test_mark_by_link_and_unknown_records(self):
        self.mark("evaluated", recommendation="use-externally", confidence="low")
        d.mark("https://www.example.com/tool/", "deferred", "later", vault=self.root)
        self.assertEqual(self.props()["status"], "deferred")
        with self.assertRaises(ValidationError):
            d.mark("nothing-here", "evaluated", "x", vault=self.root)

    def test_unknown_status_is_reported_not_rewritten(self):
        self.path.write_text(self.path.read_text().replace("status: researching", "status: maybe"))
        result = d.status(self.root)
        self.assertFalse(result["ok"])
        self.assertEqual(result["problems"][0]["problem"], "unknown status 'maybe'")
        with self.assertRaises(ValidationError):
            self.mark("evaluated", recommendation="adopt", confidence="low")


class SettingsAndPlanTests(DiscoveryCase):
    def write_settings(self, props, body="## Criteria\n\n- Keep data local.\n"):
        (self.folder / "Settings.md").write_text("---\n" + props + "---\n# Settings\n\n" + body, encoding="utf-8")

    def test_default_settings_and_obsidian_block_lists(self):
        settings = d.status(self.root)["settings"]
        self.assertFalse(settings["proactive"])
        self.assertEqual((settings["max_candidates"], settings["depth"]), (5, "standard"))
        self.write_settings("proactive: true\ninterests:\n  - project setup\n  - backups\nsources: [example.org, \"docs.example.com\"]\n"
                            "max_candidates: 2\ndepth: deep\n")
        settings = d.status(self.root)["settings"]
        self.assertTrue(settings["proactive"])
        self.assertEqual(settings["interests"], ["project setup", "backups"])
        self.assertEqual(settings["sources"], ["example.org", "docs.example.com"])
        self.assertEqual(settings["criteria"], "- Keep data local.")
        plan = d.plan(self.root, runtimes=[])
        self.assertEqual(plan["proactive"]["enabled"], True)
        self.assertEqual(plan["proactive"]["interests"], ["project setup", "backups"])

    def test_invalid_settings_fall_back_to_defaults_and_are_reported(self):
        self.write_settings("proactive: sometimes\nmax_candidates: 500\ndepth: extreme\n")
        result = d.status(self.root)
        self.assertFalse(result["ok"])
        self.assertEqual(len(result["settings"]["errors"]), 3)
        self.assertEqual((result["settings"]["proactive"], result["settings"]["max_candidates"]), (False, 5))
        env = dict(os.environ, PYTHONPATH=SRC, PYTHONDONTWRITEBYTECODE="1")
        for extra in ([], ["--json"]):  # same exit code with and without --json
            run = subprocess.run([sys.executable, "-m", "nexo", "discover", "status", "--vault", str(self.root), *extra],
                                 env=env, capture_output=True, text=True)
            self.assertEqual(run.returncode, 1, run.stderr)

    def test_plan_limits_candidates_resumes_research_first_and_one_candidate_per_task(self):
        self.write_settings("max_candidates: 2\ndepth: quick\n")
        self.paste("https://example.com/a\nhttps://example.com/b\nhttps://example.com/c\nhttps://example.com/a/")
        d.record("example-com-c", vault=self.root)
        plan = d.plan(self.root, runtimes=[])
        self.assertEqual([c["id"] for c in plan["candidates"]], ["example-com-c", "example-com-a"])
        self.assertEqual(plan["remaining"], 1)
        self.assertEqual([t["task"] for t in plan["candidates"][0]["tasks"]], ["screen", "recommend"])
        self.assertNotIn("entries", json.dumps(plan["candidates"]))
        self.assertTrue(any("never the whole inbox" in rule for rule in plan["rules"]))

    def test_code_candidates_get_a_read_only_risk_review(self):
        self.paste("https://github.com/example/tool\nhttps://example.com/article")
        plan = d.plan(self.root, runtimes=[])
        tasks = {c["hint"]: [t["task"] for t in c["tasks"]] for c in plan["candidates"]}
        self.assertEqual(tasks["code"], ["screen", "alternatives", "risk-review", "recommend"])
        self.assertEqual(tasks["web"], ["screen", "alternatives", "recommend"])

    def orchestration(self, profile):
        (self.tmp / "orchestration.toml").write_text(
            'profile = "{}"\n\n[workers.cheap]\nruntime = "manual"\ntier = "free"\n\n'
            '[workers.solid]\nruntime = "manual"\ntier = "strong"\n'.format(profile), encoding="utf-8")
        self.paste("https://github.com/example/tool")
        manual = [{"id": "manual", "name": "Manual", "available": True}]
        return {t["task"]: t for t in d.plan(self.root, runtimes=manual)["candidates"][0]["tasks"]}

    def test_plan_routes_through_the_orchestration_profile(self):
        economy = self.orchestration("economy")
        self.assertEqual(economy["screen"]["decision"], "delegate")
        self.assertEqual(economy["screen"]["worker"]["name"], "cheap")
        self.assertEqual(economy["alternatives"]["decision"], "delegate")
        self.assertEqual(economy["recommend"]["decision"], "primary")

    def test_balanced_and_quality_profiles(self):
        balanced = self.orchestration("balanced")
        self.assertEqual(balanced["screen"]["decision"], "delegate")
        self.assertEqual(balanced["alternatives"]["decision"], "primary")  # small tasks stay with the primary
        self.assertEqual(balanced["recommend"]["decision"], "primary")
        (self.tmp / "orchestration.toml").write_text(
            'profile = "quality"\n\n[workers.solid]\nruntime = "manual"\ntier = "strong"\n', encoding="utf-8")
        quality = {t["task"]: t for t in d.plan(self.root, runtimes=[{"id": "manual", "name": "Manual", "available": True}])
                   ["candidates"][0]["tasks"]}
        self.assertEqual(quality["screen"]["worker"]["name"], "solid")
        self.assertEqual(quality["recommend"]["verification"], "thorough")

    def test_plan_without_workers_keeps_everything_with_the_primary(self):
        self.paste("https://example.com/a")
        tasks = d.plan(self.root, runtimes=[])["candidates"][0]["tasks"]
        self.assertTrue(all(t["decision"] == "primary" for t in tasks))


class ReviewRegressionTests(DiscoveryCase):
    """Cases found by the independent review of the first version."""

    def test_captured_ideas_read_back_as_written(self):
        first = d.add("a weekly digest", note="for stale projects", vault=self.root)
        self.assertTrue(first["added"])
        self.assertFalse(d.add("a weekly digest", note="for stale projects", vault=self.root)["added"])
        self.assertEqual([e["key"] for e in self.entries() if e["kind"] == "idea"], [first["key"]])
        for text, note in (("idea:   ", None), ("my idea", "see https://example.com/x"), ("my idea", "ftp://bad.example/b")):
            with self.assertRaises(ValidationError):
                d.add(text, note=note, vault=self.root)

    def test_record_for_an_inbox_idea_named_by_its_text_keeps_its_origin(self):
        d.add("offline search", vault=self.root)
        created = d.record("offline search", vault=self.root)
        self.assertEqual(created["origin"], "inbox")

    def test_init_keeps_the_version_of_a_vault_not_yet_updated(self):
        other = self.tmp / "old"
        initialize_vault(other)
        current = validate_vault(other)["config"]["product_version"]
        for relative in (CONFIG_PATH, ".nexo/manifest.json"):
            path = other / relative
            path.write_text(path.read_text(encoding="utf-8").replace(current, "0.0.9"), encoding="utf-8")
        d.init(other, yes=True)
        config = validate_vault(other)["config"]
        self.assertEqual((config["product_version"], config["discovery"]), ("0.0.9", d.DEFAULT_FOLDER))

    def test_colliding_ids_get_distinct_records(self):
        self.paste("https://github.com/foo/bar\nhttps://github.com/foo-bar\n- C++\n- C")
        entries = self.entries()
        self.assertEqual(len({e["id"] for e in entries}), 4)
        first = d.record(entries[0]["id"], vault=self.root)
        second = d.record("https://github.com/foo-bar", vault=self.root)
        self.assertNotEqual(first["path"], second["path"])
        states = {e["url"]: (e["state"], e["record"]) for e in self.entries() if e["url"]}
        self.assertEqual(states["https://github.com/foo/bar"], ("researching", first["path"]))
        self.assertEqual(states["https://github.com/foo-bar"], ("researching", second["path"]))
        d.mark(second["id"], "deferred", "later", vault=self.root)
        self.assertEqual(d.front_matter((self.root / first["path"]).read_text())[0]["status"], "researching")

    def test_add_never_reencodes_existing_bytes_and_refuses_invalid_utf8_rewrites(self):
        raw = self.inbox.read_bytes() + "\n- caf\u00e9 https://example.com/cafe\n".encode("utf-8")
        self.inbox.write_bytes(raw)
        d.add("https://example.com/new", vault=self.root, today="2026-01-01")
        self.assertTrue(self.inbox.read_bytes().startswith(raw))
        broken = self.inbox.read_bytes() + b"\n- latin1 \xe9\n"
        self.inbox.write_bytes(broken)
        with self.assertRaises(ValidationError):
            d.add("https://example.com/other", vault=self.root)
        self.assertEqual(self.inbox.read_bytes(), broken)

    def test_add_refuses_comment_markers_and_unclosed_blocks(self):
        for kwargs in ({"text": "foo <!-- bar"}, {"text": "https://example.com/x", "note": "a --> b"}):
            with self.assertRaises(ValidationError):
                d.add(vault=self.root, **kwargs)
        self.paste("<!-- forgotten comment")
        before = self.inbox.read_bytes()
        with self.assertRaises(ValidationError):
            d.add("https://example.com/after", vault=self.root)
        self.assertEqual(self.inbox.read_bytes(), before)

    def test_links_with_parentheses_round_trip(self):
        url = "https://en.wikipedia.org/wiki/Foo_(bar)"
        d.add(url, title="W", note="note", vault=self.root)
        entry = self.entries()[0]
        self.assertEqual((entry["url"], entry["title"], entry["note"]), (url, "W", "note"))
        self.assertFalse(d.add(url, vault=self.root)["added"])
        parsed = d.parse_inbox("- [W](https://example.com/a_(b)) - n\n")["entries"][0]
        self.assertEqual((parsed["url"], parsed["note"]), ("https://example.com/a_(b)", "n"))

    def test_disguised_private_hosts_are_refused_and_real_domains_accepted(self):
        for url in ("http://127.1/", "http://0x7f.0.0.1/", "http://169.254.169.254./latest", "http://10.0.0.1./",
                    "http://metadata.google.internal/", "http://printer.local/", "http://localhost./"):
            self.assertIsNotNone(d.check_url(url)[1], url)
        for url in ("https://example.de/x", "https://example.be", "https://cafe.fr", "https://x.ac", "https://1password.com"):
            self.assertIsNone(d.check_url(url)[1], url)

    def test_lookup_and_record_accept_prefixed_ideas_and_text_around_links(self):
        d.add("idea: weekly digest", vault=self.root)
        self.assertTrue(d.lookup("idea: weekly digest", vault=self.root)["known"])
        self.assertTrue(d.lookup("Weekly digest", vault=self.root)["known"])
        d.add("https://example.com/tool", vault=self.root)
        self.assertTrue(d.lookup("see https://example.com/tool", vault=self.root)["known"])
        made = d.record("look at https://example.com/tool please", vault=self.root)
        self.assertEqual(made["url"], "https://example.com/tool")

    def test_valid_links_after_an_invalid_one_are_kept(self):
        result = d.parse_inbox("- see ftp://example.com/x and https://example.com/ok\n")
        self.assertEqual([e["url"] for e in result["entries"]], ["https://example.com/ok"])
        self.assertEqual(len(result["invalid"]), 1)

    def test_text_status_says_empty(self):
        self.assertIn("  empty", d.render_status(d.status(self.root)))

    def test_mark_refuses_a_record_changed_after_the_check(self):
        self.paste("https://example.com/race")
        made = d.record("example-com-race", vault=self.root)
        path = self.root / made["path"]
        real_status = d.status

        def stale_status(*args, **kwargs):
            result = real_status(*args, **kwargs)
            path.write_text(path.read_text().replace("status: researching", "status: rejected"))
            return result

        with unittest.mock.patch.object(d, "status", stale_status), self.assertRaises(ConflictError):
            d.mark(made["id"], "accepted", "x", vault=self.root)
        self.assertNotIn("researching → accepted", path.read_text())


class SafetyTests(unittest.TestCase):
    def test_discovery_module_never_fetches_or_executes(self):
        source = (REPO / "src" / "nexo" / "discovery.py").read_text()
        for forbidden in ("subprocess", "urlopen", "urllib.request", "http.client", "socket", "importlib", "exec(", "eval(", "os.system"):
            self.assertNotIn(forbidden, source)

    def test_config_key_is_validated_and_preserved(self):
        base = {"schema_version": 1, "product_version": "0.1.0"}
        for bad in ("../outside", "/abs", ".nexo", "a/.hidden", 3):
            with self.assertRaises(ValidationError):
                validate_vault_config(dict(base, discovery=bad))
        for config in (dict(base, discovery="60-Discovery"), dict(base, layout="custom", extension="x.py", discovery="a b/c")):
            parsed = tomllib.loads(config_bytes(config).decode())
            self.assertEqual(parsed["discovery"], config["discovery"])
            self.assertEqual(parsed.get("layout"), config.get("layout"))


class CliTests(DiscoveryCase):
    def nexo(self, *args):
        env = dict(os.environ, PYTHONPATH=SRC, PYTHONDONTWRITEBYTECODE="1")
        result = subprocess.run([sys.executable, "-m", "nexo", "discover", *map(str, args), "--vault", str(self.root), "--json"],
                                env=env, capture_output=True, text=True)
        return result.returncode, json.loads(result.stdout)

    def test_cli_round_trip_and_exit_codes(self):
        self.assertEqual(self.nexo("add", "https://example.com/tool", "--note", "for later")[0], 0)
        code, status = self.nexo("status")
        self.assertEqual((code, status["counts"]["pending"]), (0, 1))
        code, made = self.nexo("record", "example-com-tool", "--resource", "tool")
        self.assertEqual(code, 0)
        self.assertEqual(self.nexo("record", "example-com-tool")[0], 3)
        self.assertEqual(self.nexo("mark", "example-com-tool", "evaluated", "--reason", "x")[0], 2)
        code, marked = self.nexo("mark", "example-com-tool", "evaluated", "--reason", "x", "--recommendation", "adopt",
                                 "--confidence", "low")
        self.assertEqual((code, marked["to"]), (0, "evaluated"))
        code, plan = self.nexo("plan")
        self.assertEqual((code, plan["awaiting_decision"][0]["id"]), (0, "example-com-tool"))
        code, found = self.nexo("lookup", "https://www.example.com/tool/")
        self.assertTrue(found["known"])

    def test_configured_vault_is_the_default(self):
        Path(os.environ["NEXO_CONFIG"]).write_text('vault = {}\n'.format(json.dumps(str(self.root))), encoding="utf-8")
        env = dict(os.environ, PYTHONPATH=SRC, PYTHONDONTWRITEBYTECODE="1")
        result = subprocess.run([sys.executable, "-m", "nexo", "discover", "add", "https://example.com/x"], env=env,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("https://example.com/x", self.inbox.read_text())


@unittest.skipUnless((REPO / "docs").is_dir(), "the documentation is not shipped in the sdist")
class DocumentationTests(unittest.TestCase):
    def test_docs_name_every_command_state_and_recommendation(self):
        guide = (REPO / "docs" / "discovery.md").read_text(encoding="utf-8")
        reference = (REPO / "docs" / "reference" / "cli.md").read_text(encoding="utf-8")
        skill = (REPO / "src" / "nexo" / "data" / "skills" / "nexo-discover" / "SKILL.md").read_text(encoding="utf-8")
        for action in ("init", "add", "status", "lookup", "record", "mark", "plan"):
            self.assertIn("nexo discover " + action, guide)
            self.assertIn("nexo discover " + action, reference)
        for name in d.STATES + d.RECOMMENDATIONS:
            self.assertRegex(guide, r"`{}`".format(re.escape(name)))
        for name in d.RECOMMENDATIONS:
            self.assertIn(name, skill + (REPO / "src" / "nexo" / "data" / "skills" / "nexo-discover" / "references"
                                         / "research-method.md").read_text(encoding="utf-8"))
        self.assertIn(d.DEFAULT_FOLDER, guide)


if __name__ == "__main__":
    unittest.main()
