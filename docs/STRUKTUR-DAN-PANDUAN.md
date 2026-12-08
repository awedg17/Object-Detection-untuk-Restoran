# Struktur File & Panduan Belajar Visi Ruang Makan (CVPR 2026: WeDetect)

Dokumen ini merangkum fungsi setiap file penting di proyek **Visi Ruang Makan**, lokasi setiap fitur di dalam kode, dan penjelasan cara kerja model Computer Vision **WeDetect-Tiny (CVPR 2026)**.

---

## 1. Peta Folder Utama

```text
Project Individu/
├── app.py                     # Server web lokal (localhost) & penghubung ke exporter ML
├── index.html                 # Tampilan antarmuka (UI) operator
├── ui.mjs                     # Logika UI browser, gambar poligon zona, & ambil SS bukti
├── engine.mjs                 # Mesin aturan bisnis (3 alarm: meja 120s, barang 60s, tumpahan 2s)
├── Mulai.bat                  # Shortcut klik ganda di Windows untuk menjalankan python app.py
├── test*.py / test*.mjs       # Pengujian otomatis aturan, API upload MP4, dan UI
├── ml/                        # Seluruh pipeline model CV, training, evaluasi, dan exporter
│   ├── wedetect.py            # Wrapper model CVPR 2026 WeDetect-Tiny + Mode A/B
│   ├── export_wedetect.py     # Exporter MP4 -> JSON menggunakan WeDetect-Tiny
│   ├── evaluate_wedetect.py   # Benchmark WeDetect Mode A vs Mode B vs YOLO v1
│   ├── export_video.py        # Exporter MP4 -> JSON menggunakan 2 model YOLO11n v1 (beku)
│   ├── score.py               # Perhitungan IoU, pencocokan 1-to-1, precision, recall, AP
│   ├── pipeline.py            # Pipeline training & validasi lokal YOLO11n v1
│   └── cache/wedetect/        # Bobot resmi wedetect_tiny.pth & kode upstream WeChatCV/WeDetect
├── demo/                      # Video uji, verifikasi, dan skrip cek browser
│   ├── occupied/              # Rekaman uji meja terisi (01_meja_terisi.mp4, 02_tamu_berdiri...)
│   ├── v1/                    # Rekaman uji tumpahan kopi (coffee_cleanup.mp4)
│   └── wedetect/              # Output uji WeDetect (smoke.json, eval-v1/, 01_meja_terisi_wedetect.json)
├── docs/                      # Dokumentasi teknis, hasil uji, dan draf postingan LinkedIn
└── Brain/                     # Catatan desain, keputusan aturan, dan log sesi
```

---

## 2. Fungsi Setiap File Penting

### Aplikasi Web & Mesin Aturan (Root)
| File | Fungsi Utama |
|---|---|
| `app.py` | Menjalankan server HTTP lokal (`127.0.0.1:8769`), menyajikan `index.html`/`ui.mjs`/`engine.mjs`, memvalidasi unggahan MP4 di `POST /process`, lalu memanggil `ml/export_wedetect.py` atau `ml/export_video.py`. |
| `index.html` | Struktur halaman dashboard operator: pemilih MP4, dropdown pilihan model (`WeDetect-Tiny (CVPR 2026)`, `WeDetect-Tiny + Tumpahan v1`, `YOLO11n v1`), canvas video, panel gambar zona, dan antrean kartu alarm. |
| `ui.mjs` | Mengelola interaksi browser: memutar MP4, menggambar poligon meja/kursi/lantai, mengirim video + `X-Detector` + `X-Zones` ke `/process`, melacak ID objek (`trackBoxes`), menggambar **Overlay CV & HUD** langsung di canvas, mengambil screenshot (SS) frame sumber dengan decoder terpisah, dan konfirmasi manual pengambilan barang. |
| `engine.mjs` | Otak logika kejadian (*state machine*): memetakan deteksi kotak ke poligon zona (`observations`) dan menghitung timer berbasis **waktu media** (`clear_table` 120 detik, `left_item` 60 detik, `spill` 2 detik). |

### Modul Computer Vision (`ml/`)
| File | Fungsi Utama |
|---|---|
| `ml/wedetect.py` | Memuat bobot resmi **WeDetect-Tiny** (`wedetect_tiny.pth`), menyaring tensor checkpoint, menyandikan prompt teks Mandarin sekali di awal, dan menyediakan `compare_frame()` untuk Mode A (frame utuh) vs Mode B (frame utuh + crop poligon meja). |
| `ml/export_wedetect.py` | Membaca MP4 memakai `ffprobe`/`ffmpeg` tiap jendela 0,5 detik, menjalankan `WeDetect-Tiny` (opsional digabung detektor tumpahan v1), menormalisasi koordinat `[0, 1]`, lalu menulis JSON replay sesuai kontrak aplikasi. |
| `ml/evaluate_wedetect.py` | Mengukur precision & recall Mode A vs Mode B vs YOLO v1 pada 5 frame beku (`demo/wedetect/reference.json`) dan menghasilkan gambar perbandingan 3 panel. |
| `ml/export_video.py` | Exporter beku untuk dua model YOLO11n v1 (`objects` + `spills`). Dipertahankan agar artefak v1 tidak berubah. |
| `ml/score.py` | Fungsi evaluasi kotak deteksi (`_iou`, `_match` satu-ke-satu, AP, mAP). Juga dipakai ulang oleh `wedetect.py` dan `render_demo_video.py`. |

