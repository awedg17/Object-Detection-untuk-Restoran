const thresholds={prior_occupancy:5,spill_persistence:2,table_vacancy:120,item_absence_of_group:60,evidence_gone:3};
const classes=new Set(['person','plate','bowl','cup','bag','phone','liquid_spill']);
export function validateDetections(data){
 if(data?.version!==1||!Array.isArray(data.frames)||!data.frames.length)throw Error('JSON deteksi perlu version: 1 dan frames yang tidak kosong.');
 let last=-1;
 for(const f of data.frames){
  if(!Number.isFinite(f?.t)||f.t<0||f.t<=last||!Array.isArray(f.boxes)||typeof(f.observable??true)!=='boolean')throw Error('Timestamp deteksi harus naik; boxes wajib array.');
  last=f.t;
  for(const b of f.boxes){
   if(!classes.has(b?.label)||!Array.isArray(b.box)||b.box.length!==4||!b.box.every(x=>Number.isFinite(x)&&x>=0&&x<=1)||b.box[0]>=b.box[2]||b.box[1]>=b.box[3]||(b.score!==undefined&&(!Number.isFinite(b.score)||b.score<0||b.score>1)))throw Error('Label, koordinat xyxy atau confidence tidak valid.');
  }
 }
 return data.frames;
}
function contains(poly,x,y){return poly.some(([a,b],i)=>{const [c,d]=poly[(i+1)%poly.length]; return Math.abs((x-a)*(d-b)-(y-b)*(c-a))<1e-10&&x>=Math.min(a,c)&&x<=Math.max(a,c)&&y>=Math.min(b,d)&&y<=Math.max(b,d);}) || !!poly.reduce((inside,[a,b],i)=>{const [c,d]=poly[(i+1)%poly.length];return (b>y)!==(d>y)&&x<(c-a)*(y-b)/(d-b)+a ? !inside : inside;},false);}
export function observations(frame,zones){
 const rows=zones.map(z=>({zone:z.name,people:0,seated:0,ware:0,item:0,spill:0,visible:frame.observable!==false,personBoxes:[],wareDetections:[],wareBoxes:[],itemLabels:new Set(),itemBoxes:[],spillBoxes:[]}));
 for(const detection of frame.boxes){
  const {label,box:[x1,y1,x2,y2]}=detection;
  const x=(x1+x2)/2,y=label==='person'?y2:(y1+y2)/2;
  if(label==='person'){
   zones.forEach((z,i)=>{if(z.floor)return; const seat=contains(z.seat,x,y); if(seat||contains(z.area,x,y)){rows[i].people++;rows[i].personBoxes.push(detection);} if(seat)rows[i].seated++;}); continue;
  }
  const i=zones.findIndex(z=>(!z.floor||label==='liquid_spill')&&(contains(z.area,x,y)||(['bag','phone'].includes(label)&&contains(z.seat,x,y))));
  if(i<0)continue;
  if(label==='liquid_spill'){rows[i].spill++;rows[i].spillBoxes.push(detection);}
  else if(['plate','cup','bowl'].includes(label)){rows[i].ware++;rows[i].wareBoxes.push([label,x,y]);rows[i].wareDetections.push(detection);}
  else {rows[i].item++;rows[i].itemLabels.add(label);rows[i].itemBoxes.push(detection);}
 }
 return rows;
}

// Intersect all footprints in a run, not just adjacent boxes or a mean center.
// ponytail: geometry is a proxy for identity; calibrate jitter on labelled camera tracks.
function fit(track,{label,box}){
 if(track.label!==label)return null;
 if(!box||!track.core)return box===track.core ? {core:null,extent:null} : null; // count-only fixture
 const core=box.map((v,i)=>(i<2?Math.max:Math.min)(v,track.core[i]));
 const extent=box.map((v,i)=>(i<2?Math.min:Math.max)(v,track.extent[i]));
 const area=b=>Math.max(0,b[2]-b[0])*Math.max(0,b[3]-b[1]);
 if(core.some((v,i)=>Math.abs(v-extent[i])>.02)||area(core)<.6*area(extent))return null;
 return {core,extent};
}

