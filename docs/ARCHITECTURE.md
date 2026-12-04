# Architecture

`app.py` menerima MP4 via POST loopback, menjalankan `ml/export_video.py` dengan dua bobot v1 beku, lalu mengembalikan observasi internal. `engine.mjs` menghitung kejadian dalam waktu media dan menyimpan timestamp serta kotak dari sampel asal. `ui.mjs` memakai decoder video terpisah untuk SS; posisi playback bukan sumber gambar kartu. Zona dan tindakan disimpan di browser. v1 tidak memberi identitas orang, ID barang yang andal saat tertutup, atau aksi mengambil. Posisi kotak dipakai untuk bukti kandidat, bukan konfirmasi pengambilan.
