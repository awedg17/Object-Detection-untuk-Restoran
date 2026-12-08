# Visi Ruang Makan

Aplikasi web lokal (`localhost`) untuk pemantauan area makan restoran/kafe menggunakan **WeDetect-Tiny (CVPR 2026)** (*Open-Vocabulary Object Detection as Retrieval*) dan **YOLO11n v1** sebagai baseline. Dokumentasi belajar & peta kode: [Panduan Struktur File & Model CV](docs/STRUKTUR-DAN-PANDUAN.md) · [Draf Postingan LinkedIn](docs/LINKEDIN-POST.md) · [Catatan WeDetect](docs/WEDETECT.md).

## Cara Menjalankan

### 1. Mode Demo Siap Putar (Langsung Screen-Record)
Jalankan salah satu perintah berikut dari root folder proyek, lalu tekan **Putar** di browser (tutup server dengan `Ctrl+C` sebelum berganti preset):

| Perintah | Isi Preset |
|---|---|
| `python app.py --demo wedetect` | **WeDetect-Tiny (CVPR 2026)** Mode B + **Overlay CV & HUD** pada klip meja terisi (`01_meja_terisi.mp4`) |
| `python app.py --demo restoran` | Rekaman **CCTV restoran asli** (`6th_Floor_Hall_Cam_02`, 59 s) + deteksi WeDetect-Tiny Mode B & HUD |
| `python app.py --demo cafe` | Rekaman **CCTV kafe asli** (`PlaceB_reduced.mp4`, dataset CAFE) + deteksi WeDetect-Tiny Mode B & HUD |
| `python app.py --demo alarm-120` | Klip uji fungsional komposit 140 s (`demo_uji_alarm_120s.mp4`) yang memicu alarm **`clear_table`** pada detik 132 |
| `python app.py --demo` | Preset v1 tumpahan kopi (`coffee_cleanup.mp4`) |
| `python app.py --demo meja-01` / `meja-02` | Preset kontrol v1 meja terisi & perubahan cahaya |

### 2. Mode Unggah Video Sendiri (Alur Petugas)
Klik `Mulai.bat` atau jalankan `python app.py`. Video siap-unggah sudah tersedia di folder `demo/` (`demo/demo_uji_alarm_120s.mp4` dan `demo/demo_restoran_cctv.mp4`).

1. Klik **Import MP4** dan pilih berkas `.mp4` H.264 (maksimal 128 MiB).
2. Buka **Zona dan timer**, gambar poligon **Meja** dan **Kursi** dengan nama yang sama (atau **Lantai** bila perlu).
3. Pilih model (`WeDetect-Tiny (CVPR 2026)`, `WeDetect-Tiny + Tumpahan v1`, atau `YOLO11n v1 (Lokal)`), lalu tekan **Proses**. Mode **Overlay CV & HUD** otomatis aktif untuk WeDetect sehingga bounding box, `ID` pelacakan, poligon zona, dan panel status HUD tampil langsung di video.
4. Tekan **Putar** atau lompat ke waktu kejadian. Untuk pengambilan barang tertinggal yang terlihat jelas, jeda pada waktu pengambilan lalu pilih **Dikonfirmasi diambil kembali** (batas 5 menit dari waktu pergi).

### 3. Perintah CLI ML (Opsional)
```console
ml\.venv\Scripts\python.exe -B ml/wedetect.py --image demo/wedetect/diagnosis-01-57s.png --out demo/wedetect/smoke.json
ml\.venv\Scripts\python.exe -B ml/evaluate_wedetect.py --out demo/wedetect/eval-v1
ml\.venv\Scripts\python.exe -B ml/export_wedetect.py --video demo/demo_restoran_cctv.mp4 --zones demo/external/restaurant_cctv_zone.json --out demo/external/hasil_baru.json
```

---

## Hasil Pengujian

### 1. Evaluasi Detektor: WeDetect-Tiny (CVPR 2026) vs YOLO11n v1
Diukur pada 5 frame referensi beku (`demo/wedetect/reference.json`, IoU ≥ 0,50, ambang 0,30) di **NVIDIA GeForce RTX 4050 Laptop GPU** ([detail metrik](demo/wedetect/eval-v1/metrics.json)):
- **Smoke test:** `demo/wedetect/smoke.json` mendeteksi **12 kotak** dalam **0,614 s**.
- **Frame diagnosis meja terisi (`01_meja_terisi` & `02_tamu_berdiri`):**
  - **YOLO11n v1:** `plate` **0/4**, `cup` **0/2**.
  - **WeDetect Mode A (frame utuh):** `plate` **0/4**, `cup` **1/2** (recall 0,50).
  - **WeDetect Mode B (frame utuh + crop zona meja):** `plate` **2/4** (precision 0,67, recall 0,50), `cup` **1/2** (recall 0,50).
- **Frame holdout (`heldout-B`, `heldout-E`, `cleanup-1s`):**
  - **WeDetect Mode B:** `plate` **3/3** (precision 1,00, recall 1,00), `cup` **2/3** (precision 0,67, recall 0,67).

### 2. Pengujian Video CCTV Nyata & Uji Alarm 120 Detik
- **CCTV Restoran Asli (`demo/demo_restoran_cctv.mp4`, 59,08 s, 119 sampel):**
  - Mode A (4,811 s GPU): **1.130 kotak** (`person`: 1.092, `cup`: 38).
  - Mode B dengan zona `Meja Tengah` (10,017 s GPU): **1.137 kotak** (`person`: 1.092, `cup`: 40, **`phone`: 5**). Meja tetap terisi sepanjang klip sehingga menghasilkan **0 alarm palsu**.
- **CCTV Kafe Asli (`PlaceB_reduced.mp4`, 4 s, 8 sampel):**
  - Mode B (0,844 s GPU): **157 kotak** (`person`: 79, `cup`: 50, `phone`: 20, `bag`: 8).
- **Uji Fungsional Alarm 120 Detik (`demo/demo_uji_alarm_120s.mp4`, 140 s, 280 sampel):**
  - Klip komposit (0–12 s tamu duduk makan + 12–140 s meja kosong dengan piring tertinggal) diproses dengan `WeDetect-Tiny` Mode B (**2.004 kotak**, 34,57 s GPU). Mesin aturan `engine.mjs` membuka alarm **`clear_table` ("Meja siap dibereskan") tepat pada detik `132` (`02:12`)**.

### 3. Pengujian Otomatis Aplikasi & Pipeline
- `node test.mjs`: **Lulus** (12 fixture ZIP + regresi 120s).
- `node --test test_alarm.mjs test_evidence.mjs`: **29/29 lulus**.
- `python -B -m unittest test_process test_demo_presets`: **7/7 lulus**.
- `python test_ui.py`: **Lulus**.
- `ml\.venv\Scripts\python.exe -B -m unittest discover -s ml -p 'test_*.py'`: **29/29 lulus**.

---

## Sambungkan Model Apa Pun (Kontrak JSON)

```json
{"version":1,"video":"meja.mp4","frames":[{"t":0,"boxes":[]},{"t":1,"boxes":[{"label":"plate","box":[0.2,0.3,0.4,0.5],"score":0.9}]}]}
```

Label didukung: `person`, `plate`, `bowl`, `cup`, `bag`, `phone`, `liquid_spill`. Untuk pelatihan lokal v1 lihat [perintah training](ml/README.md), [laporan evaluasi foto](ml/LAPORAN.md), dan [batas pengukuran alarm](ml/ALARM.md). Lihat juga [TESTING](docs/TESTING.md) dan [UJI-PETUGAS](docs/UJI-PETUGAS.md).