function follow(previous,proposals,t,active,grace){
 // A missing candidate loses its run. Only the *open card* can recover its
 // own footprint within loss confirmation. Never reseed ownership in vacancy.
 const old=previous.filter(tr=>tr.missing==null||t-tr.missing<grace);
 const claims=new Map();
 const matches=proposals.map(p=>{
  const options=[];
  for(const tr of old){
   const shape=fit(tr,p);
   if(shape){options.push({tr,shape});claims.set(tr,(claims.get(tr)??0)+1);}
  }
  return options;
 });
 const next=proposals.map(({label,box},i)=>{
  const [match]=matches[i];
  if(matches[i].length===1&&claims.get(match.tr)===1){
   const {tr,shape}=match;
   if(tr.missing!=null)tr.since=t;
   return Object.assign(tr,shape,{missing:null});
  }
  // Splits and merges are ambiguous, not a reason to hand off the clock.
  return {label,core:box,extent:box,since:t,missing:null,associated:false};
 });
 if(active&&old.includes(active)&&!claims.has(active)){
  active.missing??=t;
  if(t-active.missing<grace)next.push(active);
 }
 return next;
}

function advanceItems(s,o,t,cfg,events,cases,boxes,prior){
 const matches=c=>boxes.filter(b=>fit(c.track,b));
 for(const c of cases){
  if(c.zone!==o.zone)continue;
  const hits=matches(c), hit=hits.length===1?hits[0]:null;
  if(!hit||o.people)c.verification=true;
  if(!c.event){
   if(t>c.leave_s+300){cases.delete(c);continue;}
   if(!hit)c.stationary=null;
   else{
    c.stationary??=t;Object.assign(c.track,fit(c.track,hit));
    if(!o.people&&t-c.stationary>=cfg.item_absence_of_group){
     c.event={kind:'left_item',zone:c.zone,detail:c.track.label,open_s:t,close_s:null,leave_s:c.leave_s,group:c.group,
      verification:c.verification,proof:[c.before,{t,boxes:hit.box?[hit]:[]}]};
     events.push(c.event);
    }
   }
  }
  if(c.event)c.event.verification=c.verification;
 }
 // ponytail: stationary geometry links observations, not people or pickup actions.
 // Only an explicit review can confirm pickup until a validated association signal exists.
 if(o.people){
  s.group ||= o.people>1;
  s.itemSeatAt=o.seated?(s.itemSeatAt??t):null;
  s.itemQualified ||= s.itemSeatAt!=null&&t-s.itemSeatAt>=cfg.prior_occupancy;
  for(const tr of s.items){
   const hit=boxes.find(b=>fit(tr,b));
   if(!hit||[...cases].some(c=>c.zone===o.zone&&fit(c.track,hit)))continue;
   tr.before={t,boxes:[...(o.personBoxes??[]),...(hit.box?[hit]:[])]};
   if(o.people>1)tr.groupFrame=tr.before;
  }
 }else if(s.hadPeople){
  for(const tr of prior){
   if(s.itemQualified&&tr.before&&tr.before.t===s.lastSeen){
    const hits=boxes.filter(b=>fit(tr,b));
    cases.add({kind:'left_item',zone:o.zone,detail:tr.label,track:{...tr,before:null,groupFrame:null},before:tr.groupFrame??tr.before,
     leave_s:t,group:!!s.group,verification:hits.length!==1,stationary:hits.length===1?t:null,event:null});
    tr.before=tr.groupFrame=null;
   }
  }
  s.group=s.itemQualified=false;s.itemSeatAt=null;
 }
 s.hadPeople=!!o.people;
 if(o.people)s.lastSeen=t;
}

