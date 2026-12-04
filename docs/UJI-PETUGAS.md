# Hasil uji alarm meja makan dengan model v1

Tiga MP4 diputar sampai selesai di dashboard lokal menggunakan JSON prediksi asli dari dua model v1, tanpa pelatihan ulang. Model mengambil satu sampel tiap 0,5 detik. Semua waktu berikut mengacu pada video.

| Rekaman | Harapan | Hasil |
|---|---|---|
| `coffee_cleanup.mp4` (32 detik) | Kartu muncul setelah genangan terlihat menetap 2 detik | Genangan terlihat sejak 00:00. Kartu **Tumpahan** buka 00:02, tutup 00:12. Lap mulai menutupi genangan sekitar 00:07. Pada 00:24 sampai 00:29 permukaan masih mengilap. Bercak terlihat lagi menjelang akhir tanpa kartu kedua. Waktu meja benar-benar kering tidak diketahui. |
| `01_meja_terisi.mp4` (155 detik) | Tidak ada perintah mengangkat alat makan, termasuk saat tamu meraih makanan pada 00:57 | 0 kartu alat makan. Orang terdeteksi di zona pada 274/310 sampel. Ada 12 pembukaan kartu Tumpahan, mulai detik 2. Pada 00:57 sejumlah kotak mengenai kepala dan wadah tanpa genangan jelas. |
| `02_tamu_berdiri_cahaya_berubah.mp4` (160 detik) | Tidak ada perintah mengangkat alat makan saat cahaya berubah pada 00:54 atau tamu berdiri sekitar 01:06 sampai 01:18 | 0 kartu alat makan. Orang terdeteksi di zona pada 308/320 sampel. Ada 11 pembukaan kartu Tumpahan, mulai detik 3,5. |

Tidak satu pun piring, mangkuk, atau cangkir terdeteksi pada 630 sampel kedua klip meja terisi. Jeda terpanjang tanpa deteksi orang hanya empat sampel berturut-turut. Jadi hasil nol kartu sesuai harapan, tetapi tidak membuktikan timer bekerja pada piring yang berhasil dideteksi. Sebanyak 23 pembukaan kartu Tumpahan bukan 23 genangan terverifikasi. Klip kopi satu sumber dengan data latih; hasilnya tidak mengukur akurasi lapangan.

## Tampilan petugas

![Saat video kopi diputar pada detik 2, kartu Tumpahan menampilkan zona dan tindakan; setelah diklik, kotak kecil menyorot dugaan genangan.](bukti-uji/operator-kopi.png)

Kartu aktif dapat diklik tanpa menjeda video. Jika objek tidak dapat ditunjuk dengan pasti, dashboard menyorot zonanya. Model mengenali kelas `liquid_spill`, sehingga kartu menggunakan **Tumpahan**, tanpa menebak makanan atau minuman. HP dan tas tidak diklasifikasikan sebagai sampah berdasarkan lama ditinggal.

## Yang belum teruji dengan video

Meja kosong 130 detik setelah tamu pergi, tamu terakhir kembali pada +45 detik, serta dua kartu aktif bersamaan: **belum teruji dengan video**. Dalam uji aturan terpisah, tamu keluar pada detik 7: kartu HP buka pada 67, lalu kartu alat makan pada 127. Keduanya punya tindakan terpisah. Jika tamu kembali pada +45 dan tetap di zona, kedua alarm tidak muncul. Timer alat makan tetap 120 detik tanpa orang di zona.

## Bukti dan asal data

[Log replay kopi](bukti-uji/operator-kopi.json) · [meja 01](bukti-uji/operator-meja-01.json) · [meja 02](bukti-uji/operator-meja-02.json). Waktu pada log browser adalah saat perubahan kartu terlihat; waktu aturan pada tabel berasal dari timestamp prediksi. Impor manual kopi diuji pada enam timestamp. Ekspor ulang menghasilkan JSON identik byte demi byte.

Sumber kopi: [oggata, Wiping spilled coffee](https://huggingface.co/datasets/oggata/wiping-spilled-coffee), Apache-2.0 menurut dataset card. Dua kontrol: [Human-Human Commensality Dataset](https://doi.org/10.7910/DVN/IZYYPB), CC0 menurut manifest paket. Laporan ini mendokumentasikan versi yang diuji di laptop proyek. Publikasi ini tidak menyertakan perubahan aplikasi, MP4, dataset, atau bobot.
