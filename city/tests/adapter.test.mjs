import { adapt } from '../src/adapter.js';
import { PROFILE, mergeProfile } from '../src/profile.js';
import { signAt } from '../src/architecture.js';
import { buildCity, emptyMemory, renameInMemory } from '../src/city.js';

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
function island(org, id) { return [...org.focusIslands, ...org.supportIslands].find(item => item.id === id); }
function standard(paths) { return adapt(snap(paths), PROFILE); }

function standardLayout() {
  const org = standard(['00-System/Templates/a.md', '00-System/Indexes/b.md', '30-Knowledge/A/n.md', '20-Projects/P.md', '40-References/R.md', '10-Inbox/I.md', '50-Resources/f.pdf', '90-Archive/2020/a.md', 'Home.md']);
  assert(org.focusIslands.map(x => x.id).sort().join(',') === 'knowledge,projects', 'standard focus islands');
  for (const id of ['references', 'inbox', 'resources', 'archive', 'home']) assert(!!island(org, id), `missing ${id}`);
  assert(org.workshop.id === 'workshop' && org.workshop.folder === '00-System/', 'workshop folder');
  assert(org.workshop.children.some(x => x.name === 'templates') && org.workshop.children.some(x => x.name === 'indexes'), 'workshop components');
}
function projectStates() {
  const org = standard([{ruta:'20-Projects/Active.md',props:{status:'active'}},{ruta:'20-Projects/Paused.md',props:{status:'paused'}},{ruta:'20-Projects/Done.md',props:{status:'done'}},'20-Projects/Review.md']);
  assert(island(org,'projects').children.map(x=>x.state).sort().join(',') === 'en-uso,pausado,sin-revisar,terminado', 'project note states');
}
function typedKnowledge() {
  const org = standard([{ruta:'30-Knowledge/Science/a.md',props:{type:'concept'}},{ruta:'30-Knowledge/Science/b.md',props:{type:'tool'}},{ruta:'30-Knowledge/Science/c.md',props:{type:'research'}}]);
  const groups=island(org,'knowledge').children[0].groups.map(x=>x.resource).sort().join(',');
  assert(groups==='concepto,herramienta,investigacion','knowledge type groups');
}
function unknownFolders() {
  const org=standard(['Work/Alpha/a.md','Loose/a.md']);
  assert(island(org,'c-work').kind==='foco' && island(org,'c-work').children[0].name==='Alpha','unknown focus folder');
  assert(island(org,'c-loose').kind==='soporte','unknown support folder');
}
function depthOverride() {
  const p=mergeProfile(PROFILE,{islands:{School:{kind:'focus',children:'folders',depth:2}}});
  const o=adapt(snap(['School/Active/Math/n.md']),p), n=o.focusIslands[0].children[0];
  assert(n.name==='Math' && n.folder==='School/Active/Math','depth override');
}
function hiddenOverride() {
  const p=mergeProfile(PROFILE,{islands:{'90-Archive':{hidden:true}}});
  assert(!island(adapt(snap(['90-Archive/a.md']),p),'archive'),'hidden island override');
}
function workshopSkills() {
  const p=mergeProfile(PROFILE,{workshop:{folder:'Meta'}}), o=adapt(snap(['30-Knowledge/A/n.md',{ruta:'Meta/Skills/Research/SKILL.md',props:{name:'Research',description:'works on Knowledge'}}]),p);
  assert(o.workshop.folder==='Meta/' && o.prompts.length===1 && o.prompts[0].visits.includes('knowledge') && o.hangar==='n:Meta/Skills','workshop skill');
}
function emptyVault() { const o=standard([]); assert(!o.focusIslands.length&&!o.supportIslands.length&&o.warnings.length,'empty vault warning'); }
function rootFiles() { const o=standard(['Home.md','AGENTS.md','a.md']); assert(island(o,'home').path==='Home.md'&&island(o,'home').files.rules==='AGENTS.md','root files'); }
function hiddenPaths() { const o=standard(['.obsidian/x.json','A/.git/y.md','A/.z.md','A/visible.md']); assert(o.count.files===1,'hidden paths ignored'); }
function unicodeNames() { const o=standard(['30-Knowledge/Ciencia y Técnica/Ñandú.md']); assert(o.focusIslands[0].children[0].name==='Ciencia y Técnica','unicode names'); }
function links() { const o=adapt(snap([{ruta:'30-Knowledge/A/n.md',enlaces:['20-Projects/P.md']},'30-Knowledge/Home.md','20-Projects/P.md']),PROFILE); assert(o.relations.length===1&&o.relations[0].count===1,'index link excluded'); }
function determinism() { const s=snap(['30-Knowledge/A/n.md','20-Projects/P.md']),a=buildCity(s),b=buildCity(s); assert(a.signature===b.signature&&JSON.stringify(a.buildings.slice(0,50).map(x=>[x.x,x.z]))===JSON.stringify(b.buildings.slice(0,50).map(x=>[x.x,x.z])),'determinism'); }
function signs() { const signs=buildCity(snap(['25-Courses/A/n.md','30-Knowledge/A/n.md','20-Projects/P.md','10-Inbox/i.md'])).buildings.flatMap(e=>e.parts.filter(p=>p.signType)); assert(signs.length>3,'signs exist'); for(const p of signs){const at=signAt(p),[nx,nz]=p.normal,out=(at[0]-p.c[0])*nx+(at[2]-p.c[2])*nz; assert(out>(nx?p.s[0]:p.s[2])/2,'the text of a sign is in front of its panel: '+p.text);} }
function memory() { const a=buildCity(snap(['30-Knowledge/A/n.md'])), b=buildCity(snap(['30-Knowledge/A/n.md','30-Knowledge/B/new.md']),a.memory); const old=a.buildings.find(x=>x.node==='30-Knowledge/A/n.md'), next=b.buildings.find(x=>x.node==='30-Knowledge/A/n.md'); assert(old&&next&&old.x===next.x&&old.z===next.z,'memory preserves building positions'); const m=emptyMemory();m.lotes['30-Knowledge/Old/a.md']={x:1,z:2};renameInMemory(m,'30-Knowledge/Old','30-Knowledge/New');assert(m.lotes['30-Knowledge/New/a.md'],'memory rename'); }
function courses() {
  const files = ['25-Courses/Algebra/Home.md', '25-Courses/Algebra/theory/vectors.md', '25-Courses/Algebra/sources/slides.pdf', '25-Courses/History/Home.md', '30-Knowledge/A/n.md'];
  const org = standard(files), c = island(org, 'courses');
  assert(c && org.focusIslands.includes(c) && c.children.map(x => x.name).sort().join(',') === 'Algebra,History', 'courses island with one tower per course');
  const city = buildCity(snap(files)), isl = city.plan.islands;
  assert(isl.every((A, i) => isl.every((B, j) => i === j || Math.hypot(A.center[0] - B.center[0], A.center[1] - B.center[1]) >= A.radius + B.radius)), 'islands do not overlap');
}
function partialProfile() {
  const files = ['Lab/Alpha/a.md', '30-Knowledge/A/n.md', '00-System/Skills/x/SKILL.md'];
  const extra = {islands:{Lab:{kind:'focus',children:'folders',layout:{bearing:40}}}};
  assert(island(adapt(snap(files), mergeProfile(PROFILE, extra)), 'c-lab').name === 'Lab', 'an island without a name takes its folder');
  const city = buildCity(snap(files), emptyMemory(), mergeProfile(PROFILE, extra));
  assert(city.plan.islands.every(I => I.center.every(Number.isFinite)), 'a partial layout keeps the other defaults');
}
for (const test of [partialProfile,courses,standardLayout,projectStates,typedKnowledge,unknownFolders,depthOverride,hiddenOverride,workshopSkills,emptyVault,rootFiles,hiddenPaths,unicodeNames,links,determinism,signs,memory]) test();
(typeof print === "function" ? print : console.log)(`ok ${checks}`);
