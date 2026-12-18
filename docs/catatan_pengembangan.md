# Catatan Pengembangan

Catatan untuk anggota tim dan siapa pun yang melanjutkan TrafficLens: aturan
kerja, status, rencana, dan hal yang belum diputuskan. Deskripsi proyek, cara
instalasi, dan cara menjalankan ada di [README](../README.md).

## Aturan kerja

Komentar, docstring, pesan error, teks antarmuka, dokumentasi, dan pesan commit
ditulis dalam Bahasa Indonesia.

### Parameter sementara

Semua nilai berikut adalah titik awal yang belum dikalibrasi.

| Parameter | Nilai | Lokasi |
|---|---|---|
| Bobot kelas | mobil 1,0; motor 0,25; bus 2,0; truk 2,0 | [src/density.py](../src/density.py) |
| Kapasitas C | 10 | [src/density.py](../src/density.py) |
| Ambang sedang / tinggi | 0,4 / 0,7 | [src/density.py](../src/density.py) |
| Hijau minimum / maksimum | 15 / 60 detik | [src/controller.py](../src/controller.py) |
| Kuning / semua merah | 3 / 2 detik | [src/controller.py](../src/controller.py) |
| Batas tunggu | 90 detik | [src/controller.py](../src/controller.py) |
| Laju keluar per lajur (ASUMSI) | 0,5 kendaraan berbobot/detik | [src/controller.py](../src/controller.py) |
| Jarak antar-frame video | 30 frame | [src/video.py](../src/video.py) |

Nilai ini tidak boleh disebut hasil eksperimen. Perubahannya perlu disepakati
dan dicatat, dan label "SEMENTARA" atau "belum dikalibrasi" tetap dipasang
sampai kalibrasi selesai.

Peringatan bahwa program ini simulasi dan angkanya bukan ukuran akurasi juga
harus tetap muncul di terminal, tampilan web, Streamlit, dan laporan.

### Kode

- **YOLO dijalankan sekali per gambar atau frame.** Hasil `detect()` dipakai
  ulang oleh `count_in_roi()` untuk tiap ROI.
- **Logika tidak ditulis ulang.** Modul baru memakai fungsi yang sudah ada,
  seperti pada `src/video.py` dan `app.py`.
- **ROI baru disimpan sebagai pecahan** (0..1), lalu diubah ke piksel dengan
  `scale_roi()`. `ROI_A` masih dalam piksel karena dibuat sebelum aturan ini.
- **Satuan N berbeda.** `process_video()`, `jalankan_klip.py`, dan `app.py`
  memakai jumlah frame, sedangkan `--setiap` di `ambil_frame.py` memakai detik.
- **Skor dibulatkan 6 desimal** sebelum dibandingkan dengan ambang, supaya galat
  angka desimal tidak menggeser kategori.
- **Letak skrip.** `jalankan_klip.py` tetap di folder utama karena diimpor
  `app.py`, dan `coba_pipeline.py` karena diimpor `lihat_hasil.py`.
- **Skrip eksperimen** dijalankan dari folder utama dengan
  `python -m eksperimen.<nama>`. Menjalankan berkasnya langsung membuat impor
  `src` gagal.
- **Hanya `web/` yang di-deploy**, ke Vercel dengan root directory `web/`. Semua path di
  sana harus relatif. Program Python dijalankan lokal dan tidak memerlukan konfigurasi deploy.
- **Server hanya untuk login.** Isinya `web/middleware.js` dan `web/api/`, tanpa database dan
  tanpa pustaka tambahan. Berkas baru di `web/` tertutup sampai login; yang harus terbuka
  sebelum login ditambahkan ke `TERBUKA` di `web/api/_inti.js`.
- **Password, hash, dan secret tidak masuk git**, juga tidak ke tes, issue, atau chat. Nilainya
  dibuat dengan `buat_hash.py` dan hanya disimpan di Vercel.
- **Angka di `web/` tidak diketik tangan.** Semuanya berasal dari `ekspor_web.py`,
  supaya sama dengan laporan di `hasil/`.
