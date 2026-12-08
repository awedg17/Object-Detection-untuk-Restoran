"""Compare WeDetect full frame vs table crops on frozen original video samples."""
import argparse
from contextlib import closing
from hashlib import file_digest
import json
from pathlib import Path
from time import perf_counter

from PIL import Image, ImageDraw
from export_video import ROOT, probe_video, sample_frames
from score import _match
from wedetect import MERGE_IOU, THRESHOLD, WEIGHT_SHA, WeDetect, compare_frame, inside

REF = ROOT / 'demo/wedetect/reference.json'
NAMES = {'phone': 'HP', 'plate': 'Piring', 'bowl': 'Mangkuk', 'cup': 'Cangkir'}


def digest(path):
    with path.open('rb') as f:
        return file_digest(f, 'sha256').hexdigest()


def read_sample(sample):
    video = ROOT / sample['video']
    media = probe_video(video)
    with closing(sample_frames(video, media)) as frames:
        for index, pts, pixels in frames:
            if index == sample['frame_index']:
                break
        else:
            raise ValueError(f'Frame bukan sampel exporter: {sample["id"]}')
    if (pts, str(media.time_base), float(pts * media.time_base)) != (sample['pts'], sample['time_base'], sample['t']):
        raise ValueError(f'PTS berbeda: {sample["id"]}')
    image = Image.fromarray(pixels[:, :, ::-1].copy())
    png = REF.with_name(sample['id'] + '.png')
    if digest(png) != sample['png_sha256'] or Image.open(png).convert('RGB').tobytes() != image.tobytes():
        raise ValueError(f'Piksel berbeda dari anotasi: {sample["id"]}')
    w, h = image.size
    if 'zone_ref' in sample:
        zone = json.loads((ROOT / sample['zone_ref']).read_bytes())
        if digest(video) != zone['clip_sha256']:
            raise ValueError(f'Video berbeda dari footage diagnosis: {video}')
        area = zone['zone']['area']
    else:
        area = [(x / w, y / h) for x, y in sample['area_px']]
    return image, area


def in_table(box, area, width, height):
    x, y, u, v = box
    return inside(area, (x+u)/(2*width), (y+v)/(2*height))


def compare_class(truth, predictions):
    gt = [(i, None, box) for i, box in enumerate(truth)]
    pred = [(i, row['score'], row['box']) for i, row in enumerate(predictions)]
    cell = _match(gt, pred, [.50])
    matched = {i: j for (i, _), j in zip(cell.ranked, cell.matches[.50], strict=True)}
    tp = sum(j >= 0 for j in matched.values())
    return dict(tp=tp, fp=len(pred)-tp, fn=len(gt)-tp, matches=matched)


def draw_comparison(image, rows, out):
    w, h = image.size
    panel = Image.new('RGB', (3*w, h+28), '#17191e')
    colors = {'phone': '#f6c453', 'plate': '#6bc8ff', 'bowl': '#f471b5', 'cup': '#8be296'}
    for i, (title, pred) in enumerate(rows):
        x = i*w
        annotated = image.copy()
        draw = ImageDraw.Draw(annotated)
        for row in pred:
            a, b, _, _ = row['box']
            c = colors[row['label']]
            draw.rectangle(row['box'], outline=c, width=2)
            label = NAMES[row['label']] + (f' {row["score"]:.2f}' if 'score' in row else '')
            draw.text((a, max(0, b-14)), label, fill=c, stroke_width=1, stroke_fill='black')
        panel.paste(annotated, (x, 28))
        ImageDraw.Draw(panel).text((x+8, 7), title, fill='white')
    with out.open('xb') as f:
        panel.save(f, 'PNG')


def evaluate(out, device):
    ref = json.loads(REF.read_bytes())
    assert (ref['protocol']['threshold'], ref['protocol']['merge_iou']) == (THRESHOLD, MERGE_IOU)
    samples = [(s, *read_sample(s)) for s in ref['samples']]
    out.mkdir(parents=True, exist_ok=False)
    begin = perf_counter()
    model = WeDetect(device)
    load_s = perf_counter() - begin
    model.detect(samples[0][1])  # one warmup on diagnosis; holdout is untouched
    results, totals = [], {}
    for sample, image, area in samples:
        w, h = image.size
        a, b, full_s, crop_s = compare_frame(image, [area], model.detect)
        modes = {'A': a, 'B': b}
        if 'v1_replay' in sample:
            frames = json.loads((ROOT / sample['v1_replay']).read_bytes())['frames']
            same, = [frame for frame in frames if frame['t'] == sample['t']]
            modes['YOLO v1'] = [{**r, 'box': [q * s for q, s in zip(r['box'], (w,h,w,h))]} for r in same['boxes']]
        scored = {}
        for name, preds in modes.items():
            rows = [r for r in preds if r['label'] in NAMES and in_table(r['box'], area, w, h)]
            scored[name] = {}
            for k in sample['scored_classes']:
                labels = sample['boxes'].get(k, [])
                if any(not in_table(box, area, w, h) for box in labels):
                    raise ValueError(f'Anotasi di luar zona: {sample["id"]}, {k}')
                scores = compare_class(labels, [r for r in rows if r['label'] == k])
                scored[name][k] = scores
                val = totals.setdefault((sample['split'], name, k), dict(samples=0, tp=0, fp=0, fn=0))
                val['samples'] += 1
                for field in ('tp', 'fp', 'fn'):
                    val[field] += scores[field]
        gt = [dict(label=k, box=box) for k, boxes in sample['boxes'].items() for box in boxes]
        draw_comparison(image, [('A: Frame utuh', [r for r in a if r['label'] in NAMES and in_table(r['box'], area,w,h)]),
                                ('B: Frame utuh + zona', [r for r in b if r['label'] in NAMES and in_table(r['box'], area,w,h)]),
                                ('Acuan visual (kelas dinilai)', gt)], out / (sample['id'] + '.png'))
        results.append(dict(id=sample['id'], split=sample['split'], t=sample['t'], area=area, boxes=modes,
                            A_s=full_s, B_s=full_s+crop_s, scores=scored))
    rows = []
    for (split, mode, label), vals in sorted(totals.items()):
        tp, fp, fn = (vals[k] for k in ('tp', 'fp', 'fn'))
        rows.append(dict(split=split, mode=mode, label=label, **vals,
                         precision=tp/(tp+fp) if tp+fp else None, recall=tp/(tp+fn) if tp+fn else None))
    with (out/'metrics.json').open('x', encoding='utf8') as f:
        json.dump(dict(reference_sha256=digest(REF), checkpoint_sha256=WEIGHT_SHA,
                       device=device, hardware=model.hardware, load_s=load_s, frames=results, metrics=rows),
                  f, ensure_ascii=False, indent=2, allow_nan=False)
    print(f'{len(results)} frames diuji: {out / "metrics.json"}')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--out', required=True, type=Path)
    cli.add_argument('--device', choices=('cuda:0', 'cpu'), default='cuda:0')
    cfg = cli.parse_args()
    evaluate(cfg.out, cfg.device)
