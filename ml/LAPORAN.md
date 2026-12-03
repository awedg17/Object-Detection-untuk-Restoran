# Hasil training detektor ruang makan, v1

Kedua model YOLO11n selesai dilatih dan diuji. Pada test, 45 dari 117 kotak objek cocok dengan anotasi; untuk tumpahan hanya 1 dari 17. Pengenalan lokasi tumpahan belum cukup untuk mengandalkan model sebagai pemicu alarm. Kinerja alarm kamera belum terukur.

## Hasil test: lokasi objek

Pasangan benar (TP) harus satu foto, satu kelas, dan cukup bertumpang tindih (IoU ≥ 0,50). Prediksi tanpa pasangan dihitung FP terhadap anotasi; kotak anotasi tanpa pasangan dihitung FN. Duplikat tidak mendapat TP kedua. TN per kotak tidak terdefinisi karena jumlah posisi latar yang mungkin tidak ditentukan.

| Detektor | Foto | GT | Prediksi | TP | FP | TN | FN | Presisi | Recall | F1 mikro | F1 makro | mAP50 | mAP50:95 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Objek (6 kelas) | 60 | 117 | 71 | 45 | 26 | N/A | 72 | 0,634 | 0,385 | 0,479 | 0,454 | 0,4745 | 0,3963 |
| Tumpahan | 20 | 17 | 59 | 1 | 58 | N/A | 16 | 0,017 | 0,059 | 0,026 | 0,026 | 0,0045 | 0,0024 |

FP objek bersifat relatif terhadap anotasi Open Images yang parsial. F1 mikro menggabungkan seluruh kotak; F1 makro memberi bobot sama pada setiap kelas. mAP menilai urutan semua kandidat berluas positif sejak confidence 0,001, bukan hanya kandidat di atas ambang keputusan. AP memakai interpolasi 101 titik; mAP50:95 merata-ratakan IoU 0,50 sampai 0,95 dengan langkah 0,05.

| Kelas | Foto beranotasi | Kotak GT | TP | FP | FN | Presisi | Recall | F1 | AP50 | AP50:95 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| person | 10 | 22 | 2 | 2 | 20 | 0,500 | 0,091 | 0,154 | 0,1045 | 0,0609 |
| plate | 10 | 25 | 4 | 0 | 21 | 1,000 | 0,160 | 0,276 | 0,2915 | 0,2413 |
| bowl | 8 | 18 | 1 | 3 | 17 | 0,250 | 0,056 | 0,091 | 0,1174 | 0,1071 |
| cup | 18 | 28 | 19 | 16 | 9 | 0,543 | 0,679 | 0,603 | 0,7187 | 0,5984 |
| bag | 11 | 13 | 9 | 4 | 4 | 0,692 | 0,692 | 0,692 | 0,7137 | 0,5356 |
| phone | 8 | 11 | 10 | 1 | 1 | 0,909 | 0,909 | 0,909 | 0,9010 | 0,8348 |
| liquid_spill | 16 | 17 | 1 | 58 | 16 | 0,017 | 0,059 | 0,026 | 0,0045 | 0,0024 |

Pada foto test, HP cocok 10/11, tetapi orang 2/22, piring 4/25 dan mangkuk 1/18. Jumlah ini kecil dan kelasnya tidak seimbang. [CSV objek](results/objects_test_per_class.csv) dan [CSV tumpahan](results/spills_test_per_class.csv) memuat angka tanpa pembulatan. Pasangan TP serta indeks FP/FN setiap foto tersedia untuk [objek](results/objects_test_errors.jsonl) dan [tumpahan](results/spills_test_errors.jsonl).

## Ada atau tidak di foto

Satu keputusan untuk setiap pasangan foto dan kelas. Prediksi “ada” berarti sedikitnya satu kotak melewati ambang; lokasinya bisa salah. Untuk objek, kelas tanpa anotasi diberi status *tidak diketahui*. Untuk tumpahan, label kosong menandai foto negatif.

| Split dan detektor | Pasangan dinilai / total | TP | FP | TN | FN | Tidak diketahui |
|---|---:|---:|---:|---:|---:|---:|
| test objek (6 kelas) | 65 / 360 | 42 | N/A | N/A | 23 | 295 |
| test tumpahan | 20 / 20 | 7 | 3 | 1 | 9 | 0 |
| val objek (6 kelas) | 102 / 552 | 72 | N/A | N/A | 30 | 450 |
| val tumpahan | 93 / 93 | 45 | 10 | 22 | 16 | 0 |

