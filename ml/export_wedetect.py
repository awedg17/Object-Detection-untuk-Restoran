"""Ekspor replay video JSON menggunakan WeDetect-Tiny (CVPR 2026) untuk Visi Ruang Makan."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic

from PIL import Image

if __package__:
    from . import export_video, pipeline
    from .wedetect import THRESHOLD, WEIGHT_REV, WEIGHT_SHA, WeDetect, compare_frame
else:
    import export_video, pipeline
    from wedetect import THRESHOLD, WEIGHT_REV, WEIGHT_SHA, WeDetect, compare_frame

ROOT = pipeline.ROOT


def parse_zones(path: Path | None) -> list[list[list[float]]]:
    """Ekstrak poligon area meja ternormalisasi [0, 1] dari berkas JSON zona."""
    if path is None:
        return []
    doc = json.loads(path.read_text(encoding='utf8'))
    if isinstance(doc, dict):
        if 'zone' in doc and isinstance(doc['zone'], dict):
            doc = [doc['zone']]
        elif 'zones' in doc and isinstance(doc['zones'], list):
            doc = doc['zones']
        elif 'area' in doc:
            doc = [doc]
        else:
            raise ValueError('Format JSON zona tidak dikenali')
    if not isinstance(doc, list):
        raise ValueError('JSON zona harus berupa daftar poligon atau objek zona')
    areas = []
    for item in doc:
        poly = item.get('area') if isinstance(item, dict) else item
        if isinstance(item, dict) and item.get('floor'):
            continue
        if not isinstance(poly, list) or len(poly) < 3:
            continue
        clean = [[float(pt[0]), float(pt[1])] for pt in poly]
        if any(not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0) for x, y in clean):
            raise ValueError('Koordinat zona harus ternormalisasi di rentang [0, 1]')
        areas.append(clean)
    return areas


def normalize_boxes(rows: list[dict], width: int, height: int) -> list[dict]:
    """Konversi kotak piksel [x1, y1, x2, y2] ke koordinat ternormalisasi [0, 1]."""
    out = []
    for row in rows:
        x1, y1, x2, y2 = row['box']
        nx1 = max(0.0, min(1.0, x1 / width))
        ny1 = max(0.0, min(1.0, y1 / height))
        nx2 = max(0.0, min(1.0, x2 / width))
        ny2 = max(0.0, min(1.0, y2 / height))
        if nx1 < nx2 and ny1 < ny2:
            out.append({
                'label': row['label'],
                'box': [round(nx1, 6), round(ny1, 6), round(nx2, 6), round(ny2, 6)],
                'score': round(float(row['score']), 6),
            })
    return out


def _load_spill_v1(lock: dict, runtime_dir: str):
    os.environ.update(
        YOLO_CONFIG_DIR=runtime_dir,
        MPLCONFIGDIR=runtime_dir,
        YOLO_AUTOINSTALL='false',
        YOLO_OFFLINE='true',
        YOLO_VERBOSE='false',
        WANDB_MODE='disabled',
        COMET_MODE='DISABLED',
    )
    import torch, ultralytics
    if not torch.cuda.is_available():
        raise RuntimeError('CUDA 0 tidak tersedia untuk detektor tumpahan v1')
    path = ROOT / lock['tasks']['spills']['weights'].replace('\\', '/')
    model = ultralytics.YOLO(str(path))
    export_video.check_names(model.names, pipeline.C['models']['spills'])
    return model, export_video.predict_kwargs(lock), lock['tasks']['spills']['threshold']


def export_wedetect_video(
    video: Path,
    out: Path,
    zones_path: Path | None = None,
    mode: str = 'auto',
    device: str = 'cuda:0',
    with_spill: bool = False,
) -> dict:
    """Proses MP4 dengan WeDetect-Tiny dan simpan JSON kontrak v1 + trace."""
    out, trace_path = export_video.output_paths(out.absolute())
    video = video.resolve(strict=True)
    areas = parse_zones(zones_path) if mode != 'a' else []
    use_mode_b = mode == 'b' or (mode == 'auto' and bool(areas))
    if mode == 'b' and not areas:
        raise ValueError('Mode B memerlukan --zones dengan minimal satu poligon meja')

    start = monotonic()
    sha = pipeline.digest(video)
    media = export_video.probe_video(video)
    model = WeDetect(device)

    spill_bundle = None
    tmp_ctx = None
    if with_spill:
        lock = export_video.checked_lock()
        tmp_ctx = TemporaryDirectory(prefix='export-wedetect-spill-')
        spill_bundle = _load_spill_v1(lock, tmp_ctx.name)

    frames = []
    infer_s = 0.0
    try:
        with closing(export_video.sample_frames(video, media)) as decoded:
            for _, pts, pixels in decoded:
                rgb = Image.fromarray(pixels[:, :, ::-1].copy())
                t = float(pts * media.time_base)
                if use_mode_b:
                    _, dets, full_s, crop_s = compare_frame(rgb, areas, model.detect)
                    infer_s += full_s + crop_s
                else:
                    t0 = monotonic()
                    dets = model.detect(rgb)
                    infer_s += monotonic() - t0
                boxes = normalize_boxes(dets, media.width, media.height)
                if spill_bundle is not None:
                    spill_model, spill_kwargs, spill_thr = spill_bundle
                    res, = spill_model.predict([pixels], **spill_kwargs)
                    rows = export_video.raw_rows(res, pixels, pipeline.C['models']['spills'])
                    spill_boxes, _ = export_video.postprocess(rows, pipeline.C['models']['spills'], spill_thr)
                    boxes.extend(spill_boxes)
                frames.append({'t': t, 'boxes': boxes})
                if len(frames) % 32 == 0:
                    print(f'{len(frames)} sampel selesai; PTS terakhir {t:g} s', file=sys.stderr, flush=True)
    finally:
        if tmp_ctx is not None:
            tmp_ctx.cleanup()

    if pipeline.digest(video) != sha:
        raise ValueError('Video berubah selama ekspor')

    counts = {
        'samples': len(frames),
        'empty_samples': sum(not f['boxes'] for f in frames),
        'boxes': sum(len(f['boxes']) for f in frames),
        'mode': 'B (full + zone crop)' if use_mode_b else 'A (full frame)',
        'with_spill_v1': with_spill,
        'inference_s': round(infer_s, 3),
        'elapsed_s': round(monotonic() - start, 3),
    }
    trace = {
        'video': video.name,
        'video_sha256': sha,
        'detector': 'WeDetect-Tiny (CVPR 2026)',
        'checkpoint_sha256': WEIGHT_SHA,
        'checkpoint_revision': WEIGHT_REV,
        'threshold': THRESHOLD,
        'hardware': model.hardware,
        'device': device,
        'mode': counts['mode'],
        'zones_count': len(areas),
        'with_spill_v1': with_spill,
        'stream': {
            'width': media.width,
            'height': media.height,
            'time_base': str(media.time_base),
            'decoded_frames': len(media.pts),
            'duration_s': media.duration_s,
        },
        'counts': counts,
        'generated_utc': datetime.now(timezone.utc).isoformat(),
    }

    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='.export-wd-', dir=out.parent) as staging:
        replay, audit = Path(staging) / 'replay', Path(staging) / 'trace'
        for path_obj, data in ((replay, {'version': 1, 'video': video.name, 'frames': frames}), (audit, trace)):
            with path_obj.open('x', encoding='utf8', newline='\n') as f:
                json.dump(data, f, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
                f.write('\n')
        os.replace(audit, trace_path)
        try:
            os.replace(replay, out)
        except BaseException:
            trace_path.unlink(missing_ok=True)
            raise
    return counts


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--video', type=Path, required=True, help='MP4 lokal dengan PTS')
    cli.add_argument('--out', type=Path, required=True, help='JSON replay baru; .trace.json ditulis di sampingnya')
    cli.add_argument('--zones', type=Path, default=None, help='JSON zona meja ternormalisasi untuk Mode B')
    cli.add_argument('--mode', choices=('auto', 'a', 'b'), default='auto')
    cli.add_argument('--device', choices=('cuda:0', 'cpu'), default='cuda:0')
    cli.add_argument('--with-spill', action='store_true', help='Sertakan detektor tumpahan v1')
    args = cli.parse_args()
    try:
        print(json.dumps(export_wedetect_video(
            args.video, args.out, args.zones, args.mode, args.device, args.with_spill
        ), ensure_ascii=False))
    except (ValueError, OSError, RuntimeError, subprocess.CalledProcessError) as e:
        cli.exit(1, f'Ekspor WeDetect gagal: {e}\n')


if __name__ == '__main__':
    main()
