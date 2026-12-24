/* What every Nexo page shares: language, drawing helpers, storage, theme and the way to reach Nexo.
   `localapp.py` serves this before each page's own app.js, as it does with page-base.css. */
"use strict";

function nexoPage(name, STR) {
  // Inside Obsidian the Nexo plugin hosts the page: it answers the API through the nexo command line instead of a local
  // server, and passes Obsidian's language and theme. In a browser there is no host.
  const HOST = window.NEXO_HOST || null;
  const LANG = ((HOST && HOST.lang) || navigator.language || "en").toLowerCase().startsWith("es") ? "es" : "en";
  const root = document.documentElement;
  root.lang = LANG;
  const t = (key, vars) => {
    let text = STR[LANG][key] ?? STR.en[key] ?? key;
    for (const [k, v] of Object.entries(vars || {})) text = text.split("{" + k + "}").join(String(v));
    return text;
  };

  // ---------------------------------------------------------------- elements (text never becomes markup)
  const NS = ["http:", "", "www.w3.org", "2000", "svg"].join("/");   // an XML namespace identifier, never fetched
  const PROPERTIES = ["checked", "selected", "disabled"];
  const kidsOf = (kids) => kids.flat(Infinity).filter((kid) => kid != null && kid !== false);
  function add(el, ...kids) {
    for (const kid of kidsOf(kids)) el.append(kid instanceof Node ? kid : String(kid));
    return el;
  }
  function put(el, ...kids) { el.replaceChildren(); return add(el, ...kids); }
  function h(tag, attrs, ...kids) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null || v === false) continue;
      if (k === "class") el.className = v;
      else if (k === "style") el.style.cssText = v;   // CSSOM, allowed by the page's style-src 'self' policy
      else if (k === "dataset") Object.assign(el.dataset, v);
      else if (PROPERTIES.includes(k)) el[k] = Boolean(v);
      else if (k === "value") el.value = String(v);
      else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v === true ? "" : String(v));
    }
    return add(el, ...kids);
  }
  function s(tag, attrs) {
    const el = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null) continue;
      if (k === "style") el.style.cssText = v; else el.setAttribute(k, String(v));
    }
    return el;
  }
  /* One stroke in a square of `size` */
  function shape(size, d, attrs) {
    const svg = s("svg", { viewBox: `0 0 ${size} ${size}`, "aria-hidden": "true", ...(size === 24 ? { class: "i" } : {}) });
    svg.append(s("path", { d, ...attrs }));
    return svg;
  }
  const MARK = [[12, 3], [7.5, 7.5], [16.5, 7.5], [3, 12], [12, 12], [21, 12], [7.5, 16.5], [16.5, 16.5], [12, 21]];
  function mark() {
    const svg = s("svg", { viewBox: "0 0 24 24", class: "mark", "aria-hidden": "true" });
    for (const [x, y] of MARK) svg.append(s("rect", { x: x - 1.8, y: y - 1.8, width: 3.6, height: 3.6, transform: `rotate(45 ${x} ${y})` }));
    return svg;
  }
  /* A dialog takes its name from its own heading, so a screen reader says what was opened */
  function showDialog(dialog, box) {
    const title = box.querySelector("h2");
    dialog.replaceChildren(box);
    dialog.setAttribute("aria-label", title ? title.textContent : document.title);
    dialog.showModal();
  }
  /* Says a short text to a screen reader: what was selected, not the whole panel that shows it */
  const live = h("div", { class: "said", role: "status" });
  function say(text) {
    if (!live.isConnected) document.body.append(live);
    if (live.textContent !== text) live.textContent = text;
  }
  /* The user's day, not the one in Greenwich */
  function localDate(now = new Date()) {
    return [now.getFullYear(), now.getMonth() + 1, now.getDate()].map((n) => String(n).padStart(2, "0")).join("-");
  }
  const fold = (text) => String(text || "").normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

  // ---------------------------------------------------------------- storage (a page may run where there is none)
  const storage = (area) => ({
    get(k) { try { return window[area].getItem(k); } catch (e) { return null; } },
    set(k, v) { try { window[area].setItem(k, v); } catch (e) { /* no storage here */ } },
  });
  const store = storage("localStorage"), session = storage("sessionStorage");

  // ---------------------------------------------------------------- theme: Obsidian's inside it, the user's choice in a browser
  const themeKey = `nexo-${name}-theme`;
  function setTheme(next) {
    root.dataset.theme = next;
    if (!HOST) store.set(themeKey, next);
  }
  const toggleTheme = () => setTheme(root.dataset.theme === "light" ? "dark" : "light");
  root.dataset.theme = (HOST && HOST.theme) || store.get(themeKey)
    || (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark");

  // ---------------------------------------------------------------- the rail: the parts of Nexo first, the same on every page, then the page's tools
  const SUN = "M10 2.5v1.5M10 16v1.5M2.5 10H4M16 10h1.5M4.7 4.7l1 1M14.3 14.3l1 1M4.7 15.3l1-1M14.3 5.7l1-1M10 6.5a3.5 3.5 0 1 0 0 7a3.5 3.5 0 1 0 0-7";
  const PARTS = (HOST && HOST.parts) || [];     // in a browser each page has its own address, and there is nothing to go to
  const hasPart = (id) => PARTS.some((part) => part.id === id);
  function railButton(d, label, onclick, pressed, pip) {
    return h("button", { class: "ic", type: "button", "aria-label": label, "aria-pressed": pressed == null ? null : String(!!pressed), onclick },
      shape(20, d), pip ? h("span", { class: "pip" }) : null, h("span", { class: "tip" }, label));
  }
  function partButton({ id, label, icon, open }) {
    const el = railButton(icon, label, open ? null : () => HOST.go(id));
    if (open) { el.setAttribute("aria-current", "page"); el.classList.add("brk"); }
    return el;
  }
  const railOf = (...tools) => [PARTS.length > 1 ? [PARTS.map(partButton), h("hr")] : null, tools, h("div", { class: "grow" }), h("hr"),
    railButton(SUN, LANG === "es" ? "Tema" : "Theme", toggleTheme)].flat(Infinity).filter(Boolean);

  // ---------------------------------------------------------------- requests
  const token = (() => {   // it arrives in the address and leaves it at once
    const key = `nexo-${name}-token`, m = /token=([^&]+)/.exec(location.hash);
    if (!m) return session.get(key) || "";
    session.set(key, m[1]);
    history.replaceState(null, "", location.pathname);
    return m[1];
  })();
  async function api(path, body) {
    if (HOST) return HOST.api(path, body || null);
    const headers = { "X-Nexo-Token": token };
    const res = await fetch(path, body ? { method: "POST", body: JSON.stringify(body), headers: { "Content-Type": "application/json", ...headers } } : { headers });
    return res.json();
  }
  const GONE = LANG === "es" ? "Nexo no responde. Si cerraste el panel, pedile a tu agente que lo abra otra vez." : "Nexo does not answer. If you closed the panel, ask your agent to open it again.";
  /* Like api, but a failure is an answer too: { ok: false, error } */
  async function call(path, body) {
    try { return (await api(path, body)) || { ok: false, error: "No answer" }; }
    catch (err) {
      if (err instanceof TypeError && !HOST) return { ok: false, error: GONE };
      return { ok: false, error: String((err && err.message) || err) };
    }
  }
  return { HOST, LANG, t, h, s, add, put, shape, mark, showDialog, say, localDate, fold, store, session, setTheme, toggleTheme, railButton, railOf, hasPart, api, call };
}
