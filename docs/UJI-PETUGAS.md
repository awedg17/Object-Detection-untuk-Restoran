# Uji replay petugas dengan bobot v1

## Hasil build lokal: MP4 tanpa impor JSON

| Rekaman | Hasil setelah tekan Proses di Brave | Frame sumber SS pertama | Bukti |
|---|---|---|---|
| `coffee_cleanup.mp4` | 1 kartu Tumpahan, 0 kartu meja; proses 107,506 s | 00:02.000 | [Screenshot](../demo/verification/evidence-v2/kopi.png) · [log](../demo/verification/evidence-v2/kopi.json) |
| `01_meja_terisi.mp4` | 12 kartu Tumpahan, 0 kartu meja; proses 66,147 s | 00:02.000 | [Screenshot](../demo/verification/evidence-v2/meja-01.png) · [log](../demo/verification/evidence-v2/meja-01.json) |
| `02_tamu_berdiri_cahaya_berubah.mp4` | 11 kartu Tumpahan, 0 kartu meja; proses 93,611 s | 00:03.500 | [Screenshot](../demo/verification/evidence-v2/meja-02.png) · [log](../demo/verification/evidence-v2/meja-02.json) |

Hash SS pertama identik sesudah seek dan putar 4× pada ketiga MP4. `ffprobe` menemukan timestamp tersebut tepat satu kali per rekaman: frame indeks 16, 60, dan 105 (indeks dari nol), sesuai urutan tabel. Dua klip meja terisi adalah kontrol negatif kartu meja. Kartu Tumpahan di dua kontrol merupakan dugaan model, bukan 23 tumpahan terkonfirmasi. V1 tidak membedakan makanan tumpah, minuman tumpah, dan sisa makanan; perlu model tersendiri untuk klasifikasi itu.

## Simulasi aturan, terpisah dari footage

| Waktu video | Hasil aktual di Brave |
|---|---|
| 00:20 | Orang terakhir pergi. SS konteks diambil dari 00:19. |
| 01:20 | Kartu HP muncul. SS barang dari 01:20. |
| 02:20 | Kartu Meja siap dibereskan muncul, SS dari 02:20. Dua kasus berdiri sendiri. |
| 03:00 | Sebelum konfirmasi: Perlu verifikasi. Setelah tombol konfirmasi: hanya kasus HP, dua SS, dan entri riwayat HP hilang. Bukti meja masih bisa dibuka di riwayat. |
| 05:21 | Pada skenario barang tetap ada, kasus dan dua SS bertahan. Konfirmasi di timestamp ini ditolak karena batas 05:20 terlewati. |

Kontrol HP tertutup pada 01:32 dan orang lain datang pada 01:40 tidak menghapus bukti. Sampel uji punya warna saksi pada frame sumber: hash gambar tidak berubah saat seek atau 4×. [Kartu 02:20](../demo/verification/evidence-v2/simulasi-0220.png) · [Sebelum konfirmasi](../demo/verification/evidence-v2/simulasi-0300-sebelum.png) · [Sesudah konfirmasi](../demo/verification/evidence-v2/simulasi-0300-sesudah.png) · [Lewat batas](../demo/verification/evidence-v2/simulasi-lewat-0520.png) · [Kontrol orang lain/tertutup](../demo/verification/evidence-v2/simulasi-orang-lain-dan-tertutup.png) · [log dan hash](../demo/verification/evidence-v2/simulasi.json).

Belum lulus pada footage nyata: alarm meja positif setelah kosong 120 detik, serta satu urutan utuh barang tertinggal dan pengambilan oleh tamu awal. V1 hanya mengeluarkan kelas dan kotak, sehingga pengambilan tidak dipastikan otomatis. Produk tidak menghapus kasus hanya karena barang hilang dari deteksi atau orang muncul.

## Putar preset replay lama

Dari folder `Project Individu`, pilih satu perintah. Tekan **Putar**; klik kartu aktif untuk menyorot lokasi. Tutup server dengan Ctrl+C sebelum menjalankan preset berikutnya.

| Perintah | Klip | Prediksi yang diputar |
|---|---|---|
| `python app.py --demo` | [Kopi, 32 detik](../demo/v1/coffee_cleanup.mp4) | [coffee_cleanup.json](../demo/v1/coffee_cleanup.json) |
| `python app.py --demo meja-01` | [Meja terisi, 155 detik](../demo/occupied/01_meja_terisi.mp4) | [01_meja_terisi.json](../demo/occupied/01_meja_terisi.json) |
| `python app.py --demo meja-02` | [Tamu berdiri dan cahaya berubah, 160 detik](../demo/occupied/02_tamu_berdiri_cahaya_berubah.mp4) | [02_tamu_berdiri_cahaya_berubah.json](../demo/occupied/02_tamu_berdiri_cahaya_berubah.json) |

![Replay kopi pada 00:02: fokus pada genangan, kartu Tumpahan aktif](../demo/verification/operator-kopi.png)

Ketiga preset diputar sampai habis di Brave. [Kopi dan klik kartu saat video berjalan](../demo/verification/operator-kopi.json) · [meja 01](../demo/verification/operator-meja-01.json) · [meja 02](../demo/verification/operator-meja-02.json) · [impor manual di enam timestamp](../demo/verification/operator-import.json). Deteksi dan waktu media tetap asli; laju putar 4× dipakai untuk menyelesaikan pemeriksaan, bukan memendekkan timer. Ekspor ulang kopi identik byte demi byte dengan JSON yang diputar.

