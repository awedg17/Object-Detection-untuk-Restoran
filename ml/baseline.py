"""Ekspor kandidat YOLO11n COCO untuk objects/val saja; bukan scorer."""

import csv
import json
import os
from pathlib import Path
import sys
import tempfile

ML = Path(__file__).resolve().parent
CACHE = ML / 'baseline_cache'
OUTPUT = ML / 'results/baseline_objects_val.json'
COCO_TARGET = {'person': 'person', 'bowl': 'bowl', 'cup': 'cup',
               'handbag': 'bag', 'backpack': 'bag', 'cell phone': 'phone'}


def map_coco_ids(names, objects):
    """ID sumber berasal dari model.names; ID keluaran dari urutan kontrak."""
    pairs = names.items() if isinstance(names, dict) else enumerate(names)
    allowed = [(int(i), name) for i, name in pairs if name in COCO_TARGET]
    if sorted(name for _, name in allowed) != sorted(COCO_TARGET):
        raise ValueError('Checkpoint tidak memiliki keenam nama COCO yang disyaratkan')
    return {i: objects.index(COCO_TARGET[name]) for i, name in allowed}


def collect_results(results, expected, mapping, floor, max_det):
    """Terima [] hanya dari Results valid; loader dapat melewati JPEG yang rusak."""
    raw = {}
    for result in results:
        path = Path(result.path).resolve()
        if path not in expected or expected[path] in raw:
            raise ValueError(f'Hasil di luar manifest atau duplikat: {path}')
        boxes = result.boxes
        if boxes is None or len(boxes) > max_det:
            raise ValueError(f'Hasil detektor tidak sah: {path}')
        rows = []
        for cls, conf, xyxy in zip(boxes.cls.tolist(), boxes.conf.tolist(),
                                   boxes.xyxyn.tolist(), strict=True):
            if cls != int(cls) or not 0 <= cls < 80:
                raise ValueError(f'ID kelas COCO tidak sah: {path}: {cls}')
            if int(cls) not in mapping:
                continue
            x1, y1, x2, y2 = xyxy  # xyxyn relatif terhadap gambar asli, bukan canvas 640.
            if not (floor <= conf <= 1 and 0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1):
                raise ValueError(f'Kotak/skor tidak sah: {path}: {conf}, {xyxy}')
            rows.append([mapping[int(cls)], conf, x1, y1, x2, y2])
        raw[expected[path]] = rows
    missing = set(expected.values()) - raw.keys()
    if missing:
        raise ValueError(f'Tidak ada hasil inferensi untuk {len(missing)} ID: {min(missing)}')
    return raw


def val_inputs(objects):
    directory = (objects / 'images/val').resolve(strict=True)
    expected = {}
    with (objects / 'manifest.csv').open(encoding='utf-8-sig', newline='') as f:
        for r in csv.DictReader(f):
            if r['split'] != 'val':
                continue
            rel = Path(r['file'])
            if rel.parent != Path('images/val') or rel.stem != r['id'] or rel.suffix != '.jpg':
                raise ValueError(f"Path objects/val tidak sah: {r['file']}")
            path = (objects / rel).resolve(strict=True)
            if path.parent != directory or path in expected:
                raise ValueError(f'Path salah atau duplikat: {path}')
            expected[path] = r['id']
    if len(expected) != 92 or set(directory.iterdir()) != set(expected):
        raise ValueError('Manifest dan isi images/val harus berisi 92 gambar yang sama')
    return directory, expected


