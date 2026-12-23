"""Behaviour of the degree, calendar and project pages: the real scripts, against the real API of a synthetic vault.

They run in JavaScriptCore (macOS) or Node.js with a small DOM (tests/fixtures/pages/dom.js), so nothing here checks how
the pages look."""

import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from datetime import date
from pathlib import Path

from nexo import academic_calendar, calendar_app, calendar_model, degree, degree_app, work, work_app, work_model
from nexo.errors import NexoError

REPO = Path(__file__).resolve().parents[1]
PAGES = REPO / "tests" / "fixtures" / "pages"
JSC = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc"
RUNNER = JSC if os.path.exists(JSC) else shutil.which("node")
NODE = """const fs = require("fs"); let rest = "";
globalThis.print = (s) => fs.writeSync(1, s + "\\n");
globalThis.readline = () => { const b = Buffer.alloc(65536); while (!rest.includes("\\n")) rest += b.toString("utf8", 0, fs.readSync(0, b));
  const i = rest.indexOf("\\n"), line = rest.slice(0, i); rest = rest.slice(i + 1); return line; };
"""
HOSTILE = '<img src=x onerror="alert(1)">'


def demo(name):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@unittest.skipUnless(RUNNER, "needs JavaScriptCore or Node.js")
class PageCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name).resolve()

    def run_page(self, app, vault, scenario, served=None):
        """Load the page, run the JavaScript ``scenario`` and return the requests it sent. With ``served`` (a token) the
        page runs as in a browser, over HTTP, instead of inside Obsidian."""
        script = self.dir / "page.js"
        parts = ["" if RUNNER == JSC else NODE, "const SERVED = {};".format(json.dumps(served)), (PAGES / "dom.js").read_text(encoding="utf-8"),
                 (PAGES / "run.js").read_text(encoding="utf-8"),
                 "(async () => { try {\n" + app.APP.page()["js"] + "\nawait settle();\ncheck(!$('#app').hidden, 'the page never opened');\n"
                 + scenario + "\n} catch (err) { failures.push(String(err && err.message) + ' ' + String(err && err.stack).slice(0, 600)); }\n"
                 "say({ done: failures }); })();"]
        script.write_text("\n".join(parts), encoding="utf-8")
        process = subprocess.Popen([RUNNER, str(script)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, text=True, encoding="utf-8")
        requests, noise = [], []
        try:
            for line in process.stdout:
                if not line.startswith("@@"):
                    noise.append(line)
                    continue
                message = json.loads(line[2:])
                if "done" in message:
                    self.assertEqual(message["done"], [], "".join(noise))
                    return requests
                requests.append(message["request"])
                if served:
                    self.assertEqual(message["headers"]["X-Nexo-Token"], served)
                    self.assertEqual(message["method"], "POST" if "op" in message["request"] else "GET")
                    self.assertIn(message["request"]["path"], app.APP.post_paths if message["method"] == "POST" else app.APP.get_paths)
                try:
                    result = app.api(message["request"], vault)
                except NexoError as exc:
                    result = {"ok": False, "error": str(exc)}
                process.stdin.write(json.dumps(result) + "\n")
                process.stdin.flush()
        finally:
            process.kill()
            process.communicate()
        self.fail("the page stopped: " + "".join(noise)[-3000:])


class ServedPageTests(PageCase):
    def test_every_page_reaches_its_own_server_with_its_token(self):
        for name, app in (("degree", degree_app), ("calendar", calendar_app), ("work", work_app)):
            with self.subTest(page=name):
                built = demo(name + "_demo").build(self.dir / name)
                vault = built[0] if isinstance(built, tuple) else built
                requests = self.run_page(app, vault, "", served="token-of-" + name)
                self.assertTrue(requests)


class DegreePageTests(PageCase):
    def setUp(self):
        super().setUp()
        self.vault = demo("degree_demo").build(self.dir / "vault")

    def test_every_view_shows_the_plan(self):
        self.run_page(degree_app, self.vault, """
            check($$('.node').length === 38, 'one node per subject, not ' + $$('.node').length);
            for (const view of ['LIST', 'ROADMAP', 'HISTORY', 'GRAPH']) { await click(view); check(text().includes('Calculus I'), view + ' lists the subjects'); }
            await click('LIST');
            const row = $$('tr').find((r) => r.textContent.includes('Databases'));
            fire(row, 'keydown', { key: 'Enter' }); await settle();
            check($('.pin') && !$('.pin').hidden && $('.pin').textContent.includes('Databases'), 'Enter opens a row of the list');
            check($('.said').textContent.includes('Databases'), 'a screen reader hears which subject it is');
            check(!$('.pin').getAttribute('aria-live'), 'and not the whole panel');
        """)

    def test_recording_a_final_from_the_page_reaches_the_history(self):
        requests = self.run_page(degree_app, self.vault, """
            await click('LIST');
            await click($$('tr').find((r) => r.textContent.includes('Databases')));
            await click($$('.pin button').find((b) => /final/i.test(b.textContent)));
            const form = $('#dialog form'); check(form, 'the form opens');
            check($('#dialog').getAttribute('aria-label') === form.querySelector('h2').textContent, 'the dialog is named after its heading');
            check(form.querySelector('.msgs').getAttribute('role') === 'alert', 'its errors are announced');
            const grade = form.querySelectorAll('input').find((i) => i.getAttribute('name') === 'grade' || i.getAttribute('inputmode') === 'decimal');
            check(grade, 'it asks for the grade: ' + form.textContent); grade.value = '9';
            await submit(form); if ($('#dialog').open) await submit($('#dialog form'));
            check(!$('#dialog').open, 'the form closes: ' + $('#dialog').textContent);
        """)
        self.assertTrue(any(r.get("yes") for r in requests), requests)
        self.assertEqual(degree.status(self.vault)["subjects"]["CS301"]["state"], "passed")


class CalendarPageTests(PageCase):
    def setUp(self):
        super().setUp()
        self.vault = demo("calendar_demo").build(self.dir / "vault")

    def test_every_view_opens(self):
        self.run_page(calendar_app, self.vault, """
            for (const view of ['WEEK', 'AGENDA', 'UPCOMING', 'HISTORY', 'MONTH']) {
              await click(view); check(text().includes('Calculus'), view + ' shows the subjects: ' + text().slice(0, 300)); }
        """)


    def test_every_subject_has_its_own_color(self):
        self.run_page(calendar_app, self.vault, """
            await click('AGENDA');
            const colors = $$('.fchip').map((c) => c.style.getPropertyValue('--sc') || (c.querySelector('.sw') && c.querySelector('.sw').style.getPropertyValue('--sc'))).filter(Boolean);
            check(colors.length >= 4 && new Set(colors).size === colors.length, 'the colors repeat: ' + colors);
        """)

    def test_marking_a_session_as_done_reaches_the_log(self):
        before = len(calendar_model.Workspace(self.vault).load().log["records"])
        requests = self.run_page(calendar_app, self.vault, """
            await click('AGENDA');
            await click($$('button, [tabindex]').find((b) => /planned/i.test(b.getAttribute('aria-label') || b.textContent)));
            check($('.pin') && !$('.pin').hidden, 'the session opens');
            const partial = () => $('.pin [data-act="partial"]');
            await click(partial()); check(document.activeElement.closest('.inl'), 'the focus goes to the form that opened');
            await click(partial()); check(document.activeElement === partial(), 'and back to its button when it closes');
            await click($$('.pin button').find((b) => /complete|done/i.test(b.textContent)));
        """)
        self.assertTrue(any(r.get("yes") for r in requests), requests)
        records = calendar_model.Workspace(self.vault).load().log["records"]
        self.assertEqual((len(records), records[-1]["status"]), (before + 1, "completed"))


class SharedPageTests(PageCase):
    def test_the_day_is_the_one_of_the_user(self):
        """Late in the evening the day in Greenwich is already another one."""
        base = (Path(degree_app.__file__).parent / "data/page-base.js").read_text(encoding="utf-8")
        body = base[base.index("  function localDate"):base.index("  const fold =")]
        for zone, expected in (("America/Argentina/Buenos_Aires", "2027-03-09"), ("Asia/Tokyo", "2027-03-10")):
            out = subprocess.run([RUNNER, "-e", body + "(globalThis.print || console.log)(localDate(new Date('2027-03-10T01:30:00Z')))"],
                                 env=dict(os.environ, TZ=zone), capture_output=True, text=True, check=True).stdout.strip()
            self.assertEqual(out, expected)


class WorkPageTests(PageCase):
    def setUp(self):
        super().setUp()
        self.vault = demo("work_demo").build(self.dir / "demo")

    def test_a_project_and_its_views_open(self):
        self.run_page(work_app, self.vault, """
            check(text().includes('Notes API') && text().includes('Campus Shuttle'), 'both projects are listed');
            await click($$('.pcard').find((c) => c.textContent.includes('Notes API')));
            const tabs = $$('.nav button').length; let seen = 0;
            check(tabs >= 3, 'the project has sections: ' + tabs);
            for (let i = 0; i < tabs; i++) {
              await click($$('.nav button')[i]);
              for (let j = 0; j < $$('.scale button').length; j++) { await click($$('.scale button')[j]); seen++; check(!$('.msg.err'), 'error: ' + text().slice(0, 300)); }
            }
            check(seen >= 8, 'and views: ' + seen);
            await click($$('.nav button')[1]); await click('Table');
            await click($$('tr').find((r) => r.textContent.includes('T-2')));
            check($('.pin') && !$('.pin').hidden && $('.pin').textContent.includes('T-2'), 'a task opens');
            check($('.said').textContent.includes('T-2'), 'and is announced');
        """)


class FirstProjectTests(PageCase):
    def test_a_project_created_in_the_page_opens(self):
        from nexo.vault import initialize_vault
        vault = self.dir / "vault"
        initialize_vault(vault)
        work.init(vault, yes=True)
        self.run_page(work_app, vault, """
            await click('New project');
            const field = (name) => $$('#dialog label').find((l) => l.textContent.trim().startsWith(name)).querySelector('input');
            field('ID').value = 'thesis'; field('Name').value = 'My thesis';
            await click($$('#dialog button').find((b) => b.textContent.trim().toLowerCase().startsWith('preview')));
            await click($$('#dialog button').find((b) => b.textContent.trim().toLowerCase().startsWith('apply')));
            check($('#app').textContent.includes('My thesis') && !text().includes('No projects yet'), 'the new project is open: ' + $('#app').textContent.slice(0, 300));
        """)
        self.assertEqual(work_model.Workspace(vault).projects(), ["thesis"])


class HostileTextTests(PageCase):
    """Names and notes come from documents and agents: they must appear as text, never become elements."""

    def test_markup_in_names_stays_text(self):
        from nexo.vault import initialize_vault
        vault = self.dir / "vault"
        initialize_vault(vault)
        work.init(vault, yes=True)
        work.change_batch([{"action": "project.create", "id": "p", "name": HOSTILE, "description": HOSTILE}], None, vault, True)
        self.run_page(work_app, vault, """
            check(text().includes('<img src=x'), 'the name is shown');
            check($$('img').length === 0, 'and no element was created');
        """)
        academic_calendar.init(vault, yes=True)
        academic_calendar.change_batch([{"action": "subject", "id": "A", "name": HOSTILE}], vault, yes=True, today=date(2027, 3, 1))
        self.run_page(calendar_app, vault, "check($$('img').length === 0, 'no element was created');")


if __name__ == "__main__":
    unittest.main()
