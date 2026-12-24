/* The study timer as pure logic: no DOM, no clock of its own, no Obsidian. `s` is the state that the plugin keeps in its
   data.json, `c` the user's settings and `now` the time in milliseconds. It keeps when the phase ends, not a count of
   seconds, so it is right after a pause, a slow window or a restart. */

export const USUAL = { focus: 25, short_break: 5, long_break: 15, rounds: 4, auto: false, sound: true };
const PHASES = ["focus", "short_break", "long_break"], STATES = ["idle", "running", "paused", "ask"];
const LATE_MS = 90000;   // a focus that ended longer ago than this, with nobody counting, is asked about
const MINUTE = 60000;

export const fresh = () => ({ phase: "focus", state: "idle", length: 0, ends: 0, left: 0, began: 0, round: 0, day: "", target: {} });

/* What was kept, or a timer that has not started if it makes no sense */
export function restore(kept) {
  const s = fresh();
  if (!kept || typeof kept !== "object" || !PHASES.includes(kept.phase) || !STATES.includes(kept.state)) return s;
  for (const key of ["length", "ends", "left", "began", "round"]) if (Number.isFinite(kept[key]) && kept[key] >= 0) s[key] = kept[key];
  if (kept.state === "idle" || s.length > 0) { s.phase = kept.phase; s.state = kept.state; }
  if (typeof kept.day === "string") s.day = kept.day;
  if (kept.target && typeof kept.target === "object" && !Array.isArray(kept.target)) s.target = kept.target;
  return s;
}

export function settingsOf(given) {
  const c = { ...USUAL };
  for (const [key, usual] of Object.entries(USUAL)) if (given && typeof given[key] === typeof usual) c[key] = given[key];
  return c;
}
const pad = (n) => String(n).padStart(2, "0");
export const dayOf = (ms) => { const d = new Date(ms); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`; };
export const hourOf = (ms) => { const d = new Date(ms); return `${pad(d.getHours())}:${pad(d.getMinutes())}`; };
export const clock = (ms) => { const total = Math.max(0, Math.ceil(ms / 1000)); return `${pad(Math.floor(total / 60))}:${pad(total % 60)}`; };
export const spoken = (minutes) => (minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h${minutes % 60 ? " " + pad(minutes % 60) : ""}`);

/* Milliseconds left of this phase */
export function remaining(s, c, now) {
  if (s.state === "running") return Math.max(0, s.ends - now);
  if (s.state === "paused") return s.left;
  return s.state === "ask" ? 0 : c[s.phase] * MINUTE;
}
/* Which pomodoro of the series is this one: 0 is the first */
export const place = (s, c) => (s.phase === "focus" ? s.round % c.rounds : (s.round - 1 + c.rounds) % c.rounds);

export function start(s, c, now) {
  if (s.state === "paused") { s.ends = now + s.left; s.state = "running"; return; }
  if (s.state !== "idle") return;
  if (s.day !== dayOf(now)) { s.day = dayOf(now); s.round = 0; s.phase = "focus"; }   // a new day starts a new series
  s.length = c[s.phase] * MINUTE; s.ends = now + s.length; s.began = now; s.state = "running";
}
export function pause(s, now) {
  if (s.state !== "running") return;
  s.left = Math.max(0, s.ends - now); s.state = "paused";
}
function next(s, c, phase, now) {
  s.phase = phase !== "focus" && !c[phase] ? "focus" : phase;
  s.state = "idle";
  if (c.auto) start(s, c, now);
}
const block = (s, minutes, complete) => ({ minutes, complete, date: dayOf(s.began), start: hourOf(s.began), key: "t" + s.began, ...s.target });

/* A focus that is over: the pomodoro to record */
function finish(s, c, now) {
  const made = block(s, Math.max(1, Math.round(s.length / MINUTE)), true);
  s.round++;
  next(s, c, s.round % c.rounds ? "short_break" : "long_break", now);
  return made;
}
/* Called every second. Answers {over: phase, made?: pomodoro} when a phase ends, {over, ask: true} when it ended while
   nobody was counting (Obsidian was closed or the computer slept), or null. */
export function tick(s, c, now) {
  if (s.state !== "running" || now < s.ends) return null;
  const over = s.phase, late = now - s.ends > LATE_MS;
  if (over !== "focus") { if (late) { s.phase = "focus"; s.state = "idle"; } else next(s, c, "focus", now); return { over, late }; }
  if (late) { s.state = "ask"; return { over, ask: true }; }
  return { over, made: finish(s, c, now) };
}
/* The answer to "did you study it?" */
export function answer(s, c, yes, now) {
  if (s.state !== "ask") return null;
  const made = yes ? finish(s, { ...c, auto: false }, now) : null;
  if (!yes) { s.phase = "focus"; s.state = "idle"; }
  return made;
}
/* Leave this phase. A focus of a minute or more is time studied, though not a whole pomodoro. */
export function stop(s, c, now) {
  const focus = s.phase === "focus" && ["running", "paused"].includes(s.state);
  const minutes = focus ? Math.floor((s.length - remaining(s, c, now)) / MINUTE) : 0;
  const made = minutes ? block(s, minutes, false) : null;
  s.phase = "focus"; s.state = "idle";
  return made;
}
/* The changes to send for a pomodoro. A target that no longer exists must not lose the time: each retry says less. */
export function changeFor(made) {
  const { subject, session, item, project, label, ...rest } = made;
  const target = session ? { session } : item ? { item } : subject ? { subject } : project ? { project } : {};
  return { action: "pomodoro", ...rest, ...target };
}
export function lessPrecise(made) {
  const { session, item, project, subject, ...rest } = made;
  return (session || item) && subject ? { ...rest, subject } : rest;
}
/* What the timer can be for, in the order of the menu: today's sessions, then each subject with what comes next, projects */
export function targets(data) {
  const names = new Map((data.subjects || []).map((x) => [x.id, x.name])), found = [];
  for (const x of data.sessions || []) found.push({ group: "today", done: x.done, needed: x.needed, target: { session: x.session, subject: x.subject, label: `${names.get(x.subject) || x.subject} · ${x.title}` } });
  for (const x of data.subjects || []) {
    if (x.archived) continue;
    found.push({ group: "subjects", target: { ...(x.next && x.next.session ? { session: x.next.session } : x.next ? { item: x.next.item } : {}), subject: x.id, label: x.next ? `${x.name} · ${x.next.title}` : x.name } });
  }
  for (const x of data.projects || []) if (x.active) found.push({ group: "projects", target: { project: x.id, label: x.name } });
  return found;
}
/* The same thing to study, whatever session or content it was yesterday */
export const sameTarget = (a, b) => ["session", "item", "subject", "project"].every((key) => (a || {})[key] === (b || {})[key]);
/* A session that is finished, or was yesterday's, gives way to what comes next in its subject */
export function follow(target, data) {
  if (!target || !target.subject || !(target.session || target.item)) return target || {};
  const found = targets(data), same = found.find((x) => sameTarget(x.target, target));
  const next = same || found.find((x) => x.group === "subjects" && x.target.subject === target.subject);
  return next ? next.target : target;
}
