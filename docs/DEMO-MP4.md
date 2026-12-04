# Demo MP4: prediksi dua model lokal

Dari root proyek di laptop ini:

```console
python app.py --demo
```

Tekan **Putar**. Dashboard memuat [rekaman kopi 32 detik](../demo/v1/coffee_cleanup.mp4), [prediksi v1](../demo/v1/coffee_cleanup.json) dan zona meja yang ditentukan dari video sebelum prediksi dilihat. Tidak perlu GPU untuk memutar ulang. Untuk MP4 lain, ekspor dulu dengan perintah Windows berikut. Pilih nama keluaran baru supaya eksperimen lama tetap utuh.

```console
ml\.venv\Scripts\python.exe ml/export_video.py --video demo/v1/coffee_cleanup.mp4 --out demo/coffee_ulangan.json
```

Impor MP4, lalu JSON (jangan pilih `.trace.json`), gambar zona, tekan Putar. Kedua checkpoint sesuai [lock v1](../ml/results/lock.json). Ambang objek 0,35 dan genangan 0,15. Pada klip kopi, 64 sampel tiap 0,5 detik menghasilkan 361 kotak. Pada kontrol VFR `LeftBag.mp4`, sampel kosong tetap tercatat di 5,00 dan 8,52 detik. [Asal, lisensi, hash dan jejak inferensi](../demo/v1/provenance.json).

## Alarm yang benar-benar tampil

| Skenario | Harapan | Teramati | Jenis bukti |
|---|---|---|---|
| Kopi sudah terlihat pada awal klip | Buka pada detik 2 dari awal pengamatan | Buka 2, tutup 12. Dashboard menampilkan kartu di 2,2 dan 6,1; sudah tidak aktif di 12,1. | MP4 + hasil dua model, diimpor kembali ke Brave. Waktu mulai tumpah terpotong; waktu tepat permukaan bersih tidak bisa dipastikan karena lap dan pantulan. |
| Tamu pergi detik 7 meninggalkan piring dan HP; piring luput di detik 100 | Barang 67; alat makan 127 | Kedua kartu aktif pada 127 | Regresi aturan, bukan rekaman tamu. |
| Tamu kembali sebelum 120 detik | Timer lama batal | Orang kembali berdiri pada 100 mencegah kartu meja di 127 | Regresi aturan. |
| Meja benar-benar kosong lalu muncul barang baru | Tidak ada kartu dari kunjungan lama | Tidak ada kartu lama | Regresi aturan. |
| Dugaan genangan lompat kiri, tengah, kanan | Tidak ada alarm | Tidak ada alarm; kontrol genangan menetap membuka kartu di 2 | Regresi aturan. |

[Patokan visual sebelum prediksi](../demo/verification/coffee_reference.json) · [replay mesin aturan](../demo/verification/events.json) · [enam timestamp di Brave](../demo/verification/browser.json) · [tampilan detik 2](../demo/verification/dashboard-2s.png) · [25 tes aturan](../test_alarm.mjs). Pada detik 2 kotak `liquid_spill` 66% memang mengenai genangan, tetapi ada kotak salah pada benda di tepi bawah. Klip ini satu sumber dengan data latih v1; satu alarm yang tepat waktu tidak mengukur akurasi di restoran. Tes lama 12 fixture dan 5 tes exporter juga lulus.

## Perbandingan pada data uji baru

Bobot dan ambang dibekukan sebelum penilaian test. Foto yang dinilai sama untuk kedua model per kelas; unit TP/FP/FN adalah kotak, IoU minimal 0,50. AP per kelas dilaporkan pada skala 0 sampai 1. Tidak ada TN per kotak.

| Kelas / model | TP | FP | FN | Presisi | Recall | AP50 | AP50:95 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Orang v1 | 1 | 0 | 65 | 1,000 | 0,015 | 0,2243 | 0,0410 |
| Orang v2 (YOLO11n COCO) | 35 | 29 | 31 | 0,547 | 0,530 | 0,5211 | 0,2619 |
| Piring v1 | 2 | 0 | 17 | 1,000 | 0,105 | 0,1301 | 0,1110 |
| Piring v2 (spesialis) | 2 | 0 | 17 | 1,000 | 0,105 | 0,2865 | 0,1946 |
| Genangan v1 | 0 | 24 | 4 | 0 | 0 | 0,0021 | 0,0004 |
| Genangan v2 | 0 | 3 | 4 | 0 | 0 | 0,0055 | 0,0023 |

