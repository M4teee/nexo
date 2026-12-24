/* The study timer in the sidebar: a small card that counts, what it is for, and the time studied. The rules are in
   pomodoro.js and what is recorded goes through `nexo calendar`, like everything the calendar shows. The timer belongs to
   the plugin, not to the view: it goes on with the panel closed, and the status bar shows it. */
import { t } from "./i18n.js";
import { findNexo, runApi } from "./pages.js";
import { answer, changeFor, clock, follow, lessPrecise, pause, place, remaining, restore, sameTarget, settingsOf, spoken, start, stop, targets, tick } from "./pomodoro.js";

const { ItemView, Menu, Notice, setIcon } = require("obsidian");
export const TIMER_VIEW = "nexo-timer";
const MAX_WAITING = 200;      // pomodoros that wait for a calendar, or for a nexo that answers
const RETRY_MS = 60000;
const FIELDS = [["focus", 1, 180], ["short_break", 0, 60], ["long_break", 0, 120], ["rounds", 1, 12]];

export class StudyTimer {
  constructor(plugin) {
    const kept = plugin.settings.timer || {};
    this.plugin = plugin; this.views = new Set(); this.queue = Promise.resolve(); this.data = null; this.problem = null; this.sending = false; this.lastTry = 0;
    this.s = restore(kept.now); this.c = settingsOf(kept.settings);
    this.waiting = Array.isArray(kept.waiting) ? kept.waiting.filter((x) => x && Number.isFinite(x.minutes)).slice(-MAX_WAITING) : [];
  }
  keep() { this.plugin.settings.timer = { now: this.s, settings: this.c, waiting: this.waiting }; this.plugin.save(); }
  changed() { this.keep(); this.draw(); }
  draw() { this.views.forEach((v) => v.render()); this.drawStatus(); }

  /* Every second */
  beat() {
    const event = tick(this.s, this.c, Date.now());
    if (event) this.over(event); else { this.views.forEach((v) => v.count()); this.drawStatus(); }
    if (this.waiting.length && !this.sending && Date.now() - this.lastTry > RETRY_MS) this.send();
  }
  over({ over, made, ask, late }) {
    if (made) this.save(made); else this.changed();
    if (late) return;
    this.tell(ask ? t("timerAsk") : over === "focus" ? t("timerFocusOver") : t("timerBreakOver"));
  }
  tell(text) {
    new Notice("Nexo: " + text);
    if (this.c.sound) chime();
    // Obsidian is behind another window: the system says it
    try { if (!document.hasFocus() && window.Notification) new window.Notification("Nexo", { body: text, silent: true }); } catch (_) { /* not allowed here */ }
  }

  toggle() { this.s.state === "running" ? pause(this.s, Date.now()) : start(this.s, this.c, Date.now()); this.changed(); }
  leave() { const made = stop(this.s, this.c, Date.now()); if (made) { this.save(made); new Notice("Nexo: " + t("timerSaved", { n: made.minutes })); } else this.changed(); }
  reply(yes) { const made = answer(this.s, this.c, yes, Date.now()); if (made) this.save(made); else this.changed(); }
  aim(target) { this.s.target = target; this.changed(); }

