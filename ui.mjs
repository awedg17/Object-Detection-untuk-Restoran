import {createEngine,observations,validateDetections} from './engine.mjs';
const $=id=>document.getElementById(id), v=$('video'), canvas=$('overlay'), ctx=canvas.getContext('2d');
let clips=[],zones=[],engine=createEngine(),cursor=0,frame=null,url='',draft=null,mode='',run=crypto.randomUUID(),demo=false,key='',simEpoch=0,evidence=new Map();
const load=(k,f)=>{try{return JSON.parse(localStorage.getItem(k))??f;}catch{return f;}}, save=(k,x)=>{try{localStorage.setItem(k,JSON.stringify(x));}catch{status('Penyimpanan browser penuh atau dinonaktifkan.');}};
let records=load('visi-history-v1',[]);
const status=x=>$('status').textContent=x;
const time=t=>`${String(Math.floor(t/60)).padStart(2,'0')}:${String(Math.floor(t%60)).padStart(2,'0')}`;
const label={spill:'Cek tumpahan',clear_table:'Angkat alat makan',left_item:'Cek barang tertinggal'};
const job={spill:'Petugas kebersihan · cek dan bersihkan area',clear_table:'Waiter / server · cek meja dan angkat alat makan',left_item:'Petugas · cek dan amankan barang'};
const element=(tag,text)=>Object.assign(document.createElement(tag),{textContent:text});
function pick(){return JSON.stringify([demo,engine.events.map(e=>[e.kind,e.zone,e.open_s,e.close_s]),records]);}
let rendered='';
function render(){
 const signature=pick(); if(rendered===signature)return; rendered=signature;
 const q=$('queue'),h=$('history');q.replaceChildren();h.replaceChildren();let n=0;
 const active=engine.events.map(e=>({...e,id:`${run}|${e.kind}|${e.zone}|${e.open_s}`,simulation:demo}));
 const current=new Map(active.map(e=>[e.id,e]));
 const incidents=[...active,...records.filter(r=>!current.has(r.id))];
 for(const e of incidents.sort((a,b)=>Number(b.kind==='spill')-Number(a.kind==='spill')||a.open_s-b.open_s)){
  const r=records.find(x=>x.id===e.id), state=r?.state??(e.close_s===null?'Baru':'Kondisi hilang');
  const live=current.has(e.id)&&e.close_s===null&&!['Selesai','Alarm salah'].includes(state);
  if(live)n++;
  const card=element('article','');card.dataset.kind=e.kind;
  card.append(element('h3',`${label[e.kind]} · ${e.zone}`),element('p',job[e.kind]),element('small',`${e.simulation?'Simulasi aturan · ':''}${time(e.open_s)} · ${state}${e.detail?' · '+e.detail:''}`));
  if(e.close_s!==null)card.append(element('small',`Bukti hilang ${time(e.close_s)}`));
  const thumbnail=evidence.get(e.id);if(thumbnail){const image=new Image();image.alt=`Bukti ${label[e.kind]} di ${e.zone}`;image.src=thumbnail;card.append(image);}
  if(live){
   const buttons=element('div','');buttons.className='actions';
   for(const [title,next] of [['Ambil tugas','Diambil'],['Selesai','Selesai'],['Alarm salah','Alarm salah']]){
    const b=element('button',title);b.disabled=state===next;b.onclick=()=>{records=[...records.filter(x=>x.id!==e.id),{...e,state:next,handledAt:new Date().toISOString()}];save('visi-history-v1',records);render();};buttons.append(b);
   }card.append(buttons);
  }
  (live?q:h).append(card);
 }
 $('count').textContent=`${n} aktif`; $('queue-hint').textContent=n?'':'Belum ada alarm aktif.';
}
function reset(){engine=createEngine({table_vacancy:Number($('wait').value)});cursor=0;frame=null;run=crypto.randomUUID();evidence.clear();render();}
function line(points,color,closed=true){if(!points?.length)return;ctx.beginPath();points.forEach(([x,y],i)=>i?ctx.lineTo(x*canvas.width,y*canvas.height):ctx.moveTo(x*canvas.width,y*canvas.height));if(closed)ctx.closePath();ctx.strokeStyle=color;ctx.stroke();}
function draw(){
 if(!v.videoWidth)return; canvas.width=v.videoWidth;canvas.height=v.videoHeight;ctx.lineWidth=Math.max(2,canvas.width/600);ctx.font=`${Math.max(12,canvas.width/62)}px sans-serif`;
 for(const z of zones){line(z.area,z.floor?'#ffc773':'#c995ff');line(z.seat,'#80dcd6');const [x,y]=z.area[0];ctx.fillStyle='#f3f1f6';ctx.fillText(z.name,x*canvas.width+4,y*canvas.height+16);}
 if(draft)line(draft,'#fff',false);
 if($('boxes').checked&&frame?.observable!==false)for(const b of frame?.boxes??[]){const [x,y,x2,y2]=b.box.map((n,i)=>n*(i%2?canvas.height:canvas.width));ctx.strokeStyle='#80dcd6';ctx.strokeRect(x,y,x2-x,y2-y);ctx.fillStyle='#80dcd6';ctx.fillText(b.label+(b.score===undefined?'':` ${Math.round(b.score*100)}%`),x,Math.max(12,y-3));}
}
function capture(){
 if(!v.videoWidth||v.readyState<2||demo)return;
 for(const e of engine.events.filter(e=>e.open_s===frame?.t)){
  const thumb=document.createElement('canvas');thumb.width=Math.min(320,v.videoWidth);thumb.height=Math.round(thumb.width*v.videoHeight/v.videoWidth);const c=thumb.getContext('2d');c.drawImage(v,0,0,thumb.width,thumb.height);c.drawImage(canvas,0,0,thumb.width,thumb.height);evidence.set(`${run}|${e.kind}|${e.zone}|${e.open_s}`,thumb.toDataURL('image/jpeg',.76));
 }
}
function update(){
 if(demo)return;
 const t=v.currentTime;$('seek').value=t;$('clock').textContent=time(t)+(Number.isFinite(v.duration)?` / ${time(v.duration)}`:'');
 if(v.seeking)return;
 if(cursor&&clips[cursor-1].t>t){engine=createEngine({table_vacancy:Number($('wait').value)});cursor=0;frame=null;}
 while(cursor<clips.length&&clips[cursor].t<=t){frame=clips[cursor++];engine.step(frame.t,observations(frame,zones));}
 if(frame&&t-frame.t>1.5){frame=null;status('Tidak ada observasi deteksi dekat waktu ini. Timer tidak berjalan tanpa bukti.');}
 draw();capture();render();
}
function tick(){update();requestAnimationFrame(tick);}requestAnimationFrame(tick);
function refreshZones(){
 $('zones').replaceChildren();for(const z of zones){const li=element('li',`${z.name} · ${z.floor?'lantai':z.seat.length?'meja + kursi':'meja; kursi belum ada'} `),b=element('button','Hapus');b.onclick=()=>{zones=zones.filter(x=>x!==z);commitZones();};li.append(b);$('zones').append(li);}draw();
}
function commitZones(){if(key)save(key,zones);reset();refreshZones();update();}
function finishDraft(){draft=null;canvas.classList.remove('editing');for(const id of ['save','cancel','point'])$(id).disabled=true;$('points').value='0 titik';draw();}
function addPoint(x,y){if(!draft)return;if(![x,y].every(n=>Number.isFinite(n)&&n>=0&&n<=1)){status('Titik harus di dalam video (0–1).');return;}draft.push([x,y]);$('points').value=`${draft.length} titik`;draw();}
$('movie').onchange=()=>{
 const file=$('movie').files[0];if(!file)return;if(!/\.mp4$/i.test(file.name)){status('Pilih file .mp4.');return;}
 demo=false;simEpoch++;v.pause();clips=[];finishDraft();if(url)URL.revokeObjectURL(url);url=URL.createObjectURL(file);v.src=url;v.hidden=false;$('empty').hidden=true;key=`visi-zones-v1:${file.name}:${file.size}:${file.lastModified}`;zones=load(key,[]);reset();refreshZones();$('location').textContent=file.name;$('mode').textContent='MODEL BELUM TERHUBUNG';status('Video lokal. Impor JSON keluaran model untuk menghasilkan alarm dari video.');
};
v.onloadedmetadata=()=>{for(const id of ['play','restart','seek'])$(id).disabled=false;$('seek').max=v.duration;update();};v.onerror=()=>status('Video gagal dibuka. Coba MP4 H.264.');v.onplay=()=>$('play').textContent='Jeda';v.onpause=()=>$('play').textContent='Putar';v.onended=()=>$('play').textContent='Putar';
$('play').onclick=()=>{if(demo){demo=false;simEpoch++;reset();$('mode').textContent=clips.length?'OUTPUT MODEL · REPLAY':'MODEL BELUM TERHUBUNG';}if(v.paused)v.play().catch(e=>status(e.message));else v.pause();};
$('speed').onchange=()=>v.playbackRate=Number($('speed').value);
$('seek').oninput=()=>{if(!demo)v.currentTime=Number($('seek').value);};
$('restart').onclick=()=>{demo=false;simEpoch++;v.pause();v.currentTime=0;reset();$('mode').textContent=clips.length?'OUTPUT MODEL · REPLAY':'MODEL BELUM TERHUBUNG';status('Sesi replay baru.');};
$('wait').onchange=()=>{if(!$('wait').checkValidity()||!$('wait').value){$('wait').value=120;status('Timer harus 1–3600 detik.');}reset();update();};
$('detections').onchange=async()=>{
 const file=$('detections').files[0];if(!file)return;
 try{if(!v.videoWidth)throw Error('Impor MP4 sebelum JSON.');if(file.size>50_000_000)throw Error('JSON terlalu besar (maksimal 50 MB).');
 const data=JSON.parse(await file.text());if(data.video&&data.video!==$('movie').files[0]?.name)throw Error('JSON ini untuk video lain.');
 const parsed=validateDetections(data);if(parsed.at(-1).t>v.duration+.05)throw Error('Timestamp JSON melebihi durasi MP4.');
 demo=false;simEpoch++;clips=parsed;reset();$('mode').textContent='OUTPUT MODEL · REPLAY';status(`${clips.length} sampel deteksi dimuat.${zones.length?'':' Gambar zona sebelum uji alarm.'}`);update();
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
render();