Di 20 foto test tumpahan, model mengatakan “ada” pada 7/16 foto positif dan pada 3/4 foto negatif. Hanya 1/4 foto negatif dijawab “tidak ada”. Ini menjelaskan kenapa ada 7 TP per foto meski hanya 1 TP per kotak. Untuk objek, 16 dari 295 pasangan tak berlabel mendapat prediksi positif; tidak ada bukti cukup untuk menghitungnya sebagai FP atau TN kehadiran.

Sebanyak 13 foto tumpahan berasal dari satu grup video overhead. Di sana hanya 1 dari 13 kotak cocok (16 FP, 12 FN). Pada 7 foto Commons dari 7 grup lain, tidak ada dari 4 kotak yang cocok (42 FP, 4 FN). Lihat `by_group` dan `by_source` dalam [hasil test tumpahan](results/spills_test_metrics.json). Foto berurutan dari satu sumber tidak mewakili kamera yang independen.

## Data, training dan pemilihan ambang

Semua 1.847 checksum paket cocok, dan 449 foto objek serta 357 foto tumpahan terdekode. Pembagian asli dipertahankan; tidak ditemukan hash gambar atau grup manifest yang sama melintasi split dalam masing-masing task. Grup kreator foto objek hanya proksi. Tidak ada perubahan label atau ZIP. [Audit data](results/audit.json).

| Detektor | Foto train / val / test | Grup train / val / test | Epoch selesai | Batch terproses | Waktu fit | Ambang confidence |
|---|---|---|---:|---:|---:|---:|
| Objek | 297 / 92 / 60 | 274 / 88 / 58 | 80 | 6.000 | 1.274,61 s | 0,35 |
| Tumpahan | 244 / 93 / 20 | 17 / 1 / 8 | 16 | 976 | 281,77 s | 0,15 |

Dua salinan bobot awal resmi dilatih secara terpisah pada RTX 4050 Laptop. Input 640 px, AdamW, `lr0=0.001`, batch 4, seed 42, batas 80 epoch, patience 15. Augmentasi hanya pada train. Kedua checkpoint terbaik dapat dimuat ulang. Untuk tumpahan, nilai mAP50:95 validasi bawaan trainer tertinggi tercatat pada epoch 1; menambah epoch saja belum didukung hasil ini. [Bobot objek](runs/objects/weights/best.pt), [bobot tumpahan](runs/spills/weights/best.pt), riwayat [objek](runs/objects/results.csv) dan [tumpahan](runs/spills/results.csv), [environment](results/environment.json) dan [cara menjalankan](README.md).

Untuk setiap model, ambang dipilih dari 0,05 sampai 0,95 (langkah 0,05) berdasarkan F1 makro kotak tertinggi di validasi. Threshold NMS 0,70, maksimal 300 kandidat/foto. [Grid objek](results/objects_calibration.json) dan [grid tumpahan](results/spills_calibration.json). Bobot, ambang, konfigurasi inferensi dan kode penghitung [dikunci](results/lock.json) sebelum inferensi test. Kandidat yang terpotong tepat di tepi gambar hingga luas nol disimpan di raw tetapi tidak dapat menjadi deteksi: 15/184 kandidat objek/tumpahan pada val, 8/95 pada test. Tidak ada GT yang dibuang.

### Hasil validasi dengan ambang terpilih

| Detektor | Foto | GT | Prediksi | TP | FP | TN | FN | Presisi | Recall | F1 mikro | F1 makro | mAP50 | mAP50:95 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Objek (6 kelas) | 92 | 143 | 101 | 77 | 24 | N/A | 66 | 0,762 | 0,538 | 0,631 | 0,567 | 0,5528 | 0,4466 |
| Tumpahan | 93 | 181 | 136 | 46 | 90 | N/A | 135 | 0,338 | 0,254 | 0,290 | 0,290 | 0,2319 | 0,0814 |

Validasi tumpahan seluruhnya dari satu grup lantai (`alyyan_floor_a`); di train, 453 dari 459 kotak tumpahan berasal dari `alyyan_floor_b`. Perbedaan sumber dan sudut antara validasi dan test membatasi arti kenaikan skor validasi. Tidak ada ambang yang diubah setelah melihat test.

## Sebelum dan sesudah fine-tune

Perbandingan hanya pada 92 foto validasi yang sama dan 117 kotak dari lima kelas yang didukung COCO: orang, mangkuk, cangkir, tas, HP. Piring dan tumpahan tidak didukung bobot awal, sehingga dikeluarkan dari prediksi dan GT untuk perbandingan ini. Tidak ada baseline tumpahan lapangan. [Pemetaan dan runtime baseline](results/baseline.md).