Pada 3 orang duduk yang diperiksa di data pengembangan pada ambang sama 0,35, v1 melewatkan ketiganya; YOLO11n pretrained menemukan ketiganya. Sebaliknya, dari 2 zona yang dipastikan kosong, model pretrained salah menganggap 1 berisi orang, v1 tidak. Jika orang luput, timer dapat mulai terlalu dini; jika kursi kosong dianggap terisi, timer dapat tertahan. Ini pengukuran pada frame, bukan jeda alarm kontinu. [Contoh label vs prediksi](../ml/experiments/restaurant_v2/objects/evidence/dev_C01_231_96_person.jpg). Spesialis piring menjalani 16 epoch; urutan skor membaik tetapi jumlah piring yang ditemukan di ambang terpilih tak bertambah. Kelas mangkuk, cangkir, tas dan HP tidak punya label uji baru yang diperiksa, sehingga hasil barunya N/A. [CSV semua kelas](../ml/experiments/restaurant_v2/objects/test_per_class.csv), [pilihan detektor per kelas](../ml/experiments/restaurant_v2/objects/selection_lock.json), [manifest sumber](../ml/experiments/restaurant_v2/objects/source_manifest.json).

Kandidat genangan menjalani 23 epoch. Pada 7 gambar dari 7 grup ia mengurangi FP, tetapi kedua model melewatkan keempat lokasi genangan. Pada 3 foto negatif yang diperiksa, TN kehadiran v1 = 1, v2 = 3; ini bukan jumlah alarm palsu yang dicegah. [Laporan, contoh visual dan dataset](../ml/experiments/restaurant_v2/spills/REPORT.md), [sumber dan izin](../ml/experiments/restaurant_v2/spills/SOURCES.md). Gunakan v1 untuk replay kopi yang sudah teruji; profil campuran v2 adalah eksperimen terpisah, tidak dipasang diam-diam ke exporter. Bobot asli dan hasil v1 tidak ditimpa.

[Laporan objek dan piring](../ml/experiments/restaurant_v2/objects/REPORT.md): 70 gambar dari 56 grup (39 train, 6 diagnosis, 12 validasi, 13 uji). Sampel orang mencakup kamera enam kafe. Pengukuran piring memakai foto, bukan video kamera diam. Pada satu foto meja ramai kedua detektor melewatkan seluruh 12 piring. [Pasangan label dan prediksi](../ml/experiments/restaurant_v2/objects/evidence/index.json).

## Rekaman yang masih dibutuhkan dengan kamera restoran

Belum ada bukti video kamera target untuk dua kartu setelah tamu pergi. Gunakan kamera diam dari sudut yang memperlihatkan kursi dan permukaan meja sekaligus; minta izin semua peserta. Satu pengambilan tanpa potongan: mulai dari meja kosong, tamu duduk lebih dari 5 detik, memakai/menggeser piring dan meletakkan HP atau tas, lalu semua meninggalkan zona. Biarkan piring dan barang terlihat tanpa orang setidaknya 130 detik. Angkat piring, lalu ambil barang. Tandai detik orang terakhir keluar; bandingkan kartu barang pada waktu keluar +60 dan alat makan pada +120. Untuk kontrol, ulangi dengan seseorang kembali, misalnya pada +45 detik, lalu tetap di zona. Rekam genangan kecil di alas meja tahan air, biarkan terlihat lebih dari 2 detik, lalu lap hingga area kembali terlihat. Jangan menumpahkan cairan ke lantai atau dekat perangkat. Anotasi kejadian, wilayah dan durasi teramati sebelum membuka hasil model; jangan mengisi interval tertutup sebagai negatif.

Alarm salah per jam, recall kejadian dan jeda kartu di restoran tetap belum terukur. Tidak ada pengulangan video, timer dipercepat, atau JSON sintetis yang dihitung sebagai bukti rekaman ini.