## Hasil per klip (waktu video)

| Klip | Harapan | Hasil v1 pada zona yang ditetapkan sebelum inferensi |
|---|---|---|
| `coffee_cleanup.mp4` | Kartu setelah genangan terlihat menetap 2 detik | Genangan sudah terlihat pada 00:00. Kartu **Tumpahan** buka **00:02**, tutup **00:12**. Lap mulai menutupi genangan sekitar 00:07. Awal tumpah sebelum rekaman tidak diketahui. |
| `01_meja_terisi.mp4` | Tidak ada kartu Angkat alat makan sepanjang 00:00 sampai 02:35, termasuk saat tamu meraih makanan pada 00:57 | **0 kartu alat makan.** Orang masuk zona pada 274/310 sampel, alat makan 0/310. Ada **12 pembukaan kartu Tumpahan**, mulai 00:02. [Frame 00:57 dengan kotak prediksi](../demo/verification/01-raw-57s.jpg): kepala, tanaman dan beberapa benda kecil ikut ditandai meski tidak tampak genangan jelas. |
| `02_tamu_berdiri_cahaya_berubah.mp4` | Tidak ada kartu Angkat alat makan sepanjang 00:00 sampai 02:40, termasuk perubahan cahaya 00:54 dan saat satu tamu berdiri 01:06 sampai 01:18 | **0 kartu alat makan.** Orang masuk zona pada 308/320 sampel, alat makan 0/320. Ada **11 pembukaan kartu Tumpahan**, mulai 00:03,5. |

Dua kontrol berasal dari dua sesi di ruang yang sama. Rentang terpanjang tanpa kotak orang di zona hanya empat sampel berturut-turut (cakupan 2 detik pada interval 0,5 detik), jauh di bawah 120 detik. Karena tidak ada prediksi alat makan di zona, syarat pemakaian alat makan juga tidak terpenuhi. Hasil nol kartu sesuai ekspektasi, tetapi belum membuktikan ketepatan timer pada piring yang terdeteksi. ZIP tidak memberi anotasi genangan per frame; 23 pembukaan kartu Tumpahan di klip meja terisi tidak dapat dijadikan angka akurasi. [Semua waktu buka/tutup dan kotak orang per sampel](../demo/verification/occupied-v1-20261203T183138Z-81dcf3/timeline.json).

**Sesudah lap.** Pada 00:08 sampai 00:23 lap, lengan robot, dan pantulan menyulitkan penilaian. Pada 00:24 sampai 00:29 bercak masih mengilap, tanpa genangan berwarna yang jelas; tidak bisa dinyatakan kering. Pada 00:30 sampai 00:31 bentuk kecokelatan terlihat lagi setelah perubahan adegan, tanpa kartu kedua sebelum rekaman berakhir. Tutup pada 00:12 berarti bukti untuk kartu pertama tidak lagi bertahan, bukan pernyataan bahwa meja sudah kering. [Frame sebelum lap](../demo/verification/reference-1.jpg) · [frame setelah lap](../demo/verification/reference-2.jpg). Klip kopi satu sumber dengan data latih, cocok untuk demo alur, bukan ukuran akurasi di restoran.

## Proses MP4 berikutnya

1. Jalankan `python app.py` dari folder proyek. Pilih **Import MP4** (MP4 H.264, maksimal 128 MiB).
2. Buka **Zona dan timer**. Gambar area meja, lalu poligon kursi dengan **nama meja yang sama**. Untuk orang dipakai titik tengah bawah kotak; untuk alat makan dipakai titik tengah kotak. Untuk tumpahan, gambar area permukaan yang dipantau.
3. Tekan **Proses**, lalu putar atau geser ke waktu yang ingin diperiksa. Jangan impor JSON. Proses memakai `ml/.venv`, dua bobot di `ml/runs/*/weights/best.pt`, CUDA 0, `ffmpeg` dan `ffprobe`. Preset `--demo` tidak menjalankan ulang model.
4. Klik SS untuk mengunduhnya. Jika orang dan barang yang sama terlihat saat diambil, jeda di timestamp pengambilan dan tekan **Dikonfirmasi diambil kembali**. Lewat lima menit sejak waktu pergi, tombol tidak menghapus kasus. V1 tidak mengonfirmasi aksi pengambilan secara otomatis.

## Cakupan uji

Timer alat makan tetap 120 detik waktu video setelah orang terakhir keluar, dengan bukti kunjungan duduk dan pemakaian alat makan. Barang pribadi memakai aturan terpisah 60 detik. Jika keduanya memenuhi syarat, kartu alat makan menyusul kartu barang; keduanya dapat aktif bersamaan. Barang lama tidak berubah jadi sampah.

- Meja ditinggal **130 detik**, orang terakhir kembali pada **+45 detik**, serta **dua kartu aktif bersamaan**: belum teruji dengan video yang merekam urutan lengkap. `table_cleanup.mp4` hanya 60,8 detik dan mulai saat piring sudah diangkat. Klip CAVIAR memperlihatkan lobi, bukan meja dengan piring dan HP/tas sesudah kunjungan makan.
- Regresi terpisah (`node --test test_alarm.mjs`): pada kotak uji, orang terakhir keluar detik 7, kartu HP buka 67, kartu alat makan buka 127. Orang kembali pada +45 dan tetap di zona sampai melewati batas 120 mencegah kedua alarm. Ini menguji aturan, bukan kemampuan model menemukan HP atau orang.
