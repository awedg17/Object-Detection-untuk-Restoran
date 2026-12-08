# Draf Postingan LinkedIn (Tugas Proyek Individu Pengganti UAS)

Siap disalin ke LinkedIn bersama rekaman layar (*screen record*) aplikasi live saat menjalankan `python app.py --demo wedetect` (atau `python app.py` → Import MP4 → pilih **WeDetect-Tiny (CVPR 2026)** → **Proses** → **Putar**).

---

## Versi Bahasa Indonesia

Mencoba mengimplementasikan paper **CVPR 2026** — **WeDetect: Fast Open-Vocabulary Object Detection as Retrieval** (Fu et al., WeChatCV) ke dalam proyek individu saya: **Visi Ruang Makan** 🍽️📷

**Latar belakang proyek:**
Di area makan/kafe, petugas perlu cepat mengetahui tiga hal dari kamera ruang makan:
1. Meja yang sudah ditinggal tamu dan siap dibereskan (`clear_table`, timer 120 detik setelah kunjungan & alat makan terpakai).
2. Barang pribadi tertinggal seperti HP/tas (`left_item`, timer 60 detik dengan bukti gambar berpasangan + verifikasi manual petugas).
3. Tumpahan di area meja/lantai (`liquid_spill`).

**Kenapa memakai WeDetect (CVPR 2026)?**
Detektor *closed-set* standar sering kesulitan saat objek kecil di meja (piring, cangkir, mangkuk) terlihat dari sudut kamera CCTV yang agak jauh. WeDetect menawarkan deteksi *open-vocabulary* real-time berbasis *dual-tower retrieval* (ConvNeXt-Tiny + XLM-RoBERTa text embedding tanpa *cross-modal fusion* yang berat).

**Yang saya kerjakan di proyek ini:**
- Menjalankan **WeDetect-Tiny** secara lokal di GPU (RTX 4050 Laptop, ~34 ms/frame penuh) dengan prompt kelas ruang makan (`person`, `plate`, `bowl`, `cup`, `bag`, `phone`).
- Membandingkan **Mode A (frame utuh)** vs **Mode B (frame utuh + crop poligon zona meja)** lalu memetakannya kembali ke koordinat frame asli.
- Pada uji diagnosis frame meja terisi, **Mode B** meningkatkan deteksi `plate` dari **0/4** (YOLO11n v1 & Mode A) menjadi **2/4**, dan pada sampel *holdout* mencapai **3/3 `plate`** (precision 1.00, recall 1.00) serta **2/3 `cup`**.
- Menghubungkan output deteksi ke pelacak IoU ringan (`ID` + titik pusat), poligon zona meja/kursi, mesin aturan waktu media, serta dashboard operator lokal (`app.py`).

🔗 Paper CVPR 2026: https://openaccess.thecvf.com/content/CVPR2026/html/Fu_WeDetect_Fast_Open-Vocabulary_Object_Detection_as_Retrieval_CVPR_2026_paper.html
🔗 Official GitHub (`WeChatCV/WeDetect`): https://github.com/WeChatCV/WeDetect

#ComputerVision #CVPR2026 #WeDetect #OpenVocabularyDetection #AIEngineering #DeepLearning #ObjectDetection #VideoAnalytics

---

## English Version (Optional)

Implementing **WeDetect: Fast Open-Vocabulary Object Detection as Retrieval** (**CVPR 2026**, Fu et al. / WeChatCV) into my individual Computer Vision project: **Visi Ruang Makan** (Smart Dining Area Monitor) 🍽️📷

**What it does:**
Transforms fixed-camera dining footage into real-time zone analytics and operator alerts:
- **Table Ready to Clear** (120s vacancy timer after a seated visit with tableware usage).
- **Left-Behind Personal Items** (`phone` / `bag` 60s alert with paired source-frame evidence).
- **Zone-Aware Tracking & HUD** (table/seat polygons, persistent IoU track IDs, and live occupancy counters).

**Why WeDetect (CVPR 2026)?**
Using its dual-tower retrieval architecture (ConvNeXt-Tiny + XLM-RoBERTa) locally on an RTX 4050 Laptop (~34 ms/full frame), I compared **Full-Frame (Mode A)** against **Full-Frame + Table-Zone Crop (Mode B)**. Adding zone-level cropping boosted `plate` recall on distant dining table frames from `0/4` (baseline YOLO11n & Mode A) to `2/4`, and achieved `3/3` `plate` (1.00 precision / 1.00 recall) and `2/3` `cup` on held-out frames.

🔗 Paper (CVPR 2026): https://openaccess.thecvf.com/content/CVPR2026/html/Fu_WeDetect_Fast_Open-Vocabulary_Object_Detection_as_Retrieval_CVPR_2026_paper.html
🔗 Official GitHub: https://github.com/WeChatCV/WeDetect

#ComputerVision #CVPR2026 #WeDetect #AIEngineering #VideoAnalytics #DeepLearning
