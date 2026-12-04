import assert from 'node:assert/strict';
import test from 'node:test';
import {createEngine, observations, validateDetections} from './engine.mjs';

// Rule replays, not detector/field measurements. All times are media seconds.
const rect=(y1,y2)=>[[0,y1],[1,y1],[1,y2],[0,y2]];
const table={name:'A',area:rect(0,.7),seat:rect(.7,1)};
const floor={name:'Floor',area:rect(0,1),seat:[],floor:true};
const box=(label,x,y=.4,r=.02)=>({label,box:[x-r,y-r,x+r,y+r]});
const seated=box('person',.3,.84), standing=box('person',.3,.50);
const plate=box('plate',.33), phone=box('phone',.66), bag=box('bag',.72);
const guest=t=>t<7 && seated;
function replay(end, scene, {zone=table,skip=[],hidden=[],dt=1}={}) {
  const frames=[];
  for(let t=0;t<=end;t+=dt) if(!skip.includes(t))
    frames.push({t,boxes:scene(t).filter(Boolean),observable:!hidden.includes(t)});
  const e=createEngine(); // No fast profile.
  for(const f of validateDetections({version:1,frames})) e.step(f.t,observations(f,[zone]));
  return e.events;
}
const times=events=>events.map(e=>[e.kind,e.open_s,e.close_s]);

test('one missed plate at 100: both cards active at 127',()=>{
  assert.deepEqual(times(replay(127,t=>[guest(t),phone,t!==100 && plate])),
    [['left_item',67,null],['clear_table',127,null]]);
});

test('no opening on missing plate at deadline; confirm removal independently',()=>{
  assert.deepEqual(times(replay(140,t=>[guest(t),phone,t!==127 && t<132 && plate])),
    [['left_item',67,null],['clear_table',128,135]]);
});

test('confirmed empty: later objects and a sub-5s visit cannot borrow prior visit',()=>{
  assert.deepEqual(times(replay(148,t=>t<7 ? [seated,phone,plate] : t<12 ? [] :
    [t>=14 && t<=15 && seated,bag,box('bowl',.56)])),[]);
});

test('confirmed ware loss before opening: new ware not credited while phone remains',()=>{
  assert.deepEqual(times(replay(160,t=>[guest(t),phone,t<12 ? plate : t>=20 && box('bowl',.45)])),
    [['left_item',67,null]]);
});

for(const [name,replacement] of [['different class at same spot',box('bag',.66)],
                                  ['same class at another spot',box('phone',.56)]]) {
  test(`item miss then ${name}: no reassociation, even with ware still present`,()=>{
    assert.deepEqual(times(replay(140,t=>[guest(t),plate,t<18 ? phone : t>18 && replacement])),
      [['clear_table',127,null]]);
  });
}

test('standing return resets the table clock, not item case',()=>{
  assert.deepEqual(times(replay(251,t=>[guest(t),t===130 && standing,phone,plate])),[
    ['left_item',67,null],['clear_table',127,130],['clear_table',251,null]]);
});

test('45s return stays in the zone past the original 120s deadline (rule, not footage)',()=>{
  // Last guest leaves at t=7, returns at 52 and remains through t=137.
  assert.deepEqual(times(replay(137,t=>[guest(t),t>=52 && standing,phone,plate])),[]);
});

test('standing return at 100 preserves item and prevents original 127s table opening',()=>{
  assert.deepEqual(times(replay(221,t=>[guest(t),t===100 && standing,phone,plate])),[
    ['left_item',67,null],['clear_table',221,null]]);
});

test('new qualified visit can open a distinct bag case without erasing old HP',()=>{
  const events=replay(275,t=>t<140 ? [guest(t),phone,plate] : t<147 ? [] : [t<155 && seated,bag,box('bowl',.46)]);
  assert.deepEqual(times(events),[
    ['left_item',67,null],['clear_table',127,143],['left_item',215,null],['clear_table',275,null]]);
  assert.deepEqual(events.filter(e=>e.kind==='left_item').map(e=>e.detail),['phone','bag']);
});

