import { adaptar } from '../src/adaptador.js';
import { PERFIL, combinarPerfil } from '../src/perfil.js';
import { construir, memoriaVacia, renombrarEnMemoria } from '../src/ciudad.js';

let checks = 0;
function assert(condition, message) {
  checks++;
  if (!condition) throw new Error(message);
}
function snap(paths) {
  return { boveda: 'Test', generada: '2026-12-20', archivos: paths.map(item => typeof item === 'string'
    ? { ruta: item, tam: 100, mtime: 0, props: {}, enlaces: [] }
    : { tam: 100, mtime: 0, props: {}, enlaces: [], ...item }) };
}
function island(org, id) { return [...org.focos, ...org.soporte].find(item => item.id === id); }
function standard(paths) { return adaptar(snap(paths), PERFIL); }

function standardLayout() {
  const org = standard(['00-System/Templates/a.md', '00-System/Indexes/b.md', '30-Knowledge/A/n.md', '20-Projects/P.md', '40-References/R.md', '10-Inbox/I.md', '50-Resources/f.pdf', '90-Archive/2020/a.md', 'Home.md']);
  assert(org.focos.map(x => x.id).sort().join(',') === 'knowledge,projects', 'standard focus islands');
  for (const id of ['references', 'inbox', 'resources', 'archive', 'home']) assert(!!island(org, id), `missing ${id}`);
  assert(org.taller.id === 'workshop' && org.taller.carpeta === '00-System/', 'workshop folder');
  assert(org.taller.hijos.some(x => x.nombre === 'templates') && org.taller.hijos.some(x => x.nombre === 'indexes'), 'workshop components');
}
function projectStates() {
  const org = standard([{ruta:'20-Projects/Active.md',props:{status:'active'}},{ruta:'20-Projects/Paused.md',props:{status:'paused'}},{ruta:'20-Projects/Done.md',props:{status:'done'}},'20-Projects/Review.md']);
  assert(island(org,'projects').hijos.map(x=>x.estado).sort().join(',') === 'en-uso,pausado,sin-revisar,terminado', 'project note states');
}
function typedKnowledge() {
  const org = standard([{ruta:'30-Knowledge/Science/a.md',props:{type:'concept'}},{ruta:'30-Knowledge/Science/b.md',props:{type:'tool'}},{ruta:'30-Knowledge/Science/c.md',props:{type:'research'}}]);
  const groups=island(org,'knowledge').hijos[0].grupos.map(x=>x.recurso).sort().join(',');
  assert(groups==='concepto,herramienta,investigacion','knowledge type groups');
}
function unknownFolders() {
  const org=standard(['Work/Alpha/a.md','Loose/a.md']);
  assert(island(org,'c-work').clase==='foco' && island(org,'c-work').hijos[0].nombre==='Alpha','unknown focus folder');
  assert(island(org,'c-loose').clase==='soporte','unknown support folder');
}
function depthOverride() {
  const p=combinarPerfil(PERFIL,{islands:{School:{kind:'focus',children:'folders',depth:2}}});
  const o=adaptar(snap(['School/Active/Math/n.md']),p), n=o.focos[0].hijos[0];
  assert(n.nombre==='Math' && n.carpeta==='School/Active/Math','depth override');
}
function hiddenOverride() {
  const p=combinarPerfil(PERFIL,{islands:{'90-Archive':{hidden:true}}});
  assert(!island(adaptar(snap(['90-Archive/a.md']),p),'archive'),'hidden island override');
}
function workshopSkills() {
  const p=combinarPerfil(PERFIL,{workshop:{folder:'Meta'}}), o=adaptar(snap(['30-Knowledge/A/n.md',{ruta:'Meta/Skills/Research/SKILL.md',props:{name:'Research',description:'works on Knowledge'}}]),p);
  assert(o.taller.carpeta==='Meta/' && o.prompts.length===1 && o.prompts[0].recorre.includes('knowledge') && o.hangar==='n:Meta/Skills','workshop skill');
}
function emptyVault() { const o=standard([]); assert(!o.focos.length&&!o.soporte.length&&o.avisos.length,'empty vault warning'); }
function rootFiles() { const o=standard(['Home.md','AGENTS.md','a.md']); assert(island(o,'home').ruta==='Home.md'&&island(o,'home').archivos.reglas==='AGENTS.md','root files'); }
function hiddenPaths() { const o=standard(['.obsidian/x.json','A/.git/y.md','A/.z.md','A/visible.md']); assert(o.conteo.archivos===1,'hidden paths ignored'); }
function unicodeNames() { const o=standard(['30-Knowledge/Ciencia y Técnica/Ñandú.md']); assert(o.focos[0].hijos[0].nombre==='Ciencia y Técnica','unicode names'); }
function links() { const o=adaptar(snap([{ruta:'30-Knowledge/A/n.md',enlaces:['20-Projects/P.md']},'30-Knowledge/Home.md','20-Projects/P.md']),PERFIL); assert(o.relaciones.length===1&&o.relaciones[0].conteo===1,'index link excluded'); }
function determinism() { const s=snap(['30-Knowledge/A/n.md','20-Projects/P.md']),a=construir(s),b=construir(s); assert(a.firma===b.firma&&JSON.stringify(a.edificios.slice(0,50).map(x=>[x.x,x.z]))===JSON.stringify(b.edificios.slice(0,50).map(x=>[x.x,x.z])),'determinism'); }
function memory() { const a=construir(snap(['30-Knowledge/A/n.md'])), b=construir(snap(['30-Knowledge/A/n.md','30-Knowledge/B/new.md']),a.memoria); const old=a.edificios.find(x=>x.nodo==='30-Knowledge/A/n.md'), next=b.edificios.find(x=>x.nodo==='30-Knowledge/A/n.md'); assert(old&&next&&old.x===next.x&&old.z===next.z,'memory preserves building positions'); const m=memoriaVacia();m.lotes['30-Knowledge/Old/a.md']={x:1,z:2};renombrarEnMemoria(m,'30-Knowledge/Old','30-Knowledge/New');assert(m.lotes['30-Knowledge/New/a.md'],'memory rename'); }
function courses() {
  const files = ['25-Courses/Algebra/Home.md', '25-Courses/Algebra/theory/vectors.md', '25-Courses/Algebra/sources/slides.pdf', '25-Courses/History/Home.md', '30-Knowledge/A/n.md'];
  const org = standard(files), c = island(org, 'courses');
  assert(c && org.focos.includes(c) && c.hijos.map(x => x.nombre).sort().join(',') === 'Algebra,History', 'courses island with one tower per course');
  const city = construir(snap(files)), isl = city.urb.islas;
  assert(isl.every((A, i) => isl.every((B, j) => i === j || Math.hypot(A.centro[0] - B.centro[0], A.centro[1] - B.centro[1]) >= A.radio + B.radio)), 'islands do not overlap');
}
for (const test of [courses,standardLayout,projectStates,typedKnowledge,unknownFolders,depthOverride,hiddenOverride,workshopSkills,emptyVault,rootFiles,hiddenPaths,unicodeNames,links,determinism,memory]) test();
(typeof print === "function" ? print : console.log)(`ok ${checks}`);
