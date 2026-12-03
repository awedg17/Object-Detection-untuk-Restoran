# Baseline foto: YOLO11n COCO, objects/val

**92 ID validasi, 1.828 kotak kandidat setelah pemetaan.** Sebanyak 90 foto memiliki kandidat sah; dua ID sisanya tetap ada dengan `[]`. Ini jumlah baris hasil inferensi, bukan jumlah objek benar atau nilai akurasi. Tidak ada training, pencarian ambang, inferensi split test, atau penilaian alarm dari foto.

| Nama COCO pada bobot (ID) | Kelas proyek (ID) | Kotak kandidat |
|---|---|---:|
| person (0) | person (0) | 802 |
| bowl (45) | bowl (2) | 387 |
| cup (41) | cup (3) | 317 |
| backpack (24), handbag (26) | bag (4) | 213 |
| cell phone (67) | phone (5) | 109 |
| tidak didukung | plate (1, objects) | N/A |
| tidak didukung | liquid_spill (0, **spills**, task berbeda) | N/A |

Pemetaan memakai `model.names` dan urutan kelas pada [kontrak](../kontrak.json). `suitcase` (28) dan `wine glass` (40) tidak ikut. NMS bekerja per kelas COCO dengan batas 300 per gambar; pemetaan dilakukan sesudah NMS, tanpa NMS kedua untuk `bag`.

## Berkas dan pemeriksaan

- Bobot: `ml/weights/yolo11n.pt`, SHA-256 `0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1`, cocok dengan kontrak. Input: `ml/work/v1/data/objects/images/val`; hash 92 gambar cocok dengan baris `val` dalam `objects/manifest.csv`.
- [Kode](../baseline.py) menjalankan `YOLO.predict` pada CPU: Python 3.11.15, torch 2.13.0+cpu, ultralytics 8.4.120; batch 1, workers 0, thread PyTorch intra/inter-op 2/1. `imgsz=640`, `rect=False`, `augment=False`, `iou=0.7`, `conf=0.001`, `max_det=300`. Nilai 0,001 adalah batas bawah untuk menyimpan kandidat, bukan ambang keputusan.
- [Raw](baseline_objects_val.json), SHA-256 `bc04efae5f2f6befe3da5bf2ef235b7416636fc8c1cf71f01b245ed50be29ab6`. JSON diperiksa ulang: tepat 92 kunci manifest, tanpa duplikat. Tiap baris `[class_id, confidence, x1, y1, x2, y2]` memiliki ID sah, skor dalam rentang, dan kotak berluas positif pada koordinat `[0,1]` **gambar asli**. ID yang gagal dibaca/diprediksi atau `boxes=None` menghentikan ekspor; file tujuan baru diganti sesudah semua ID berhasil.
- [Dua uji unit](../test_baseline.py) lulus. Uji mapper ditulis sebelum implementasi; nama COCO dengan nomor yang digeser tetap dipetakan dengan benar. Uji lain membedakan hasil yang hilang dari prediksi kosong yang sah.

## Pemakaian

Dari root proyek di PowerShell, dengan interpreter yang sudah terpasang:

```powershell
$env:UV_OFFLINE='1'; $env:UV_PYTHON_DOWNLOADS='never'; $env:UV_CACHE_DIR="$PWD/ml/baseline_cache/uv"
uv run --no-project --python 3.11 python -B ml/test_baseline.py -v
uv run --no-project --python 3.11 python -B ml/baseline.py
```

Skrip menetapkan `YOLO_OFFLINE=true`, `YOLO_AUTOINSTALL=false`, `YOLO_CONFIG_DIR=ml/baseline_cache` (path absolut saat jalan) dan mematikan sinkronisasi serta integrasi cloud sebelum memuat model. Tidak ada unduhan atau pengganti bobot.

Untuk perbandingan detektor pada validasi, simpan semua 92 gambar tetapi batasi **prediksi dan GT** ke ID objek `{0,2,3,4,5}` pada kedua model. Jangan masukkan `plate` atau `liquid_spill` sebagai nol, FN, atau anggota rata-rata. Anotasi Open Images parsial: kotak tanpa pasangan hanya FP relatif terhadap anotasi; tidak ada TN kotak. Pada tingkat kehadiran per foto, kelas objek tanpa GT berstatus *unknown*, bukan negatif. Skrip baseline hanya menghasilkan kandidat. Perbandingan lima kelas pada validasi kemudian dihitung dari JSON tersimpan: [model awal](baseline_common5_val.json), [sesudah fine-tune](trained_common5_val.json), dan [interpretasinya](../LAPORAN.md). [Bukti alarm per zona](../ALARM.md) memakai unit dan data yang berbeda.