- **Kode yang di-deploy harus ada di repo publik.** Model YOLO11n di `web/` berlisensi
  AGPL-3.0, jadi kode sumbernya harus bisa dibuka pengunjung. Deploy selalu lewat
  pembaruan repo publik (hanya di repo arsip), oleh pemilik proyek.
- **Logika Python yang disalin ke JavaScript** hanya aturan varian B (`kendali.js`) dan
  jalur deteksi (`deteksi_inti.js`). Ubah Python-nya dulu; tes membandingkan keduanya.
- **Video di git hanya potongan 15 detik k04** di `web/media/`, paling besar 5 MB. Video k01
  sampai k03 diputar dari YouTube dan tidak boleh masuk git. Klip mentah penuh juga tidak.

### Tes

- Setiap modul baru punya `tests/test_<modul>.py`. Awalan `test_` hanya untuk
  berkas di folder `tests/`.
- Tes yang tidak memerlukan YOLO memakai data atau fungsi palsu lewat parameter
  `detect_fn`.
- Masukan yang salah menghasilkan `ValueError` dengan pesan berbahasa Indonesia
  yang menyebut nilai yang salah.
- Semua tes harus lulus sebelum commit: `python -m pytest tests`.

### Data

- **`hitung_manual.csv` tidak boleh ditimpa atau dihapus.** Baris baru dan kolom
  `yolo_*` hanya diubah lewat `ambil_frame.py`; kolom manual diisi oleh orang.
- **Keluaran lama diganti.** `jalankan_klip.py` menghapus `frame_*.jpg` lama di
  folder klipnya, dan `ambil_frame.py` menghapus gambar lama klip itu di
  `hasil/anotasi/`. Setelah uji coba, buat ulang keluaran semula. Untuk pilot:
  `--every-n 30 --max-frames 20`.
- **ROI k04 harus sama dengan ROI pilot** di `src/roi.py`. Hal ini dijaga oleh
  tes `test_roi_json_k04_sama_dengan_pilot`.

## Aturan judul commit

Format: `<jenis>: <apa yang berubah>`, dalam Bahasa Indonesia, paling panjang
sekitar 60 karakter.

Jenis yang dipakai: `fitur`, `perbaikan`, `tes`, `dokumen`, `rapikan`, `data`.

- Judul harus spesifik dan tidak sama dengan judul sebelumnya. Periksa dulu
  dengan `git log --oneline`.
  - Benar: `dokumen: tambah bagian Menjalankan di README`
  - Salah: `app.py Streamlit`, `testing push`
- Satu commit berisi satu perubahan yang jelas. Perubahan requirements dan
  README, misalnya, menjadi dua commit.
- Commit yang dibuat dengan bantuan AI diberi baris `Co-Authored-By` di akhir
  pesannya.

## Data penelitian

| Klip | Resolusi | fps | Jumlah frame | ROI |
|---|---|---|---|---|
| k01 | 854x480 | 29,97 | 14640 | `utama` |
| k02 | 854x480 | 29,97 | 18090 | `utama` |
| k03 | 854x480 | 29,97 | 18900 | `utama` |
| k04 | 1280x720 | 30 | 9184 | `utama`, `kanan` |

k04 identik dengan klip pilot `data/pilot/klip.mp4`.

`hitung_manual.csv` berisi satu baris per klip, nomor frame, dan ROI:

| Kolom | Diisi oleh | Isi |
|---|---|---|
| `klip`, `frame`, `roi` | program | Penanda baris. Nomor frame sama dengan nomor frame di video. |
| `yolo_car` ... `yolo_truck` | program | Hitungan YOLO di dalam ROI (`conf=0.35`, `imgsz=960`) |
| `car` ... `truck` | orang | Hitungan manual |
| `label_rater1` ... `label_rater3` | rater | Penilaian tingkat kepadatan |

Saat `ambil_frame.py` dijalankan ulang:

- baris yang belum ada ditambahkan;
- baris yang kolom manualnya kosong mendapat nilai `yolo_*` terbaru;
- baris yang sudah diisi dikunci: `yolo_*` hanya diisi kalau kosong, dan
  selisihnya dilaporkan;
- tidak ada baris yang dihapus.

## Status (18 Desember 2026)

Sudah selesai:

- Deteksi, ROI, hitungan per ROI, skor kepadatan, controller, dan pemrosesan
  video.
- Halaman Streamlit (sekarang alat cadangan), skrip terminal, dan visualisasi hasil.
- Alat pengumpulan data: `roi.json`, `pilih_roi.py`, `ambil_frame.py`, dan
  `hitung_manual.csv`.
- Alat ukur waktu lintas (`ukur_lintas.py`) dan evaluasi (`evaluasi.py`).
- ROI `utama`, hitungan manual, dan label satu rater untuk k01 sampai k04.
- Hitungan buta k02 dan k03 (`hitung_buta.csv`, 43 frame).
- Kalibrasi ambang dari k01 dan k04: 0,2 / 0,4, disetujui dan final. Parameter
  di `src/` belum diubah.
- Pengujian pada k02 dan k03, dijalankan satu kali.
- Label ulang 20 frame acak oleh rater yang sama, dipindahkan ke `label_rater2`,
  dan uji konsistensi dirinya.
- Simulasi simpang virtual (W4), dijalankan satu kali dengan konfigurasi yang
  dikunci lebih dulu di `config/simpang_virtual.json`.
- Varian B menjadi rumus hijau utama di aplikasi; varian A tetap sebagai
  pembanding.
- Prediksi pada DATA SINTETIS (W5). Data dan aturan evaluasinya dikunci sebelum
  masa uji dibuka, dan evaluasinya dijalankan satu kali.
- Tampilan web delapan halaman di `web/` (W6), terbagi Mode Simulasi dan Mode Langsung,
  termasuk mode operator, override, dan catatan tindakan (S3, S4, S7).
- Repo publik dan deploy pertama ke Vercel (17 Desember 2026), versi tanpa login.
- Login dua akun dummy dengan pemeriksaan di server (S1). Diuji di Chrome dengan server tiruan
  (`tests/server_tiruan.mjs`), **belum di Vercel**. Video Sendiri dan Kamera Langsung hanya
  untuk akun operator, diperiksa di server seperti Kendali Operator (18 Desember 2026).
- Tampilan web bertema ruang kendali dengan simpang animasi dari data simulasi.
- Halaman Evaluasi dikeluarkan dari web. Hasil W1 sampai W3 dan uji konsistensi
  disajikan di laporan dan slide; ringkasannya di `hasil/evaluasi/ringkasan.json`.
- 427 tes, semuanya lulus (62 di antaranya membutuhkan Node.js).

Hasil pengujian (laporan lengkap (hanya di repo arsip)):

- Hitungan YOLO terhadap hitungan buta: MAE total 1,44 kendaraan per frame,
  MAPE 17,9%. Truk paling lemah: 23 terhitung dari 49.
- Tingkat kepadatan: akurasi 41,9% (selang 95% 28,4% sampai 56,7%), macro-F1
  0,40. Selalu menebak "sedang" memberi 58,1% dan 0,25; parameter lama memberi
  41,9% dan 0,43. Kalibrasi ini tidak terbukti lebih baik dari parameter lama.
- 23 dari 25 kesalahan tingkat terlalu tinggi, 15 di antaranya di k02.
- Konsistensi diri rater: 11 dari 20 label ulang sama dengan label pertama (55,0%),
  Cohen's kappa 0,21. Saat label pertama kolom `yolo_*` terlihat, saat label
  ulang tidak. Label acuan tetap `label_rater1`.
- k02 dan k03 sudah terpakai sebagai klip uji. Kalau C atau ambang diubah
  setelah melihat hasil ini, pengujiannya perlu klip baru.
- Eksplorasi pasca-uji (hanya di repo arsip) mencari dugaan
  penyebab kesalahan. Isinya bukan klaim akurasi.