test('same phone and its proof survive a miss and an ambiguous replacement',()=>{
  const events=replay(140,t=>[guest(t),plate,t<78 ? t!==73 && phone : t>=79 && box('phone',.55)]);
  assert.deepEqual(times(events),[['left_item',67,null],['clear_table',127,null]]);
  assert.equal(events[0].verification,true);
});

test('half-second samples use media time, including an item in the seat polygon',()=>{
  assert.deepEqual(times(replay(127.5,t=>[t>=1 && t<7.5 && seated,t>=1 && plate,
    t>=1 && box('bag',.70,.84),t>=3.5 && t<12.5 && box('liquid_spill',.2)],{dt:.5})),
    [['spill',5.5,15.5],['left_item',67.5,null],['clear_table',127.5,null]]);
});

test('standing friend still in zone prevents both openings',()=>{
  assert.deepEqual(times(replay(145,t=>[guest(t),standing,phone,plate])),[]);
});

test('preset stationary plate with a seated visitor: no evidence of use',()=>{
  assert.deepEqual(times(replay(150,t=>[plate,t>=3 && t<12 && seated])),[]);
});

// Pairwise matches exist on every transition, but no box survives three frames.
// Nearby centers alone would also join these non-overlapping proposals.
const xs=[.48,.50,.52];
const pairs=[[0,1],[1,2],[2,0]];
test('alternating nearby left/mid/right spill proposals are not a stationary spill',()=>{
  assert.deepEqual(times(replay(16,t=>pairs[t%3].map(i=>box('liquid_spill',xs[i],.4,.006)),{zone:floor})),[]);
});

test('a midpoint must not bridge incompatible spill footprints',()=>{
  const x=[.50,.49,.51]; // Center box overlaps both ends; ends have only 1/3 IoU.
  assert.deepEqual(times(replay(16,t=>[box('liquid_spill',x[t%3])],{zone:floor})),[]);
});

test('two nearby proposals alternating with one ambiguous midpoint cannot share a track',()=>{
  assert.deepEqual(times(replay(16,t=>(t%2 ? [.50] : [.49,.51]).map(x=>box('liquid_spill',x,.4,.04)),{zone:floor})),[]);
});

test('stationary spill among reordered distractors: open at 2, close after its own loss',()=>{
  const events=replay(12,t=>{
    const b=pairs[t%3].map(i=>box('liquid_spill',xs[i],.4,.006));
    if(t<7)b.splice(t%2,0,box('liquid_spill',.31+(t%2)*.001));
    return b;
  },{zone:floor});
  assert.deepEqual(times(events),[['spill',2,10]]);
  assert.equal(events[0].zone,'Floor');
});

test('alternating item proposals cannot pool 60s of stationarity',()=>{
  assert.deepEqual(times(replay(140,t=>[guest(t),...pairs[t%3].map(i=>box('bag',xs[i],.4,.006))])),[]);
});

test('only stationary item seen with guests identifies card, not new unassociated bag',()=>{
  const events=replay(80,t=>[t>=7 && bag,guest(t),box('phone',.66+(t%2)*.001)]);
  assert.deepEqual(times(events),[['left_item',67,null]]);
  assert.equal(events[0].detail,'phone');
});

for(const interruption of ['gap','occlusion']) {
  const options=interruption==='gap' ? {skip:[60]} : {hidden:[60]};
  test(`${interruption}: no unattended timer or visit carried across unknown time`,()=>{
    assert.deepEqual(times(replay(200,t=>[guest(t),plate,phone],options)),[]);
  });
  test(`${interruption}: existing item persists for review; table timer restarts`,()=>{
    const cut=interruption==='gap' ? {skip:[75]} : {hidden:[75]};
    const events=replay(200,t=>[guest(t),plate,phone],cut);
    assert.deepEqual(times(events),[['left_item',67,null]]);
    assert.equal(events[0].verification,true);
  });
  test(`${interruption}: spill needs a new full 2s track`,()=>{
    assert.deepEqual(times(replay(64,t=>[t>=59 && box('liquid_spill',.3)],{...options,zone:floor})),
      [['spill',63,null]]);
  });
}
