/* Standalone page (development and screenshots): loads a snapshot made by tools/snapshot.py from the URL in ?data=
   (default ./demo/snapshot.json, git-ignored). Inside Obsidian the city runs as the nexo-city plugin (plugin/main.js). */
import { PLANTILLA } from "./plantilla.js";
import { construir, memoriaVacia } from "./ciudad.js";
import { iniciarInteraccion } from "./interaccion.js";

const raiz = document.querySelector("#nexo");
raiz.tabIndex = 0;
raiz.innerHTML = PLANTILLA;
const params = new URLSearchParams(location.search);
const fuente = params.get("data") || "./demo/snapshot.json";

let inst = null;
try { inst = await fetch(fuente, { cache: "no-store" }).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }); }
catch (err) { raiz.insertAdjacentHTML("beforeend", `<div class="nogl">No snapshot at ${fuente}. Create one with <code>python3 city/tools/snapshot.py VAULT --out city/demo/snapshot.json</code>.</div>`); }

if (inst) {
  const C = construir(inst, memoriaVacia());
  let escena = null;
  try {
    const prueba = document.createElement("canvas");
    if (!(prueba.getContext("webgl2") || prueba.getContext("webgl"))) throw new Error("no WebGL");
    const { crearEscena } = await import("./render.js");
    escena = crearEscena(raiz.querySelector("#map"), C.urb, C.edificios, C.trafico, { alturaMinima: C.alturaMinima, ambiental: C.ambiental });
  } catch (err) {
    raiz.querySelector("#map").insertAdjacentHTML("afterbegin", `<div class="nogl">WebGL is not available: ${String(err.message || err)}</div>`);
  }
  const anfitrion = {
    abrir(n) { const ruta = n.tipo === "documento" ? n.id : n.datos.ruta; if (ruta && !n.datos.externo) location.href = `obsidian://open?vault=${encodeURIComponent(inst.boveda)}&file=${encodeURIComponent(ruta)}`; },
    ajustes: { leer: () => ({}), guardar: () => {} },
    actualizar: () => location.reload(),
    estado: `SNAPSHOT ${String(inst.generada).slice(0, 16).replace("T", " ")}`
  };
  window.__ciudad = { inst, ...C, escena, ui: iniciarInteraccion({ raiz, C, escena, anfitrion }) };
}
