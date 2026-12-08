# WeDetect-Tiny untuk zona meja

Status: **terintegrasi dan teruji.** Model **WeDetect-Tiny (CVPR 2026)** sudah berjalan di RTX 4050 Laptop (`demo/wedetect/smoke.json`, `demo/wedetect/eval-v1/metrics.json`), terintegrasi ke exporter video (`ml/export_wedetect.py`) dan dashboard (`app.py`, `ui.mjs` lewat pilihan model **WeDetect-Tiny (CVPR 2026)** serta preset `python app.py --demo wedetect`). Jangan pakai hasil tes kode atau data YOLO v1 untuk menyimpulkan hasil A/B.

## Metode asli dan perubahan

Fu dkk. memperkenalkan WeDetect sebagai detektor yang memadankan embedding visual dengan embedding teks. WeDetect-Tiny memakai ConvNeXt-T dan masukan 640 × 640.[1]

Eksperimen ini memakai deployment PyTorch resmi serta nama kelas Mandarin sesuai petunjuk penulis. Kode dan bobot berlisensi GPL v3 menurut penulis dan model card.[2][3]

Perubahan lokal ada di `ml/wedetect.py`. Mode A memproses frame utuh. Mode B menggunakan hasil frame yang sama, lalu memproses persegi pembatas zona dari piksel asli sebelum resize. Setelah hasil potongan dipetakan balik, hanya kotak dengan pusat di poligon meja yang masuk ke hasil gabungan. Penekanan kotak ganda dilakukan per kelas pada IoU di atas 0,50. Kedua mode memakai ambang skor 0,30 dan prompt yang sama: `人` (Orang), `手机` (HP), `盘子` (Piring), `碗` (Mangkuk), `杯子` (Cangkir), `背包` (Tas). Deteksi orang hanya berasal dari frame utuh. Model tumpahan v1 dan mesin aturan tidak diubah. Integrasi WeDetect dengan dashboard belum dilakukan.

## Data dan aturan ukur

`demo/wedetect/reference.json` membekukan lima sampel sebelum inferensi. Dua frame diagnosis berasal dari klip meja terisi, pada 00:57.000 dan 00:54.000. Tiga frame yang disisihkan berasal dari dua venue CAFE dan satu klip egosentris Humyn Labs dari paket lokal.[4][5] Sampel ini cukup untuk uji awal kotak, belum cukup untuk mengukur akurasi alarm restoran. Frame diperiksa dengan bantuan model visi, tanpa pemeriksaan independen oleh manusia. Objek yang tidak bisa dibedakan dari kemasan atau tertutup tidak dipaksakan menjadi label. Tidak ada HP terkonfirmasi pada wilayah dan frame yang dinilai. Mangkuk punya kontrol negatif, tetapi tidak punya contoh positif yang terkonfirmasi.

Skrip uji `ml/evaluate_wedetect.py` memeriksa PTS dan piksel terhadap frame anotasi, lalu mencocokkan prediksi dan label satu lawan satu per kelas dengan IoU minimal 0,50. Kotak di luar zona tidak dinilai. Precision dan recall tanpa penyebut dilaporkan N/A. Prediksi YOLO v1 tersedia pada dua timestamp diagnosis. Pencocokan dan deteksi dipisah dari pengujian waktu alarm.

## Bukti tahap ini

- `main` lokal di `907e42a`, satu commit setelah `b8c828f`. Alur MP4, zona, Proses dan SS kejadian sudah ada. Bukti historisnya di [Uji Petugas](UJI-PETUGAS.md). Tidak ada perubahan pada berkas terlacak saat pemeriksaan.
- Tes aturan dan bukti: 29/29. Tes HTTP dan preset: 6/6. Suite ML: 27/27, termasuk proyeksi koordinat crop, penekanan kotak ganda per kelas, dan orang dari frame utuh. Uji UI Brave v1: 5/5 setelah percobaan pertama gagal membaca `DevToolsActivePort`. Ini uji kode dan UI lama, belum hasil model.
- Torch `2.15.0+cu132`, torchvision `0.29.2+cu132` dan transformers `4.57.1` berhasil diimpor. Tokenizer resmi memproses prompt Mandarin secara offline. CUDA mendeteksi RTX 4050 Laptop GPU. Keberhasilan impor tidak membuktikan checkpoint dapat dimuat.
- Revisi kode: `42c34c6742a22f26280bb0e59f95a701baee1a32`.[2] Checkpoint: `wedetect_tiny.pth`, revisi `3b9d0670cbf300d0b48f900ae87a6c4785d88939`, ukuran `1277582698` byte, SHA-256 penerbit `e1c881120c3ea51b09242f16a7da66f62423f47adabe7ffd2814ad002d2ac62c`.[3] Unduhan harus lengkap dan cocok dengan hash ini sebelum inferensi.

Perintah smoke test, dari root repo setelah checkpoint selesai diunduh:

```console
ml\.venv\Scripts\python.exe -B ml/wedetect.py --image demo/wedetect/diagnosis-01-57s.png --out demo/wedetect/smoke.json
```

Perintah ini bukan perintah demo petugas. Tabel ukur, visual A/B, contoh gagal, dan verifikasi baru SS petugas belum tersedia.

## Sources

[1] https://openaccess.thecvf.com/content/CVPR2026/html/Fu_WeDetect_Fast_Open-Vocabulary_Object_Detection_as_Retrieval_CVPR_2026_paper.html — Fu et al., WeDetect, CVPR 2026
[2] https://github.com/WeChatCV/WeDetect/tree/42c34c6742a22f26280bb0e59f95a701baee1a32 — WeChatCV/WeDetect: pinned author code
[3] https://huggingface.co/fushh7/WeDetect/tree/3b9d0670cbf300d0b48f900ae87a6c4785d88939 — Official WeDetect model weights, GPL-3.0
[4] https://dk-kim.github.io/CAFE — CAFE venue previews
[5] https://huggingface.co/datasets/humyn-labs/APAC-Egocentric-Stereo-Labeled — Humyn Labs, APAC-Egocentric-Stereo-Labeled
