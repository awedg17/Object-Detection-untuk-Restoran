# Latih dan uji

[Paket model v1](model-v1.zip) berisi dua `best.pt`, ambang terkunci, kontrak dan CSV hasil test per kelas. [Hasil dan batas pemakaian](LAPORAN.md).

Buka terminal dari root `Project Individu`. Dashboard dan ZIP asli tetap terpisah dari runtime ML. Ekstrak direktori `data/` dari ZIP ke `ml/work/v1/`. Tempatkan bobot awal resmi [YOLO11n v8.3.0](https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt) di `ml/weights/yolo11n.pt`. SHA-256 bobot ada di `kontrak.json`. Ultralytics YOLO11 dan bobot mengikuti [lisensi Ultralytics](https://www.ultralytics.com/license) (AGPL-3.0 atau lisensi Enterprise). Atribusi dan lisensi tiap aset ada di `ml/work/v1/data/licenses/SOURCES.md` dan kedua manifest CSV. Tidak ada dataset yang dikirim ke cloud.

Environment run ini memakai Python 3.12, PyTorch `2.15.0+cu132`, torchvision `0.29.2+cu132`, Ultralytics `8.4.211` dan `PyYAML 6.0.4`. Untuk membangun ulang pada Windows dengan kedua wheel CUDA lokal di `ml/cache/wheels`, dari Git Bash jalankan `uv venv --python 3.12 ml/.venv`, lalu `uv pip install --python ml/.venv/Scripts/python.exe --default-index https://pypi.org/simple ml/cache/wheels/*.whl ultralytics==8.4.211 PyYAML`. Jangan membuat ulang environment yang sedang dipakai.

Perintah di bawah untuk Windows Command Prompt, dari root proyek, memakai Python dari environment ML. Jika environment sudah aktif, `python` merujuk interpreter tersebut.

```text
ml\.venv\Scripts\activate
python ml/pipeline.py audit
python ml/pipeline.py smoke
python ml/pipeline.py fit objects
python ml/pipeline.py fit spills
python ml/pipeline.py predict objects val
python ml/pipeline.py predict spills val
python ml/score.py calibrate objects
python ml/score.py calibrate spills
python ml/pipeline.py freeze
python ml/score.py evaluate objects val
python ml/score.py evaluate spills val
python ml/pipeline.py predict objects test
python ml/pipeline.py predict spills test
python ml/score.py evaluate objects test
python ml/score.py evaluate spills test
```

Gunakan data asli tanpa `fit` ulang jika `best.pt` sudah ada. `resume` menggantikan `fit` hanya untuk run terputus yang masih punya checkpoint optimizer dan belum selesai. Untuk replikasi dari nol gunakan salinan workspace tanpa `ml/runs` dan `ml/results`; jangan hapus hasil yang dikunci.

Konfigurasi aktual YOLO ada di `ml/runs/{objects,spills}/args.yaml`, epoch di `results.csv`, bobot di `weights/{best,last}.pt`. `ml/results/environment.json` mencatat versi paket dan GPU pada run. [Laporan](LAPORAN.md).