| Model | Ambang validasi 5 kelas | TP | FP | FN | F1 makro | mAP50 | mAP50:95 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Awal COCO | 0,30 | 78 | 69 | 39 | 0,520 | 0,554 | 0,453 |
| Terlatih | 0,35 | 71 | 24 | 46 | 0,606 | 0,601 | 0,478 |

Sesudah fine-tune, FP validasi turun dari 69 ke 24, tetapi FN naik dari 39 ke 46. Tas yang cocok naik dari 1/12 ke 8/12, sedangkan mangkuk turun dari 12/15 ke 3/15. Kenaikan F1 makro tidak berarti semua kelas membaik. [Angka baseline](results/baseline_common5_val.json) dan [angka sesudah fine-tune](results/trained_common5_val.json).

## Pemeriksaan kesalahan dan langkah berikut

Pada [contoh objek validasi](results/trained_objects_val_examples.jpg), prediksi `cup` berskor 0,951 mengenai bagian benda putih bergagang di tepi atas foto `30684018da0c5afd`. Ia tercatat FP terhadap anotasi. Di `0ad9245badbe2d4e`, anotasi `plate` yang terlewat hanya mencakup potongan kecil di tepi kiri. Pada [contoh tumpahan](results/trained_spills_val_examples.jpg) `floor_284`, prediksi di tepi atas menumpuk sebagian dengan kotak acuan tetapi tidak mendapat pasangan. Pada `floor_271`, bercak yang luput berkontras rendah terhadap lantai. [Montage train](results/train_labels.jpg) dan [contoh baseline](results/baseline_objects_val_examples.jpg). Tidak ada relabel berdasarkan keluaran model.

Montage [foto berlabel dari train](results/train_labels.jpg) menunjukkan kotak piring, gelas, tas, dan HP mengikuti objek. Orang kadang hanya terlihat sebagian, sementara batas genangan kecil sulit dinilai. Pada foto latih `floor_835.jpg`, bercak dan pantulan sulit dibedakan dari cairan, bahkan pada ukuran asli 640 × 480. Label sumber dipertahankan; foto ini tidak membuktikan jenis cairan. Pemeriksaan sampel ini tidak menyatakan seluruh anotasi lengkap. Tidak ada perubahan label atau split. [Audit](results/audit.json) dan [persetujuan pemilik](kontrak.json).

Dua [contoh dari validasi](results/baseline_objects_val_examples.jpg) memperlihatkan bedanya kesalahan model dan keterbatasan label: di `ba0187b35badef3a`, kotak merah (skor 0,924) mengelilingi orang yang terlihat, tetapi tidak cocok dengan kotak referensi. Hitungan resmi tetap FP terhadap anotasi. Di `1109ae1bfb4efe78`, tas yang diberi kotak kuning tidak mendapat pasangan prediksi. Keduanya hasil model awal. Label referensi tidak diubah setelah melihat prediksi.

Prioritas versi berikut: kumpulkan dan anotasi tumpahan nyata beserta contoh negatif yang tampak serupa (pantulan, noda, sisa makanan) dari beberapa lantai, meja, dan sudut kamera yang diizinkan. Lengkapi label orang, piring, dan mangkuk sebelum memakai ketidakhadiran label sebagai negatif. Pisahkan seluruh sesi/kamera terkait, sediakan validasi dan test baru yang independen, lalu bandingkan dengan v1. Simpan test v1 sebagai rekam hasil, jangan dipakai memilih ulang ambang.

## Alarm petugas

TP/FP/FN per kejadian, TN per jendela negatif, false alarm per jam, dan jeda kartu pada kamera target: **belum terukur**. Template lapangan memuat 0 klip, 0 interval yang dinilai dan 0 event. Tujuh video pendamping dan 12 fixture bukan ground truth kamera target. Dashboard masih replay MP4 + JSON bertimestamp; evaluasi foto tidak menguji keduanya bersama di video. [Kebutuhan rekaman dan protokol alarm per zona](ALARM.md).

Verifikasi: [pencocokan ulang per foto](results/verifikasi.json) memeriksa label langsung dari ZIP, ekspor mentah, indeks TP/FP/FN satu-ke-satu, keputusan kehadiran, dan kecocokan CSV/JSONL/JSON pada semua 265 foto evaluasi. Seluruh 20 tes pipeline/evaluator lulus. [Kontrak dan keputusan pengguna](kontrak.json), [hasil test objek](results/objects_test_metrics.json), [hasil test tumpahan](results/spills_test_metrics.json).
