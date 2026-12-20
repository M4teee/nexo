/* Modelo lógico → grafo de nodos (V2.0). Puro JavaScript, sin three.js ni geometría.
   Nodo = { id, tipo, nombre, padre, hijos[], isla, datos }. Tipos:
     isla      foco, soporte o taller (id corto: "knowledge")
     nucleo    materia, área, proyecto, base curricular o componente del taller (id "n:<carpeta o ficha>")
     recurso   grupo de documentos de un mismo tipo dentro de un núcleo o una isla (id "g:<carpeta>#<clave>")
     documento un archivo real (id = su ruta en la bóveda)
     relacion  enlaces explícitos agregados entre dos islas (id "rel:<a>-<b>")
     prompt    una skill de la bóveda, del hangar del taller (id "prompt:<nombre>")
   Es la única fuente para paneles, resaltado y rutas: la ciudad solo lo dibuja. */

export function crearModelo(org, alcance = null) {
  const nodos = new Map();
  const add = (n) => { nodos.set(n.id, { hijos: [], ...n }); return nodos.get(n.id); };
  const islas = [...org.focos, ...org.soporte, org.taller];
  const enAlcance = (id) => !alcance || alcance.includes(id);

  const agregarGrupos = (cont, padre, I) => {
    for (const G of cont.grupos) {
      const R = org.recursos[G.recurso] || org.recursos.documento;
      add({ id: G.id, tipo: "recurso", recurso: G.recurso, nombre: G.nombre + (padre.tipo === "nucleo" ? ` · ${padre.nombre}` : ""), padre: padre.id, isla: I.id, datos: { ...R, clave: G.clave } });
      padre.hijos.push(G.id);
      for (const d of G.documentos) { add({ id: d.id, tipo: "documento", recurso: G.recurso, nombre: d.nombre, padre: G.id, isla: I.id, datos: d }); nodos.get(G.id).hijos.push(d.id); }
    }
  };
  for (const I of islas) {
    const nI = add({ id: I.id, tipo: "isla", clase: I.clase, nombre: I.nombre, padre: null, isla: I.id, datos: I });
    for (const N of I.hijos) {
      const nN = add({ id: N.id, tipo: "nucleo", nombre: N.nombre, padre: I.id, isla: I.id, datos: { ...N, tipoHijo: N.tipoHijo || I.tipoHijo, estado: N.estado || I.estado } });
      nI.hijos.push(N.id);
      agregarGrupos(N, nN, I);
    }
    agregarGrupos(I, nI, I);
  }
  for (const r of org.relaciones) add({ id: `rel:${r.id}`, tipo: "relacion", nombre: r.nombre, padre: null, isla: null, datos: r });

  // Las portadas (Home.md, README de Carrera, fichas) pertenecen a su isla o núcleo: se buscan por ruta
  const porRuta = new Map();
  for (const n of nodos.values()) if ((n.tipo === "isla" || n.tipo === "nucleo") && n.datos.ruta) porRuta.set(n.datos.ruta, n.id);
  // documents whose id differs from their path (none in the default adapter; kept for custom adapters)
  for (const n of nodos.values()) if (n.tipo === "documento" && n.datos?.ruta && n.datos.ruta !== n.id) porRuta.set(n.datos.ruta, n.id);
  const nodoDeRuta = (r) => nodos.has(r) ? r : porRuta.get(r) || null;
  // Índice de enlaces explícitos (salientes y entrantes), por ruta
  const salen = new Map(), entran = new Map();
  for (const l of org.enlaces) {
    if (!nodoDeRuta(l.de) || !nodoDeRuta(l.a)) continue;
    if (!salen.has(l.de)) salen.set(l.de, []); salen.get(l.de).push(l.a);
    if (!entran.has(l.a)) entran.set(l.a, []); entran.get(l.a).push(l.de);
  }

  // Prompts: salen del hangar de skills del taller y visitan los lugares donde intervienen
  const hangar = org.hangar || null;
  const ordenIds = (a, b) => a < b ? -1 : a > b ? 1 : 0;
  const resolver = (dest) => {
    const [isla, rec] = dest.split(":");
    if (!nodos.has(isla)) return null;
    if (!rec) return isla;
    const grupos = [...nodos.values()].filter(n => n.tipo === "recurso" && n.isla === isla && n.recurso === rec && n.hijos.length).map(n => n.id).sort(ordenIds);
    if (!grupos.length) return null;
    const g = nodos.get(grupos[0]); return g.hijos[Math.floor(g.hijos.length / 2)];   // un documento representativo del primer grupo
  };
  for (const p of org.prompts) {
    const destinos = [nodos.has(hangar) ? hangar : null, ...p.recorre.map(resolver)].filter(Boolean);
    add({ id: `prompt:${p.id}`, tipo: "prompt", nombre: p.id, padre: nodos.has(hangar) ? hangar : null, isla: null, datos: { ...p, destinos: [...new Set(destinos)], modelo: p.tarea ? org.modelos[p.tarea] : null } });
  }

  const get = (id) => nodos.get(id);
  const prompts = () => [...nodos.values()].filter(n => n.tipo === "prompt");
  /* ¿El prompt interviene en este nodo? Según lo documentado (recorre), no según la ruta concreta del vehículo. */
  function tocaA(p, id) {
    const n = get(id); if (!n) return false;
    if (id === hangar) return true;
    const rec = p.datos.recorre;
    if (n.tipo === "isla" || n.tipo === "nucleo") return rec.some(d => d.split(":")[0] === n.isla);
    if (n.tipo === "recurso" || n.tipo === "documento") return rec.includes(`${n.isla}:${n.recurso}`);
    return p.datos.destinos.includes(id);
  }
  const relacionesDe = (id) => { const isla = get(id)?.isla; return org.relaciones.filter(r => r.de === isla || r.a === isla).map(r => `rel:${r.id}`); };
  const rutaDe = (n) => n.tipo === "documento" ? (n.datos?.ruta || n.id) : n.datos?.ruta;
  const enlacesDe = (id) => { const n = get(id), r = n && rutaDe(n); return r ? { salen: [...new Set((salen.get(r) || []).map(nodoDeRuta))].filter(x => x && x !== id), entran: [...new Set((entran.get(r) || []).map(nodoDeRuta))].filter(x => x && x !== id) } : { salen: [], entran: [] }; };
  function relacionados(id) {
    const n = get(id); if (!n) return [];
    const out = new Set();
    if (n.tipo === "isla") for (const r of org.relaciones) { if (r.de === id) out.add(r.a); if (r.a === id) out.add(r.de); }
    if (n.tipo === "relacion") { out.add(n.datos.de); out.add(n.datos.a); }
    if (n.tipo === "prompt") n.datos.destinos.forEach(d => out.add(d));
    const e = enlacesDe(id); [...e.salen, ...e.entran].forEach(k => out.add(k));
    if (n.tipo !== "prompt" && n.tipo !== "relacion") for (const p of prompts()) if (tocaA(p, id)) out.add(p.id);
    out.delete(id);
    return [...out];
  }
  const ancestros = (id) => { const out = []; let n = get(id); while (n && n.padre) { out.push(n.padre); n = get(n.padre); } return out; };
  const descendientes = (id) => { const out = []; const pila = [...(get(id)?.hijos || [])]; while (pila.length) { const k = pila.pop(); out.push(k); pila.push(...(get(k)?.hijos || [])); } return out; };
  const documentos = () => [...nodos.values()].filter(n => n.tipo === "documento");

  return { org, nodos, get, islas: islas.filter(I => enAlcance(I.id)), todasLasIslas: islas, enAlcance, relacionados, relacionesDe, ancestros, descendientes, prompts, tocaA, enlacesDe, nodoDeRuta, documentos, rutaDe, hangar };
}
