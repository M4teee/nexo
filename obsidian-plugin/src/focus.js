/* Navigator and focus mode: pure logic, no DOM and no Obsidian API.
   Tested by tests/focus.test.js (JavaScriptCore) and tests/navigator.html (browser).
   A "node" is { path, name, folder, ext?, children? }; the path "" is the vault root.
   The focus is a folder path: the navigator shows only what is inside it. */

export const MAX_RECENT = 6;

/* Vault-relative path without extra slashes; "" is the root. Returns null for unacceptable input. */
export function normalizePath(p) {
  if (typeof p !== "string") return null;
  const parts = p.split("/").map(s => s.trim()).filter(Boolean);
  if (parts.some(s => s === "." || s === "..")) return null;
  return parts.join("/");
}

/* Is `path` inside `folder` (or the folder itself)? The root contains everything. */
export function within(path, folder) {
  if (folder === "") return true;
  return path === folder || path.startsWith(folder + "/");
}

/* Path after renaming or moving `from` to `to`, if it was inside `from`. */
export function renamePath(path, from, to) {
  if (!path || !from || !within(path, from)) return path;
  return to + path.slice(from.length);
}

export function parent(path) { const i = path.lastIndexOf("/"); return i < 0 ? "" : path.slice(0, i); }
export function baseName(path) { return path.slice(path.lastIndexOf("/") + 1); }

/* Path segments for the breadcrumb: [{ name, path }] from the root (excluded). */
export function crumbs(path) {
  const out = []; let acc = "";
  for (const s of (path || "").split("/").filter(Boolean)) { acc = acc ? acc + "/" + s : s; out.push({ name: s, path: acc }); }
  return out;
}

/* Breadcrumb for a narrow sidebar: with more than `max` ancestors, the first one, "…" (the hidden ones) and the last ones. */
export function compactCrumbs(path, max = 3) {
  const all = crumbs(path).slice(0, -1);            // ancestors only; the focus itself is shown apart
  if (all.length <= max) return { visible: all, hidden: [] };
  return { visible: [all[0], { name: "…", path: null }, ...all.slice(-(max - 1))], hidden: all.slice(1, -(max - 1)) };
}

/* "10-Inbox" → { index: "10", text: "Inbox" }: section numbers are shown apart, dimmed. */
export function splitIndex(name) {
  const m = /^(\d{1,3})[-_ .]+(.+)$/.exec(name || "");
  return m ? { index: m[1], text: m[2] } : { index: "", text: name || "" };
}

/* Navigator order: folders first, then files; natural order, ignoring case and accents. */
export function compare(a, b) {
  if (a.folder !== b.folder) return a.folder ? -1 : 1;
  return a.name.localeCompare(b.name, undefined, { numeric: true, sensitivity: "base" }) || (a.name < b.name ? -1 : a.name > b.name ? 1 : 0);
}

/* "Home, README" → ["Home", "README"]: candidate names of a folder note, in priority order. */
export function parseNoteNames(text) {
  if (typeof text !== "string") return [];
  return [...new Set(text.split(",").map(s => s.trim().replace(/\.md$/i, "").replace(/[\\/]/g, "")).filter(Boolean))];
}

/* Folder note: <folder>/<name>.md for the first candidate name that exists among the children. */
export function folderNote(children, path, names) {
  for (const n of names || []) {
    const wanted = (path ? path + "/" : "") + n + ".md";
    if ((children || []).some(c => !c.folder && c.path === wanted)) return wanted;
  }
  return null;
}

/* Visible rows: the scope (vault root or focus) flattened according to the open folders. The scope itself is not a row.
   With note names, each folder's note is not listed: it opens from the folder row. */
export function rows(scope, { open = new Set(), childrenOf = (n) => n.children || [], noteNames = [], hideNote = true } = {}) {
  const out = [];
  const visit = (node, level) => {
    const kids = childrenOf(node) || [];
    const note = folderNote(kids, node.path, noteNames);
    const list = kids.filter(k => !(hideNote && note && k.path === note)).slice().sort(compare);
    for (const k of list) {
      if (k.folder) {
        const sub = childrenOf(k) || [];
        const subNote = folderNote(sub, k.path, noteNames);
        const visibleCount = sub.filter(x => !(hideNote && subNote && x.path === subNote)).length;
        const isOpen = open.has(k.path) && visibleCount > 0;
        out.push({ path: k.path, name: k.name, folder: true, level, open: isOpen, empty: visibleCount === 0, note: subNote, section: level === 0, parent: node.path });
        if (isOpen) visit(k, level + 1);
      } else {
        out.push({ path: k.path, name: k.name, folder: false, level, ext: (k.ext || "").toLowerCase(), parent: node.path });
      }
    }
  };
  visit(scope, 0);
  return out;
}

/* Folders to open so that `path` becomes visible inside the scope; null when it is outside. */
export function ancestorsToReveal(path, scope) {
  if (!within(path, scope) || path === scope) return null;
  const out = []; let p = parent(path);
  while (p !== scope && p !== "") { out.unshift(p); p = parent(p); }
  return out;
}