  // ---------------------------------------------------------------- through nexo, one request at a time
  call(request) {
    const nexo = findNexo(this.plugin.settings.nexoPath);
    if (!nexo) return Promise.reject(new Error(t("degreeNoCli")));
    const run = this.queue.then(() => runApi(nexo, this.plugin.basePath(), request, "calendar"));
    this.queue = run.catch(() => {});
    return run;
  }
  save(made) {
    this.waiting.push(made);
    this.waiting = this.waiting.slice(-MAX_WAITING);
    this.changed();
    return this.send();
  }
  /* What waits is sent in order and leaves the list only when Nexo has it. Its key keeps a second try from counting twice. */
  async send() {
    if (this.sending) return;
    this.sending = true; this.lastTry = Date.now();
    try {
      while (this.waiting.length) {
        const made = this.waiting[0], res = await this.call({ path: "/api/change", op: changeFor(made), yes: true });
        if (res && res.ok !== false) this.waiting.shift();
        else if (/^No (session|content item|subject|project) /.test((res && res.error) || "")) this.waiting[0] = lessPrecise(made);
        else throw new Error((res && res.error) || t("degreeOld"));
        this.keep();
      }
    } catch (_) { /* it stays, and is sent again later */ }
    this.sending = false;
    await this.refresh();
  }
  async refresh() {
    try {
      const res = await this.call({ path: "/api/focus" });
      if (!res || res.ok === false || (res.set_up !== false && !res.timer)) throw new Error((res && res.error) || t("degreeOld"));
      this.data = res.set_up === false ? null : res;
      this.problem = res.set_up === false ? t("timerNoCalendar") : null;
      if (this.data) { this.c = settingsOf(res.timer); if (this.s.state === "idle") this.s.target = follow(this.s.target, res); this.keep(); }
    } catch (e) { this.problem = String(e.message || e); }
    this.draw();
  }
  async configure(values) {
    this.c = settingsOf({ ...this.c, ...values });
    this.changed();
    try {
      const res = await this.call({ path: "/api/change", op: { action: "settings", pomodoro: this.c }, yes: true });
      if (res && res.ok === false) new Notice("Nexo: " + res.error);
    } catch (e) { new Notice("Nexo: " + String(e.message || e)); }
  }
  /* The calendar changed outside the timer: an agent recorded something or revised the plan */
  onVaultChange(path) {
    const folder = this.data && this.data.folder;
    if (!folder || !path || !path.startsWith(folder + "/") || this.sending || !this.views.size) return;
    clearTimeout(this.reading); this.reading = setTimeout(() => this.refresh(), 800);
  }
  drawStatus() {
    const el = this.status; if (!el) return;
    const on = this.s.state !== "idle";
    el.toggleClass("is-on", on);
    if (on) el.setText(`${clock(remaining(this.s, this.c, Date.now()))}${this.s.state === "paused" ? " ❙❙" : ""} · ${this.s.phase === "focus" ? this.s.target.label || t("timerFocus") : t("timerBreak")}`);
  }
}

/* Two short notes, made here: no sound file */
function chime() {
  try {
    const audio = new window.AudioContext();
    [[660, 0], [880, .18]].forEach(([tone, at]) => {
      const wave = audio.createOscillator(), level = audio.createGain(), from = audio.currentTime + at;
      wave.frequency.value = tone; level.gain.setValueAtTime(.12, from); level.gain.exponentialRampToValueAtTime(.001, from + .5);
      wave.connect(level); level.connect(audio.destination); wave.start(from); wave.stop(from + .5);
    });
    setTimeout(() => audio.close(), 1200);
  } catch (_) { /* no sound here */ }
}

export class TimerView extends ItemView {
  constructor(leaf, plugin) { super(leaf); this.plugin = plugin; this.timer = plugin.timer; this.editing = false; }
  getViewType() { return TIMER_VIEW; }
  getDisplayText() { return t("timerTitle"); }
  getIcon() { return "timer"; }
  async onOpen() {
    this.contentEl.addClass("nexo-timer");
    this.timer.views.add(this);
    this.render();
    this.timer.waiting.length ? this.timer.send() : this.timer.refresh();
  }
  async onClose() { this.timer.views.delete(this); }

