# Visi Ruang Makan

Dashboard lokal untuk menampilkan alarm meja siap dibereskan, barang tertinggal, dan tumpahan.

Snapshot GitHub memuat aplikasi, kode evaluasi, dan hasil numerik. ZIP data, bobot model, dan contoh gambar tidak disertakan. Untuk menjalankan tes berbasis fixture ZIP, salin `Paket-Visi-Ruang-Makan.zip` dari paket lokal ke root repo. Simulasi dashboard tidak memerlukan ZIP atau bobot model.

Klik `Mulai.bat` atau jalankan `python app.py`. Aplikasi hanya di localhost. Tidak ada instalasi paket; pakai browser Chromium lokal dan Python 3.

1. Impor video MP4 H.264. Buka **Zona dan timer**, gambar poligon meja dan kursi dengan nama sama. Buat zona lantai terpisah bila perlu.
2. Impor JSON model untuk video tersebut. Tekan **Putar**. Kartu menampilkan lokasi, jenis, waktu media, arahan petugas, dan bukti gambar saat tersedia. Pilih Ambil tugas, Selesai, atau Alarm salah.
3. Tanpa model, video tetap diputar. **Simulasi aturan** terpisah dan jelas berlabel; tidak membuktikan deteksi visual.

## Sambungkan model apa pun

Ekspor prediksi dengan kontrak berikut. Nama video opsional, tetapi jika disertakan harus cocok dengan nama MP4. `t` adalah detik media, naik ketat, idealnya ada sampel setiap 0,5–1 detik termasuk frame tanpa objek. Kotak `[x1,y1,x2,y2]` dinormalisasi ke 0–1 terhadap frame asli. `score` opsional. Isi `observable:false` untuk frame yang tidak dapat dinilai. Terapkan confidence/NMS di exporter. Untuk pelatihan lokal lihat [perintah training](ml/README.md), [laporan evaluasi foto](ml/LAPORAN.md), dan [batas pengukuran alarm](ml/ALARM.md). Timestamp harus sesuai video, bukan nomor frame.

```json
{"version":1,"video":"meja.mp4","frames":[{"t":0,"boxes":[]},{"t":1,"boxes":[{"label":"plate","box":[0.2,0.3,0.4,0.5],"score":0.9}]}]}
```

Label: `person`, `plate`, `bowl`, `cup`, `bag`, `phone`, `liquid_spill`. Tiap model bebas dipilih; latihan, evaluasi, dan eksporternya di luar scope aplikasi. Ini replay prediksi prahitung, bukan inference otomatis setelah MP4 dimuat. Demo live webcam/RTSP tidak disediakan dalam scope MP4.

## Footage yang dibutuhkan

Kamera diam dari atas/sudut, tampak meja, kursi, lantai, serta tamu masuk/keluar. Lampu stabil, tidak ada cut, timestamp utuh. Gunakan peserta yang setuju atau rekaman yang memang diizinkan untuk demo.

- Prioritas: meja kosong sebentar, tamu makan/duduk, lalu semua pergi meninggalkan piring dan HP/tas. Rekam sedikitnya 2 menit kosong utuh, ditambah waktu sebelum dan sesudah. Akhiri dengan mengangkat piring lalu mengambil HP/tas.
- Tumpahan: genangan terlihat di luar wadah, diam beberapa detik, lalu dilap. Hindari bahaya terpeleset; meja dengan alas tahan air cukup.
- Kontrol: orang terakhir masih duduk/berdiri di zona; atau pergi sebentar lalu kembali. Meja tertata tanpa pernah dipakai juga kontrol.

## Uji

`node test.mjs` (Node + Python, baca fixture langsung di ZIP) dan `python test_ui.py` (HTTP smoke). Lihat [TESTING](docs/TESTING.md).