/* Recent focuses: the path first, no duplicates, capped. */
export function remember(recent, path, max = MAX_RECENT) {
  return [path, ...(recent || []).filter(r => r !== path)].slice(0, max);
}

/* Persisted settings (the plugin's data.json). Any invalid value falls back to its default. */
export const DEFAULTS = { focus: null, recent: [], folderNotes: "Home, README", density: "comfortable", restyleExplorer: true, revealActive: false, openOnStartup: true, installed: false, nexoPath: "", timer: null, timerOpen: false };
export function sanitize(d) {
  const s = { ...DEFAULTS, recent: [] };
  if (!d || typeof d !== "object") return s;
  const focus = d.focus == null ? null : normalizePath(d.focus);
  s.focus = focus ? focus : null;                  // "" (the root) is not a focus
  s.recent = Array.isArray(d.recent) ? [...new Set(d.recent.map(normalizePath).filter(Boolean))].slice(0, MAX_RECENT) : [];
  if (typeof d.folderNotes === "string") s.folderNotes = parseNoteNames(d.folderNotes).join(", ");
  if (d.density === "compact" || d.density === "comfortable") s.density = d.density;
  for (const k of ["restyleExplorer", "revealActive", "openOnStartup", "installed", "timerOpen"]) if (typeof d[k] === "boolean") s[k] = d[k];
  if (typeof d.nexoPath === "string") s.nexoPath = d.nexoPath.trim();
  if (d.timer && typeof d.timer === "object") s.timer = d.timer;   // checked by the timer
  return s;
}

/* Apply a rename or move: focus, recent focuses and open folders follow the folder. Returns whether anything changed. */
export function followRename(state, open, from, to) {
  let changed = false;
  if (state.focus && within(state.focus, from)) { state.focus = renamePath(state.focus, from, to); changed = true; }
  const rec = state.recent.map(r => renamePath(r, from, to));
  if (rec.some((r, i) => r !== state.recent[i])) { state.recent = [...new Set(rec)]; changed = true; }
  if (open) for (const o of [...open]) if (within(o, from)) { open.delete(o); open.add(renamePath(o, from, to)); changed = true; }
  return changed;
}

/* Focus state against the vault: inactive, active, or missing (deleted, moved outside Obsidian, or not loaded yet).
   A missing focus is kept: if the folder comes back (undo, git, sync) it recovers by itself. */
export function situation(focus, isFolder) {
  if (!focus) return { state: "inactive", scope: "" };
  return isFolder(focus) ? { state: "active", scope: focus } : { state: "missing", scope: null };
}

/* Tree keyboard (WAI-ARIA tree pattern). Returns { index, action } with action ∈ open | toggle | expand | collapse | null. */
export function key(list, i, k) {
  const n = list.length; if (!n) return { index: -1, action: null };
  i = Math.max(0, Math.min(i, n - 1)); const r = list[i];
  switch (k) {
    case "ArrowDown": return { index: Math.min(i + 1, n - 1), action: null };
    case "ArrowUp": return { index: Math.max(i - 1, 0), action: null };
    case "Home": return { index: 0, action: null };
    case "End": return { index: n - 1, action: null };
    case "ArrowRight":
      if (!r.folder || r.empty) return { index: i, action: null };
      return r.open ? { index: Math.min(i + 1, n - 1), action: null } : { index: i, action: "expand" };
    case "ArrowLeft": {
      if (r.folder && r.open) return { index: i, action: "collapse" };
      for (let j = i - 1; j >= 0; j--) if (list[j].level === r.level - 1) return { index: j, action: null };
      return { index: i, action: null };
    }
    case "Enter": return { index: i, action: r.folder ? (r.note ? "open" : "toggle") : "open" };
    case " ": return { index: i, action: r.folder ? "toggle" : "open" };
    default: return { index: i, action: null };
  }
}

/* Type-ahead: the next row (cyclic, from i+1) whose name starts with the text, ignoring case and accents. */
export function typeahead(list, i, text) {
  const plain = (s) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const t = plain(text); if (!t || !list.length) return -1;
  for (let k = 1; k <= list.length; k++) {
    const j = (i + k) % list.length;
    const name = list[j].folder ? splitIndex(list[j].name).text : list[j].name;
    if (plain(name).startsWith(t) || plain(list[j].name).startsWith(t)) return j;
  }
  return -1;
}

/* Size of the scope for the status line: folders, notes (.md) and other files, recursively. Folder notes count as notes. */
export function countScope(scope, childrenOf = (n) => n.children || []) {
  const c = { folders: 0, notes: 0, files: 0 };
  const visit = (node) => {
    for (const k of childrenOf(node) || []) {
      if (k.folder) { c.folders++; visit(k); }
      else if ((k.ext || "").toLowerCase() === "md") c.notes++;
      else c.files++;
    }
  };
  visit(scope);
  return c;
}

/* Quick-switch strip: recent focuses that still exist, the current one included, capped at `max`. */
export function quickFocuses(recent, focus, exists, max = 4) {
  const list = (recent || []).filter(r => r && exists(r));
  if (focus && exists(focus) && !list.includes(focus)) list.unshift(focus);
  return list.slice(0, max);
}