Hasil simulasi (laporan lengkap (hanya di repo arsip)), rata-rata
tunggu per kendaraan dengan f = 0,20 dan μ = 0,5 (ASUMSI):

| Lampu | Detik |
|---|---|
| Adaptif A (rumus lama, dari skor S) | 86,5 |
| Adaptif B (antrean / laju keluar) | 34,0 |
| Tetap terbaik (15 detik) | 34,7 |
| Tetap 30 detik | 49,5 |

Varian A kalah karena hijaunya hampir selalu 60 detik. Varian B setara dengan
lampu tetap terbaik pada beban normal, lebih baik pada beban tinggi, dan 28% lebih
lama pada beban rendah. Lampu tetap terbaik dioptimalkan dengan mengetahui
kedatangan.

Keputusan setelah hasil diterima:

- Rumus hijau utama diganti ke varian B, karena ditetapkan sebelum simulasi dan
  didukung hasilnya.
- Hijau minimum tetap 15 detik dan tidak diubah berdasarkan hasil ini. Nilai yang
  lebih pendek hanya menjadi saran untuk eksperimen baru.

Hasil prediksi pada DATA SINTETIS (laporan lengkap (hanya di repo arsip)),
bukan akurasi di dunia nyata:

| Metode | MAE skor S, 14 hari uji |
|---|---|
| Sama seperti kemarin | 0,0614 |
| Sama seperti minggu lalu | 0,0359 |
| M1: rata-rata 4 minggu | 0,0298 |
| M2: regresi ridge (utama) | 0,0284 |

Kriteria terpenuhi pada seed utama dan pada 16 dari 20 seed lain. M2 tidak
terbukti lebih baik dari M1, dan hari libur tidak bisa diprediksi.

Kelancaran Simpang Langsung tanpa GPU (17 Desember 2026, Chrome, laptop i5-11400H, video
15 detik, deteksi adaptif dan antrean simulasi aktif). Jumlah inti dibatasi lewat Windows,
jadi ini perkiraan, bukan pengukuran di komputer lain:

| Video | Ketelitian | Inti logis | Cara deteksi | Frame per detik | Tunggu sebelum lampu mulai | 4x menjadi |
|---|---|---|---|---|---|---|
| 4 klip (480p dan 720p) | 960 | 12 | proses dulu, kadang sambil diputar | 1 | 12 detik | 4x |
| 2 klip | 960 | 12 | sambil diputar | 2 sampai 3 | 1 detik | 4x |
| 4 klip | 640 | 12 | sambil diputar | 2 | 1 detik | 4x |
| 4 klip | 960 | 8 | proses dulu | 1 | 15 detik | 4x |
| 4 klip | 960 | 4 | proses dulu | 1 | 24 detik | 4x |
| 4 klip | 640 | 4 | sambil diputar | 1 | 1 detik | 4x |
| 2 klip | 960 | 4 | sambil diputar | 1 sampai 2 | 1 detik | 4x |
| 2 klip | 640 | 4 | sambil diputar | 2 sampai 3 | 1 detik | 4x |
| 4 video 1080p | 960 | 12 | mulai sambil diputar, lalu proses dulu | 1 | 1 detik, lalu berhenti 20 detik lebih | 3,9x |
| 4 video 1080p | 960 | 4 | proses dulu | 1 | 56 detik | 3,5x |
| 2 video 1080p | 640 | 4 | sambil diputar | 1 sampai 2 | 1 detik | 3,9x |

Selama berjalan, 1x dan 2x sesuai kecepatannya dan tidak ada jeda gambar di atas 0,1 detik.
Kalau videonya tidak terkejar, lampunya ikut melambat, jadi tetap selaras. Pada 12 inti dan
ketelitian 960, empat klip berada dekat batas antara kedua cara.

Kamera Langsung dengan cara ukur yang sama, ketelitian 960. Kameranya kamera palsu Chrome
(rekaman k01 atau pola uji), bukan kamera sungguhan:

