/* Runs one scenario of tests/test_pages.py: the page talks to the real API of a synthetic vault through this process's
   input and output, one JSON line per message. */
const say = (o) => print("@@" + JSON.stringify(o));
const answer = () => JSON.parse(readline());
const failures = [];
function check(ok, message) { if (!ok) failures.push(message); }
const settle = async () => { for (let i = 0; i < 60; i++) await null; };
const $ = (s) => document.querySelector(s), $$ = (s) => document.querySelectorAll(s);
const text = () => document.body.textContent;
/* The clickable element whose accessible name or text is (or starts with) `name` */
function named(name, tag = "button") {
  const label = (el) => (el.getAttribute("aria-label") || el.textContent.trim()).toLowerCase();
  name = name.toLowerCase();
  const all = $$(tag).filter((el) => !el.closest("[hidden]"));
  const found = all.find((el) => label(el) === name) || all.find((el) => label(el).startsWith(name));
  if (!found) throw new Error(`no ${tag} named "${name}"; there are: ${all.map(label).join(" | ").slice(0, 900)}`);
  return found;
}
async function click(name, tag) { const el = typeof name === "string" ? named(name, tag) : name; fire(el, "click"); await settle(); return el; }
async function submit(form) { fire(form, "submit"); await settle(); }
/* Obsidian gives the page an api function; a browser reaches the local server with fetch and the token of the address. */
if (typeof SERVED === "string") {
  location.hash = "#token=" + SERVED;
  globalThis.fetch = async (path, options) => {
    say({ request: Object.assign({ path }, options.body ? JSON.parse(options.body) : {}), method: options.method || "GET", headers: options.headers });
    const body = answer(); return { ok: true, status: 200, json: async () => body, text: async () => JSON.stringify(body) };
  };
} else window.NEXO_HOST = { lang: PAGE_LANG, theme: "dark", api: async (path, body) => { say({ request: Object.assign({ path }, body || {}) }); return answer(); } };
for (const [tag, id] of [["div", "loading"], ["div", "app"], ["dialog", "dialog"]]) {
  const el = document.createElement(tag); el.setAttribute("id", id); if (id === "app") el.hidden = true; document.body.append(el);
}
