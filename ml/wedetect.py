"""Inference lokal WeDetect-Tiny dengan deployment PyTorch resmi, tanpa model unduhan saat run."""
import argparse
import hashlib
import importlib.util
import json
import os
from math import ceil, floor
from pathlib import Path
from shutil import copyfileobj
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from zipfile import ZipFile

CACHE = Path(__file__).resolve().parent / 'cache/wedetect'
UPSTREAM = CACHE / 'upstream'
REV = '42c34c6742a22f26280bb0e59f95a701baee1a32'
WEIGHT_REV = '3b9d0670cbf300d0b48f900ae87a6c4785d88939'
WEIGHT_SHA = 'e1c881120c3ea51b09242f16a7da66f62423f47adabe7ffd2814ad002d2ac62c'
PROMPTS = {'person': '人', 'phone': '手机', 'plate': '盘子', 'bowl': '碗', 'cup': '杯子', 'bag': '背包'}
THRESHOLD = .30
MERGE_IOU = .50


def inside(poly, x, y):
    inside = False
    for (a, b), (c, d) in zip(poly, (*poly[1:], poly[0])):
        if abs((x-a)*(d-b) - (y-b)*(c-a)) < 1e-10 and min(a,c) <= x <= max(a,c) and min(b,d) <= y <= max(b,d):
            return True
        if (b > y) != (d > y) and x < (c-a)*(y-b)/(d-b)+a:
            inside = not inside
    return inside


def compare_frame(rgb, areas, detect):
    """A uses full image; B adds native table crops, never crop-level people."""
    if __package__:
        from .score import _iou
    else:
        from score import _iou
    start = perf_counter()
    def merge(rows):
        keep = []
        for row in sorted(rows, key=lambda b: -b['score']):
            if row['label'] == 'person' or not any(p['label'] == row['label'] and
                    _iou(p['box'], row['box']) > MERGE_IOU for p in keep):
                keep.append(row)
        return keep

    full = merge(detect(rgb))
    full_s = perf_counter() - start
    if not areas:
        return full, full, full_s, 0.
    start = perf_counter()
    w, h = rgb.size
    crops = []
    for poly in areas:
        xs, ys = zip(*poly)
        left, top = floor(min(xs)*w), floor(min(ys)*h)
        right, bottom = ceil(max(xs)*w), ceil(max(ys)*h)
        for row in detect(rgb.crop((left, top, right, bottom))):
            if row['label'] == 'person':
                continue
            x, y, u, v = row['box']
            x, u, y, v = x+left, u+left, y+top, v+top
            if inside(poly, (x+u)/2/w, (y+v)/2/h):
                crops.append({**row, 'box': [x, y, u, v]})
    return full, merge([*full, *crops]), full_s, perf_counter() - start


def checkpoint():
    """Strip training metadata; torch only unpickles the official tensor state_dict."""
    source = CACHE / 'wedetect_tiny.pth'
    if not source.is_file():
        raise FileNotFoundError(f'Checkpoint resmi belum lengkap: {source}')
    with source.open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != WEIGHT_SHA:
            raise ValueError('SHA-256 checkpoint resmi tidak cocok')
    target = CACHE / f'tensors-{WEIGHT_SHA}.pth'
    if target.is_file():
        return target
    with TemporaryDirectory(dir=CACHE) as folder, ZipFile(source) as src:
        part = Path(folder) / 'weights.pth'
        with ZipFile(part, 'x') as dst:
            for member in src.namelist():
                if member == 'wedetect_tiny/data.pkl':
                    raw = src.read(member)
                    # Offsets audited for this SHA only. No tensor key or storage is rewritten.
                    start, end = 280584, 435001
                    if not (raw[start:].startswith(b'X\x0a\0\0\0state_dict') and
                            raw[end:].startswith(b'X\x0b\0\0\0message_hub')):
                        raise ValueError('Struktur checkpoint resmi berubah')
                    dst.writestr(member, b'\x80\x02}(' + raw[start:end] + b'u.')
                else:
                    with src.open(member) as i, dst.open(member, 'w', force_zip64=True) as o:
                        copyfileobj(i, o, 1 << 20)
        try:
            os.link(part, target)
        except FileExistsError:
            pass
    return target


