# Bukti alarm per zona

**Belum ada ground truth end-to-end dari kamera target.** Pada `ml/work/v1/data/field/`, jumlah baris **setelah header**: `clips_template.csv` = 0 klip, `coverage_template.csv` = 0 interval, `events_template.csv` = 0 event. Isi ketiganya cocok dengan anggota ZIP. `zones_example.json` berisi `example_only: true`, bukan kalibrasi kamera target. Tidak adanya baris event tanpa cakupan `scored` tidak membuktikan nihil kejadian atau nihil alarm salah.

## Bukti yang tersedia

| Jenis / zona | Kapan alarm layak menurut kebijakan | Bukti paket dan batasnya |
|---|---|---|
| `spill` / meja atau lantai | Genangan di luar wadah terlihat di zona yang sama selama 2 detik. Pantulan sesaat tidak cukup. | `events/spill/coffee_cleanup.mp4`, 32 detik, merekam pembersihan kopi. Sumber ini juga menyumbang frame train; tidak ada interval alarm target. Baseline COCO tidak mendukung `liquid_spill`. |
| `clear_table` / meja beserta kursinya | Setelah kunjungan duduk minimal 5 detik dan ada bukti alat makan dipakai, orang terakhir pergi. Zona harus kosong dan alat makan tetap terlihat **120 detik penuh**. Orang kembali atau berdiri di zona mereset jeda; waktu terhalang/putus tidak dihitung. | `events/clearing/table_cleanup.mp4`, 60,8 detik, mulai saat piring sudah diangkat. `source_actions.jsonl` berisi 21 segmen aksi petugas. Tidak merekam saat kelompok pergi, apalagi 120 detik sesudahnya. Piring kosong saat tamu masih duduk atau meja baru ditata bukan alasan memanggil petugas. |
| `left_item` / meja atau kursi terkait | Tas/HP terlihat bersama kelompok, lalu tetap di sana selama 60 detik setelah kelompok pergi. Teman yang masih di meja dan barang yang ikut dibawa adalah kontrol. | `events/caviar/`: 4 klip skenario tas (`LeftBag*`), 1 kontrol (`Rest_InChair`), satu sudut lobi. Ada 5 baris `source_situation_leaving_object` pada `action_intervals.csv`; XML melabeli aksi orang, bukan GT zona, kepemilikan, kotak tas, atau waktu layak alarm. Tidak ada GT HP target. |

Ketujuh MP4 di atas diperiksa lewat metadata media. Tidak dilakukan inferensi video. `events/fixtures/observations.csv` dan `expected.json` cocok untuk 12 skenario sintetis (424 baris observasi pada 1 Hz, zona A). Uji `test.mjs` lulus 12 fixture dan regresi timer 120 detik. Pada fixture `two_events`, jam media menunjukkan `clear_table` buka/tutup pada detik 18/35 dan `left_item` pada 23/41: dua jenis berbeda pada zona A. Fixture memakai jeda meja 10 detik dan barang 15 detik. Regresi operasional terpisah: orang berdiri pada detik 100, kosong lagi mulai 101, `clear_table` baru buka pada 221. Itu bukti logika timer, bukan deteksi visual pada CCTV.

## Status kamera target

| Unit laporan | Zona / jenis | TP | FP | FN | TN |
|---|---|---|---|---|---|
| Event | Setiap zona relevan, per `spill`, `clear_table`, `left_item` | N/A | N/A | N/A | N/A (tidak didefinisikan per event) |
| Jendela waktu | Setiap zona relevan, per jenis yang sama | N/A | N/A | N/A | N/A (belum ada jendela negatif teranotasi) |

Presisi, recall, alarm salah per jam kamera dan median/p90 jeda juga N/A. Jumlah klip, kotak foto, frame tanpa kartu, maupun fixture negatif tidak mengisi sel tabel ini.

## Yang harus dilabeli manusia

