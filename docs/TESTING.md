# Testing

- R2: `node test.mjs` lulus 12 fixture ZIP dan regresi 120 detik/reset orang berdiri.
- R4: uji validasi payload dan proyeksi zona lulus di `node test.mjs`.
- R1/R3: `python test_ui.py` lulus smoke HTTP. Brave headless: MP4 dari ZIP terdekode dan diputar; tiga kartu simulasi tampil bersamaan; tindakan Selesai bertahan setelah reload; zona dan JSON uji menghasilkan alarm. Screenshot `evidence/dashboard.png`. JSON uji bukan keluaran inference.
- Training D-02: `python ml/test_pipeline.py` lulus 4 tes (integritas data, pemisahan test, perlindungan terhadap menimpa run, dan penolakan lock yang salah). Detail evaluasi detektor: [laporan](../ml/LAPORAN.md).
- Evaluasi D-02: `python -B -m unittest discover -s ml -p 'test_*.py'` dari root: 20 tes lulus. Di antaranya, 13 tes scorer untuk pencocokan satu-ke-satu, duplikat, salah kelas/lokasi, AP, ambang beku, kandidat terpotong di tepi, dan kelas objek tak berlabel. Dua tes baseline memeriksa pemetaan kelas COCO dan penolakan ID hilang. Tes ini menguji cara menghitung.
- Pemeriksaan data nyata terpisah mencocokkan label ZIP, prediksi mentah, indeks setiap TP/FP/FN dan keputusan kehadiran pada 92 + 60 foto objek dan 93 + 20 foto tumpahan. Total dan pecahan grup/sumber cocok dengan CSV dan JSON. [Hasil verifikasi](../ml/results/verifikasi.json) dan [laporan foto](../ml/LAPORAN.md). Bobot, dua ambang, dan konfigurasi sesuai [lock](../ml/results/lock.json); tidak ada tuning ulang pada test.
- RTSP dan evaluasi alarm lapangan belum diuji. Kedua hal ini tidak dibuktikan oleh tes fixture.
