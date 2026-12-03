"""Evidence from saved validation predictions only; does not change any labels or thresholds."""
import json
import sys
from pathlib import Path
from PIL import Image, ImageDraw
if __package__:
    from . import score
else:
    import score

ML=Path(__file__).resolve().parent
C=json.loads((ML/'kontrak.json').read_text(encoding='utf8'))
OUT=ML/'results'


def examples(rows,gt,raw):
    candidates={'FP':[],'FN':[]}
    for row in rows:
        i=row['id']
        for cls,v in row['per_class'].items():
            for j in v['fp_indices']:
                _,p,*box=raw[i][j]; candidates['FP'].append(dict(kind='FP',id=i,index=j,label=cls,score=p,box=box))
            for j in v['fn_indices']:
                _,*box=gt[i][j]; candidates['FN'].append(dict(kind='FN',id=i,index=j,label=cls,score=None,box=box))
    chosen=[]
    for kind in ('FP','FN'):
        if candidates[kind]:
            seen={v['id'] for v in chosen}
            chosen.append(min(candidates[kind],key=lambda v:(v['id'] in seen,-(v['score'] or 0),v['id'],v['index'])))
    return chosen


def board(task,stage,items,gt,meta):
    base=ML.parent/C['source']/task
    if not items: return
    img=Image.new('RGB',(500*len(items),385),'#111111'); draw=ImageDraw.Draw(img)
    for col,k in enumerate(items):
        i=k['id']; path=base/meta[i]['file']
        with Image.open(path) as im: im=im.convert('RGB'); im.thumbnail((490,325))
        x0=500*col+(500-im.width)//2; y0=24
        img.paste(im,(x0,y0))
        def bbox(box,color,width=2):
            a,b,c,d=box; draw.rectangle((x0+a*im.width,y0+b*im.height,x0+c*im.width,y0+d*im.height),outline=color,width=width)
        cls=C['models'][task].index(k['label'])
        for cid,*b in gt[i]:
            if cid==cls: bbox(b,'#50e797')
        bbox(k['box'],'#ff4f68' if k['kind']=='FP' else '#fdd561',3)
        text=f"{k['kind']}  {k['label']}  score={k['score']:.2f}" if k['score'] is not None else f"FN  {k['label']}"
        draw.text((500*col+6,3),text,fill='white'); draw.text((500*col+6,352),i,fill='white')
    out=OUT/f'{stage}_{task}_val_examples'; img.save(out.with_suffix('.jpg'),quality=92)
    out.with_suffix('.json').write_text(json.dumps(items,indent=2),encoding='utf8')


def main(task,stage):
    if (task,stage) not in {('objects','baseline'),('objects','trained'),('spills','trained')}: raise ValueError('unsupported data')
    names=C['models'][task]; gt,meta=score.load_split(ML.parent/C['source']/task,'val',len(names)); prefix='baseline_' if stage=='baseline' else ''
    raw_path=OUT/(prefix+task+'_val.json'); raw=json.loads(raw_path.read_text(encoding='utf8'))
    if task=='objects':
        take=[0,2,3,4,5]; ns=[names[j] for j in take]
        def restrict(t): return {i:[[take.index(r[0]),*r[1:]] for r in a if r[0] in take] for i,a in t.items()}
        g,p=restrict(gt),restrict(raw); cal=score._calibration(task,ns,g,p,C['operating_point']['thresholds']); m,_=score.score_predictions(task,ns,g,p,cal['threshold'])
        comparison={'stage':stage,'split':'val','classes':ns,'images':len(g),'threshold_for_comparison_only':cal['threshold'],'macro_f1':cal['macro_f1'],'map50':m['map50'],'map50_95':m['map50_95'],'box_micro':m['box_micro'],'per_class':m['per_class']}
        (OUT/f'{stage}_common5_val.json').write_text(json.dumps(comparison,indent=2),encoding='utf8')
    th=cal['threshold'] if stage=='baseline' else json.loads((OUT/f'{task}_calibration.json').read_text(encoding='utf8'))['threshold']
    _,detail=score.score_predictions(task,names,gt,raw,th)
    if stage=='baseline':
        for row in detail: row['per_class'].pop('plate')
    selected=examples(detail,gt,raw); board(task,stage,selected,gt,meta)
    print(stage,task,'val',len(raw),'conf',th,[(r['kind'],r['id'],r['label']) for r in selected])


if __name__=='__main__': main(*sys.argv[1:])
