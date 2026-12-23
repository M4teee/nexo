/* Tests for Nexo City i18n (city/src/i18n.js, template.js, architecture.js) and the built plugin bundle.
   Run from the repository root with macOS JavaScriptCore:
     /System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc -m city/tests/i18n.test.mjs
   Throws (non-zero exit) when any check fails. */
import { LANGUAGES, keysOf, setLanguage, detectLanguage, currentLanguage, t, childTypeLabel, resourceText } from "../src/i18n.js";
import { template } from "../src/template.js";
import { STATE_NAME, SHAPE_NAME } from "../src/architecture.js";

const nodeFs = typeof readFile !== "function" && typeof process !== "undefined" ? await import("node:fs") : null;
function readText(relPath) {
  if (typeof readFile === "function") return readFile(relPath);
  if (nodeFs) return nodeFs.readFileSync(relPath, "utf8");
  throw new Error("No file reader available in this JS runtime to read " + relPath);
}

export function runTests() {
  const res = [];
  const ok = (n, c, d = "") => res.push({ n, ok: !!c, d: c ? "" : String(d) });
  const eq = (n, a, b) => ok(n, JSON.stringify(a) === JSON.stringify(b), `${JSON.stringify(a)} !== ${JSON.stringify(b)}`);

  // 1. Dictionary symmetry and non-empty strings
  const en = keysOf("en").slice().sort();
  const es = keysOf("es").slice().sort();
  ok("en and es dictionaries are non-empty", en.length > 0 && es.length > 0, `en=${en.length} es=${es.length}`);
  const onlyEn = en.filter(k => !es.includes(k));
  const onlyEs = es.filter(k => !en.includes(k));
  ok("en and es have the exact same keys", onlyEn.length === 0 && onlyEs.length === 0,
    `onlyEn=[${onlyEn.join(",")}] onlyEs=[${onlyEs.join(",")}]`);
  ok("every language matches the English key set", LANGUAGES.every(l => JSON.stringify(keysOf(l).slice().sort()) === JSON.stringify(en)));

  setLanguage("en");
  const emptyEn = en.filter(k => typeof t(k) !== "string" || !t(k).trim());
  setLanguage("es");
  const emptyEs = es.filter(k => typeof t(k) !== "string" || !t(k).trim());
  ok("no empty values in en or es", emptyEn.length === 0 && emptyEs.length === 0,
    `emptyEn=[${emptyEn.join(",")}] emptyEs=[${emptyEs.join(",")}]`);

  // 2. Locale detection outside Obsidian (no window/localStorage -> English) and with mock localStorage
  eq("detectLanguage defaults to en without window", detectLanguage(), "en");
  eq("detectLanguage honors fallback when no window", detectLanguage("es-AR"), "es-AR");
  const prevWin = globalThis.window;
  try {
    globalThis.window = { localStorage: { getItem: (k) => k === "language" ? "es-AR" : null } };
    eq("detectLanguage reads window.localStorage language (es-AR)", detectLanguage(), "es-AR");
    setLanguage(detectLanguage());
    eq("es-AR selects Spanish", currentLanguage(), "es");
    globalThis.window = { localStorage: { getItem: () => "fr" } };
    setLanguage(detectLanguage());
    eq("non-es locale defaults to English", currentLanguage(), "en");
    globalThis.window = { localStorage: { getItem: () => null } };
    eq("null localStorage falls back to en", detectLanguage(), "en");
  } finally {
    if (prevWin === undefined) delete globalThis.window;
    else globalThis.window = prevWin;
  }

  // 3. Translation lookup and variable interpolation
  setLanguage("en");
  eq("t interpolates variables in English", t("avenueName", { name: "Alpha" }), "Avenue to Alpha");
  setLanguage("es");
  eq("t interpolates variables in Spanish", t("avenueName", { name: "Alpha" }), "Avenida a Alpha");
  eq("unknown key falls back to key name", t("noSuchKeyXYZ"), "noSuchKeyXYZ");

  // 4. Tower kind labels (singular and plural)
  const expectedKinds = [
    ["área", "area", "areas", "área", "áreas"],
    ["materia", "course", "courses", "materia", "materias"],
    ["proyecto", "project", "projects", "proyecto", "proyectos"],
    ["componente", "component", "components", "componente", "componentes"],
    ["base curricular", "curriculum", "curricula", "base curricular", "bases curriculares"],
    ["carpeta", "folder", "folders", "carpeta", "carpetas"],
    ["nota", "note", "notes", "nota", "notas"]
  ];
  for (const [raw, en1, enN, es1, esN] of expectedKinds) {
    setLanguage("en");
    eq(`childTypeLabel EN singular (${raw})`, childTypeLabel(raw, 1), en1);
    eq(`childTypeLabel EN plural (${raw})`, childTypeLabel(raw, 3), enN);
    setLanguage("es");
    eq(`childTypeLabel ES singular (${raw})`, childTypeLabel(raw, 1), es1);
    eq(`childTypeLabel ES plural (${raw})`, childTypeLabel(raw, 3), esN);
  }
  setLanguage("en");
  eq("resourceText translates built-in resources in EN", resourceText("concepto", "singular"), "concept");
  setLanguage("es");
  eq("resourceText translates built-in resources in ES", resourceText("concepto", "singular"), "concepto");

  // 5. Dynamic state/shape maps and template() markup
  setLanguage("en");
  eq("STATE_NAME reflects English", STATE_NAME["en-uso"], "In use");
  eq("SHAPE_NAME reflects English", SHAPE_NAME.aguja, "spire");
  const htmlEn = template();
  ok("template EN renders English UI and preserves key IDs",
    htmlEn.includes('id="app"') && htmlEn.includes('id="map"') && htmlEn.includes('id="dtabs"') &&
    htmlEn.includes("How to read the map") && htmlEn.includes("OVERVIEW"));
  setLanguage("es");
  eq("STATE_NAME reflects Spanish", STATE_NAME["en-uso"], "En uso");
  eq("SHAPE_NAME reflects Spanish", SHAPE_NAME.aguja, "aguja");
  const htmlEs = template();
  ok("template ES renders Spanish UI", htmlEs.includes("Cómo leer el mapa") && htmlEs.includes("RESUMEN"));
  setLanguage("en");

  // 6. Every t("...") key referenced in city sources exists in both dictionaries
  const sourceFiles = [
    "city/src/template.js",
    "city/src/interaction.js",
    "city/src/layout.js",
    "city/src/architecture.js",
    "city/plugin/main.js"
  ];
  const enSet = new Set(en), esSet = new Set(es), missing = [];
  for (const f of sourceFiles) {
    const text = readText(f);
    for (const m of text.matchAll(/\bt\(\s*"([A-Za-z0-9_]+)"/g)) {
      if (!enSet.has(m[1]) || !esSet.has(m[1])) missing.push(`${f}:${m[1]}`);
    }
  }
  ok("every t(...) key used in city sources exists in en and es", missing.length === 0, missing.join(", "));

  // 7. Built plugin bundle contains no personal/legacy references
  const bundle = readText("src/nexo/data/vault-template/.obsidian/plugins/nexo-city/main.js");
  const forbidden = ["Facultad", "99-sistema/", "Organization", "Antigravity", "modelos.json"];
  const found = forbidden.filter(w => bundle.includes(w));
  ok("built bundle contains no forbidden personal/legacy strings", found.length === 0, "found: " + found.join(", "));

  return res;
}

if (typeof window === "undefined" && typeof print === "function") {
  const r = runTests(), bad = r.filter(x => !x.ok);
  for (const x of r) print(`${x.ok ? "ok  " : "FAIL"} ${x.n}${x.ok ? "" : " · " + x.d}`);
  print(`\n${r.length - bad.length} of ${r.length} tests pass`);
  if (bad.length) throw new Error(`${bad.length} test(s) fail`);
} else if (typeof window === "undefined" && typeof process !== "undefined" && process.argv?.[1]?.endsWith("i18n.test.mjs")) {
  const r = runTests(), bad = r.filter(x => !x.ok);
  for (const x of r) console.log(`${x.ok ? "ok  " : "FAIL"} ${x.n}${x.ok ? "" : " · " + x.d}`);
  console.log(`\n${r.length - bad.length} of ${r.length} tests pass`);
  if (bad.length) process.exitCode = 1;
}