function advanceZone(s,o,t,cfg,events,cases){
 // Real observations always carry arrays (including empty ones). Only the
 // legacy count-only API supplies an already-stationary visibility signal.
 const spillBoxes=o.spillBoxes??(o.spill?[{label:'liquid_spill',box:null}]:[]);
 const itemBoxes=o.itemBoxes??(o.item?[{label:[...o.itemLabels??[]].join(' / '),box:null}]:[]);
 s.spills=follow(s.spills,spillBoxes,t,s.active.spill?.track,cfg.evidence_gone);
 const prior=s.items;
 s.items=follow(prior,itemBoxes,t,null,cfg.evidence_gone);
 const spills=s.spills.filter(tr=>tr.missing==null);
 advanceItems(s,o,t,cfg,events,cases,itemBoxes,prior);

 if(o.seated){
  s.seatAt??=t;
  s.qualified ||= t-s.seatAt>=cfg.prior_occupancy;
  // Usage proxy: ware appeared or moved relative to the pre-visit setting.
  s.used ||= !!o.ware && (!o.wareBoxes||!s.before||o.wareBoxes.some(([label,x,y])=>
   !s.before.some(([l,a,b])=>l===label&&Math.hypot(a-x,b-y)<.04)));
 }else{
  s.seatAt=null;
  if(!s.qualified)s.used=false;
 }
 if(o.people)s.vacant=null;
 else if(s.qualified)s.vacant??=t;

 // Loss confirmation is separate from vacancy. A missed plate cannot open a
 // card, but doesn't erase the departure time or the independent item card.
 if(o.ware)s.wareGone=null;
 else if(s.used){s.wareGone??=t;if(t-s.wareGone>=cfg.evidence_gone)s.used=false;}
 if(o.people||(s.used&&o.ware)||[...cases].some(c=>c.zone===o.zone&&itemBoxes.some(b=>fit(c.track,b))))s.emptyAt=null;
 else if(s.qualified){
  s.emptyAt??=t;
  if(t-s.emptyAt>=cfg.evidence_gone){s.qualified=s.used=false;s.vacant=null;}
 }
 if(!o.people&&!s.qualified)s.before=o.wareBoxes??null;

 function alarm(kind,ready,present){
  const a=s.active[kind];
  if(a){
   if(present)a.gone=null;else a.gone??=t;
   if(!(kind!=='spill'&&o.people)&&(present||t-a.gone<cfg.evidence_gone))return;
   a.event.close_s=t;delete s.active[kind];
  }
  if(ready){
   const boxes=kind==='spill'?spillBoxes.filter(b=>b.box&&fit(ready,b)).slice(0,1):o.wareDetections??[];
   const event={kind,zone:o.zone,open_s:t,close_s:null,detail:'',proof:[{t,boxes}]};
   events.push(event);s.active[kind]={event,track:ready,gone:null};
  }
 }
 alarm('spill',spills.find(tr=>t-tr.since>=cfg.spill_persistence),spills.includes(s.active.spill?.track));
 alarm('clear_table',s.vacant!=null&&s.used&&o.ware&&t-s.vacant>=cfg.table_vacancy,!!o.ware);
}

export function createEngine(overrides={}){
 const cfg={...thresholds,...overrides}, states=new Map(), events=[], cases=new Set(); let last=-Infinity;
 return {events,get pendingItems(){return [...cases].filter(c=>!c.event);},
 confirmPickup(target,t){
  const c=[...cases].find(c=>c===target||c.event===target);
  if(!c||!Number.isFinite(t)||t<c.leave_s||t>c.leave_s+300)return false;
  if(c.event)events.splice(events.indexOf(c.event),1);
  cases.delete(c);return true;
 },step(t,rows){
  if(!Number.isFinite(t)||t<=last)throw Error('Waktu media harus naik.');
  const visible=[...rows].filter(o=>o.visible), observed=new Set(visible.map(o=>o.zone)), gap=t-last>1.5;
  for(const c of cases)if(gap||!observed.has(c.zone)){
   if(c.event)c.event.verification=c.verification=true;else cases.delete(c);
  }
  for(const [zone,s] of states)if(gap||!observed.has(zone)){
   for(const a of Object.values(s.active))a.event.close_s=gap?last:t;
   states.delete(zone);
  }
  last=t;
  for(const o of visible){
   let s=states.get(o.zone);
   if(!s)states.set(o.zone,s={active:{},spills:[],items:[],qualified:false,used:false});
   advanceZone(s,o,t,cfg,events,cases);
  }
 }};
}