def configure_local():
    """Sebelum import torch/ultralytics agar konfigurasi berlaku sejak awal."""
    sys.dont_write_bytecode = True
    if 'ultralytics' in sys.modules or 'torch' in sys.modules:
        raise RuntimeError('Gunakan proses Python baru untuk baseline offline')
    CACHE.mkdir(exist_ok=True)
    os.environ.update(YOLO_OFFLINE='true', YOLO_AUTOINSTALL='false', YOLO_CONFIG_DIR=str(CACHE),
                      CUDA_VISIBLE_DEVICES='-1', WANDB_MODE='disabled', COMET_MODE='DISABLED',
                      HF_HUB_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1',
                      TORCH_HOME=str(CACHE / 'torch'), MPLCONFIGDIR=str(CACHE / 'mpl'),
                      XDG_CACHE_HOME=str(CACHE), TMPDIR=str(CACHE), TEMP=str(CACHE), TMP=str(CACHE))
    for key in ('OMP_NUM_THREADS', 'OMP_THREAD_LIMIT', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS',
                'NUMEXPR_NUM_THREADS', 'NUMEXPR_MAX_THREADS', 'BLIS_NUM_THREADS'):
        os.environ[key] = '2'
    # 8.4.x melengkapi kunci default yang hilang, mempertahankan pengaturan lokal ini.
    settings = CACHE / 'Ultralytics/settings.json'
    settings.parent.mkdir(exist_ok=True)
    saved = json.loads(settings.read_text(encoding='utf-8')) if settings.exists() else {}
    off = dict.fromkeys('sync clearml comet dvc mlflow neptune raytune tensorboard wandb'.split(), False)
    local = dict(off, api_key='', openai_api_key='', runs_dir=str(CACHE / 'runs'),
                 weights_dir=str(ML / 'weights'), datasets_dir=str(ML / 'work/v1/data'))
    if any(saved.get(k) != v for k, v in local.items()):
        settings.write_text(json.dumps(saved | local), encoding='utf-8')
    return off


def main():
    cfg = json.loads((ML / 'kontrak.json').read_text(encoding='utf-8'))
    weights = (ML.parent / cfg['pretrained']).resolve(strict=True)  # jangan unduh bila hilang
    directory, expected = val_inputs(ML.parent / cfg['source'] / 'objects')
    off = configure_local()
    import torch
    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    from ultralytics import utils
    from ultralytics.utils import torch_utils
    # select_device('cpu') menyetel ulang jumlah thread dari salinan konstanta ini.
    utils.NUM_THREADS = torch_utils.NUM_THREADS = 2
    os.environ['NUMEXPR_MAX_THREADS'] = '2'
    if (utils.ONLINE or utils.AUTOINSTALL or not utils.SETTINGS_FILE.is_relative_to(CACHE)
            or any(utils.SETTINGS[k] is not False for k in off)):
        raise RuntimeError('Konfigurasi Ultralytics lokal/offline tidak aktif')
    from ultralytics import YOLO

    model = YOLO(str(weights), task='detect')
    names = model.names
    if len(names) != 80:
        raise ValueError('Perlu bobot generik COCO-80, bukan hasil fine-tune')
    mapping = map_coco_ids(names, cfg['models']['objects'])
    p = cfg['inference']
    results = model.predict(source=str(directory), stream=True, batch=1, workers=0, device='cpu',
                            imgsz=p['imgsz'], rect=p['rect'], conf=p['candidate_conf'], iou=p['nms_iou'],
                            max_det=p['max_det'], augment=p['augment'], agnostic_nms=False, half=False,
                            save=False, save_txt=False, verbose=False, project=str(CACHE / 'runs'))
    raw = collect_results(results, expected, mapping, p['candidate_conf'], p['max_det'])
    if model.predictor.device.type != 'cpu' or max(torch.get_num_threads(), torch.get_num_interop_threads()) > 2:
        raise RuntimeError('Perangkat atau batas thread tidak sesuai kontrak')
    OUTPUT.parent.mkdir(exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=OUTPUT.parent, prefix='baseline_', suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(raw, f, allow_nan=False, separators=(',', ':'))
        os.replace(tmp, OUTPUT)  # raw dipublikasi hanya setelah semua ID berhasil
    finally:
        Path(tmp).unlink(missing_ok=True)
    print(f'{OUTPUT.name}: {len(raw)} ID, {sum(map(len, raw.values()))} kandidat. '
          f'CPU {torch.get_num_threads()}/{torch.get_num_interop_threads()} thread intra/inter-op. '
          f'Peta ID COCO: {mapping}')


if __name__ == '__main__':
    main()
