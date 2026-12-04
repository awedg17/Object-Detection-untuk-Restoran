import test from 'node:test';
import assert from 'node:assert/strict';
import {createEngine, observations} from './engine.mjs';
const poly=(x,y,u,v)=>[[x,y],[u,y],[u,v],[x,v]];
const zones=[{name:'Meja 02',area:poly(.1,.1,.7,.5),seat:poly(.1,.5,.7,.95)}];
const p={label:'person',box:[.2,.2,.4,.8]}, p2={label:'person',box:[.46,.2,.63,.8]}, hp={label:'phone',box:[.3,.25,.35,.3]}, plate={label:'plate',box:[.4,.25,.5,.35]}, wet={label:'liquid_spill',box:[.55,.25,.65,.35]};
function replay(last, boxes=(t)=>[...(t<20?[p]:[]),plate,hp], engine=createEngine(), start=0){
 for(let t=start;t<=last;t++){const b=boxes(t);engine.step(t,observations({t,boxes:b??[],observable:b!=null},zones));}
 return engine;
}
test('event source frames, dual evidence and independent verified removal',()=>{
 const e=replay(180,t=>[...(t<20?[p]:t>=178?[p]:[]),...(t<180?[hp]:[]),plate,...(t<=2?[wet]:[])]);
 const [spill,item,table]=e.events;
 assert.deepEqual([spill.open_s,item.leave_s,item.open_s,table.open_s],[2,20,80,140]);
 assert.deepEqual(spill.proof,[{t:2,boxes:[wet]}]);
 assert.deepEqual(item.proof,[{t:19,boxes:[p,hp]},{t:80,boxes:[hp]}]);
 assert.deepEqual(table.proof,[{t:140,boxes:[plate]}]);
 assert.equal(item.verification,true);
 assert.equal(e.confirmPickup(item,180),true);
 assert.deepEqual(e.events.map(x=>x.kind),['spill','clear_table']);
});
test('other person, missed phone and blackout do not erase; late confirmation is rejected',()=>{
 const e=replay(321,t=>t===200?null:[...(t<20?[p,p2]:t===100?[p2]:[]),plate,...(t===92?[]:[hp])]);
 const item=e.events.find(x=>x.kind==='left_item');
 assert.equal(item.group,true);
 assert.equal(item.verification,true);
 assert.equal(item.close_s,null);
 assert.equal(e.confirmPickup(item,321),false);
});
test('verified pickup before alarm clears candidate, unverified absence does not create alarm without visible item',()=>{
 const e=replay(45);
 assert.equal(e.confirmPickup(e.pendingItems[0],45),true);
 replay(90,()=>[hp,plate],e,46);
 assert.equal(e.events.some(x=>x.kind==='left_item'),false);
 const unverified=replay(90,t=>[...(t<20?[p]:[]),plate,...(t<45?[hp]:[])]);
 assert.equal(unverified.events.some(x=>x.kind==='left_item'),false);
});
