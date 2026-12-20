/* Tests of src/focus.js and src/i18n.js. No DOM, no Obsidian.
   Terminal (macOS JavaScriptCore, no Node needed):
     /System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc -m obsidian-plugin/tests/focus.test.js
   tests/test_obsidian_plugin.py runs it when jsc is available; tests/navigator.html imports it in a browser.
   Throws (non-zero exit) when a test fails. */
import * as F from "../src/focus.js";
import { LANGUAGES, keysOf, setLanguage, t } from "../src/i18n.js";

export function runTests() {
  const res = [];
  const ok = (n, c, d = "") => res.push({ n, ok: !!c, d: c ? "" : String(d) });
  const eq = (n, a, b) => ok(n, JSON.stringify(a) === JSON.stringify(b), `${JSON.stringify(a)} ≠ ${JSON.stringify(b)}`);

  // synthetic vault
  const d = (path, children) => ({ path, name: F.baseName(path), folder: true, children });
  const f = (path) => { const n = F.baseName(path), ext = n.includes(".") ? n.split(".").pop() : ""; return { path, name: ext ? n.slice(0, -(ext.length + 1)) : n, folder: false, ext }; };
  const course = d("10-Courses/Active/Signals", [f("10-Courses/Active/Signals/Home.md"), d("10-Courses/Active/Signals/theory", [f("10-Courses/Active/Signals/theory/10 - Filters.md"), f("10-Courses/Active/Signals/theory/2 - Sampling.md"), f("10-Courses/Active/Signals/theory/slides.pdf")]), d("10-Courses/Active/Signals/practice", [])]);
  const root = d("", [
    f("Home.md"), f("AGENTS.md"),
    d("10-Courses", [f("10-Courses/README.md"), d("10-Courses/Active", [course, d("10-Courses/Active2", [])])]),
    d("00-Inbox", [f("00-Inbox/idea.md")]),
    d("99-System", [d("99-System/tools", [f("99-System/tools/script.py")])])
  ]);
  const find = (n, p) => n.path === p ? n : (n.children || []).map(c => find(c, p)).find(Boolean) || null;
  const names = (l) => l.map(r => r.name);
  const NOTES = ["Home", "README"];

  // paths
  eq("normalizePath trims slashes", F.normalizePath("/a//b/"), "a/b");
  eq("normalizePath rejects ..", F.normalizePath("a/../b"), null);
  eq("normalizePath rejects non-strings", F.normalizePath(5), null);
  ok("within: the root contains everything", F.within("x/y", ""));
  ok("within: name prefixes are not ancestors", !F.within("10-Courses/Active2/x", "10-Courses/Active"));
  ok("within: a folder is within itself", F.within("a/b", "a/b"));
  eq("renamePath moves descendants", F.renamePath("a/b/c.md", "a/b", "z/b2"), "z/b2/c.md");
  eq("renamePath ignores similar prefixes", F.renamePath("a/bb/c.md", "a/b", "z"), "a/bb/c.md");
  eq("crumbs", F.crumbs("a/b/c").map(m => m.path), ["a", "a/b", "a/b/c"]);
  const cc = F.compactCrumbs("a/b/c/d/e/focus");
  eq("compactCrumbs shortens deep paths", cc.visible.map(m => m.name), ["a", "…", "d", "e"]);
  eq("compactCrumbs keeps the hidden ones for the menu", cc.hidden.map(m => m.path), ["a/b", "a/b/c"]);
  eq("compactCrumbs leaves short paths alone", F.compactCrumbs("a/b").visible.map(m => m.name), ["a"]);
  eq("splitIndex separates the number", F.splitIndex("10-Courses"), { index: "10", text: "Courses" });
  eq("splitIndex without a number", F.splitIndex("Active"), { index: "", text: "Active" });
  eq("splitIndex does not take years as an index", F.splitIndex("2026 notes").index, "");

  // order, folder notes and rows
  eq("order: folders first, natural numbering, case and accents ignored", [f("x/10 b.md"), d("x/z", []), f("x/2 a.md"), f("x/Árbol.md"), f("x/arco.md")].sort(F.compare).map(n => n.name), ["z", "2 a", "10 b", "Árbol", "arco"]);
  eq("parseNoteNames splits, trims and drops .md and slashes", F.parseNoteNames(" Home.md, README ,, a/b, Home"), ["Home", "README", "ab"]);
  eq("parseNoteNames of a non-string", F.parseNoteNames(null), []);
  eq("folderNote takes the first existing candidate", F.folderNote([f("x/README.md"), f("x/Home.md")], "x", NOTES), "x/Home.md");
  eq("folderNote falls back to the next candidate", F.folderNote([f("x/README.md")], "x", NOTES), "x/README.md");
  const r0 = F.rows(root, { noteNames: NOTES });
  eq("no focus, all collapsed: sections and root files", names(r0), ["00-Inbox", "10-Courses", "99-System", "AGENTS"]);
  ok("the root's folder note is not listed", !r0.some(r => r.path === "Home.md"));
  ok("first-level folders are sections", r0.filter(r => r.folder).every(r => r.section) && !r0.find(r => !r.folder).section);
  ok("a folder with a README exposes it as its note", r0.find(r => r.path === "10-Courses").note === "10-Courses/README.md");
  const r1 = F.rows(root, { noteNames: NOTES, open: new Set(["10-Courses", "10-Courses/Active"]) });
  eq("open folders flatten with their level", r1.map(r => `${r.level}:${r.name}`), ["0:00-Inbox", "0:10-Courses", "1:Active", "2:Active2", "2:Signals", "0:99-System", "0:AGENTS"]);
  ok("an empty folder is marked and never open", r1.find(r => r.name === "Active2").empty && !r1.find(r => r.name === "Active2").open);
  const focused = F.rows(course, { noteNames: NOTES, open: new Set(["10-Courses/Active/Signals/theory"]) });
  eq("with a focus: only the folder's contents", names(focused), ["practice", "theory", "2 - Sampling", "10 - Filters", "slides"]);
  ok("with a focus: no row outside the scope", focused.every(r => F.within(r.path, course.path) && r.path !== course.path));
  ok("with a focus: its first level are sections", focused.filter(r => r.level === 0).every(r => r.section));
  eq("attachments keep their extension", focused.find(r => r.name === "slides").ext, "pdf");
  ok("hideNote=false lists the folder note", F.rows(course, { noteNames: NOTES, hideNote: false }).some(r => r.path.endsWith("Signals/Home.md")));
  ok("without note names, Home.md is a regular file", F.rows(course, { noteNames: [] }).some(r => r.name === "Home"));
  ok("childrenOf loads children lazily", F.rows({ path: "", folder: true }, { childrenOf: (n) => n.path === "" ? [f("x.md")] : [] }).length === 1);

  // reveal
  eq("reveal opens ancestors inside the focus", F.ancestorsToReveal("10-Courses/Active/Signals/theory/2 - Sampling.md", "10-Courses/Active/Signals"), ["10-Courses/Active/Signals/theory"]);
  eq("reveal without a focus opens from the root", F.ancestorsToReveal("10-Courses/Active/x.md", ""), ["10-Courses", "10-Courses/Active"]);
  eq("reveal outside the focus returns null", F.ancestorsToReveal("00-Inbox/idea.md", "10-Courses"), null);

  // persistence
  eq("remember: first, no duplicates, capped", F.remember(["b", "a", "c", "d", "e", "f"], "a"), ["a", "b", "c", "d", "e", "f"]);
  eq("remember honors the maximum", F.remember(["1", "2", "3", "4", "5", "6"], "7").length, F.MAX_RECENT);
  eq("sanitize without data gives the defaults", F.sanitize(undefined), F.DEFAULTS);
  ok("the navigator opens at startup by default, and the choice is kept", F.DEFAULTS.openOnStartup === true && F.sanitize({ openOnStartup: false }).openOnStartup === false && F.sanitize({ openOnStartup: "no" }).openOnStartup === true);
  const dirty = { focus: "/10-Courses//Active/", recent: ["a", "a", 3, "../x", "b/"], density: "huge", restyleExplorer: "yes", folderNotes: " Home.md , README ", revealActive: 1 };
  const copy = JSON.stringify(dirty), s = F.sanitize(dirty);
  eq("sanitize normalizes the focus", s.focus, "10-Courses/Active");
  eq("sanitize cleans the recent list", s.recent, ["a", "b"]);
  ok("sanitize drops invalid types", s.density === "comfortable" && s.restyleExplorer === true && s.revealActive === false);
  eq("sanitize normalizes folder note names", s.folderNotes, "Home, README");
  ok("sanitize does not modify its input", JSON.stringify(dirty) === copy);
  eq("sanitize: the root is not a focus", F.sanitize({ focus: "/" }).focus, null);
  eq("sanitize: a focus with .. is dropped", F.sanitize({ focus: "../out" }).focus, null);
  eq("sanitize: data of another type", F.sanitize("garbage").focus, null);
  eq("sanitize keeps an explicitly empty folder note setting", F.sanitize({ folderNotes: "" }).folderNotes, "");

  // renames and situation
  const st = { focus: "10-Courses/Active/Signals", recent: ["10-Courses/Active/Signals", "00-Inbox"] }, open = new Set(["10-Courses/Active", "10-Courses/Active/Signals/theory", "00-Inbox"]);
  ok("renaming the focus reports a change", F.followRename(st, open, "10-Courses/Active/Signals", "10-Courses/Past/Signal Processing"));
  eq("the focus follows the moved folder", st.focus, "10-Courses/Past/Signal Processing");
  eq("recent focuses follow the moved folder", st.recent, ["10-Courses/Past/Signal Processing", "00-Inbox"]);
  ok("open folders follow the moved folder", open.has("10-Courses/Past/Signal Processing/theory") && !open.has("10-Courses/Active/Signals/theory") && open.has("10-Courses/Active"));
  F.followRename(st, open, "10-Courses", "Courses");
  eq("renaming an ancestor moves the focus too", st.focus, "Courses/Past/Signal Processing");
  ok("an unrelated rename changes nothing", !F.followRename(st, open, "00-Inbox/idea.md", "00-Inbox/idea2.md"));
  const isFolder = (p) => !!find(root, p)?.folder;
  eq("situation without a focus", F.situation(null, isFolder), { state: "inactive", scope: "" });
  eq("situation with an existing focus", F.situation("10-Courses", isFolder), { state: "active", scope: "10-Courses" });
  eq("situation with a deleted or moved focus", F.situation("10-Courses/Gone", isFolder).state, "missing");
  eq("situation with a focus that is now a file", F.situation("00-Inbox/idea.md", isFolder).state, "missing");

  // keyboard
  const L = r1;   // 00-Inbox, 10-Courses(open), Active(open), Active2(empty), Signals, 99-System, AGENTS
  eq("↓ moves down", F.key(L, 0, "ArrowDown"), { index: 1, action: null });
  eq("↓ on the last row stays", F.key(L, 6, "ArrowDown").index, 6);
  eq("→ on a collapsed folder expands it", F.key(L, 0, "ArrowRight"), { index: 0, action: "expand" });
  eq("→ on an open folder goes to its first child", F.key(L, 1, "ArrowRight"), { index: 2, action: null });
  eq("→ on an empty folder does nothing", F.key(L, 3, "ArrowRight"), { index: 3, action: null });
  eq("← on an open folder collapses it", F.key(L, 2, "ArrowLeft"), { index: 2, action: "collapse" });
  eq("← on a child goes to its parent", F.key(L, 4, "ArrowLeft"), { index: 2, action: null });
  eq("Enter on a folder with a note opens it", F.key(L, 1, "Enter").action, "open");
  eq("Enter on a folder without a note toggles it", F.key(L, 0, "Enter").action, "toggle");
  eq("Space on a folder toggles it", F.key(L, 1, " ").action, "toggle");
  eq("Enter on a file opens it", F.key(L, 6, "Enter").action, "open");
  eq("empty list", F.key([], 0, "ArrowDown"), { index: -1, action: null });
  eq("type-ahead ignores the section number", F.typeahead(L, 0, "cou"), 1);
  eq("type-ahead ignores accents and wraps around", F.typeahead([{ name: "Árbol" }, { name: "b" }], 1, "arb"), 0);
  eq("type-ahead without a match", F.typeahead(L, 0, "zzz"), -1);

  // scope size and quick-switch strip
  const tree = { path: "", folder: true, children: [
    { path: "A", folder: true, children: [{ path: "A/Home.md", ext: "md" }, { path: "A/x.pdf", ext: "pdf" }, { path: "A/B", folder: true, children: [] }] },
    { path: "n.MD", ext: "MD" }] };
  eq("countScope counts folders, notes and other files recursively", F.countScope(tree), { folders: 2, notes: 2, files: 1 });
  eq("countScope of an empty folder", F.countScope({ folder: true, children: [] }), { folders: 0, notes: 0, files: 0 });
  const live = (p) => p !== "gone";
  eq("quickFocuses keeps existing recent focuses in order", F.quickFocuses(["a", "gone", "b"], null, live), ["a", "b"]);
  eq("quickFocuses adds the current focus when it is not recent", F.quickFocuses(["a"], "c", live), ["c", "a"]);
  eq("quickFocuses is capped", F.quickFocuses(["a", "b", "c", "d", "e"], null, live, 3), ["a", "b", "c"]);
  eq("quickFocuses without recents", F.quickFocuses(undefined, null, live), []);

  // interface strings
  const en = keysOf("en");
  ok("every language has exactly the English keys", LANGUAGES.every(l => JSON.stringify(keysOf(l).slice().sort()) === JSON.stringify(en.slice().sort())), LANGUAGES.map(l => `${l}:${keysOf(l).length}`).join(" "));
  setLanguage("es-AR"); const es = t("leaveFocus"); setLanguage("en"); const english = t("leaveFocus"); setLanguage("fr");
  ok("Spanish for es-*, English otherwise", es === "Salir del foco" && english === "Leave focus" && t("leaveFocus") === "Leave focus");
  eq("placeholders are filled", t("widenTo", { name: "X" }), "Widen the focus to “X”");
  return res;
}

// in a terminal (jsc): print and fail when something does not pass
if (typeof window === "undefined" && typeof print === "function") {
  const r = runTests(), bad = r.filter(x => !x.ok);
  for (const x of r) print(`${x.ok ? "ok  " : "FAIL"} ${x.n}${x.ok ? "" : " · " + x.d}`);
  print(`\n${r.length - bad.length} of ${r.length} tests pass`);
  if (bad.length) throw new Error(`${bad.length} test(s) fail`);
} else if (typeof window === "undefined" && typeof process !== "undefined" && process.argv?.[1]?.endsWith("focus.test.js")) {
  // in Node.js (22+, `node obsidian-plugin/tests/focus.test.js`)
  const r = runTests(), bad = r.filter(x => !x.ok);
  for (const x of r) console.log(`${x.ok ? "ok  " : "FAIL"} ${x.n}${x.ok ? "" : " · " + x.d}`);
  console.log(`\n${r.length - bad.length} of ${r.length} tests pass`);
  if (bad.length) process.exitCode = 1;
}
