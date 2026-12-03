"""Local training pipeline. Run from any directory; keep the source ZIP immutable."""
from pathlib import Path
import csv
import hashlib
import json
import os
import sys
import subprocess

ML = Path(__file__).resolve().parent
ROOT = ML.parent
C = json.loads((ML/'kontrak.json').read_text(encoding='utf8'))
DATA = ROOT/C['source']
OUT = ML/'results'


def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def store(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name+'.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf8')
    tmp.replace(path)


def rows(task, split=None):
    with (DATA/task/'manifest.csv').open(encoding='utf-8-sig', newline='') as f:
        return [r for r in csv.DictReader(f) if split is None or r['split']==split]


def audit():
    from PIL import Image, ImageDraw
    archive = ROOT/'Paket-Visi-Ruang-Makan.zip'
    if digest(archive) != C['dataset_zip_sha256']:
        raise ValueError('ZIP checksum mismatch')
    run = subprocess.run([sys.executable,'-B',str(DATA/'tools/verify.py')], capture_output=True, text=True, check=True)
    sums = (DATA/'assets.sha256').read_text().splitlines()
    decoded, groups, candidates, examples = {}, {}, {}, []
    for task,names in C['models'].items():
        manifest = rows(task)
        decoded[task] = 0
        groups[task] = {s:len({r['group'] for r in manifest if r['split']==s}) for s in ('train','val','test')}
        for r in manifest:
            p = DATA/task/r['file']
            with Image.open(p) as im:
                rgb = im.convert('RGB'); rgb.load(); W,H=rgb.size
            decoded[task] += 1
            if r['split']!='train': continue
            lab=(DATA/task/'labels'/'train'/p.with_suffix('.txt').name).read_text().splitlines()
            boxes=[(names[int(k)],*map(float,xywh)) for k,*xywh in [l.split() for l in lab if l.strip()]]
            for k,x,y,w,h in boxes:
                candidates.setdefault(k,[]).append((w*h*W*H,str(p.relative_to(ROOT).as_posix()),boxes))
            if task=='spills' and not boxes:
                candidates.setdefault('negative_spill',[]).append((0,p.relative_to(ROOT).as_posix(),boxes))
    candidates['smallest_phone']=candidates['phone']
    colors=['#FFAE42','#55E4FA','#FFD300','#91FD8E','#FD84CC','#ACA6FF','#FF7867']
    palette=dict(zip([*C['models']['objects'],*C['models']['spills']],colors))
    board=Image.new('RGB',(1020,810),'#111111'); draw=ImageDraw.Draw(board)
    for i,key in enumerate([*C['models']['objects'],'liquid_spill','negative_spill','smallest_phone']):
        seq=sorted(candidates[key],key=lambda q:(q[0],q[1])); _,file,boxes=seq[0 if key=='smallest_phone' else len(seq)//2]
        with Image.open(ROOT/file) as im: im=im.convert('RGB'); im.thumbnail((328,228))
        px=340*(i%3)+(340-im.width)//2; py=270*(i//3)+25; board.paste(im,(px,py))
        for k,x,y,w,h in boxes:
            a,b,d,e=px+(x-w/2)*im.width,py+(y-h/2)*im.height,px+(x+w/2)*im.width,py+(y+h/2)*im.height
            draw.rectangle((a,b,d,e),outline=palette[k],width=2); draw.text((a+2,max(py,b-11)),k,fill=palette[k],stroke_width=1,stroke_fill='black')
        draw.text((340*(i%3)+6,270*(i//3)+4),key+' | '+Path(file).stem,fill='white')
        examples.append({'class':key,'file':file,'labels':boxes})
    OUT.mkdir(parents=True,exist_ok=True); board.save(OUT/'train_labels.jpg',quality=92)
    store(OUT/'audit.json',dict(zip_sha256=digest(archive), verified_assets=len(sums), decoded=decoded, groups=groups, examples=examples, verifier_stdout=run.stdout))
    print(run.stdout, decoded, flush=True)


def train_spec(task, smoke=False):
    import shutil
    import yaml
    src = DATA/task
    names = C['models'][task]
    if list(yaml.safe_load((src/'data.yaml').read_text())['names'].values()) != names:
        raise ValueError('class order mismatch: '+task)
    view = ML/'cache'/('smoke_data' if smoke else 'fit_data')/task
    for split in ('train','val'):
        taken=rows(task,split)
        if smoke: taken=taken[:(8 if split=='train' else 4)]
        for row in taken:
            rel = Path(row['file']); lab=Path('labels')/split/rel.with_suffix('.txt').name
            for f in [rel,lab]:
                target=view/f; target.parent.mkdir(parents=True,exist_ok=True)
                if not target.exists(): shutil.copyfile(src/f,target)
                if digest(target)!=digest(src/f): raise ValueError('training copy mismatch: '+str(target))
        if len(list((view/'images'/split).glob('*.jpg')))!=len(taken): raise ValueError('unexpected training images')
    spec = {'path':str(view), 'train':'images/train','val':'images/val', 'names':names}
    path = view/'fit.yaml'; path.write_text(yaml.safe_dump(spec,sort_keys=False),encoding='utf8')
    return path,spec


def fit_preflight(dst, receipt):
    if not receipt.exists(): raise ValueError('missing smoke receipt')
    s=json.loads(receipt.read_text(encoding='utf8'))
    if s.get('reload_ok') is not True or s.get('batches',0)<1: raise ValueError('invalid smoke receipt')
    if dst.exists(): raise FileExistsError(f'{dst}: use a fresh run or explicit resume')


def library():
    os.environ.update(YOLO_CONFIG_DIR=str(ML/'cache'/'ultralytics'), YOLO_AUTOINSTALL='false', YOLO_OFFLINE='true', YOLO_VERBOSE='false', MPLCONFIGDIR=str(ML/'cache'/'mpl'), WANDB_MODE='disabled', COMET_MODE='DISABLED', OMP_NUM_THREADS='2', OPENBLAS_NUM_THREADS='2', MKL_NUM_THREADS='2')
    import torch, ultralytics
    torch.set_num_threads(2)
    return torch,ultralytics


def fit(task,smoke=False,resume=False):
    from datetime import datetime,timezone
    from importlib.metadata import distributions
    from time import monotonic
    weight=ROOT/C['pretrained']; name='smoke' if smoke else task; dst=ML/'runs'/name; receipt=OUT/'smoke.json'; last=dst/'weights/last.pt'
    if digest(weight)!=C['pretrained_sha256'] or json.loads((OUT/'audit.json').read_text())['zip_sha256']!=C['dataset_zip_sha256']:
        raise ValueError('source fingerprint mismatch')
    if not smoke and not resume: fit_preflight(dst,receipt)
    if (smoke and dst.exists()) or (resume and (not last.is_file() or (OUT/(name+'_fit.json')).exists())): raise ValueError('cannot overwrite or resume this run')
    spec,_=train_spec(task,smoke); torch,ultra=library()
    if not torch.cuda.is_available(): raise RuntimeError('No CUDA: stop before silently starting a long CPU fit')
    env={'python':sys.version,'executable':sys.executable,'torch':torch.__version__,'cuda':torch.version.cuda,'ultralytics':ultra.__version__,'gpu':torch.cuda.get_device_name(0),'vram_bytes':torch.cuda.get_device_properties(0).total_memory,'packages':sorted({f"{d.metadata['Name']}=={d.version}" for d in distributions()})}
    store(OUT/'environment.json',env)
    model=ultra.YOLO(str(last if resume else weight))
    # No AMP auto-check download: train full precision in this local run.
    config=dict(data=str(spec),project=str(ML/'runs'),name=name,epochs=1 if smoke else 80,patience=15,imgsz=640,batch=4,workers=0 if smoke else 2,seed=42,device=0,pretrained=True,amp=False,deterministic=True,optimizer='AdamW',lr0=0.001,weight_decay=0.0005,mosaic=0.25,close_mosaic=5,translate=0.05,scale=0.2,hsv_h=0.005,hsv_s=0.2,hsv_v=0.25,fliplr=0.5,plots=False,cache=False,save=True,verbose=False,exist_ok=False)
    if resume: config={'resume':True,'device':0}
    batches=0; start=monotonic(); status=OUT/(name+'_status.json'); job={'job_id':name,'pid':os.getpid(),'stage':'start','epochs_cap':1 if smoke else 80,'epoch':0,'started_utc':datetime.now(timezone.utc).isoformat(),'exit_code':None}
    def update(stage,**values):
        job.update(stage=stage,elapsed_s=round(monotonic()-start,2),last_progress_utc=datetime.now(timezone.utc).isoformat(),**values); store(status,job)
    def on_batch(trainer):
        nonlocal batches
        batches+=1
        if smoke or batches==1 or batches%50==0: update('fit',epoch=int(trainer.epoch)+1,batches=batches)
    def on_epoch(trainer):
        update('epoch_saved',epoch=int(trainer.epoch)+1,batches=batches); print(f"{name} epoch {job['epoch']}, {job['elapsed_s']}s",flush=True)
    model.add_callback('on_train_batch_end',on_batch); model.add_callback('on_model_save',on_epoch); update('initializing')
    try:
        model.train(**config)
        best=dst/'weights/best.pt'
        if not best.is_file() or not last.is_file() or batches<1: raise RuntimeError('missing training artifacts')
        reloaded=ultra.YOLO(str(best)); image=DATA/task/rows(task,'val')[0]['file']
        check=reloaded.predict(str(image),imgsz=640,device=0,verbose=False,rect=False,save=False)
        if len(check)!=1 or list(reloaded.names.values())!=C['models'][task]: raise RuntimeError('checkpoint reload failed')
        with (dst/'results.csv').open(encoding='utf8') as f: hist=list(csv.DictReader(f,skipinitialspace=True))
        import math
        if not hist or not all(math.isfinite(float(v)) for r in hist for k,v in r.items() if '/loss' in k or 'loss' in k): raise RuntimeError('invalid loss history')
        info={'task':task,'smoke':smoke,'reload_ok':True,'batches':batches,'epochs':len(hist),'best':str(best.relative_to(ROOT)),'best_sha256':digest(best),'last_sha256':digest(last),'start_weights_sha256':digest(weight),'wall_s':round(monotonic()-start,2),'config':config,'epoch_history':str((dst/'results.csv').relative_to(ROOT))}
        store(receipt if smoke else OUT/(name+'_fit.json'),info); update('finished',exit_code=0); print(json.dumps(info),flush=True)
    except BaseException as e:
        update('failed',exit_code=1,error=f'{type(e).__name__}: {e}'); raise


def verify_lock(task,weight,lock):
    if not lock.is_file(): raise ValueError('missing test lock')
    spec=json.loads(lock.read_text(encoding='utf8'))
    if spec['tasks'][task]['sha256']!=digest(weight) or spec.get('contract_sha256')!=digest(ML/'kontrak.json') or spec.get('scorer_sha256')!=digest(ML/'score.py') or spec.get('inference_sha256')!=digest(Path(__file__)):
        raise ValueError('lock does not match checkpoint, inference or metric contract')
    return spec


def predict_raw(task,split):
    from time import monotonic
    if split not in ('val','test'): raise ValueError(split)
    best=ML/'runs'/task/'weights/best.pt'; dst=OUT/f'{task}_{split}.json'
    if dst.exists(): raise FileExistsError(f'{dst}: reuse saved predictions')
    if split=='test': verify_lock(task,best,OUT/'lock.json')
    manifest=rows(task,split); meta=json.loads((OUT/(task+'_fit.json')).read_text(encoding='utf8'))
    if digest(best)!=meta['best_sha256']: raise ValueError('checkpoint differs from completed fit')
    torch,ultra=library(); model=ultra.YOLO(str(best)); conf=C['inference']; raw={}; start=monotonic()
    torch.cuda.init()  # Cold inference process: initialize allocator before reading its counters.
    torch.cuda.reset_peak_memory_stats(0)
    if list(model.names.values())!=C['models'][task]: raise ValueError('class order mismatch')
    for i in range(0,len(manifest),4):
        batch=manifest[i:i+4]; imgs=[str(DATA/task/r['file']) for r in batch]
        res=model.predict(imgs,imgsz=conf['imgsz'],conf=conf['candidate_conf'],iou=conf['nms_iou'],max_det=conf['max_det'],augment=conf['augment'],rect=conf['rect'],device=0,half=False,batch=4,verbose=False,save=False)
        if len(res)!=len(batch): raise ValueError('inference missing image')
        for row,out in zip(batch,res):
            if Path(out.path).resolve() != (DATA/task/row['file']).resolve(): raise ValueError('image order mismatch')
            b=out.boxes.cpu(); raw[row['id']]=[[int(c),p,*xy] for c,p,xy in zip(b.cls.tolist(),b.conf.tolist(),b.xyxyn.clamp(0,1).tolist())]
    if len(raw)!=len(manifest): raise ValueError('duplicate or missing id')
    store(dst,raw); store(OUT/f'{task}_{split}_inference.json',{'ids':list(raw),'images':len(raw),'n_candidates':sum(map(len,raw.values())),'sha256':digest(dst),'checkpoint_sha256':digest(best),'wall_s':round(monotonic()-start,2),'peak_cuda_mib':round(torch.cuda.max_memory_allocated()/2**20,1),'inference':conf})
    print(f'{task} {split}: {len(raw)} images, {dst}',flush=True)


def freeze():
    from datetime import datetime,timezone
    dst=OUT/'lock.json'
    if dst.exists() or any((OUT/f'{t}_test.json').exists() for t in C['models']): raise FileExistsError('evaluation lock/test already exists')
    if digest(ROOT/'Paket-Visi-Ruang-Makan.zip')!=C['dataset_zip_sha256']: raise ValueError('source mismatch')
    lock={'frozen_utc':datetime.now(timezone.utc).isoformat(),'contract_sha256':digest(ML/'kontrak.json'),'scorer_sha256':digest(ML/'score.py'),'inference_sha256':digest(Path(__file__)),'inference':C['inference'],'dataset_sha256':C['dataset_zip_sha256'],'tasks':{}}
    for t in C['models']:
        b=ML/'runs'/t/'weights/best.pt'; cal=OUT/f'{t}_calibration.json'; c=json.loads(cal.read_text(encoding='utf8')); th=c['threshold']; v=OUT/f'{t}_val.json'
        meta=json.loads((OUT/f'{t}_val_inference.json').read_text(encoding='utf8'))
        if th not in C['operating_point']['thresholds'] or meta['checkpoint_sha256']!=digest(b) or meta['sha256']!=digest(v): raise ValueError('invalid validation inputs')
        lock['tasks'][t]={'threshold':th,'weights':str(b.relative_to(ROOT)),'sha256':digest(b),'calibration_sha256':digest(cal),'val_predictions_sha256':digest(v)}
    store(dst,lock); print('frozen',lock['tasks'],flush=True)


if __name__=='__main__':
    args=sys.argv[1:]
    if args==['audit']: audit()
    elif args==['smoke']: fit('objects',smoke=True)
    elif len(args)==2 and args[0] in ('fit','resume') and args[1] in C['models']: fit(args[1],resume=args[0]=='resume')
    elif len(args)==3 and args[0]=='predict' and args[1] in C['models'] and args[2] in ('val','test'): predict_raw(args[1],args[2])
    elif args==['freeze']: freeze()
    else: raise SystemExit('usage: pipeline.py audit | smoke | fit/resume TASK | predict TASK val/test | freeze')