class WeDetect:
    def __init__(self, device='cuda:0'):
        weight = checkpoint()
        os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', TORCH_FORCE_WEIGHTS_ONLY_LOAD='1')
        sys.path.append(str(CACHE / 'deps'))  # reuse Torch/NumPy already installed by v1
        import torch
        import numpy as np

        self.torch, self.np = torch, np
        self.device = torch.device(device)
        torch.set_num_threads(2)
        spec = importlib.util.spec_from_file_location('wedetect_upstream', UPSTREAM / 'deploy/test_coco_pytorch.py')
        model = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(model)
        self.model = model
        with torch.inference_mode():
            text = model.XLMRobertaLanguageBackbone(str(UPSTREAM / 'xlm-roberta-base'), weight).eval().to(self.device)
            self.embeddings = torch.nn.functional.normalize(text(list(PROMPTS.values())), dim=-1)
        del text
        self.vision = model.SimpleYOLOWorldDetector('tiny', score_thr=THRESHOLD)

        def check_loaded(_, keys):
            allowed = {
                'bbox_head.dfl_conf',
                'backbone.norm.weight',
                'backbone.norm.bias',
                'backbone.head.weight',
                'backbone.head.bias',
            }
            if keys.missing_keys or any(k not in allowed for k in keys.unexpected_keys):
                raise ValueError(f'Pemetaan bobot WeDetect-Tiny tidak cocok: {keys}')

        handle = self.vision.register_load_state_dict_post_hook(check_loaded)
        model.load_vision_checkpoint(self.vision, weight)
        handle.remove()
        self.vision.eval().to(self.device)
        self.hardware = torch.cuda.get_device_name(self.device) if self.device.type == 'cuda' else 'CPU'

    def detect(self, rgb):
        w, h = rgb.size
        padded, ratio, _ = self.model.letterbox(rgb, self.vision.img_size)
        dx, dy = ((side - round(orig * ratio)) // 2 for side, orig in zip(self.vision.img_size, (w, h)))
        torch = self.torch
        with torch.inference_mode():
            data = torch.from_numpy(self.np.array(padded)).permute(2, 0, 1)[None].to(self.device).float() / 255
            pred, = self.vision.head_predict(self.vision.neck(self.vision.backbone(data)), self.embeddings)
            coordinates = (pred['bboxes'] - pred['bboxes'].new_tensor([dx, dy, dx, dy])) / ratio
            coordinates[:, 0::2].clamp_(0, w)
            coordinates[:, 1::2].clamp_(0, h)
            if not torch.isfinite(coordinates).all() or not torch.isfinite(pred['scores']).all():
                raise ValueError('Hasil WeDetect bukan bilangan hingga')
            return [dict(label=list(PROMPTS)[c], score=s, box=b)
                    for c, s, b in zip(pred['labels'].tolist(), pred['scores'].tolist(), coordinates.tolist(), strict=True)
                    if b[0] < b[2] and b[1] < b[3]]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--image', type=Path, required=True)
    cli.add_argument('--out', type=Path, required=True, help='JSON keluaran baru; gambar kotak disimpan di sampingnya')
    cli.add_argument('--device', choices=('cuda:0', 'cpu'), default='cuda:0')
    args = cli.parse_args()
    from PIL import Image, ImageDraw

    overlay = args.out.with_suffix('.png')
    if args.out.suffix != '.json' or args.out.exists() or overlay.exists():
        cli.error('Pilih jalur .json baru; keluaran lama tidak ditimpa')
    with Image.open(args.image) as image:
        rgb = image.convert('RGB')
    start = perf_counter()
    model = WeDetect(args.device)
    loaded = perf_counter()
    boxes = model.detect(rgb)
    elapsed = perf_counter() - loaded
    result = dict(image=str(args.image), size=rgb.size, checkpoint_sha256=WEIGHT_SHA, upstream=REV,
                  checkpoint_revision=WEIGHT_REV, threshold=THRESHOLD, prompts=PROMPTS, device=args.device,
                  hardware=model.hardware, torch=str(model.torch.__version__), load_s=loaded-start,
                  inference_s=elapsed, boxes=boxes)
    draw = ImageDraw.Draw(rgb)
    for row in boxes:
        box = row['box']
        draw.rectangle(box, outline='#ffe24f', width=2)
        draw.text((box[0], max(0, box[1]-12)), f'{row["label"]} {row["score"]:.2f}', fill='white', stroke_width=1)
    with args.out.open('x', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=True, allow_nan=False, indent=2)
    with overlay.open('xb') as f:
        rgb.save(f, format='PNG')
    print(f'{model.hardware}: {len(boxes)} kotak, {elapsed:.4f} s inferensi; {args.out}')


if __name__ == '__main__':
    main()