### Demo, Pengujian, & Dokumentasi
| File | Fungsi Utama |
|---|---|
| `test.mjs` | Menguji `engine.mjs` terhadap 12 fixture resmi dari `Paket-Visi-Ruang-Makan.zip` + regresi reset timer 120 detik. |
| `test_alarm.mjs` & `test_evidence.mjs` | 29 unit test aturan alarm (barang tertinggal, orang kembali, tumpahan berpindah, batas konfirmasi 5 menit, dan celah/oklusi kamera). |
| `test_process.py` & `test_ui.py` | Menguji keamanan & validasi endpoint `POST /process` serta smoke test halaman dashboard. |
| `ml/test_wedetect.py` & `ml/test_export_wedetect.py` | Menguji proyeksi koordinat crop Mode B, parsing poligon zona, dan normalisasi kotak tanpa perlu GPU. |
| `docs/WEDETECT.md` | Catatan teknis protokol uji WeDetect-Tiny, referensi paper CVPR 2026, dan hash checkpoint. |
| `docs/LINKEDIN-POST.md` | Draf postingan LinkedIn siap salin (Indonesia & Inggris) lengkap dengan sitasi paper CVPR 2026. |

---

## 3. Mau Cari / Ubah Fitur? Buka File Ini

- **Ubah daftar objek yang dideteksi WeDetect (prompt teks):** `ml/wedetect.py` → variabel `PROMPTS` dan `THRESHOLD`.
- **Ubah cara crop zona meja (Mode B) & penggabungan kotak ganda (NMS antar full-frame dan crop):** `ml/wedetect.py` → fungsi `compare_frame()`.
- **Ubah cara video MP4 di-sampling (interval 0,5 detik) & validasi PTS:** `ml/export_video.py` → `probe_video()` dan `sample_frames()`.
- **Ubah aturan alarm 120 detik / 60 detik / 2 detik atau logika reset kunjungan:** `engine.mjs` → `createEngine()` dan `observations()`.
- **Ubah tampilan dashboard, pilihan model, atau cara SS bukti dirender:** `index.html` dan `ui.mjs` → `requestProof()`, `$('process').onclick`.
- **Ubah endpoint upload MP4 & pemilihan skrip exporter di backend:** `app.py` → `LocalApp.process_headers()` dan `LocalApp.process_video()`.
- **Ubah tampilan HUD, warna box, atau pelacak ID di live UI:** `ui.mjs` → `trackBoxes()` dan `draw()`.

---

## 4. Memahami Model CVPR 2026: WeDetect-Tiny

### Apa itu WeDetect?
**WeDetect** (*Fast Open-Vocabulary Object Detection as Retrieval*, Fu et al., CVPR 2026) adalah detektor objek *open-vocabulary* real-time dengan arsitektur **dual-tower tanpa cross-modal fusion**:
1. **Text Tower (`XLMRobertaLanguageBackbone`):** Mengubah daftar nama kelas teks menjadi vektor *embedding* ternormalisasi. Di proyek ini, embedding teks dihitung **cukup sekali saat model dimuat** (`self.embeddings` di `ml/wedetect.py`), sehingga tidak membebani waktu inferensi per frame.
2. **Vision Tower (`SimpleYOLOWorldDetector` dengan backbone `ConvNeXt-Tiny`):** Mengekstrak fitur gambar berukuran 640×640 (*letterbox*), lalu mencocokkan fitur wilayah (*region*) terhadap `self.embeddings` layaknya pencarian (*retrieval*). Karena tidak ada lapisan *cross-modal fusion* yang berat di tengah, inferensinya sangat cepat (~34 ms per frame penuh di RTX 4050 Laptop).

### Kenapa Prompt-nya Memakai Bahasa Mandarin?
Bobot resmi `WeDetect-Tiny` dari penulis (`WeChatCV/WeDetect`) dilatih menggunakan label teks berbahasa Mandarin. Oleh karena itu `ml/wedetect.py` memetakan kelas aplikasi ke prompt Mandarin:
- `person` → `人`
- `phone` → `手机`
- `plate` → `盘子`
- `bowl` → `碗`
- `cup` → `杯子`
- `bag` → `背包`

### Kenapa Ada Mode A vs Mode B?
Pada kamera CCTV ruang makan yang jaraknya agak jauh, piring atau gelas di atas meja hanya berukuran puluhan piksel. Jika seluruh frame 640×480 langsung di-resize ke 640×640, detail alat makan bisa hilang:
- **Mode A (Frame utuh):** Mendeteksi seluruh gambar satu kali. Cocok untuk objek besar seperti `person`, tetapi sering melewatkan `plate` kecil.
- **Mode B (Frame utuh + Crop zona meja):** Tetap mendeteksi `person` dari frame utuh (agar tubuh tamu di kursi tidak terpotong), lalu memotong piksel asli pada area poligon meja yang digambar operator, mendeteksi objek kecil di potongan meja tersebut, memetakan koordinatnya kembali ke frame asli, dan menghapus kotak ganda dengan IoU > 0,50.

Pada uji `ml/evaluate_wedetect.py` di laptop Anda (RTX 4050):
- Pada 2 frame diagnosis kamera meja terisi, **YOLO v1** mendapat `0/4` untuk `plate` dan `0/2` untuk `cup`, **WeDetect Mode A** mendapat `0/4` `plate` dan `1/2` `cup`, sedangkan **WeDetect Mode B** naik menjadi **`2/4` `plate` (recall 0,50, precision 0,67)** dan `1/2` `cup`.
- Pada 3 frame *holdout*, **WeDetect Mode B** mencapai **`3/3` `plate` (precision 1,00, recall 1,00)** dan **`2/3` `cup` (precision 0,67, recall 0,67)**.