| Sumber | Inti logis | Yang terjadi |
|---|---|---|
| 1 kamera + 1 video | 12 | langsung, 1 sampai 2 frame per detik |
| 1 kamera + 3 video | 12 | langsung, 1 frame per detik |
| 2 kamera | 4 | langsung, 1 frame per detik |
| 2 kamera | 2 | sebagian frame dilewati, kira-kira satu deteksi tiap 2 detik per kamera |
| 1 kamera + 1 video | 2 | videonya diproses dulu sekitar 19 detik, lalu sebagian frame kamera dilewati |

Tracking ByteTrack di `eksperimen/` belum terhubung ke pipeline. Paket `lap`
yang dibutuhkannya sengaja tidak dicantumkan di `requirements.txt`, dan perlu
ditambahkan kalau tracking jadi dipakai.

## Langkah berikutnya

Urutan ini masih usulan dan perlu disepakati sebelum dikerjakan.

1. **Memutuskan tindak lanjut hasil uji**, termasuk apakah parameter di `src/`
   diubah dan apakah perlu klip uji baru.
2. **Melengkapi W6:** nyatakan status proposal (bagian 9 spesifikasi). Video k01 sampai k03
   sekarang diputar dari YouTube, jadi bukti izin NV4RE tidak lagi menahan repo publik.
3. **Menyelesaikan tahap 4.** Mesin deteksi browser (4a), unggah video (4b), Simpang
   Langsung, dan Kamera Langsung (4c) sudah ada. Simpang Langsung, f otomatis, dan putaran
   bawaan 60 detik sudah diperiksa dan diterima pemilik proyek pada 17 Desember 2026.
   Kamera baru diuji dengan kamera palsu Chrome, jadi cobalah webcam sungguhan di localhost;
   kamera HP bisa dicoba di situs Vercel. Sisanya: ukur kecepatan di komputer
   kampus tanpa GPU dan tetapkan saran lama video (4d).
4. **Memasang login di Vercel.** Ikuti [langkah login](langkah_login.md): isi Environment
   Variables dulu, lalu perbarui repo publik, lalu kerjakan daftar periksanya.
5. **Tracking (opsional)** untuk menghitung kendaraan unik atau arus. Skrip
   eksperimennya masih mengharuskan GPU (`device=0`), dan `coba_tracking.py`
   masih menuliskan jumlah frame 9187 secara langsung.

## Pemakaian GenAI

Dicatat supaya porsinya bisa dihitung setelah dosen menjelaskan caranya.

| Bagian | Alat |
|---|---|
| Prototipe UI di `web/` (commit `c14789e`) | GPT |
| Login: `web/middleware.js`, `web/api/`, halaman login, `buat_hash.py`, dan tesnya | Claude Code |
| Tampilan web W6, deteksi di browser, `ekspor_web.py`, `banding_web.py`, dan tesnya | Claude Code |
| Kode dan dokumen lain yang commit-nya berbaris `Co-Authored-By` | Claude Code |

## Pertanyaan terbuka ke dosen

Ketiganya belum terjawab. Pekerjaan yang bergantung pada jawabannya sebaiknya
menunggu.

1. **Akurasi 85%.** Akurasi apa yang dimaksud: deteksi per kotak, hitungan
   kendaraan per frame, tingkat kepadatan, atau keputusan lampu? Diukur terhadap
   apa, dan pada berapa banyak data?
2. **Batas 50% GenAI.** Bagaimana cara menghitungnya: baris kode, jumlah berkas,
   commit, atau penilaian dosen? Jawabannya menentukan seberapa banyak kode yang
   boleh ditulis dengan bantuan AI, dan apakah bagian yang ditulis AI perlu
   dicatat.
3. **Komponen AI.** Apakah YOLO pretrained tanpa fine-tuning dan controller
   berbasis aturan sudah cukup, atau perlu pelatihan ulang atau controller yang
   belajar dari data?

- ROI k04 "kanan" tidak dilabeli dan tidak dihitung manual; evaluasi hanya memakai ROI "utama".