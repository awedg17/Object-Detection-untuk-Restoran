import {createEngine,observations,validateDetections} from './engine.mjs';
const $=id=>document.getElementById(id), v=$('video'), canvas=$('overlay'), ctx=canvas.getContext('2d');
let clips=[],zones=[],engine=createEngine(),cursor=0,frame=null,url='',draft=null,mode='',run=crypto.randomUUID(),demo=false,key='',simEpoch=0,evidence=new Map();
const load=(k,f)=>{try{return JSON.parse(localStorage.getItem(k))??f;}catch{return f;}}, save=(k,x)=>{try{localStorage.setItem(k,JSON.stringify(x));}catch{status('Penyimpanan browser penuh atau dinonaktifkan.');}};
let records=load('visi-history-v1',[]), selectedFile=null, processing=false;
const confirmed=new Map();
const status=x=>$('status').textContent=x;
const time=t=>`${String(Math.floor(t/60)).padStart(2,'0')}:${String(Math.floor(t%60)).padStart(2,'0')}`;
const precise=t=>{const s=Math.round(t*1e6), fraction=String(s%1e6).padStart(6,'0').replace(/0+$/,'');return time(Math.floor(s/1e6))+(fraction?'.'+fraction:'');};
const job={spill:'Petugas kebersihan · Bersihkan genangan setelah memastikan area tumpah.',clear_table:'Pramusaji · periksa meja dan angkat alat makan',left_item:'Petugas · periksa dan amankan barang'};
const element=(tag,text)=>Object.assign(document.createElement(tag),{textContent:text});
function pick(){return JSON.stringify([demo,engine.events.map(e=>[eventId(e),e.close_s,e.verification,evidence.get(eventId(e))?.state]),engine.pendingItems.filter(c=>c.verification).map(c=>[c.zone,c.detail,c.leave_s]),records]);}
let rendered='',selectedId=null;
function reflectSelection(){
 let found=false;
 for(const card of $('queue').children){
  const on=card.dataset.id===selectedId;
  card.classList.toggle('selected',on);card.querySelector('.focus-incident')?.setAttribute('aria-pressed',String(on));
  found ||= on;
 }
 if(!found)selectedId=null;
}
const typeName={spill:'Tumpahan',clear_table:'Meja siap dibereskan',left_item:'Barang tertinggal'};
function render(){
 const signature=pick(); if(rendered===signature)return; rendered=signature;
 const q=$('queue'),h=$('history'),focused=q.contains(document.activeElement)?document.activeElement:null;
 const focusId=focused?.closest('article')?.dataset.id;
 q.replaceChildren();h.replaceChildren();let n=0;
 const active=engine.events.map(e=>({...e,id:eventId(e),simulation:demo}));
 const current=new Map(active.map(e=>[e.id,e]));
 const incidents=[...active,...records.filter(r=>!current.has(r.id))];
 for(const e of incidents.sort((a,b)=>Number(b.kind==='spill')-Number(a.kind==='spill')||a.open_s-b.open_s)){
  const r=records.find(x=>x.id===e.id), state=r?.state??(e.close_s===null?'Baru':'Kondisi hilang');
  const live=current.has(e.id)&&e.close_s===null&&!['Selesai','Alarm salah'].includes(state);
  if(live)n++;
  const card=element('article','');card.dataset.kind=e.kind;
  const head=element('div','');head.className='incident-head';
  const title=element('div','');title.append(element('small','Jenis'),element('h3',typeName[e.kind]+(objectName[e.detail]?' · '+objectName[e.detail]:'')));
  head.append(title,element('small',`${e.simulation?'Simulasi aturan · ':''}${time(e.open_s)} · ${state}`));
  const facts=element('dl','');facts.className='incident-facts';
  const fields=[['Zona',e.zone],['Tindakan',job[e.kind]],['Waktu video',precise(e.open_s)]];
  if(e.kind==='left_item')fields.push(['Waktu pergi',precise(e.leave_s)],['Waktu alarm',precise(e.open_s)],['Batas pengambilan',precise(e.leave_s+300)]);
  for(const [k,value] of fields)facts.append(element('dt',k),element('dd',value));
  card.append(head,facts);
  if(e.verification)card.append(element('strong','Perlu verifikasi'));
  if(e.close_s!==null)card.append(element('small',`Kondisi alarm berakhir ${precise(e.close_s)}`));
  const proof=evidence.get(e.id);
  if(proof?.state==='ready'){
   const gallery=element('div','');gallery.className='evidence';
   for(const [i,{src,t}] of proof.images.entries()){
    const f=element('figure',''), text=e.kind!=='left_item'?'Frame kejadian':i?'Barang saat alarm':e.group?'Orang yang berada di meja':'Orang sebelum pergi';
    const image=new Image();image.alt=`${text} di ${e.zone}, ${precise(t)}`;image.dataset.sourceSeconds=t;image.src=src;
    const link=element('a','');link.href=src;link.download=`bukti-${e.kind}-${t}.jpg`;link.append(image);
    f.append(link,element('figcaption',`${text} · ${precise(t)}`));gallery.append(f);
   }card.append(gallery);
  }else if(proof)card.append(element('small',proof.state==='failed'?'SS gagal dimuat.':'Mengambil frame sumber…'));
  if(e.kind==='left_item'&&current.has(e.id)&&!e.simulation)card.append(pickupButton(engine.events.find(x=>eventId(x)===e.id)));
  if(live){
   const buttons=element('div','');buttons.className='actions';
   if(!e.simulation){
    card.dataset.id=e.id;
    const b=element('button','Sorot');b.type='button';b.className='focus-incident';b.setAttribute('aria-controls','overlay');
    b.setAttribute('aria-label',`Sorot ${typeName[e.kind]} di ${e.zone}`);
    const select=id=>{selectedId=id;reflectSelection();draw();};
    b.onclick=()=>select(selectedId===e.id?null:e.id);
    card.onclick=ev=>{if(!ev.target.closest('button,a')){b.focus({preventScroll:true});select(e.id);}};
    buttons.append(b);
   }
   for(const [title,next] of [['Ambil tugas','Diambil'],['Selesai','Selesai'],['Alarm salah','Alarm salah']]){
    const b=element('button',title);b.disabled=state===next;b.onclick=()=>{const {proof,...record}=e;records=[...records.filter(x=>x.id!==e.id),{...record,state:next,handledAt:new Date().toISOString()}];save('visi-history-v1',records);render();};buttons.append(b);
   }card.append(buttons);
  }
  (live?q:h).append(card);
 }
 const pending=$('pending');pending.replaceChildren();
 if(!demo)for(const c of engine.pendingItems.filter(c=>c.verification)){
  const row=element('div','');row.className='actions';row.append(element('small',`${c.zone} · ${objectName[c.detail]} · pergi ${precise(c.leave_s)} · Perlu verifikasi`),pickupButton(c));pending.append(row);
 }
 reflectSelection();
 if(focusId){
  const card=[...q.children].find(c=>c.dataset.id===focusId);
  const next=[...card?.querySelectorAll('button:enabled')??[]].find(b=>b.textContent===focused.textContent);
  (next??card?.querySelector('button:enabled')??q.querySelector('button:enabled')??h.closest('details').querySelector('summary')).focus({preventScroll:true});
 }
 $('count').textContent=`${n} aktif`; $('queue-hint').textContent=n?'':'Belum ada alarm aktif.';
}
const itemKey=e=>JSON.stringify([e.zone,e.detail,e.leave_s,e.proof?.[0]?.boxes.at(-1)?.box??e.before?.boxes.at(-1)?.box]);
const eventId=e=>e.kind==='left_item'?`${run}|item|${itemKey(e)}`:`${run}|${e.kind}|${e.zone}|${e.open_s}`;
function pickupButton(item){
 const b=element('button','Dikonfirmasi diambil kembali');b.type='button';
 b.onclick=()=>{
  if(v.seeking)return;
  v.pause();const t=v.currentTime;
  if(t<item.leave_s||t>item.leave_s+300){status(`Putar atau lompat ke waktu pengambilan (${precise(item.leave_s)}–${precise(item.leave_s+300)}).`);return;}
  if(!window.confirm(`Pada ${precise(t)}, apakah orang yang sama terlihat mengambil barang yang sama? Jika ragu, jangan konfirmasi.`))return;
  if(!engine.confirmPickup(item,t)){status('Belum ada observasi model untuk waktu ini.');return;}
  confirmed.set(itemKey(item),t);const id=eventId(item);evidence.delete(id);marks.delete(item);
  records=records.filter(r=>r.id!==id);save('visi-history-v1',records);status(`Pengambilan terkonfirmasi pada ${precise(t)}. Hanya kasus barang ini dihapus.`);draw();render();
 };return b;
}
const marks=new Map(); // Only open production events. A missing/ambiguous match stays zone-only.
let tracks=[], nextTrackId=1, activeModel='WeDetect-Tiny (CVPR 2026)';
function boxIou([a,b,c,d],[e,f,g,h]){
 const x=Math.max(0,Math.min(c,g)-Math.max(a,e)), y=Math.max(0,Math.min(d,h)-Math.max(b,f));
 const area=(c-a)*(d-b)+(g-e)*(h-f)-x*y; return area>0?(x*y)/area:0;
}
function trackBoxes(boxes){
 const used=new Set(), out=[];
 for(const b of boxes){
  let best=null, bestIou=.25;
  for(const tr of tracks){
   if(used.has(tr.id)||tr.label!==b.label)continue;
   const val=boxIou(tr.box,b.box); if(val>=bestIou){bestIou=val;best=tr;}
  }
  const id=best?(best.box=b.box,best.miss=0,best.id):(tracks.push({id:nextTrackId,label:b.label,box:b.box,miss:0}),nextTrackId++);
  used.add(id); out.push({...b,trackId:id});
 }
 tracks=tracks.filter(tr=>used.has(tr.id)||(++tr.miss<=4));
 return out;
}
function restartFrames(){engine=createEngine({table_vacancy:Number($('wait').value)});cursor=0;frame=null;marks.clear();tracks=[];nextTrackId=1;}
function reset(){restartFrames();run=crypto.randomUUID();confirmed.clear();evidence.clear();render();}
function sameFootprint(a,b){
 if(!a||!b||a.label!==b.label)return false;
 // A conservative visual match, not a second alarm clock or an object ID.
 const p=a.box,q=b.box;
 const overlap=(i)=>Math.max(0,Math.min(p[i+2],q[i+2])-Math.max(p[i],q[i]));
 const unionSpan=i=>Math.max(p[i+2],q[i+2])-Math.min(p[i],q[i]);
 return p.every((v,i)=>Math.abs(v-q[i])<=.02)&&overlap(0)*overlap(1)>=.75*unionSpan(0)*unionSpan(1);
}
function stepFrame(f){
 const rows=observations(f,zones),before=new Set(engine.events);engine.step(f.t,rows);
 if(f.observable!==false&&!f.tracked)f.tracked=trackBoxes(f.boxes??[]);
 for(const item of [...engine.pendingItems,...engine.events.filter(e=>e.kind==='left_item')]){
  const t=confirmed.get(itemKey(item));if(t!=null)engine.confirmPickup(item,Math.min(t,f.t));
 }
 for(const e of engine.events)if(!before.has(e)){marks.set(e,{});requestProof(e);}
 for(const [e] of marks)if(!engine.events.includes(e)){marks.delete(e);evidence.delete(eventId(e));}
 for(const [e,m] of marks){
  if(e.close_s!==null){marks.delete(e);continue;}
  const row=rows.find(r=>r.zone===e.zone);
  let candidates;
  if(e.kind==='spill')candidates=row.spillBoxes;
  else if(e.kind==='left_item')candidates=row.itemBoxes.filter(b=>b.label===e.detail);
  else{
   // The rule identifies a table, not a plate ID. Only localize unique visible ware.
   const [ware]=row.wareBoxes;
   candidates=row.wareBoxes.length!==1?[]:f.boxes.filter(({label,box:[x,y,u,v]})=>label===ware[0]&&(x+u)/2===ware[1]&&(y+v)/2===ware[2]);
  }
  const b=candidates.length===1?candidates[0]:null;
  if(f.t===e.open_s)m.box=m.origin=e.kind==='left_item'?e.proof.at(-1).boxes[0]??null:b;
  else m.box=sameFootprint(m.origin,b)&&sameFootprint(m.box,b)?b:null;
 }
}
const objectName={person:'Orang',plate:'Piring',bowl:'Mangkuk',cup:'Cangkir',bag:'Tas',phone:'HP',liquid_spill:'Dugaan genangan'};
const ink='#15171d', iris='#c995ff', teal='#80dcd6', amber='#ffc773';
function draw(){
 if(!v.videoWidth||demo)return;
 // The bitmap contains only the picture. CSS centers it exactly like the video;
 // clicks and evidence thumbnails therefore keep their original normalized coordinates.
 const r=canvas.getBoundingClientRect(),scale=Math.min(r.width/v.videoWidth,r.height/v.videoHeight);
 if(!scale)return;
 const w=v.videoWidth*scale,h=v.videoHeight*scale,dpr=window.devicePixelRatio||1;
 const bw=Math.max(1,Math.round(w*dpr)),bh=Math.max(1,Math.round(h*dpr));
 if(canvas.width!==bw)canvas.width=bw;if(canvas.height!==bh)canvas.height=bh;
 ctx.setTransform(bw/w,0,0,bh/h,0,0);ctx.clearRect(0,0,w,h);
 const tags=[];
 function polygon(points,color,closed=true,width=2){
  if(!points?.length)return;
  ctx.beginPath();points.forEach(([x,y],i)=>i?ctx.lineTo(x*w,y*h):ctx.moveTo(x*w,y*h));if(closed)ctx.closePath();
  ctx.strokeStyle=ink;ctx.lineWidth=width+2;ctx.stroke();ctx.strokeStyle=color;ctx.lineWidth=width;ctx.stroke();
 }
 function outline({box:[x,y,x2,y2]},color,width){
  ctx.strokeStyle=ink;ctx.lineWidth=width+2;ctx.strokeRect(x*w,y*h,(x2-x)*w,(y2-y)*h);
  ctx.strokeStyle=color;ctx.lineWidth=width;ctx.strokeRect(x*w,y*h,(x2-x)*w,(y2-y)*h);
 }
 for(const z of zones){
  const color=z.floor?amber:iris;polygon(z.area,color);polygon(z.seat,teal);
  tags.push([z.name,...z.area[0],color,17]);if(z.seat?.length)tags.push(['Kursi',...z.seat[0],teal,16]);
 }
 if(draft)polygon(draft,'#ffffff',false);
 const classColor={person:'#34d399',plate:'#38bdf8',bowl:'#a78bfa',cup:'#60a5fa',phone:'#fbbf24',bag:'#f59e0b',liquid_spill:'#f87171'};
 if($('hud')?.checked&&frame?.observable!==false){
  const list=frame?.tracked??frame?.boxes??[];
  for(const b of list){
   const color=classColor[b.label]??teal; outline(b,color,2);
   const [x1,y1,x2,y2]=b.box, cx=(x1+x2)*w/2, cy=(y1+y2)*h/2;
   ctx.fillStyle='#ef4444'; ctx.beginPath(); ctx.arc(cx,cy,3,0,Math.PI*2); ctx.fill();
   const prefix=b.trackId?`ID:${b.trackId} `:'';
   tags.push([`${prefix}${objectName[b.label]??b.label}${b.score===undefined?'':` ${Math.round(b.score*100)}%`}`,x1,y1,color,13]);
  }
 }else if($('boxes').checked&&frame?.observable!==false)for(const b of frame?.boxes??[]){
  outline(b,teal,2);tags.push([objectName[b.label]+(b.score===undefined?'':` ${Math.round(b.score*100)}%`),b.box[0],b.box[1],teal,16]);
 }
 // Active markers are independent of the optional raw detections. Reserve their label space first.
 const incidents=[],liveMarks=[...marks].sort(([a],[b])=>Number(eventId(a)===selectedId)-Number(eventId(b)===selectedId));
 for(const [e,m] of liveMarks){
  if(records.some(r=>r.id===eventId(e)&&['Selesai','Alarm salah'].includes(r.state)))continue;
  const z=zones.find(z=>z.name===e.zone),b=frame&&m.box,color=e.kind==='spill'?amber:iris;
  const selected=eventId(e)===selectedId,stroke=selected?5:3;
  const text=b?objectName[b.label]:`Zona · ${typeName[e.kind]}`;
  if(b)outline(b,color,stroke);
  else{polygon(z.area,color,true,stroke);if(e.kind==='left_item')polygon(z.seat,color,true,stroke);}
  const [x,y]=b?b.box:z.area[0];
  const tag=[selected?'Fokus · '+text:text,x,y,color,selected?20:18];
  if(selected)incidents.unshift(tag);else incidents.push(tag);
 }
 const placed=[];
 for(const [text,nx,ny,color,size] of [...incidents,...tags]){
  ctx.font=`bold ${size}px 'Trebuchet MS', sans-serif`;ctx.textBaseline='top';
  let visible=text;while(visible.length&&ctx.measureText(visible+(visible===text?'':'…')).width>w-12)visible=visible.slice(0,-1);
  if(!visible)continue;if(visible!==text)visible+='…';
  const tw=ctx.measureText(visible).width+12,th=size+8;
  const x=Math.max(0,Math.min(w-tw,nx*w)),above=ny*h-th-3;
  const y0=Math.max(0,Math.min(h-th,above>=0?above:ny*h+3));
  const ys=[y0,...placed.flatMap(p=>[p.y+p.h+2,p.y-th-2])].sort((a,b)=>Math.abs(a-y0)-Math.abs(b-y0));
  const y=ys.find(y=>y>=0&&y+th<=h&&!placed.some(p=>x<p.x+p.w&&x+tw>p.x&&y<p.y+p.h&&y+th>p.y));
  if(y===undefined)continue;
  ctx.fillStyle=ink;ctx.fillRect(x,y,tw,th);ctx.fillStyle=color;ctx.fillRect(x,y,3,th);
  ctx.fillStyle='#ffffff';ctx.fillText(visible,x+7,y+4);placed.push({x,y,w:tw,h:th});
 }
 if($('hud')?.checked&&clips.length){
  const obs=frame?observations(frame,zones):[];
  const people=obs.reduce((s,o)=>s+o.people,0), ware=obs.reduce((s,o)=>s+o.ware,0), items=obs.reduce((s,o)=>s+o.item,0), spills=obs.reduce((s,o)=>s+o.spill,0);
  const liveAlarms=engine.events.filter(e=>e.close_s===null).length;
  const st=liveAlarms?`ALARM AKTIF (${liveAlarms})`:people?'TERISI':'KOSONG';
  const hudW=Math.min(w-20,Math.max(250,Math.round(w*.44))), lines=[
   activeModel,
   `Status: ${st} · Zona: ${zones.map(z=>z.name).join(', ')||'-'}`,
   `Orang: ${people} | Alat makan: ${ware} | Barang: ${items}${spills?` | Tumpahan: ${spills}`:''}`,
  ];
  const lineH=18, hudH=14+lines.length*lineH;
  ctx.fillStyle='rgba(12,13,16,0.78)'; ctx.fillRect(10,10,hudW,hudH);
  ctx.strokeStyle='rgba(201,149,255,0.75)'; ctx.lineWidth=1; ctx.strokeRect(10,10,hudW,hudH);
  ctx.font=`bold 12px Consolas, monospace`; ctx.textBaseline='top';
  lines.forEach((line,i)=>{
   ctx.fillStyle=i===0?'#c995ff':i===1?(liveAlarms?'#fbbf24':'#34d399'):'#f3f1f6';
   ctx.fillText(line,18,17+i*lineH,hudW-16);
  });
  const ts=precise(v.currentTime); ctx.font=`bold 13px Consolas, monospace`;
  const tw=ctx.measureText(ts).width+12; ctx.fillStyle='rgba(12,13,16,0.78)'; ctx.fillRect(w-tw-10,10,tw,24);
  ctx.fillStyle='#ffffff'; ctx.fillText(ts,w-tw-4,15);
 }
}
let proofQueue=Promise.resolve(), decoder=null;
function mediaEvent(media,name){
 return new Promise((resolve,reject)=>{
  const finish=error=>{clearTimeout(timer);media.removeEventListener(name,ok);media.removeEventListener('error',fail);error?reject(error):resolve();};
  const ok=()=>finish(), fail=()=>finish(Error('Tidak dapat mendekode frame sumber.'));
  const timer=setTimeout(fail,10000);media.addEventListener(name,ok);media.addEventListener('error',fail);
 });
}
function requestProof(e){
 if(demo||!url||!e.proof?.length)return;
 const id=eventId(e), src=url, zone=zones.find(z=>z.name===e.zone);
 if(evidence.has(id))return;
 const entry={state:'pending'};evidence.set(id,entry);
 proofQueue=proofQueue.then(async()=>{
  if(evidence.get(id)!==entry||url!==src)return;
  try{
   if(decoder?.getAttribute('src')!==src||decoder?.error){
    decoder=document.createElement('video');decoder.preload='auto';decoder.muted=true;
    const ready=mediaEvent(decoder,'loadeddata');decoder.src=src;await ready;
   }
   const images=[];
   for(const {t,boxes} of e.proof){
    if(evidence.get(id)!==entry||url!==src)return;
    // Bias a microsecond inside the sampled frame to avoid rounding to the previous PTS.
    const seek=mediaEvent(decoder,'seeked');decoder.currentTime=Math.min(t+.000001,decoder.duration);await seek;
    const thumb=document.createElement('canvas');thumb.width=Math.min(640,decoder.videoWidth);thumb.height=Math.round(thumb.width*decoder.videoHeight/decoder.videoWidth);
    const c=thumb.getContext('2d'), w=thumb.width, h=thumb.height;
    c.drawImage(decoder,0,0,w,h);c.setLineDash([5,4]);
    for(const poly of [zone?.area, ...(e.kind==='left_item'?[zone?.seat]:[])])if(poly?.length){
     c.beginPath();poly.forEach(([x,y],i)=>i?c.lineTo(x*w,y*h):c.moveTo(x*w,y*h));c.closePath();
     c.lineWidth=4;c.strokeStyle=ink;c.stroke();c.lineWidth=2;c.strokeStyle=e.kind==='spill'?amber:iris;c.stroke();
    }
    c.setLineDash([]);
    for(const {label,box:[x,y,u,b]} of boxes){
     c.lineWidth=5;c.strokeStyle=ink;c.strokeRect(x*w,y*h,(u-x)*w,(b-y)*h);
     c.lineWidth=3;c.strokeStyle=label==='person'?teal:e.kind==='spill'?amber:iris;c.strokeRect(x*w,y*h,(u-x)*w,(b-y)*h);
    }
    images.push({t,src:thumb.toDataURL('image/jpeg',.86)});
   }
   Object.assign(entry,{state:'ready',images});
  }catch{entry.state='failed';}
  if(evidence.get(id)===entry)render();
 });
}
function update(){
 if(demo)return;
 const t=v.currentTime;$('seek').value=t;$('clock').textContent=time(t)+(Number.isFinite(v.duration)?` / ${time(v.duration)}`:'');
 if(v.seeking)return;
 if(cursor&&clips[cursor-1].t>t)restartFrames();
 while(cursor<clips.length&&clips[cursor].t<=t){frame=clips[cursor++];stepFrame(frame);}
 if(frame&&t-frame.t>1.5){frame=null;status('Tidak ada observasi deteksi dekat waktu ini. Timer tidak berjalan tanpa bukti.');}
 draw();render();
}
function tick(){update();requestAnimationFrame(tick);}requestAnimationFrame(tick);
function refreshZones(){
 $('zones').replaceChildren();for(const z of zones){const li=element('li',`${z.name} · ${z.floor?'lantai':z.seat.length?'meja + kursi':'meja; kursi belum ada'} `),b=element('button','Hapus');b.onclick=()=>{zones=zones.filter(x=>x!==z);commitZones();};li.append(b);$('zones').append(li);}draw();
}
function updateProcess(){ $('process').disabled=processing||!selectedFile||!v.videoWidth||!zones.length; }
function commitZones(){if(key)save(key,zones);reset();refreshZones();updateProcess();update();}
function finishDraft(){draft=null;canvas.classList.remove('editing');for(const id of ['save','cancel','point'])$(id).disabled=true;$('points').value='0 titik';draw();}
function addPoint(x,y){if(!draft)return;if(![x,y].every(n=>Number.isFinite(n)&&n>=0&&n<=1)){status('Titik harus di dalam video (0–1).');return;}draft.push([x,y]);$('points').value=`${draft.length} titik`;draw();}
$('movie').onchange=()=>{
 const file=$('movie').files[0];if(!file)return;if(!/\.mp4$/i.test(file.name)){status('Pilih file .mp4.');return;}
 demo=false;simEpoch++;v.pause();clips=[];selectedFile=file;finishDraft();if(url)URL.revokeObjectURL(url);url=URL.createObjectURL(file);v.src=url;v.hidden=false;$('empty').hidden=true;key=`visi-zones-v1:${file.name}:${file.size}:${file.lastModified}`;zones=load(key,[]);reset();refreshZones();$('process').disabled=true;$('location').textContent=file.name;$('mode').textContent='MODEL BELUM TERHUBUNG';$('zone-panel').open=!zones.length;status(zones.length?'Zona tersimpan. Tekan Proses.':'Tentukan zona meja dan kursi, lalu tekan Proses.');
};
v.onloadedmetadata=()=>{for(const id of ['play','restart','seek'])$(id).disabled=false;$('seek').max=v.duration;updateProcess();update();};v.onerror=()=>status('Video gagal dibuka. Coba MP4 H.264.');v.onplay=()=>$('play').textContent='Jeda';v.onpause=()=>$('play').textContent='Putar';v.onended=()=>$('play').textContent='Putar';
$('play').onclick=()=>{if(demo){demo=false;simEpoch++;reset();$('mode').textContent=clips.length?'OUTPUT MODEL · REPLAY':'MODEL BELUM TERHUBUNG';}if(v.paused)v.play().catch(e=>status(e.message));else v.pause();};
$('speed').onchange=()=>v.playbackRate=Number($('speed').value);
$('seek').oninput=()=>{if(!demo)v.currentTime=Number($('seek').value);};
$('restart').onclick=()=>{demo=false;simEpoch++;v.pause();v.currentTime=0;reset();$('mode').textContent=clips.length?'OUTPUT MODEL · REPLAY':'MODEL BELUM TERHUBUNG';status('Sesi replay baru.');};
$('wait').onchange=()=>{if(!$('wait').checkValidity()||!$('wait').value){$('wait').value=120;status('Timer harus 1–3600 detik.');}reset();update();};
function setPredictions(data,file){
 if(data.video&&data.video!==file.name)throw Error('Prediksi ini untuk video lain.');
 const parsed=validateDetections(data);if(parsed.at(-1).t>v.duration+.05)throw Error('Timestamp prediksi melebihi durasi MP4.');
 demo=false;simEpoch++;clips=parsed;reset();$('mode').textContent='OUTPUT MODEL · REPLAY';update();return parsed.length;
}
$('process').onclick=async()=>{
 const file=selectedFile;if(!file||!zones.length||processing)return;
 const generation=simEpoch, detector=$('detector')?.value??'wedetect';
 const tableAreas=zones.filter(z=>!z.floor&&z.area?.length>=3).map(z=>z.area);
 const label=detector==='v1'?'dua model v1':detector==='wedetect-spill'?'WeDetect-Tiny + Tumpahan v1':'WeDetect-Tiny (CVPR 2026)';
 processing=true;updateProcess();v.pause();$('zone-panel').open=false;$('mode').textContent=detector==='v1'?'MEMPROSES V1':'MEMPROSES WEDETECT';
 status(`${label} sedang memproses MP4 di komputer ini.`);
 try{
  const headers={'Content-Type':'application/octet-stream','X-Video-Name':encodeURIComponent(file.name),'X-Detector':detector};
  if(detector!=='v1'&&tableAreas.length)headers['X-Zones']=JSON.stringify(tableAreas);
  const res=await fetch('/process',{method:'POST',headers,body:file});
  const data=await res.json();if(!res.ok)throw Error(data.error??`Proses gagal (${res.status}).`);
  if(file!==selectedFile||simEpoch!==generation)return;
  const count=setPredictions(data,file);
  activeModel=detector==='v1'?'YOLO11n v1 (Lokal)':detector==='wedetect-spill'?'WeDetect-Tiny + Tumpahan v1':'WeDetect-Tiny (CVPR 2026)';
  if(detector!=='v1'&&$('hud'))$('hud').checked=true;
  draw();
  status(`${count} sampel dari ${label}. Tekan Putar atau geser ke waktu yang ingin diperiksa.`);
 }catch(e){if(file===selectedFile&&simEpoch===generation){$('mode').textContent=clips.length?'OUTPUT MODEL · REPLAY':'MODEL BELUM TERHUBUNG';status(e.message);}}
 finally{processing=false;updateProcess();}
};
$('detections').onchange=async()=>{
 const file=$('detections').files[0];if(!file)return;
 try{if(!v.videoWidth)throw Error('Impor MP4 sebelum JSON.');if(file.size>50_000_000)throw Error('JSON terlalu besar (maksimal 50 MB).');
 const count=setPredictions(JSON.parse(await file.text()),selectedFile);
 status(`${count} sampel deteksi dimuat.${zones.length?'':' Gambar zona sebelum uji alarm.'}`);
 }catch(e){status(e.message);}
};
$('draw').onclick=()=>{if(!v.videoWidth||demo){status('Impor atau kembali ke video lebih dulu.');return;}v.pause();mode=$('zone-mode').value;draft=[];canvas.classList.add('editing');for(const id of ['save','cancel','point'])$(id).disabled=false;$('points').value='0 titik';draw();};
$('cancel').onclick=finishDraft;
$('point').onclick=()=>{const a=$('coords').value.trim();if(!/^\d*\.?\d+\s*,\s*\d*\.?\d+$/.test(a)){status('Format koordinat: 0.2,0.4');return;}addPoint(...a.split(',').map(Number));};
canvas.onclick=e=>{const r=canvas.getBoundingClientRect(),s=Math.min(r.width/v.videoWidth,r.height/v.videoHeight),w=v.videoWidth*s,h=v.videoHeight*s;addPoint((e.clientX-r.left-(r.width-w)/2)/w,(e.clientY-r.top-(r.height-h)/2)/h);};
$('save').onclick=()=>{const name=$('zone-name').value.trim();if(!name||draft.length<3||Math.abs(draft.reduce((sum,[x,y],i)=>{const [u,w]=draft[(i+1)%draft.length];return sum+x*w-u*y;},0))<.000001){status('Isi nama dan buat poligon dengan area nyata.');return;}const old=zones.find(z=>z.name===name);
 if(mode==='seat'&&(!old||old.floor)){status('Simpan zona meja dengan nama sama terlebih dulu.');return;}
 const z=mode==='seat'?{...old,seat:draft}:{name,area:draft,seat:mode==='floor'?[]:old?.seat??[],floor:mode==='floor'};zones=[...zones.filter(x=>x.name!==name),z];finishDraft();commitZones();status(`Zona ${name} disimpan.`);
};
$('clear').onclick=()=>{if(!confirm('Hapus riwayat tindakan petugas di browser ini?'))return;records=[];save('visi-history-v1',records);render();};
$('simulation').onclick=()=>{v.pause();finishDraft();demo=true;const generation=++simEpoch;reset();ctx.clearRect(0,0,canvas.width,canvas.height);engine=createEngine({table_vacancy:10,item_absence_of_group:15});$('mode').textContent='SIMULASI ATURAN';status('Data sintetis. Kartu simulasi tidak berasal dari video atau model.');let t=0;
 const advance=()=>{if(!demo||generation!==simEpoch)return;engine.step(t,[{zone:'Meja A',people:+(t<8),seated:+(t<8),ware:1,item:1,itemLabels:['phone'],spill:0,visible:true},{zone:'Lantai A',people:0,seated:0,ware:0,item:0,spill:+(t>=5),visible:true}]);$('clock').textContent=time(t);render();if(t++<24)setTimeout(advance,100);};advance();
};
$('hud')?.addEventListener('change',()=>draw());
render();
if(location.hash.startsWith('#demo')) loadPreset().catch(e=>status(`Demo gagal dimuat: ${e.message}`));
async function loadPreset(){
 status('Memuat rekaman dan prediksi lokal…');
 const fetchLocal=async path=>{const r=await fetch(`/demo/${path}`);if(!r.ok)throw Error(`Bahan ${path} tidak tersedia.`);return r;};
 const [video,pred,ref]=await Promise.all([fetchLocal('movie').then(r=>r.blob()),fetchLocal('predictions').then(r=>r.json()),fetchLocal('reference').then(r=>r.json())]);
 if(pred.video!==ref.clip)throw Error('Nama video dan JSON berbeda.');
 const parsed=validateDetections(pred);
 url=URL.createObjectURL(video);v.hidden=false;$('empty').hidden=true;
 const ready=new Promise((ok,fail)=>{v.addEventListener('loadedmetadata',ok,{once:true});v.addEventListener('error',()=>fail(Error('MP4 tidak dapat diputar.')),{once:true});});
 v.src=url;await ready;
 if(parsed.at(-1).t>v.duration+.05)throw Error('Timestamp di luar video.');
 const isWeDetect=['#demo=wedetect','#demo=cafe','#demo=restoran','#demo=alarm-120'].includes(location.hash);
 activeModel=isWeDetect?'WeDetect-Tiny (CVPR 2026)':'YOLO11n v1 (Lokal)';
 if(isWeDetect&&$('hud'))$('hud').checked=true;
 zones=[ref.zone];clips=parsed;reset();refreshZones();update();$('location').textContent=pred.video;$('mode').textContent=isWeDetect?'WEDETECT CVPR 2026 · REPLAY':'OUTPUT MODEL · REPLAY';
 status(`${clips.length} sampel dari ${activeModel}. Tekan Putar.`);
}