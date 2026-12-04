"""Ekspor replay v1 dari piksel dan PTS video lokal, tanpa fitting ulang."""
import argparse
import json
import os
import subprocess
import sys
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from fractions import Fraction
from itertools import batched
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile
from time import monotonic

if __package__:
    from . import pipeline, score
else:
    import pipeline, score

ML, ROOT = pipeline.ML, pipeline.ROOT
LOCK = ML / 'results/lock.json'
CONTRACT = ML / 'experiments/restaurant_v2/contracts.json'


def checked_lock(path: Path = LOCK) -> dict:
    contract = json.loads(CONTRACT.read_text(encoding='utf8'))
    if pipeline.digest(path) != contract['v1_lock_sha256']:
        raise ValueError('SHA-256 lock v1 tidak cocok')
    lock = json.loads(path.read_text(encoding='utf8'))
    for task, spec in lock['tasks'].items():
        weight = ROOT / spec['weights'].replace('\\', '/')
        pipeline.verify_lock(task, weight, path)  # bobot, kontrak, scorer, kode inferensi
        for suffix, key in [('calibration', 'calibration_sha256'), ('val', 'val_predictions_sha256')]:
            if pipeline.digest(ML / 'results' / f'{task}_{suffix}.json') != spec[key]:
                raise ValueError(f'SHA-256 {task}_{suffix} tidak cocok')
    if lock['inference'] != pipeline.C['inference'] or pipeline.digest(ROOT / 'Paket-Visi-Ruang-Makan.zip') != lock['dataset_sha256']:
        raise ValueError('Konfigurasi inferensi atau hash paket berbeda dari lock')
    return lock


def predict_kwargs(lock: dict) -> dict:
    c = lock['inference']
    return dict(imgsz=c['imgsz'], conf=c['candidate_conf'], iou=c['nms_iou'], max_det=c['max_det'],
                augment=c['augment'], rect=c['rect'], device=0, half=False, batch=4, verbose=False, save=False)


def check_names(actual, expected):
    if actual != dict(enumerate(expected)):
        raise ValueError(f'ID/urutan kelas checkpoint tidak cocok: {actual!r}, perlu {expected!r}')


def postprocess(rows, names, threshold):
    """Gunakan validator scorer v1 sebelum ambang. Simpan indeks asli pasca-NMS."""
    groups = score._group_rows(rows, len(names), True, 'video')
    retained = {i: {'label': names[c], 'box': list(box), 'score': conf}
                for c, group in enumerate(groups) for i, conf, box in group}
    kept = [i for i in range(len(rows)) if i in retained and retained[i]['score'] >= threshold]
    border = [i for i in range(len(rows)) if i not in retained]
    return [retained[i] for i in kept], dict(raw=rows, kept=kept, discarded_border=border)


@dataclass(frozen=True)
class Media:
    width: int
    height: int
    time_base: Fraction
    pts: tuple[int, ...]
    duration_s: float


def probe_video(video: Path) -> Media:
    # PTS hasil dekode dalam urutan tampil, bukan DTS paket atau rata-rata FPS.
    cmd = ['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_frames', '-show_entries',
           'stream=width,height,time_base,nb_frames:stream_side_data=rotation:'
           'frame=pts,width,height:format=duration', '-of', 'json', str(video.resolve(strict=True))]
    p = subprocess.run(cmd, capture_output=True, check=True)
    if p.stderr.strip():
        raise ValueError(p.stderr.decode(errors='replace'))
    doc = json.loads(p.stdout)
    if len(doc['streams']) != 1 or not doc.get('frames'):
        raise ValueError('Stream video pertama kosong/tidak tersedia')
    stream, frames = doc['streams'][0], doc['frames']
    w, h = stream['width'], stream['height']
    if any(d.get('rotation', 0) % 360 for d in stream.get('side_data_list', [])):
        raise ValueError('Video berotasi: orientasi tampilan tidak didukung')
    if any((f['width'], f['height']) != (w, h) or not isinstance(f.get('pts'), int) for f in frames):
        raise ValueError('Ukuran frame berubah atau PTS asli tidak tersedia')
    if 'nb_frames' in stream and int(stream['nb_frames']) != len(frames):
        raise ValueError('Jumlah frame hasil dekode berbeda dari metadata stream')
    pts = tuple(f['pts'] for f in frames)
    tb = Fraction(stream['time_base'])
    if tb <= 0 or pts[0] < 0 or any(a >= b for a, b in zip(pts, pts[1:])):
        raise ValueError('PTS harus nonnegatif dan naik ketat, time_base harus positif')
    return Media(w, h, tb, pts, float(doc['format']['duration']))