1. Rekam kamera diam dengan izin peserta. Simpan `clip_id`, kamera, grup sudut/sesi, split, durasi aktual, FPS dan kalibrasi poligon meja/kursi/lantai. Pisahkan grup pengambilan terkait antar-split. Untuk meja, rekam sebelum kunjungan, orang terakhir pergi, **lebih dari 120 detik** kosong yang terlihat, lalu alat makan diangkat atau tamu kembali. Sertakan aktivitas normal panjang dan contoh negatif yang mirip kejadian.
2. Anotator meninjau seluruh waktu **per zona dan jenis**. Tandai interval `scored` (dapat dinilai), `ignored` (misalnya tertutup), atau `unknown`. Klip negatif yang sah punya cakupan `scored` dan tidak punya event untuk zona/jenis tersebut. Batas terpotong atau riwayat tidak cukup ditandai tersensor; jangan menebak waktu. Tinjau kasus ambigu dengan penilai kedua. Bekukan label, zona, ambang, timer dan aturan pencocokan sebelum melihat keluaran yang akan dinilai.
3. Untuk tiap event, catat `event_id`, `clip_id`, `zone_id`, `event_type`, `object_ref` dan tiga waktu dalam detik **media**. `visible_onset_s`: genangan pertama terlihat atau kelompok terakhir pergi dengan bukti masih di zona. `eligible_s`: syarat waktu dan riwayat terpenuhi. `clear_s`: bukti fisik hilang atau kelompok kembali sesuai jenis. Catat `open_s`/`close_s` keluaran sistem secara terpisah: penutupan otomatis dapat menunggu bukti hilang stabil 3 detik. Jangan menyalin timestamp alarm menjadi label manusia.

## Dua cara melapor, tanpa mencampur penyebut

**Per event.** Dalam cakupan `scored`, pasangkan satu alarm ke paling banyak satu event dari klip, zona dan jenis yang sama, dengan `eligible_s − 1 detik ≤ open_s ≤ clear_s`. Untuk event serentak gunakan `object_ref`/posisi terdekat, lalu selisih waktu terkecil. Pasangan memberi TP; alarm tanpa pasangan (terlalu dini, sesudah kejadian atau duplikat) FP; event layak tanpa pasangan FN. TN tidak punya unit pada daftar event. Untuk pasangan, ukur `open_s − eligible_s`, laporkan n, median dan p90; jeda sejak `visible_onset_s` boleh dilaporkan terpisah. Alarm salah per jam memakai durasi kamera unik yang berlabel untuk jenis itu; gabungkan waktu tumpang tindih, jangan mengalikan jam dengan jumlah meja. Untuk seluruh sistem gunakan waktu dengan cakupan lengkap ketiga jenis.

**Per jendela (contoh protokol untuk dikunci sebelum penilaian).** Satu unit = satu `(kamera, klip, zona, jenis, [30k, 30(k+1)) detik)` dari waktu 0 klip, dengan k bilangan bulat nonnegatif. Tidak ada overlap dalam satu seri; klip dari waktu kamera yang sama tidak dihitung dua kali. Pakai hanya jendela penuh yang seluruhnya `scored` dengan riwayat cukup; keluarkan jendela parsial, tersensor, `ignored` atau `unknown`. Referensi positif jika interval layak `[eligible_s, clear_s)` beririsan dengan jendela; negatif hanya jika anotator memastikan tidak ada event layak sepanjang jendela. Prediksi positif jika ada alarm jenis itu aktif di zona tersebut selama bagian mana pun dari jendela. Hitung satu TP/FP/FN/TN per unit. Contoh: `Meja 2 / clear_table / [150,180)` yang dipastikan negatif memberi **TN** bila tidak ada alarm aktif dan **FP** jika ada. Ini contoh definisi, bukan hasil. Event panjang bisa mengisi beberapa jendela tetapi tetap satu event pada laporan per-event.

Rujukan: `Paket-Visi-Ruang-Makan.zip` anggota `docs/04-UJI-LAPANGAN.md` (label, pencocokan dan jam kamera), `docs/02-DATA.md` (asal klip); folder `events/` dan `field/` di bawah `ml/work/v1/data/`. Jeda operasional mengikuti [keputusan meja](../Brain/Aturan%20Meja%20Siap%20Dibereskan.md) dan [engine.mjs](../engine.mjs), bukan profil cepat fixture. [Baseline foto validasi](results/baseline.md).
