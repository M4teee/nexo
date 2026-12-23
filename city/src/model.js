/* Logical model → graph of nodes (V2.0). Plain JavaScript, no three.js or geometry.
   Node = { id, type, name, parent, children[], island, data }. Types (values of `type`):
     isla      focus, support or workshop island (short id: "knowledge")
     nucleo    tower: course, area, project, curriculum or workshop component (id "n:<folder or note>")
     recurso   group of documents of one type inside a tower or an island (id "g:<folder>#<key>")
     documento a real file (id = its path in the vault)
     relacion  explicit links between two islands, added up (id "rel:<a>-<b>")
     prompt    a skill of the vault, from the workshop's hangar (id "prompt:<name>")
   It is the only source for panels, highlighting and routes: the city only draws it. */

export function createModel(org, scope = null) {
  const nodes = new Map();
  const add = (n) => { nodes.set(n.id, { children: [], ...n }); return nodes.get(n.id); };
  const islands = [...org.focusIslands, ...org.supportIslands, org.workshop];
  const inScope = (id) => !scope || scope.includes(id);

  const addGroups = (cont, parent, I) => {
    for (const G of cont.groups) {
      const R = org.resources[G.resource] || org.resources.documento;
      add({ id: G.id, type: "recurso", resource: G.resource, name: G.name + (parent.type === "nucleo" ? ` · ${parent.name}` : ""), parent: parent.id, island: I.id, data: { ...R, key: G.key } });
      parent.children.push(G.id);
      for (const d of G.documents) { add({ id: d.id, type: "documento", resource: G.resource, name: d.name, parent: G.id, island: I.id, data: d }); nodes.get(G.id).children.push(d.id); }
    }
  };
  for (const I of islands) {
    const nI = add({ id: I.id, type: "isla", kind: I.kind, name: I.name, parent: null, island: I.id, data: I });
    for (const N of I.children) {
      const nN = add({ id: N.id, type: "nucleo", name: N.name, parent: I.id, island: I.id, data: { ...N, childType: N.childType || I.childType, state: N.state || I.state } });
      nI.children.push(N.id);
      addGroups(N, nN, I);
    }
    addGroups(I, nI, I);
  }
  for (const r of org.relations) add({ id: `rel:${r.id}`, type: "relacion", name: r.name, parent: null, island: null, data: r });

  // Index notes (Home.md, a degree's README, project notes) belong to their island or tower: they are found by path
  const byPath = new Map();
  for (const n of nodes.values()) if ((n.type === "isla" || n.type === "nucleo") && n.data.path) byPath.set(n.data.path, n.id);
  // documents whose id differs from their path (none in the default adapter; kept for custom adapters)
  for (const n of nodes.values()) if (n.type === "documento" && n.data?.path && n.data.path !== n.id) byPath.set(n.data.path, n.id);
  const nodeOfPath = (r) => nodes.has(r) ? r : byPath.get(r) || null;
  // Index of explicit links (outgoing and incoming), by path
  const outgoing = new Map(), incoming = new Map();
  for (const l of org.links) {
    if (!nodeOfPath(l.from) || !nodeOfPath(l.to)) continue;
    if (!outgoing.has(l.from)) outgoing.set(l.from, []); outgoing.get(l.from).push(l.to);
    if (!incoming.has(l.to)) incoming.set(l.to, []); incoming.get(l.to).push(l.from);
  }

  // Prompts: they leave the workshop's skills hangar and visit the places they work on
  const hangar = org.hangar || null;
  const compareIds = (a, b) => a < b ? -1 : a > b ? 1 : 0;
  const resolveStop = (dest) => {
    const [island, rec] = dest.split(":");
    if (!nodes.has(island)) return null;
    if (!rec) return island;
    const groups = [...nodes.values()].filter(n => n.type === "recurso" && n.island === island && n.resource === rec && n.children.length).map(n => n.id).sort(compareIds);
    if (!groups.length) return null;
    const g = nodes.get(groups[0]); return g.children[Math.floor(g.children.length / 2)];   // a representative document of the first group
  };
  for (const p of org.prompts) {
    const stops = [nodes.has(hangar) ? hangar : null, ...p.visits.map(resolveStop)].filter(Boolean);
    add({ id: `prompt:${p.id}`, type: "prompt", name: p.id, parent: nodes.has(hangar) ? hangar : null, island: null, data: { ...p, stops: [...new Set(stops)], model: p.task ? org.models[p.task] : null } });
  }

  const get = (id) => nodes.get(id);
  const prompts = () => [...nodes.values()].filter(n => n.type === "prompt");
  /* Does the prompt work on this node? According to what is documented (visits), not to the actual route of the vehicle. */
  function touches(p, id) {
    const n = get(id); if (!n) return false;
    if (id === hangar) return true;
    const rec = p.data.visits;
    if (n.type === "isla" || n.type === "nucleo") return rec.some(d => d.split(":")[0] === n.island);
    if (n.type === "recurso" || n.type === "documento") return rec.includes(`${n.island}:${n.resource}`);
    return p.data.stops.includes(id);
  }
  const relationsOf = (id) => { const island = get(id)?.island; return org.relations.filter(r => r.from === island || r.to === island).map(r => `rel:${r.id}`); };
  const pathOf = (n) => n.type === "documento" ? (n.data?.path || n.id) : n.data?.path;
  const linksOf = (id) => { const n = get(id), r = n && pathOf(n); return r ? { outgoing: [...new Set((outgoing.get(r) || []).map(nodeOfPath))].filter(x => x && x !== id), incoming: [...new Set((incoming.get(r) || []).map(nodeOfPath))].filter(x => x && x !== id) } : { outgoing: [], incoming: [] }; };
  function related(id) {
    const n = get(id); if (!n) return [];
    const out = new Set();
    if (n.type === "isla") for (const r of org.relations) { if (r.from === id) out.add(r.to); if (r.to === id) out.add(r.from); }
    if (n.type === "relacion") { out.add(n.data.from); out.add(n.data.to); }
    if (n.type === "prompt") n.data.stops.forEach(d => out.add(d));
    const e = linksOf(id); [...e.outgoing, ...e.incoming].forEach(k => out.add(k));
    if (n.type !== "prompt" && n.type !== "relacion") for (const p of prompts()) if (touches(p, id)) out.add(p.id);
    out.delete(id);
    return [...out];
  }
  const ancestors = (id) => { const out = []; let n = get(id); while (n && n.parent) { out.push(n.parent); n = get(n.parent); } return out; };
  const descendants = (id) => { const out = []; const stack = [...(get(id)?.children || [])]; while (stack.length) { const k = stack.pop(); out.push(k); stack.push(...(get(k)?.children || [])); } return out; };
  const documents = () => [...nodes.values()].filter(n => n.type === "documento");

  return { org, nodes, get, islands: islands.filter(I => inScope(I.id)), allIslands: islands, inScope, related, relationsOf, ancestors, descendants, prompts, touches, linksOf, nodeOfPath, documents, pathOf, hangar };
}