def sample_frames(video: Path, media: Media):
    """Frame asli pertama tiap jendela 0,5 s yang terisi. Tidak mengisi celah VFR."""
    import numpy as np
    size = media.width * media.height * 3
    cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-copyts', '-noautorotate', '-i',
           str(video.resolve(strict=True)), '-map', '0:v:0', '-fps_mode', 'passthrough',
           '-pix_fmt', 'bgr24', '-f', 'rawvideo', 'pipe:1']
    with TemporaryFile() as err, subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=err) as proc:
        try:
            previous = -1
            for i, pts in enumerate(media.pts):
                frame = proc.stdout.read(size)
                if len(frame) != size:
                    raise ValueError(f'Dekode terpotong pada frame {i}')
                bucket = (2 * pts * media.time_base.numerator) // media.time_base.denominator
                if bucket != previous:
                    previous = bucket
                    yield i, pts, np.frombuffer(frame, np.uint8).reshape(media.height, media.width, 3)
            if proc.stdout.read(1):
                raise ValueError('Frame dekode melebihi daftar PTS')
            code = proc.wait()
            err.seek(0)
            message = err.read().decode(errors='replace').strip()
            if code or message:
                raise ValueError(f'ffmpeg ({code}): {message}')
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.stdout.close()


def output_paths(out: Path):
    if out.suffix.lower() != '.json':
        raise ValueError('--out harus berupa berkas .json baru')
    trace = out.with_suffix('.trace.json')
    frozen = json.loads(CONTRACT.read_text(encoding='utf8'))['frozen_v1']
    for p in (out, trace):
        if any(p.resolve().is_relative_to((ROOT / f).resolve()) for f in frozen):
            raise ValueError(f'Tujuan termasuk artefak beku v1: {p}')
        if os.path.lexists(p):
            raise FileExistsError(f'{p} sudah ada; pilih nama keluaran baru')
    return out, trace


def raw_rows(result, image, names):
    import numpy as np
    import torch
    if result.orig_shape != image.shape[:2] or not np.array_equal(result.orig_img, image):
        raise ValueError('Piksel/urutan hasil YOLO berbeda dari frame masukan')
    b = result.boxes.cpu()
    xy = b.xyxyn
    if not torch.isfinite(xy).all().item():
        raise ValueError('Koordinat model tidak hingga')
    return [[score._class_id(c, len(names), 'YOLO'), p, *box]
            for c, p, box in zip(b.cls.tolist(), b.conf.tolist(), xy.clamp(0, 1).tolist(), strict=True)]


def infer(video, media, lock, runtime_dir):
    # Pengaturan memori sementara; jangan tulis konfigurasi, cache atau run ke v1.
    os.environ.update(YOLO_CONFIG_DIR=runtime_dir, MPLCONFIGDIR=runtime_dir, YOLO_AUTOINSTALL='false',
                      YOLO_OFFLINE='true', YOLO_VERBOSE='false', WANDB_MODE='disabled', COMET_MODE='DISABLED',
                      OMP_NUM_THREADS='2', OPENBLAS_NUM_THREADS='2', MKL_NUM_THREADS='2')
    import torch, ultralytics
    torch.set_num_threads(2)
    if not torch.cuda.is_available():
        raise RuntimeError('CUDA 0 tidak tersedia; tidak mengganti device v1')
    models = {}
    names, kwargs = pipeline.C['models'], predict_kwargs(lock)
    for task, labels in names.items():
        path = ROOT / lock['tasks'][task]['weights'].replace('\\', '/')
        model = ultralytics.YOLO(str(path))
        check_names(model.names, labels)
        models[task] = model
    runtime = dict(python=sys.version.split()[0], torch=str(torch.__version__), cuda=torch.version.cuda,
                   gpu=torch.cuda.get_device_name(0), ultralytics=ultralytics.__version__)
    frames, samples = [], []
    with closing(sample_frames(video, media)) as decoded:
        for batch in batched(decoded, kwargs['batch']):
            images = [image for _, _, image in batch]
            obs = [dict(t=float(pts * media.time_base), boxes=[]) for _, pts, _ in batch]
            log = [dict(frame_index=i, pts=pts, tasks={}) for i, pts, _ in batch]
            for task, model in models.items():
                results = model.predict(images, **kwargs)
                for frame, entry, image, result in zip(obs, log, images, results, strict=True):
                    rows = raw_rows(result, image, names[task])
                    boxes, entry['tasks'][task] = postprocess(rows, names[task], lock['tasks'][task]['threshold'])
                    frame['boxes'].extend(boxes)
            frames.extend(obs)
            samples.extend(log)
            if len(frames) % 32 == 0:
                print(f'{len(frames)} sampel selesai; PTS terakhir {frames[-1]["t"]:g} s', file=sys.stderr, flush=True)
    return frames, samples, runtime


