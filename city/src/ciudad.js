/* Construcción completa de la ciudad a partir de una instantánea del entorno real. Puro JavaScript (sin three.js).
   Lo usan el plugin de Obsidian, la página independiente y las pruebas: una sola tubería para los tres. */
import { PERFIL } from "./perfil.js";
import { adaptar, firma } from "./adaptador.js";
import { crearModelo } from "./modelo.js";
import { generarUrbanismo, memoriaVacia } from "./urbanismo.js";
import { generarEdificios } from "./arquitectura.js";
import { indiceEspacial, generarTrafico, generarAmbiental } from "./trafico.js";

export { memoriaVacia, firma };

export function construir(instantanea, memoria = memoriaVacia(), correspondencias = PERFIL) {
  const t0 = performance.now();
  const org = adaptar(instantanea, correspondencias);
  const modelo = crearModelo(org);
  const urb = generarUrbanismo(modelo, memoria);
  const edificios = generarEdificios(urb, modelo);
  const idx = indiceEspacial(edificios);
  const trafico = generarTrafico(modelo, edificios, idx, urb);
  const ambiental = generarAmbiental(urb, edificios);
  const alturaMinima = (x, z) => Math.max(urb.suelo(x, z) + 4, idx.techoEn(x, z, 3) + 5);
  return { org, modelo, urb, edificios, idx, trafico, ambiental, alturaMinima, memoria: urb.memoria, firma: firma(org), tiempos: { generacionMs: Math.round(performance.now() - t0) } };
}

/* Renombrar o mover en la memoria: traslada lotes y ángulos de una ruta (o carpeta) a otra, sin regenerar nada. */
export function renombrarEnMemoria(memoria, vieja, nueva) {
  const mover = (obj, pref) => { for (const k of Object.keys(obj)) { const sin = k.startsWith(pref) ? k.slice(pref.length) : null; if (sin === null) continue; for (const [a, b] of [[vieja, nueva], [vieja + "/", nueva + "/"]]) if (sin === a || (a.endsWith("/") && sin.startsWith(a))) { obj[pref + b + sin.slice(a.length)] = obj[k]; delete obj[k]; break; } } };
  mover(memoria.lotes || {}, ""); mover(memoria.nucleos || {}, "n:");
  return memoria;
}

/* Reconciliación al abrir: si un archivo se movió con Nexo cerrado (terminal, Git), su lugar se recupera emparejando
   por nombre de archivo las rutas recordadas que ya no existen con las rutas nuevas sin lugar. */
export function reconciliar(memoria, instantanea) {
  const existe = new Set(instantanea.archivos.map(a => a.ruta));
  const perdidos = Object.keys(memoria.lotes || {}).filter(k => !existe.has(k));
  if (!perdidos.length) return 0;
  const nuevos = instantanea.archivos.map(a => a.ruta).filter(r => !(r in memoria.lotes));
  const nombre = (r) => r.split("/").pop();
  let n = 0;
  for (const p of perdidos) {
    const cands = nuevos.filter(r => nombre(r) === nombre(p));
    if (cands.length === 1) { memoria.lotes[cands[0]] = memoria.lotes[p]; delete memoria.lotes[p]; nuevos.splice(nuevos.indexOf(cands[0]), 1); n++; }
  }
  return n;
}
