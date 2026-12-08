import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
const {createEngine, observations, validateDetections} = await import('./engine.mjs').catch(() => ({}));
assert.equal(typeof createEngine,'function','engine must expose createEngine');
const readZipScript = `import json,zipfile; z=zipfile.ZipFile('Paket-Visi-Ruang-Makan.zip'); print(json.dumps([json.loads(z.read('data/events/fixtures/expected.json')),z.read('data/events/fixtures/observations.csv').decode()]))`;
let rawZip;
for (const py of ['python3', 'python']) {
 try { rawZip = execFileSync(py, ['-c', readZipScript], {encoding:'utf8'}); break; } catch {}
}
if (!rawZip) throw new Error('Python interpreter (python3 or python) not found');
const [spec,csv]=JSON.parse(rawZip);
for(const [id,{expected}] of Object.entries(spec.cases)){
 // ZIP expects disappearance to close item cases. New policy requires positive confirmation.
 const e=createEngine(spec.profile_s);
 for(const row of csv.trim().split(/\r?\n/).slice(1)){
  const [which,t,zone,people,ware,item,spill,visible]=row.split(',');
  if(which===id)e.step(+t,[{zone,people:+people,seated:+people,ware:+ware,item:+item,spill:+spill,visible:!!+visible}]);
 }
 assert.deepEqual(e.events.map(({kind,zone,open_s,close_s})=>({kind,zone,open_s,close_s})),expected.map(x=>x.kind==='left_item'?{...x,close_s:null}:x),id);
}
const e=createEngine();
for(let t=0;t<=140;t++){
 const people=+(t<7 || t===100);
 e.step(t,[{zone:'A',people,seated:+(t<7),ware:1,item:1,spill:0,visible:true}]);
}
assert.equal(e.events.filter(x=>x.kind==='clear_table').length,0,'standing person resets 120s vacancy');
for(let t=141;t<=221;t++)e.step(t,[{zone:'A',people:0,seated:0,ware:1,item:1,spill:0,visible:true}]);
assert.equal(e.events.find(x=>x.kind==='clear_table').open_s,221);
assert.throws(()=>validateDetections({version:1,frames:[{t:0,boxes:[{label:'person',box:[0,0,1,2]}]}]}));
const f=validateDetections({version:1,frames:[{t:0,boxes:[{label:'person',box:[.1,.1,.2,.2]}]}]})[0];
assert.equal(observations(f,[{name:'A',area:[[0,0],[1,0],[1,1],[0,1]],seat:[[0,0],[.5,0],[.5,.5],[0,.5]]}])[0].seated,1);
console.log('PASS: 12 fixture ZIP, timer 120s + reset, kontrak deteksi, asosiasi zona');