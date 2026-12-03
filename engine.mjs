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
 const rows=zones.map(z=>({zone:z.name,people:0,seated:0,ware:0,item:0,spill:0,visible:frame.observable!==false,wareBoxes:[],itemLabels:new Set()}));
 for(const {label,box:[x1,y1,x2,y2]} of frame.boxes){
  const x=(x1+x2)/2,y=label==='person'?y2:(y1+y2)/2;
  if(label==='person'){
   zones.forEach((z,i)=>{if(z.floor)return; const seat=contains(z.seat,x,y); if(seat||contains(z.area,x,y))rows[i].people++; if(seat)rows[i].seated++;}); continue;
  }
  const i=zones.findIndex(z=>(!z.floor||label==='liquid_spill')&&(contains(z.area,x,y)||(['bag','phone'].includes(label)&&contains(z.seat,x,y))));
  if(i<0)continue;
  if(label==='liquid_spill')rows[i].spill++;
  else if(['plate','cup','bowl'].includes(label)){rows[i].ware++;rows[i].wareBoxes.push([label,x,y]);}
  else {rows[i].item++;rows[i].itemLabels.add(label);}
 }
 return rows;
}
export function createEngine(overrides={}){
 const cfg={...thresholds,...overrides}, states=new Map(), events=[]; let last=-Infinity;
 return {events,step(t,rows){
  if(!Number.isFinite(t)||t<=last)throw Error('Waktu media harus naik.');
  const gap=t-last>1.5; last=t;
  for(const o of rows){
   let s=states.get(o.zone);
   if(!s)states.set(o.zone,s={active:{},gone:{},before:null});
   if(gap||!o.visible){for(const k of ['seatAt','vacant','spillAt','itemAt','wareAt'])s[k]=null; s.used=s.associated=s.qualified=false; s.gone={};s.before=null; if(!o.visible)continue;}
   if(o.seated){
    s.seatAt??=t; s.qualified ||= t-s.seatAt>=cfg.prior_occupancy;
    // ponytail: movement is a visual proxy, not proof of use. Add tracking when labelled camera evidence exists.
    s.used ||= !!o.ware && (!o.wareBoxes||s.before?.some===undefined||o.wareBoxes.some(([label,x,y])=>!s.before.some(([l,a,b])=>l===label&&Math.hypot(a-x,b-y)<.04)));
    s.associated ||= !!o.item;
   } else {s.seatAt=null;if(!s.qualified){s.used=s.associated=false; if(!o.people)s.before=o.wareBoxes??null;}}
   if(o.people){s.vacant=null;s.wareAt=s.itemAt=null;}else if(s.qualified)s.vacant??=t;
   for(const [kind,present,delay,eligible,start] of [
    ['spill',!!o.spill,cfg.spill_persistence,true,'spillAt'],['clear_table',!!o.ware,cfg.table_vacancy,s.qualified&&s.used&&s.vacant!==null,'wareAt'],['left_item',!!o.item,cfg.item_absence_of_group,s.qualified&&s.associated&&s.vacant!==null,'itemAt']]){
    if(!present||!eligible)s[start]=null;else s[start]??=t;
    const incident=s.active[kind];
    if(incident){
     if(present)s.gone[kind]=null;else s.gone[kind]??=t;
     if((kind!=='spill'&&o.seated)||(!present && t-s.gone[kind]>=cfg.evidence_gone)){
      incident.close_s=t;delete s.active[kind];s.gone[kind]=null;
      if(kind==='clear_table')s.used=false;
      if(kind==='left_item')s.associated=false;
     }
    }else if(s[start]!=null&&t-s[start]>=delay){
     const e={kind,zone:o.zone,open_s:t,close_s:null,detail:kind==='left_item'?[...o.itemLabels??[]].join(' / '):''}; events.push(e);s.active[kind]=e;
    }
   }
  }
 }};
}