  /* Only the count: once a second */
  count() {
    if (!this.time) return;
    const { s, c } = this.timer, left = remaining(s, c, Date.now()), total = s.state === "idle" ? left : s.length || 1;
    this.time.setText(clock(left));
    const on = s.state === "idle" ? 0 : Math.round((1 - left / total) * this.bar.children.length);
    [...this.bar.children].forEach((el, n) => el.toggleClass("is-on", n < on));
  }
  render() {
    const root = this.contentEl, { s, c, data } = this.timer, focus = s.phase === "focus";
    if (this.editing && root.querySelector(".nexo-timer-set")) return this.count();   // never under the user's fingers
    const active = root.contains(document.activeElement) ? document.activeElement.getAttribute("data-key") : null;
    root.empty();
    const card = root.createDiv({ cls: "nexo-timer-card" + (s.state === "running" ? " is-running" : "") });
    const head = card.createDiv({ cls: "nexo-timer-head" });
    const chip = head.createSpan({ cls: "nexo-nav-chip" });
    chip.createSpan({ cls: "nexo-nav-dot" + (s.state === "running" ? (focus ? " is-ok" : " is-rest") : "") });
    chip.createSpan({ text: s.state === "paused" ? t("timerPaused") : focus ? t("timerFocus") : s.phase === "long_break" ? t("timerLongBreak") : t("timerBreak") });
    const at = place(s, c), rounds = head.createSpan({ cls: "nexo-timer-rounds", attr: { role: "img", "aria-label": t("timerRound", { a: at + 1, b: c.rounds }) } });
    for (let n = 0; n < c.rounds; n++) rounds.createEl("i", { cls: n < at || (n === at && !focus) ? "is-on" : n === at ? "is-now" : "" });
    this.tool(head, "gear", this.editing ? "x" : "settings-2", t("timerSettings"), () => { this.editing = !this.editing; root.empty(); this.render(); });
    if (this.editing) { this.time = null; this.settings(card); return; }

    this.time = card.createDiv({ cls: "nexo-timer-time", attr: { role: "timer" } });
    this.bar = card.createDiv({ cls: "nexo-timer-bar", attr: { "aria-hidden": "true" } });
    for (let n = 0; n < 25; n++) this.bar.createEl("i");
    const pick = card.createEl("button", { cls: "nexo-timer-for", attr: { "data-key": "for", "aria-haspopup": "menu", "aria-label": `${t("timerFor")}: ${s.target.label || t("timerNothing")}` } });
    pick.createSpan({ cls: "nexo-timer-name" + (s.target.label ? "" : " is-none"), text: s.target.label || t("timerChoose") });
    setIcon(pick.createSpan({ cls: "nexo-timer-caret" }), "chevron-down");
    pick.onclick = (ev) => this.menu(ev, pick);
    const row = card.createDiv({ cls: "nexo-timer-actions" });
    if (s.state === "ask") {
      card.insertBefore(Object.assign(document.createElement("p"), { className: "nexo-timer-note", textContent: t("timerAskText") }), row);
      this.action(row, "yes", t("timerCount"), () => this.timer.reply(true), true);
      this.action(row, "no", t("timerDiscard"), () => this.timer.reply(false));
    } else {
      this.action(row, "go", s.state === "running" ? t("timerPause") : s.state === "paused" ? t("timerResume") : focus ? t("timerStart") : t("timerRest"), () => this.timer.toggle(), s.state !== "running");
      if (s.state !== "idle" || !focus) this.action(row, "end", focus ? t("timerStop") : t("timerSkip"), () => this.timer.leave());
    }
    this.count();
    this.studied(root);
    if (active) { const el = root.querySelector(`[data-key="${active}"]`); if (el) el.focus(); }
  }
  tool(parent, key, icon, label, onclick) {
    const el = parent.createEl("button", { cls: "nexo-nav-close", attr: { "aria-label": label, "data-key": key } });
    setIcon(el, icon); el.onclick = onclick;
    return el;
  }
  action(parent, key, label, onclick, primary) {
    const el = parent.createEl("button", { cls: "nexo-nav-action" + (primary ? " is-primary" : ""), text: label, attr: { "data-key": key } });
    el.onclick = onclick;
  }
  /* One line with today and the week, which opens to the time of each subject */
  studied(root) {
    const { data, problem, waiting } = this.timer, box = root.createDiv({ cls: "nexo-timer-stats" });
    if (waiting.length && (problem || !data)) box.createEl("p", { cls: "nexo-timer-note", text: t("timerWaiting", { n: waiting.length }) });
    if (problem) box.createEl("p", { cls: "nexo-timer-note", text: problem });
    if (!data) return;
    const planned = data.subjects.reduce((n, x) => n + x.planned_week, 0), open = Boolean(this.plugin.settings.timerOpen);
    const line = box.createEl("button", { cls: "nexo-timer-line", attr: { "aria-expanded": String(open), "data-key": "more" } });
    const fact = (label, value) => { const el = line.createSpan({ cls: "nexo-timer-fact" }); el.createSpan({ cls: "k", text: label }); el.createSpan({ text: value }); };
    fact(t("timerToday"), spoken(data.today.minutes));
    fact(t("timerWeek"), planned ? `${data.week.pomodoros}/${planned}` : spoken(data.week.minutes));
    line.createSpan({ cls: "nexo-timer-more", text: open ? "−" : "+" });
    line.onclick = () => { this.plugin.settings.timerOpen = !open; this.plugin.save(); this.render(); };
    if (!open) return;
    const rows = [...data.subjects.filter((x) => !x.archived && (x.week.pomodoros || x.planned_week || x.week.minutes)), ...data.projects.filter((x) => x.week.minutes)];
    const list = box.createDiv({ cls: "nexo-timer-rows" });
    for (const x of rows) {
      const row = list.createDiv({ cls: "nexo-timer-row" }), need = Math.max(x.planned_week || 0, x.week.pomodoros), ticks = Math.min(need, 14);
      row.createSpan({ cls: "nexo-timer-name", text: x.name });
      row.createSpan({ cls: "k", text: x.planned_week ? `${x.week.pomodoros}/${x.planned_week}` : spoken(x.week.minutes) });
      const bar = row.createDiv({ cls: "nexo-timer-ticks", attr: { "aria-hidden": "true" } });
      for (let n = 0; n < ticks; n++) bar.createEl("i", { cls: n < Math.round(x.week.pomodoros / need * ticks) ? "is-on" : "" });
      if (x.behind) row.createSpan({ cls: "nexo-timer-late", text: t("timerBehind", { n: x.behind }) });
    }
    if (!rows.length) list.createEl("p", { cls: "nexo-timer-note", text: t("timerNoWeek") });
    const total = list.createDiv({ cls: "nexo-timer-row is-total" });
    total.createSpan({ text: t("timerTotal") });
    total.createSpan({ cls: "k", text: spoken(data.total.minutes) });
    this.action(box.createDiv({ cls: "nexo-timer-actions" }), "calendar", t("timerSeeAll"), () => { this.plugin.keepForPage("nexo-calendar-go", "time"); this.plugin.openApp("calendar"); });
  }
  menu(ev, anchor) {
    const menu = new Menu(), { s, data } = this.timer, found = data ? targets(data) : [], add = (title, target, icon) => menu.addItem((it) => {
      it.setTitle(title).setChecked?.(sameTarget(target, s.target));
      if (icon) it.setIcon(icon);
      it.onClick(() => this.timer.aim(target));
    });
    let group = null;
    for (const x of found) {
      if (group && group !== x.group) menu.addSeparator();
      group = x.group;
      add(x.group === "today" ? `${t("timerNow")} · ${x.target.label} · ${x.done}/${x.needed}` : x.target.label, x.target);
    }
    if (found.length) menu.addSeparator();
    add(t("timerNothing"), {});
    const at = anchor.getBoundingClientRect();
    menu.showAtPosition({ x: at.left, y: at.bottom + 2 });
  }
  settings(card) {
    const { c } = this.timer, form = card.createEl("form", { cls: "nexo-timer-set" }), inputs = {};
    for (const [key, min, max] of FIELDS) {
      const row = form.createEl("label"); row.createSpan({ text: t("timer_" + key) });
      inputs[key] = row.createEl("input", { attr: { type: "number", min, max, required: "", "data-key": key } });
      inputs[key].value = String(c[key]);
    }
    for (const key of ["auto", "sound"]) {
      const row = form.createEl("label", { cls: "is-check" }); row.createSpan({ text: t("timer_" + key) });
      inputs[key] = row.createEl("input", { attr: { type: "checkbox", "data-key": key } });
      inputs[key].checked = c[key];
    }
    form.createEl("button", { cls: "nexo-nav-action is-primary", text: t("timerApply"), attr: { type: "submit", "data-key": "apply" } });
    form.onsubmit = (ev) => {
      ev.preventDefault();
      const values = Object.fromEntries(FIELDS.map(([key, min, max]) => [key, Math.min(max, Math.max(min, Math.round(Number(inputs[key].value)) || min))]));
      this.editing = false; this.contentEl.empty();
      this.timer.configure({ ...values, auto: inputs.auto.checked, sound: inputs.sound.checked });
    };
    inputs.focus.focus();
  }
}
