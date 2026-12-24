/* The part of the DOM that Nexo's pages use, so their behaviour can be tested without a browser (tests/test_pages.py).
   No layout: every size is a constant. A page that needs something missing here fails loudly. */
(function (global) {
  "use strict";
  const kebab = (k) => k.replace(/[A-Z]/g, (c) => "-" + c.toLowerCase());
  const SIMPLE = /([#.]?[\w-]+)|\[([\w-]+)(?:="([^"]*)")?\]/g;

  class Node {
    constructor() { this.childNodes = []; this.parentNode = null; }
    get firstChild() { return this.childNodes[0] || null; }
    get nextSibling() { const l = this.parentNode ? this.parentNode.childNodes : []; return l[l.indexOf(this) + 1] || null; }
    get isConnected() { let n = this; while (n.parentNode) n = n.parentNode; return n === document.documentElement; }
    get textContent() { return this.childNodes.map((c) => c.textContent).join(""); }
    set textContent(v) { this.replaceChildren(...(v === "" || v == null ? [] : [String(v)])); }
    contains(other) { for (let n = other; n; n = n.parentNode) if (n === this) return true; return false; }
    remove() { if (this.parentNode) { const l = this.parentNode.childNodes; l.splice(l.indexOf(this), 1); this.parentNode = null; } }
    _put(at, kids) {
      for (const kid of kids) {
        const node = kid instanceof Node ? kid : new Text(String(kid));
        node.remove(); this.childNodes.splice(at++, 0, node); node.parentNode = this;
      }
    }
    append(...kids) { this._put(this.childNodes.length, kids); }
    appendChild(kid) { this.append(kid); return kid; }
    prepend(...kids) { this._put(0, kids); }
    insertBefore(kid, ref) { this._put(ref ? this.childNodes.indexOf(ref) : this.childNodes.length, [kid]); return kid; }
    after(...kids) { this.parentNode._put(this.parentNode.childNodes.indexOf(this) + 1, kids); }
    replaceChildren(...kids) { for (const c of [...this.childNodes]) c.remove(); this.append(...kids); }
  }
  class Text extends Node {
    constructor(text) { super(); this.data = text; }
    get textContent() { return this.data; }
  }
  class Element extends Node {
    constructor(tag) {
      super(); this.localName = tag; this.tagName = tag.toUpperCase(); this.attributes = {}; this.listeners = {};
      this.scrollTop = this.scrollLeft = 0; this.clientWidth = this.offsetWidth = 1200; this.clientHeight = this.offsetHeight = 700;
      const el = this, name = (k) => "data-" + kebab(k);
      this.dataset = new Proxy({}, { get: (_, k) => el.attributes[name(k)], has: (_, k) => name(k) in el.attributes,
        set: (_, k, v) => { el.attributes[name(k)] = String(v); return true; }, deleteProperty: (_, k) => delete el.attributes[name(k)] });
      this.style = { setProperty(k, v) { this[k] = String(v); }, getPropertyValue(k) { return this[k] || ""; } };
      this.classList = { _: () => el.className.split(/\s+/).filter(Boolean),
        add(...c) { el.className = [...new Set([...this._(), ...c])].join(" "); }, contains(c) { return this._().includes(c); },
        remove(...c) { el.className = this._().filter((x) => !c.includes(x)).join(" "); },
        toggle(c, on) { on = on === undefined ? !this.contains(c) : on; on ? this.add(c) : this.remove(c); return on; } };
    }
    get children() { return this.childNodes.filter((n) => n instanceof Element); }
    get className() { return this.attributes.class || ""; }
    set className(v) { this.attributes.class = String(v); }
    getAttribute(k) { return k in this.attributes ? this.attributes[k] : null; }
    setAttribute(k, v) { this.attributes[k] = String(v); }
    removeAttribute(k) { delete this.attributes[k]; }
    addEventListener(type, fn) { (this.listeners[type] = this.listeners[type] || []).push(fn); }
    removeEventListener(type, fn) { this.listeners[type] = (this.listeners[type] || []).filter((f) => f !== fn); }
    getBoundingClientRect() { return { left: 0, top: 0, right: 200, bottom: 40, width: 200, height: 40, x: 0, y: 0 }; }
    focus() { document.activeElement = this; }
    blur() { document.activeElement = document.body; }
    select() {} scrollIntoView() {} setPointerCapture() {}
    showModal() { this.open = true; }
    close() { this.open = false; fire(this, "close"); }
    matches(selector) {
      return selector.split(",").some((one) => {
        const steps = one.trim().split(/\s+/); let el = this;
        if (!one_(el, steps.pop())) return false;
        while (steps.length) { const s = steps.pop(); do el = el.parentNode; while (el && !one_(el, s)); if (!el) return false; }
        return true;
      });
    }
    closest(selector) { for (let el = this; el instanceof Element; el = el.parentNode) if (el.matches(selector)) return el; return null; }
    querySelectorAll(selector) { const out = []; const walk = (n) => { for (const c of n.children) { if (c.matches(selector)) out.push(c); walk(c); } }; walk(this); return out; }
    querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
    get value() {
      if (this._value !== undefined) return this._value;
      if (this.localName === "select") { const all = this.querySelectorAll("option"), on = all.find((o) => o.selected) || all[0]; return on ? on.value : ""; }
      if (this.localName === "option") return "value" in this.attributes ? this.attributes.value : this.textContent;
      return this.localName === "textarea" ? this.textContent : this.attributes.value || "";
    }
    set value(v) { this._value = String(v); }
  }
  for (const name of ["checked", "disabled", "selected", "hidden", "open"]) Object.defineProperty(Element.prototype, name, {
    get() { return name in this.attributes; }, set(v) { if (v) this.attributes[name] = ""; else delete this.attributes[name]; } });
  function one_(el, selector) {
    if (!(el instanceof Element)) return false;
    let ok = true;
    for (const m of selector.matchAll(SIMPLE)) {
      if (m[2]) ok = ok && m[2] in el.attributes && (m[3] === undefined || el.attributes[m[2]] === m[3]);
      else if (m[1][0] === ".") ok = ok && el.classList.contains(m[1].slice(1));
      else if (m[1][0] === "#") ok = ok && el.attributes.id === m[1].slice(1);
      else ok = ok && el.localName === m[1].toLowerCase();
    }
    return ok;
  }
  function make(tag) {
    const el = new Element(tag);
    if (tag !== "form") return el;
    // form.name and form.elements.name give the control with that name
    const named = (k) => typeof k === "string" ? el.querySelectorAll("input, select, textarea").find((c) => c.attributes.name === k || c.attributes.id === k) : undefined;
    Object.defineProperty(el, "elements", { get: () => new Proxy({}, { get: (_, k) => named(k) }) });
    return new Proxy(el, { get: (o, k) => { const v = Reflect.get(o, k, o); if (v !== undefined) return typeof v === "function" ? v.bind(o) : v; return named(k); },
      set: (o, k, v) => { o[k] = v; return true; } });
  }
  /* Dispatch an event through the ancestors, then document and window */
  function fire(target, type, init) {
    const ev = Object.assign({ type, target, defaultPrevented: false, stopped: false, button: 0, clientX: 10, clientY: 10,
      dataTransfer: { data: {}, setData(k, v) { this.data[k] = v; }, getData(k) { return this.data[k] || ""; } },
      preventDefault() { this.defaultPrevented = true; }, stopPropagation() { this.stopped = true; } }, init);
    for (let n = target; n && !ev.stopped; n = n.parentNode) { ev.currentTarget = n; for (const fn of [...(n.listeners && n.listeners[type] || [])]) fn.call(n, ev); }
    if (!ev.stopped) for (const fn of [...(document.listeners[type] || []), ...(window.listeners[type] || [])]) fn(ev);
    return ev;
  }
  const holder = () => ({ listeners: {}, addEventListener: Element.prototype.addEventListener, removeEventListener: Element.prototype.removeEventListener });
  const document = Object.assign(holder(), { documentElement: make("html"), body: make("body"), createElement: (t) => make(t.toLowerCase()),
    createElementNS: (_, t) => make(t), createTextNode: (t) => new Text(t), execCommand: () => true, elementFromPoint: () => null,
    getElementById: (id) => document.documentElement.querySelector("#" + id),
    querySelector: (s) => document.documentElement.querySelector(s), querySelectorAll: (s) => document.documentElement.querySelectorAll(s) });
  document.documentElement.append(document.body); document.activeElement = document.body;
  const storage = () => ({ data: {}, getItem(k) { return k in this.data ? this.data[k] : null; }, setItem(k, v) { this.data[k] = String(v); }, removeItem(k) { delete this.data[k]; } });
  const window = Object.assign(global, holder(), { document, Node, Element, HTMLElement: Element, innerWidth: 1280, innerHeight: 800,
    localStorage: storage(), sessionStorage: storage(), location: { hash: "", pathname: "/", href: "/" },
    history: { places: [null], at: 0, replaceState(state) { this.places[this.at] = state; }, pushState(state) { this.places.splice(++this.at, 99, state); },
      back() { fire(window, "popstate", { state: this.places[--this.at] }); } }, matchMedia: () => ({ matches: false, addEventListener() {} }), requestAnimationFrame: (fn) => Promise.resolve().then(fn),
    setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, clearInterval() {} });
  Object.defineProperty(global, "navigator", { value: { language: "en", clipboard: { writeText: async () => {} } }, configurable: true, writable: true });
  window.window = window;
  global.fire = fire; global.make = make;
})(globalThis);