def count_results(frames, samples, names):
    labels = Counter({label: 0 for group in names.values() for label in group})
    labels.update(box['label'] for f in frames for box in f['boxes'])
    by_task = {}
    for task in names:
        parts = [s['tasks'][task] for s in samples]
        raw, kept, border = (sum(len(p[key]) for p in parts) for key in ('raw', 'kept', 'discarded_border'))
        by_task[task] = dict(raw=raw, kept=kept, discarded_border=border, below_threshold=raw-kept-border)
    return dict(samples=len(frames), empty_samples=sum(not f['boxes'] for f in frames),
                boxes=sum(labels.values()), boxes_by_label=dict(labels), by_task=by_task)


def export_video(video: Path, out: Path):
    out, trace_path = output_paths(out.absolute())
    video = video.resolve(strict=True)
    start = monotonic()
    lock = checked_lock()  # memeriksa SEMUA hash sebelum salah satu .pt dimuat
    sha = pipeline.digest(video)
    media = probe_video(video)
    with TemporaryDirectory(prefix='export-v1-') as tmp:
        frames, samples, runtime = infer(video, media, lock, tmp)
    if pipeline.digest(video) != sha:
        raise ValueError('Video berubah selama ekspor')
    names = pipeline.C['models']
    counts = count_results(frames, samples, names)
    trace = dict(video=video.name, video_sha256=sha, lock_sha256=pipeline.digest(LOCK),
                 exporter_sha256=pipeline.digest(Path(__file__)), contract_sha256=lock['contract_sha256'],
                 inference_sha256=lock['inference_sha256'], scorer_sha256=lock['scorer_sha256'],
                 models=lock['tasks'], class_names=names, predict_kwargs=predict_kwargs(lock), runtime=runtime,
                 stream=dict(width=media.width, height=media.height, time_base=str(media.time_base),
                             decoded_frames=len(media.pts), duration_s=media.duration_s),
                 sampling='Frame asli pertama tiap jendela [k/2, (k+1)/2) yang terisi; t = PTS * time_base.',
                 raw_schema='[class_id,score,x1,y1,x2,y2]; indeks nol, pasca-NMS dan clamp terhadap frame asli.',
                 counts=counts, samples=samples, generated_utc=datetime.now(timezone.utc).isoformat(),
                 elapsed_s=round(monotonic()-start, 3))
    out.parent.mkdir(parents=True, exist_ok=True)
    # Hard link satu filesystem: data utuh terlihat sekaligus, tujuan yang sudah ada tidak pernah diganti.
    with TemporaryDirectory(prefix='.export-', dir=out.parent) as staging:
        replay, audit = Path(staging) / 'replay', Path(staging) / 'trace'
        def save(p, obj):
            with p.open('x', encoding='utf8', newline='\n') as f:
                json.dump(obj, f, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
                f.write('\n')
        save(replay, dict(version=1, video=video.name, frames=frames))
        trace['replay_sha256'] = pipeline.digest(replay)
        save(audit, trace)
        os.link(audit, trace_path)
        try:
            os.link(replay, out)
        except BaseException:
            trace_path.unlink()
            raise
    return counts


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--video', type=Path, required=True, help='MP4 lokal dengan PTS')
    cli.add_argument('--out', type=Path, required=True, help='JSON replay baru; .trace.json ditulis di sampingnya')
    args = cli.parse_args()
    try:
        print(json.dumps(export_video(args.video, args.out), ensure_ascii=False))
    except (ValueError, OSError, RuntimeError, subprocess.CalledProcessError) as e:
        cli.exit(1, f'Ekspor gagal: {e}\n')
