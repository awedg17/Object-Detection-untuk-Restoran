# Visi Ruang Makan

Untuk presentasi dari laptop proyek, jalankan `python app.py --demo` (kopi), `python app.py --demo meja-01` (meja terisi), atau `python app.py --demo meja-02` (perubahan cahaya dan tamu berdiri). Tekan **Putar**, lalu klik kartu aktif untuk menyorot buktinya. Setiap preset memuat MP4, JSON prediksi asli v1 dan zona klip itu. Tutup server dengan Ctrl+C sebelum berganti preset. [Hasil per klip dan bukti layar](docs/UJI-PETUGAS.md) · [laporan model dan batas evaluasi](docs/DEMO-MP4.md).

Untuk memilih video sendiri, klik `Mulai.bat` atau jalankan `python app.py`. Aplikasi hanya di localhost. Tidak ada instalasi paket; pakai browser Chromium lokal dan Python 3.

1. Impor MP4 H.264. Buka **Zona dan timer**, gambar poligon meja dan kursi dengan nama sama. Buat zona lantai bila perlu.
2. Tekan **Proses**. Dua model v1 berjalan lokal; petugas tidak perlu impor JSON. Processing memerlukan `ml/.venv`, dua bobot v1, CUDA 0, `ffmpeg`, dan `ffprobe`. Batas unggahan 128 MiB.
3. Tekan **Putar** atau lompat ke bagian video. Kartu menampilkan jenis, zona, waktu video, tindakan, dan frame sumber. Klik gambar untuk mengunduhnya.
4. Untuk pengambilan yang terlihat, jeda pada waktu pengambilan lalu pilih **Dikonfirmasi diambil kembali**. Pakai tombol hanya jika orang dan barang yang sama terlihat jelas; batasnya lima menit dari waktu pergi.

## Sambungkan model apa pun

Ekspor prediksi dengan kontrak berikut. Nama video opsional, tetapi jika disertakan harus cocok dengan nama MP4. `t` adalah detik media, naik ketat, idealnya ada sampel setiap 0,5–1 detik termasuk frame tanpa objek. Kotak `[x1,y1,x2,y2]` dinormalisasi ke 0–1 terhadap frame asli. `score` opsional. Isi `observable:false` untuk frame yang tidak dapat dinilai. Terapkan confidence/NMS di exporter. Untuk pelatihan lokal lihat [perintah training](ml/README.md), [laporan evaluasi foto](ml/LAPORAN.md), dan [batas pengukuran alarm](ml/ALARM.md). Timestamp harus sesuai video, bukan nomor frame.

```json
{"version":1,"video":"meja.mp4","frames":[{"t":0,"boxes":[]},{"t":1,"boxes":[{"label":"plate","box":[0.2,0.3,0.4,0.5],"score":0.9}]}]}
```

Label: `person`, `plate`, `bowl`, `cup`, `bag`, `phone`, `liquid_spill`. Exporter lokal `ml/export_video.py` menjalankan dua model v1; model lain juga bisa dipakai bila JSON-nya mengikuti kontrak ini. Tombol **Proses** memanggil exporter ini; preset `--demo` memutar prediksi yang sudah disiapkan. Demo live webcam/RTSP tidak disediakan dalam scope MP4.

## Footage yang dibutuhkan

Kamera diam dari atas/sudut, tampak meja, kursi, lantai, serta tamu masuk/keluar. Lampu stabil, tidak ada cut, timestamp utuh. Gunakan peserta yang setuju atau rekaman yang memang diizinkan untuk demo.

- Prioritas: meja kosong sebentar, tamu makan/duduk, lalu semua pergi meninggalkan piring dan HP/tas. Rekam sedikitnya 2 menit kosong utuh, ditambah waktu sebelum dan sesudah. Akhiri dengan mengangkat piring lalu mengambil HP/tas.
- Tumpahan: genangan terlihat di luar wadah, diam beberapa detik, lalu dilap. Hindari bahaya terpeleset; meja dengan alas tahan air cukup.
- Kontrol: orang terakhir masih duduk/berdiri di zona; atau pergi sebentar lalu kembali. Meja tertata tanpa pernah dipakai juga kontrol.

## Uji

`node test.mjs` (Node + Python, baca fixture langsung di ZIP) dan `python test_ui.py` (HTTP smoke). Lihat [TESTING](docs/TESTING.md).
