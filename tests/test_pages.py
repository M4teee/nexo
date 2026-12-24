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

from nexo import academic_calendar, calendar_app, calendar_model, degree, degree_app, work, work_app, work_model, work_views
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

    def run_page(self, app, vault, scenario, served=None, lang="en", before=""):
        """Load the page, run the JavaScript ``scenario`` and return the requests it sent. With ``served`` (a token) the
        page runs as in a browser, over HTTP, instead of inside Obsidian. ``before`` runs before the page does."""
        script = self.dir / "page.js"
        parts = ["" if RUNNER == JSC else NODE, "const SERVED = {}, PAGE_LANG = {};".format(json.dumps(served), json.dumps(lang)), (PAGES / "dom.js").read_text(encoding="utf-8"),
                 (PAGES / "run.js").read_text(encoding="utf-8"),
                 before + "\n(async () => { try {\n" + app.APP.page()["js"] + "\nawait settle();\ncheck(!$('#app').hidden, 'the page never opened');\n"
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


    def test_the_time_studied_is_shown_by_subject(self):
        self.run_page(calendar_app, self.vault, """
            await click('Time'); await settle();
            check($$('.tday').length === 28 && $$('.tbar i').length > 5, 'a bar for each day');
            const rows = $$('.ttable tbody tr').map((r) => r.textContent); check(rows.length >= 3 && rows[0].includes('Calculus I'), 'a row for each subject: ' + rows.join(' | '));
            check($$('.tday').find((d) => d.getAttribute('tabindex')).getAttribute('aria-label').includes('min'), 'a day says its time');
            check(!text().includes('Study this now'), 'without a timer to start in a browser');
        """)


class SharedPageTests(PageCase):
    def test_every_page_offers_the_other_parts_and_the_timer(self):
        parts = "const parts = (open) => ['degree', 'calendar', 'timer'].map((id) => ({ id, label: 'Go ' + id, icon: 'M0 0', open: id === open })), went = [];" \
                "Object.assign(window.NEXO_HOST, { parts: parts(OPEN), go: (id, target) => went.push([id, target]) });"
        vault = demo("calendar_demo").build(self.dir / "vault")
        self.run_page(calendar_app, vault, """
            check($$('.rail .ic').slice(0, 3).map((b) => b.getAttribute('aria-label')).join() === 'Go degree,Go calendar,Go timer', 'the same group, first');
            check($('.rail [aria-current="page"]').getAttribute('aria-label') === 'Go calendar', 'where the reader is');
            await click('Go degree'); check(went[0][0] === 'degree', 'and the others are one click away');
            await click('Agenda'); await click($$('.ev').find((x) => !x.classList.contains('fixed'))); await click('Study this now');
            check(went[1][0] === 'timer' && went[1][1].session && went[1][1].label, 'a session goes to the timer: ' + JSON.stringify(went[1]));
        """, before=parts.replace("OPEN", "'calendar'"))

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

    def open_demo(self, scenario):
        return self.run_page(work_app, self.vault, "await click($$('.pcard').find((c) => c.textContent.includes('Notes API')));\n" + scenario)

    def task(self, ident):
        return work_views.get("notes-api", ident, self.vault)

    def test_a_project_and_its_views_open(self):
        self.run_page(work_app, self.vault, """
            check(text().includes('Notes API') && text().includes('Campus Shuttle'), 'both projects are listed');
            for (const name of ['Notes API', 'Campus Shuttle']) {
              await click($$('.pcard').find((c) => c.textContent.includes(name)));
              let seen = 0;
              for (let i = 0; i < $$('.nav button').length; i++) {
                await click($$('.nav button')[i]);
                for (let j = 0; j < Math.max(1, $$('.scale button').length); j++) {
                  if ($$('.scale button')[j]) await click($$('.scale button')[j]);
                  seen++; check(!$('.msg.err') && !$('.toast.bad'), 'error: ' + text().slice(0, 300)); }
              }
              check(seen >= 8, name + ' has views: ' + seen);
              await click('Projects');
            }
            await click($$('.pcard').find((c) => c.textContent.includes('Notes API')));
            await click('Tasks'); await click('List');
            await click($$('tr').find((r) => r.textContent.includes('T-2')));
            check($$('tr').find((r) => r.textContent.includes('T-2')).nextSibling.querySelector('.detail').textContent.includes('Minimize'), 'a task opens under its row');
            check($('.said').textContent.includes('T-2'), 'and is announced');
        """)

    def test_one_click_changes_a_task_and_another_undoes_it(self):
        requests = self.open_demo("""
            await click('Tasks'); await click($$('.tcard').find((c) => c.textContent.includes('T-6')));
            await click($$('.detail button').find((b) => b.textContent === 'Resume'));
            check(!$('#dialog').open, 'nothing else is asked'); check($('.detail').textContent.includes('In progress'), 'the panel shows it');
            const box = $('.detail .crit-list input'); box.checked = true; fire(box, 'change'); await settle();
            check($('.detail .crit-list input').checked, 'the criterion stays ticked');
            await click($$('.toast button').find((b) => b.textContent === 'Undo'));
            check(!$('.detail .crit-list input').checked, 'and undo takes it back');
        """)
        self.assertEqual(self.task("T-6")["item"]["status"], "in_progress")
        written = [n for n, r in enumerate(requests) if r.get("yes")]
        self.assertEqual(len(written), 3)
        self.assertEqual(written, list(range(written[0], written[0] + 3)), "a change needs one request, not three")

    def test_finishing_a_task_asks_only_what_nexo_needs(self):
        self.open_demo("""
            await click('Tasks'); await click($$('.tcard').find((c) => c.textContent.includes('T-6')));
            await click($$('.detail button').find((b) => b.textContent === 'Resume'));
            await click($$('.detail button').find((b) => b.textContent === 'Finish'));
            const form = $('#dialog form'); check(form, 'it asks');
            await submit(form); check($('#dialog').open && !form.querySelector('.err').hidden, 'and does not take less');
            for (const box of form.querySelectorAll('input')) box.checked = true;
            await submit(form); check($('#dialog').open, 'nor a check without how');
            form.querySelector('textarea').value = 'Tried it by hand';
            await submit(form); check(!$('#dialog').open, 'it closes: ' + $('#dialog').textContent);
        """)
        task = self.task("T-6")
        self.assertEqual(task["item"]["status"], "done")
        self.assertIn(task["verification"]["state"], ("passed", "waived"))
        self.assertTrue(all(c["met"] for c in task["item"]["acceptance"]))

    def test_a_task_without_criteria_can_be_written_and_finished(self):
        self.open_demo("""
            await click('Can start');
            const line = $('[data-key="task"]'); line.value = 'Buy a domain'; await submit(line.closest('form'));
            check($('[data-key="task"]').value === '', 'the line is ready for another one');
            await click($$('.toast button')[0]); check($('.of-task').getAttribute('aria-label').includes('Buy a domain'), 'it can be opened');
            await click($$('.detail button').find((b) => b.textContent === 'Start'));
            await click($$('.detail button').find((b) => b.textContent === 'Finish'));
            const form = $('#dialog form'); form.querySelector('input').checked = true; form.querySelector('textarea').value = 'Bought';
            await submit(form); check(!$('#dialog').open, 'finished: ' + $('#dialog').textContent);
        """)
        task = next(t for t in work_views.tasks("notes-api", self.vault)["tasks"] if t["title"] == "Buy a domain")
        self.assertEqual((task["status"], task["verification"]), ("done", "passed"))

    def test_a_refused_move_says_why_and_changes_nothing(self):
        waiting = next(t for t in work_views.tasks("notes-api", self.vault)["tasks"] if t["waiting_for"] and t["status"] in ("backlog", "ready"))
        requests = self.open_demo("""
            await click('Tasks'); await click($$('.tcard').find((c) => c.textContent.includes('%s')));
            check(!$$('.detail button').some((b) => b.textContent === 'Start'), 'it offers to start a task that waits for another');
            const card = $$('.tcard').find((c) => c.textContent.includes('%s')), dataTransfer = { setData() {} };
            fire(card, 'dragstart', { dataTransfer }); fire($$('.bcol')[1], 'drop', { dataTransfer }); await settle();
            check($('.toast.bad').textContent.includes('%s'), 'it names what comes first: ' + $('.toast').textContent);
        """ % (waiting["id"], waiting["id"], waiting["waiting_for"][0]))
        self.assertFalse(any(r.get("yes") for r in requests))

    def change(self, *ops):
        result = work.change_batch(list(ops), "notes-api", self.vault, True)
        self.assertTrue(result["ok"], result.get("errors"))
        return [i for item in result["changes"] for i in item.get("created", [])]

    def test_a_finished_task_can_be_taken_back(self):
        self.open_demo("""
            await click('Tasks'); await click($$('.tcard').find((c) => c.textContent.includes('T-6')));
            await click($$('.detail button').find((b) => b.textContent === 'Resume'));
            await click($$('.detail button').find((b) => b.textContent === 'Finish'));
            const form = $('#dialog form'); for (const box of form.querySelectorAll('input')) box.checked = true;
            form.querySelector('textarea').value = 'Tried it'; await submit(form);
            check($('.detail').textContent.includes('Done'), 'it is finished');
            await click($$('.toast button').find((b) => b.textContent === 'Undo'));
            check($('.detail').textContent.includes('In progress') && !$('.detail .crit-list input').checked, 'and it is not any more: ' + $('.detail').textContent);
        """)
        self.assertEqual(self.task("T-6")["item"]["status"], "in_progress")

    def test_what_is_late_comes_first_and_can_be_corrected_there(self):
        old, soon = self.change({"action": "milestone.add", "title": "Far away", "target": "2999-01-01", "criteria": ["ok"]},
                                {"action": "milestone.add", "title": "First demo", "target": "2020-01-01", "criteria": ["ok"]})
        self.change({"action": "task.add", "title": "Slides", "milestone": soon})
        self.open_demo("""
            await click('Waiting for you'); const first = $('.dbody .item'); check(first.textContent.includes('First demo') && first.textContent.includes('was due on'), 'it is the first thing: ' + first.textContent);
            await click('Deliveries');
            const rows = $$('.dbody .item').filter((x) => x.querySelector('[data-spot]') && x.querySelector('[data-spot]').dataset.spot.startsWith('m-')).map((x) => x.textContent), at = (name) => rows.findIndex((x) => x.includes(name));
            check(at('First demo') === 0 && at('First demo') < at('Far away'), 'and the deliveries go by date: ' + rows.join(' | '));
            await click($$('.item-link').find((x) => x.dataset.task === '%s'));
            check($('.detail').textContent.includes('Slides'), 'with their tasks');
            await click('Waiting for you'); await click($$('.item button').find((b) => b.textContent === 'Change the date'));
            const form = $('#dialog form'); form.querySelector('[name="target"]').value = '2999-06-01'; await submit(form);
            check(!$('#dialog').open && !$('.dbody').textContent.includes('First demo'), 'it waits no more: ' + $('.dbody').textContent);
            await click('Deliveries'); await click($$('.item-link').find((x) => x.dataset.task === '%s'));
            await click($$('.detail button').find((b) => b.textContent === 'Edit'));
            await click($$('#dialog button').find((b) => b.textContent === 'Delete')); await submit($('#dialog form'));
            check(!$$('.item-link').some((x) => x.dataset.task === '%s'), 'and it can be deleted');
        """ % (soon, soon, soon))
        self.assertIsNone(next(t for t in work_views.tasks("notes-api", self.vault)["tasks"] if t["title"] == "Slides")["milestone"])

    def test_a_task_opens_under_the_row_that_was_pressed(self):
        self.change({"action": "milestone.add", "title": "Bug fixes", "tasks": ["T-6"]})
        self.open_demo("""
            const link = (spot) => $$('.item-link').find((x) => x.dataset.task === 'T-6' && x.dataset.spot.startsWith(spot)), below = (spot) => link(spot).closest('.item').nextSibling;
            await click('In progress'); await click(link('doing')); check(below('doing').classList.contains('of-task') && $$('.of-task').length === 1, 'under its row, once');
            await click('Deliveries'); check(!$('.of-task'), 'another part of the dock starts closed');
            await click($$('.item-link').find((x) => x.dataset.spot.startsWith('m-') && x.textContent.includes('Bug fixes')));
            await click(link('m-')); check(below('m-').classList.contains('of-task') && $$('.of-task').length === 1, 'and in the delivery, where it was pressed');
            check(!$$('.detail button').some((b) => b.textContent.includes('Minimize')), 'the row has the only button to minimize');
            await click(link('m-').closest('.item').querySelector('.tg'));
            check(!$('.of-task') && $('.detail') && document.activeElement === link('m-'), 'minimizing it leaves the delivery open');
            await click($$('.item.sel .tg')[0]); check(!$('.detail'), 'which has the same button');
        """)

    def test_several_tasks_are_grouped_in_a_delivery(self):
        one, two, three = self.change(*[{"action": "task.add", "title": "Loose {}".format(n)} for n in range(3)])
        self.open_demo("""
            await click('Tasks'); await click('List');
            const tick = async (id) => { const x = $(`[data-key="pick-${id}"]`); x.checked = true; fire(x, 'change'); await settle(); };
            await tick('ONE'); await tick('TWO'); check($('.picked').textContent.includes('2 chosen') && !$('.detail'), 'they are chosen, not opened');
            await click($$('.picked button').find((b) => b.textContent.includes('Group')));
            const form = $('#dialog form'); check(form.querySelectorAll('.pick input').filter((x) => x.checked).length === 2, 'the form has them ticked');
            form.querySelector('[name="title"]').value = 'Version 0.6.0'; await submit(form);
            check(!$('#dialog').open && !$('.picked'), 'saved: ' + $('#dialog').textContent);
            await tick('THREE'); const to = $('.picked select'); to.value = to.querySelectorAll('option').find((o) => o.textContent === 'Version 0.6.0').value; fire(to, 'change'); await settle();
            await click('Overview'); await click('Deliveries'); check($$('.item').some((x) => x.textContent.includes('Version 0.6.0') && x.textContent.includes('0/3')), 'the overview counts them: ' + text());
        """.replace("ONE", one).replace("TWO", two).replace("THREE", three))
        self.assertEqual([t["id"] for t in work_views.get("notes-api", "version 0.6.0", self.vault)["tasks"]], [one, two, three])

    def test_a_new_delivery_can_be_undone(self):
        self.change({"action": "milestone.add", "title": "First", "tasks": ["T-6"]})
        before = work_views.show("notes-api", self.vault)["milestones"]
        self.open_demo("""
            await click('Deliveries'); await click('New delivery'); const form = $('#dialog form'); form.querySelector('[name="title"]').value = 'Second';
            const box = form.querySelectorAll('.pick input').find((x) => x.value === 'T-6'); box.checked = true; await submit(form);
            check($('.detail').textContent.includes('T-6'), 'it opens with its task');
            await click($$('.toast button').find((b) => b.textContent === 'Undo'));
        """)
        after = work_views.show("notes-api", self.vault)["milestones"]
        self.assertEqual([(m["title"], m["progress"]["task_ids"]) for m in after], [(m["title"], m["progress"]["task_ids"]) for m in before])

    def test_the_keyboard_goes_to_the_task_and_comes_back(self):
        self.open_demo("""
            await click('Tasks'); await click($$('.tcard').find((c) => c.textContent.includes('T-6')));
            check(document.activeElement.dataset.task === 'T-6' && document.activeElement.getAttribute('aria-expanded') === 'true', 'the card keeps the focus');
            fire(document.activeElement, 'keydown', { key: 'Escape' }); await settle();
            check(!$('.detail') && document.activeElement.dataset.task === 'T-6', 'and the card has it back');
            await click($$('.tcard').find((c) => c.textContent.includes('T-6'))); await click('Overview');
            check(!$('.detail'), 'another tab closes the detail');
        """)

    def test_search_reads_the_description_and_says_when_nothing_matches(self):
        self.change({"action": "task.add", "title": "Slides", "description": "for the quokka talk"})
        self.open_demo("""
            await click('Tasks'); const find = $('[data-key="find"]');
            find.value = 'quokka'; fire(find, 'input'); check($$('.tcard').length === 1, 'the description counts');
            const again = $('[data-key="find"]'); again.value = 'zzz'; fire(again, 'input'); check(text().includes('No task matches'), 'an empty board says so');
        """)

    def test_everything_that_can_start_is_reachable(self):
        self.change(*[{"action": "task.add", "title": "Extra {}".format(n)} for n in range(8)])
        self.open_demo("""
            await click('Can start'); const shown = () => $$('.dbody .item-link').some((x) => x.textContent.includes('Extra 7'));
            check(!shown(), 'only some at first'); await click($('.item.more')); check(shown(), 'and the rest on demand');
        """)

    def test_the_building_has_floors_for_each_delivery_that_open_it(self):
        self.open_demo("""
            const floors = () => $$('.floor'), names = floors().map((x) => x.querySelector('b').textContent + ' ' + x.querySelector('.floor-n').textContent);
            check(names.length === 3 && names[1].startsWith('Export released 1/3') && names[2].startsWith('Without a delivery 0/2'), 'from the top down: the last delivery, the first one, and the podium: ' + names);
            check($('[data-tab="deliveries"]').getAttribute('aria-selected') === 'true' && !$('.home').classList.contains('near'), 'the deliveries come first, under the card of the project');
            const building = $('.build'), ids = $$('.floor[data-delivery]').map((x) => x.dataset.delivery);
            for (const id of ids) {
              await click($$('.floor').find((x) => x.dataset.delivery === id));
              check($$('.item.sel').length === 1 && $('.item.sel').querySelector('[data-spot]').dataset.spot === 'm-' + id, id + ' opens in the list, and only it');
              check(document.activeElement.dataset.spot === 'm-' + id, 'and takes the focus');
              check($('.home').classList.contains('near') && $('.build') === building, 'the card makes room and the building is the same one');
            }
            fire(document.activeElement, 'keydown', { key: 'Escape' }); await settle();
            check(!$('.item.sel') && !$('.home').classList.contains('near') && document.activeElement.dataset.spot === 'm-' + ids[ids.length - 1], 'Escape goes back to the whole building');
            await click($$('.floor[data-delivery]')[0]); await click('Can start');
            check(!$('.home').classList.contains('near'), 'and so does another part of the list');
        """)

    def test_the_list_of_projects_shows_the_same_building(self):
        self.change({"action": "milestone.add", "title": "Old one", "target": "2020-01-01", "tasks": ["T-6"]})
        one = next(p for p in work_views.status(self.vault)["projects"] if p["id"] == "notes-api")
        self.assertEqual(one["deliveries"][0]["title"], "Old one", "by date")
        self.assertEqual(sum(len(d["tasks"]) for d in one["deliveries"]) + len(one["loose"]), sum(n for state, n in one["tasks"].items() if state != "cancelled"))
        self.run_page(work_app, self.vault, """
            const spec = $$('.pcard').find((c) => c.textContent.includes('Notes API')).querySelector('.tower-view').spec;
            check(spec.sections.length === 3 && spec.sections[1].tasks.join() === 'doing,done,todo', 'a group of floors for each delivery: ' + JSON.stringify(spec));
        """)

    def test_finished_projects_can_be_hidden_and_archived(self):
        work.change({"action": "project.create", "id": "old-app", "name": "Old App"}, None, self.vault, True)
        work.change({"action": "project.update", "status": "completed", "by": "user"}, "old-app", self.vault, True)
        self.run_page(work_app, self.vault, """
            const names = () => $$('.pcard .proj-nm').map((x) => x.textContent).join(' ');
            check(names() === 'Notes API Campus Shuttle Old App', 'a finished one is in sight: ' + names());
            await click('Active'); check(names() === 'Notes API Campus Shuttle', 'unless it is hidden: ' + names());
            await click('Finished'); check(names() === 'Old App', 'or looked for: ' + names());
            await click('All'); await click('Archive'); check(names() === 'Notes API Campus Shuttle', 'archived, it is out of the way: ' + names());
            await click('Archived'); await click('Restore'); await click('All'); check(names().includes('Old App'), 'and it comes back');
        """)
        self.assertEqual(work_views.show("old-app", self.vault)["project"]["status"], "completed")

    def test_a_stage_says_what_it_lacks_and_how_to_go_on(self):
        self.open_demo("""
            await click('Agent'); await click('Workflows');
            check($('.split-main').textContent.includes('Still missing: the review'), 'in plain words: ' + $('.split-main').textContent);
            check($$('.split-main button').some((b) => b.textContent === 'Copy the request'), 'with the next step');
        """)

    def test_back_returns_to_where_the_reader_was(self):
        self.run_page(work_app, self.vault, """
            await click($$('.pcard').find((c) => c.textContent.includes('Notes API')));
            await click('Tasks'); await click($$('.tcard').find((c) => c.textContent.includes('T-6')));
            history.back(); await settle(); await settle(); check(!$('.detail') && $('.board'), 'the board without the task');
            history.back(); await settle(); await settle(); check($('.home'), 'the overview');
            history.back(); await settle(); await settle(); check($('.grid-cards'), 'the projects');
        """, served="abc")

    def test_the_page_speaks_one_language(self):
        self.run_page(work_app, self.vault, """
            await click($$('.pcard').find((c) => c.textContent.includes('Notes API')));
            await click('Agente'); await click('Flujos');
            check($('.split-main').textContent.includes('Falta la revisión') && $('.pipeline').textContent.includes('Revisión y correcciones'), 'the workflow: ' + $('.split-main').textContent);
        """, lang="es")

    def test_every_message_that_a_person_can_cause_is_translated(self):
        from nexo import work_library
        texts = []
        def refused(*ops, project="notes-api"):
            try:
                result = work.change_batch([dict(op, by="user") for op in ops], project, self.vault, False)
                texts.extend(e.split(": ", 1)[1] for e in result["errors"])
                texts.extend(w for item in result["changes"] for w in item.get("warnings", []))
            except NexoError as exc:
                texts.append(str(exc))
        waiting = next(t for t in work_views.tasks("notes-api", self.vault)["tasks"] if t["waiting_for"])["id"]
        self.change({"action": "milestone.add", "title": "Demo", "criteria": ["ok"], "deliverables": ["slides"]}, {"action": "task.add", "title": "Loose"})
        loose, demo_ = work_views.tasks("notes-api", self.vault, sort="id")["tasks"][-1]["id"], work_views.show("notes-api", self.vault)["milestones"][-1]["id"]
        to = lambda task, state, **more: dict({"action": "task.move", "id": task, "to": state}, **more)  # noqa: E731
        for ops in ([to(waiting, "in_progress")], [to(loose, "done")], [to(loose, "backlog")], [to(loose, "in_progress"), to(loose, "in_review"), to(loose, "done")],
                    [to(loose, "in_progress"), {"action": "task.archive", "id": loose}], [{"action": "task.update", "id": loose, "depends_on": ["T-99"]}],
                    [{"action": "task.update", "id": loose, "depends_on": [loose]}], [{"action": "task.update", "id": loose, "title": "x" * 300}],
                    [{"action": "task.archive", "id": loose}, {"action": "task.update", "id": loose, "title": "x"}], [{"action": "milestone.update", "id": demo_, "close": True}],
                    [{"action": "milestone.update", "id": "M-99", "title": "x"}], [{"action": "milestone.add", "title": "x", "target": "2027-02-30"}],
                    [{"action": "project.update", "repository": "code"}], [{"action": "project.update", "repository": str(self.dir / "gone"), "start": "2027-02-01", "target": "2027-01-01"}],
                    [{"action": "milestone.update", "id": demo_, "tasks": ["T-1"]}, {"action": "milestone.add", "title": "x", "tasks": ["T-1"]}],
                    [{"action": "project.update", "status": "completed"}], [{"action": "project.delete"}], [{"action": "run.resume", "run": "W-1"}]):
            refused(*ops)
        refused({"action": "task.add", "title": "x"}, project="gone")
        self.assertGreater(len(texts), 17)
        stages = [text for template in work_library.all_templates(work_model.empty_library()).values() for stage in template["stages"] for text in (stage["name"], stage["purpose"])]
        script = self.dir / "engine.js"
        source = (Path(work_app.__file__).parent / "data/work-app/engine.js").read_text(encoding="utf-8")
        script.write_text(source + "\nconst engine = nexoEngine('es', (key, fallback) => fallback), out = globalThis.print || console.log;\n"
                          "out(JSON.stringify([{}.map(engine.tell), {}.filter((x) => engine.stage(x) === x)]));".format(json.dumps(texts), json.dumps(stages)), encoding="utf-8")
        told, untold = json.loads(subprocess.run([RUNNER, str(script)], capture_output=True, text=True, encoding="utf-8", check=True).stdout)
        self.assertEqual([t for t in told if "en inglés" in t], [])
        self.assertEqual(set(untold), {"Plan"}, "a stage without its Spanish text")


class NotebookPageTests(PageCase):
    def setUp(self):
        super().setUp()
        from nexo.vault import initialize_vault
        self.vault = self.dir / "vault"
        initialize_vault(self.vault)
        work.init(self.vault, yes=True)
        work.change_batch([{"action": "project.create", "id": "thesis", "name": "Thesis", "type": "software"},
                           {"action": "artifact.add", "kind": "brief", "title": "What it is", "body": "## Goal\n\nGraduate."},
                           {"action": "artifact.add", "kind": "dod", "title": "When it is done", "body": "Tests pass."}], None, self.vault, True)
        self.ideas = self.vault / "20-Projects/Thesis/IDEAS.md"

    def test_the_drafts_that_stop_the_start_are_approved_from_the_overview(self):
        self.run_page(work_app, self.vault, """
            await click($$('.pcard')[0]);
            check(text().includes('What it is') && text().includes('When it is done'), 'both drafts wait for the user');
            check(text().includes('how it is tested') && $$('.item button').filter((b) => b.textContent === 'Copy the request').length === 1, 'and what nobody wrote is one request');
            await click($$('.item button').find((b) => b.textContent === 'Read'));
            check($('.prose').textContent.includes('Graduate'), 'one is read');
            await click($$('.split-main button').find((b) => b.textContent === 'Approve'));
            await click('Next one waiting'); await click($$('.split-main button').find((b) => b.textContent === 'Approve'));
        """)
        project = work_views.opened("thesis", self.vault).now
        self.assertEqual([(a["status"], a["status_history"][-1]["by"]) for a in project["artifacts"]], [("approved", "user")] * 2)

    def test_a_note_is_empty_only_while_nobody_wrote_in_it(self):
        roadmap = self.ideas.with_name("ROADMAP.md")
        empty = lambda: {n["note"] for n in work_app.project(self.vault, "thesis")["notebook"]["notes"] if n["empty"]}  # noqa: E731
        self.assertIn("ROADMAP.md", empty())
        roadmap.write_text(roadmap.read_text(encoding="utf-8").replace("## Later", "## Later\n\nA second edition."), encoding="utf-8")
        self.assertNotIn("ROADMAP.md", empty())
        self.assertIn("STATUS.md", empty())
        (roadmap.parent / "references" / "paper.pdf").write_bytes(b"x")
        self.assertEqual(work_app.project(self.vault, "thesis")["notebook"]["folders"], {"references": 1})
        self.run_page(work_app, self.vault, "await click($$('.pcard')[0]); await click('Documents'); await click('Notebook'); check(text().includes('references (1)'), 'what the page does not show is named');")

    def test_an_idea_is_noted_and_becomes_a_task(self):
        self.run_page(work_app, self.vault, """
            await click($$('.pcard')[0]); await click('Notebook');
            const line = $('[data-key="idea"]'); line.value = 'Export to PDF'; await submit(line.closest('form'));
            await click('Open');
            check($('.prose').textContent.includes('Export to PDF'), 'the note shows it: ' + $('.split-main').textContent);
            await click($$('.prose button').find((b) => b.textContent === 'Make it a task'));
            check($('.prose .tlink') && $('.prose .tlink').textContent.includes('T-1'), 'and points at its task');
            await click('Roadmap'); check($('.split-main').textContent.includes('In progress'), 'the other notes open too');
        """)
        self.assertIn("- Export to PDF (", self.ideas.read_text(encoding="utf-8"))
        self.assertEqual(work_views.tasks("thesis", self.vault)["tasks"][0]["title"], "Export to PDF")

    def test_a_note_with_its_own_shape_keeps_it(self):
        self.ideas.write_bytes("---\naudience: private\n---\n\n# Ideas\n\n## Para pensar\n\n- **Uno** (1/2/2027). Con detalle.\n\n## Descartadas\n\n- Dos\n".encode())
        work.add_idea("thesis", "Tres", self.vault)
        text = self.ideas.read_text(encoding="utf-8")
        self.assertRegex(text, r"Con detalle\.\n- Tres \(\d{4}-\d\d-\d\d\)\n\n## Descartadas\n\n- Dos\n$")
        self.assertTrue(text.startswith("---\naudience: private\n---\n\n# Ideas\n"))
        self.run_page(work_app, self.vault, """
            await click($$('.pcard')[0]); await click('Notebook'); await click('Ideas');
            check($$('.prose .mini').length === 2, 'only what is not discarded can become a task: ' + $$('.prose .mini').length);
            await click($$('.prose .mini')[0]); """)
        task = work_views.get("thesis", "T-1", self.vault)["item"]
        self.assertEqual((task["title"], task["description"]), ("Uno", "Con detalle."))

    def test_only_notes_of_the_notebook_are_read(self):
        from nexo.errors import ValidationError
        (self.vault / "secret.md").write_text("secret", encoding="utf-8")
        for name in ("../../secret.md", "/etc/hosts", "references/README.md", "", None, 3):
            with self.subTest(note=name), self.assertRaises(ValidationError):
                work_app.dispatch(self.vault, "/api/note", {"op": {"project": "thesis", "note": name}})
        for idea in ("", "two\nlines"):
            with self.subTest(idea=idea), self.assertRaises(ValidationError):
                work.add_idea("thesis", idea, self.vault)


class FirstProjectTests(PageCase):
    def test_a_project_created_in_the_page_opens(self):
        from nexo.vault import initialize_vault
        vault = self.dir / "vault"
        initialize_vault(vault)
        work.init(vault, yes=True)
        self.run_page(work_app, vault, """
            await click('New project');
            const form = $('#dialog form'); form.querySelector('input').value = 'Mi tesis: ¿año 1?';
            await submit(form);
            check(!$('#dialog').open && $('#app').textContent.includes('Mi tesis') && !text().includes('No projects yet'), 'the new project is open: ' + text().slice(0, 300));
        """)
        self.assertEqual(work_model.Workspace(vault).projects(), ["mi-tesis-ano-1"])

    def test_a_project_that_was_a_mistake(self):
        from nexo.vault import initialize_vault
        vault = self.dir / "vault"
        initialize_vault(vault)
        work.init(vault, yes=True)
        self.run_page(work_app, vault, """
            await click('New project'); const form = $('#dialog form'), set = (name, value) => { const x = form.querySelector(`[name="${name}"]`); x.value = value; fire(x, 'change'); };
            set('name', 'Oops'); set('type', 'personal'); check(form.querySelector('[name="rigor"]').value === 'light', 'something personal starts light');
            set('repository', 'GONE'); await submit(form);
            check($('#dialog').open && form.querySelector('.err').textContent.includes('Press Save again'), 'a folder that is not there is asked about: ' + form.textContent);
            await submit(form); check(!$('#dialog').open && text().includes('Oops'), 'and accepted');
            check(text().includes('The code folder is not there') || !text().includes('to settle'), 'nothing formal is asked first');
            await click('Edit project'); await click('Delete project'); await submit($('#dialog form'));
            check(text().includes('No projects yet'), 'it is gone: ' + text().slice(0, 200));
        """.replace("GONE", (self.dir / "gone").as_posix()))
        self.assertEqual(work_model.Workspace(vault).projects(), [])
        self.assertFalse((vault / "20-Projects/Oops").exists())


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
