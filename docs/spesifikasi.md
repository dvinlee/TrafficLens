# Spesifikasi TrafficLens

**Status: disetujui 16 Desember 2026.** Bagian evaluasi dan kalibrasi (W1 sampai
W3) disesuaikan setelah data terkumpul: satu rater, C per ROI sudah ditetapkan,
dan keterbatasan cara anotasi dicatat di bagian 4.1.

Kondisi proyek saat ini ada di [README](../README.md) dan
[catatan pengembangan](catatan_pengembangan.md).

## 1. Tujuan dan batasan

Proyek ini menjawab tiga pertanyaan:

1. Seberapa dekat hitungan kendaraan dan tingkat kepadatan dari sistem dengan
   hitungan dan penilaian manusia?
2. Pada persimpangan virtual, apakah lampu adaptif menghasilkan rata-rata waktu
   tunggu yang lebih pendek daripada lampu berdurasi tetap?
3. Pada data sintetis, apakah prediksi kepadatan lebih baik daripada tebakan
   "sama seperti kemarin"?

Batasan yang berlaku di semua bagian:

- **Semuanya simulasi.** Tidak ada lampu sungguhan yang dikendalikan.
- **Klip k01 sampai k04 bukan rekaman Indonesia.** Hasil evaluasi hanya berlaku
  untuk klip ini dan tidak bisa dianggap mewakili lalu lintas Indonesia.
- **Jabodetabek hanya skenario penerapan** dengan data contoh. Tidak ada data
  lalu lintas Jabodetabek yang dipakai, dan klip tidak dikaitkan dengan simpang
  mana pun di sana.
- **Persimpangannya virtual.** Keempat klip adalah ruas jalan dari rekaman
  terpisah, lalu diperlakukan sebagai lengan satu persimpangan.
- **Data multi-hari adalah data sintetis** dan selalu diberi label.
- **C dan ambang di kode belum berubah.** C akan ditetapkan per ROI dari
  kapasitas yang terlihat di gambar (bagian 4.3), dan ambang dikalibrasi dari
  label manual. Nilai di `src/` baru diganti setelah disetujui.

## 2. Peran

Situs yang di-deploy memakai login dengan dua akun dummy (fitur S1, bagian 4.9). Kendali
simpang virtual ada di halaman Kendali Operator.

| Akun | Peran | Contoh | Dapat mengakses |
|---|---|---|---|
| `operator` | `admin` | Petugas Dishub | Semua halaman, termasuk kendali simpang virtual, Video Sendiri, dan Kamera Langsung |
| `pengguna` | `user` | Pengendara | Mode Simulasi tanpa Kendali Operator, dan Deteksi Klip |

## 3. Daftar fitur

### Wajib

| Kode | Fitur | Selesai kalau |
|---|---|---|
| W1 | Evaluasi deteksi | MAE dan MAPE hitungan YOLO terhadap hitungan manual tampil per kelas, per klip, dan total, beserta jumlah frame |
| W2 | Evaluasi tingkat kepadatan | Confusion matrix, akurasi, dan macro-F1 terhadap label rater tersedia, beserta pembanding sederhana |
| W3 | Kalibrasi dan pengujian | Parameter ditentukan hanya dari klip kalibrasi, dikunci, lalu diuji pada klip uji |
| W4 | Simulasi simpang virtual | Lampu adaptif dibandingkan dengan lampu tetap terbaik (pembanding utama) dan lampu tetap 30 detik (acuan tambahan); ketiganya menerima kedatangan yang sama persis, dan rata-rata tunggu serta sisa antreannya ditampilkan |
| W5 | Prediksi kepadatan pada data sintetis | Galat prediksi dan galat tebakan "sama seperti kemarin" ditampilkan berdampingan; seed yang sama menghasilkan data yang sama |
| W6 | Tampilan web (`web/`) | Deteksi, simulasi (W4), dan prediksi (W5) tampil; label "SIMULASI" dan "DATA SINTETIS" ada di setiap halaman terkait. Hasil W1 sampai W3 ada di laporan, tidak di web |

### Sebaiknya

| Kode | Fitur |
|---|---|
| S1 | Login dengan dua akun dummy, pengguna dan operator; peran diperiksa di server |
| S2 | Peta titik "Simpang Contoh 1..n". **Dilewati**: butuh internet, dan datanya hanya satu titik |
| S3 | Mode Otomatis/Manual pada simpang virtual, termasuk tampilan rekomendasi sistem dan batas hijau minimum/maksimum |
| S4 | Override hijau sementara |
| S5 | Pembanding prediksi tambahan: "sama seperti hari yang sama minggu lalu" |
| S6 | Uji kepekaan hasil W4 terhadap laju keluar dan tingkat permintaan |
| S7 | Catatan tindakan operator |

S5 dan S6 penting untuk laporan. S5 menunjukkan apakah prediksi lebih baik
daripada sekadar mengulang pola mingguan. S6 menunjukkan apakah hasil W4 tetap
berlaku kalau nilai asumsinya berbeda.

### Kalau sempat

| Kode | Fitur |
|---|---|
| K1 | Saran waktu berangkat |
| K2 | Kelola klip per lengan |
| K3 | Kedatangan dihitung dengan tracking ByteTrack |
| K4 | Animasi simpang virtual yang berjalan terus |
| K5 | Unggah klip baru dan pembuatan ROI dari halaman web |
| K6 | Kedatangan acak (Poisson) dengan banyak seed |
| K7 | Model prediksi yang dilatih, misalnya gradient boosting |

## 4. Perilaku

### 4.1 Evaluasi deteksi (W1)

Hitungan YOLO (kolom `yolo_*` di `hitung_manual.csv`) dibandingkan dengan
**hitungan buta** di `data/klip/hitung_buta.csv` pada frame dan ROI yang sama.
Hitungan buta dibuat untuk klip uji (k02 dan k03, 43 frame) dari gambar `_roi.jpg`
saja, tanpa melihat angka YOLO atau label.

- **MAE:** rata-rata selisih mutlak jumlah kendaraan.
- **MAPE:** rata-rata selisih mutlak dibagi hitungan manual. Nilai ini tidak
  terdefinisi kalau hitungan manualnya 0, sehingga baris itu dikeluarkan dari
  MAPE dan jumlahnya dilaporkan. Baris tersebut tetap masuk MAE.
- **Bias dan WAPE:** rata-rata selisih bertanda (YOLO dikurangi manual), dan total
  selisih mutlak dibagi total kendaraan. WAPE tetap bisa dihitung walaupun
  sebagian frame bernilai 0.
- ROI `kanan` di k04 tidak dihitung manual dan tidak dilabeli, sehingga diabaikan
  di semua evaluasi.
- **Hitungan manual lama tidak independen (pre-annotation).** Hitungan di
  `hitung_manual.csv` dibuat dengan mengoreksi angka YOLO yang terlihat di CSV,
  bukan menghitung dari nol. Ada risiko bias penjangkaran (*anchoring*): kesalahan YOLO yang tidak disadari ikut
  tersalin. Galat di W1 karena itu cenderung lebih kecil daripada galat sebenarnya.
  Pada data sekarang, 95 dari 97 frame sama persis dengan YOLO, sehingga galat W1
  terhadap hitungan ini **tidak bisa dipakai sebagai ukuran akurasi**. Hitungan
  lama tetap disimpan dan dilaporkan sebagai catatan.
- **Perbedaan definisi kelas.** Pedoman anotasi memasukkan pickup dan mobil boks
  ke kelas truk, sedangkan YOLO bisa menyebutnya mobil. Sebagian galat per kelas
  berasal dari perbedaan ini.
- Yang dievaluasi adalah **jumlah kendaraan**, bukan ketepatan letak tiap kotak.
  Kendaraan yang terlewat bisa tertutup oleh deteksi palsu pada frame yang sama.

### 4.2 Evaluasi tingkat kepadatan (W2)

- Label dibuat oleh **satu rater**. Label acuannya adalah `label_rater1`, sehingga
  kesepakatan antar-rater tidak bisa dihitung. Ini keterbatasan: hasilnya
  menunjukkan kecocokan dengan penilaian satu orang.
- Definisi rendah, sedang, dan tinggi ada di
  [pedoman anotasi](pedoman_anotasi.md), berdasarkan okupansi yang terlihat.
- `label_rater2` disediakan untuk label ulang oleh rater yang sama pada sekitar 20
  frame, tanpa melihat label pertama. Kalau terisi, persentase yang sama dan tabel
  silangnya dilaporkan sebagai **konsistensi diri**. Kalau kosong, dilewati.
  Hasilnya 11 dari 20 sama (55,0%), Cohen's kappa 0,21. Saat label pertama kolom
  `yolo_*` terlihat, saat label ulang tidak.
- Angka YOLO terlihat di CSV yang sama, jadi label mungkin tidak sepenuhnya
  terpisah dari keluaran sistem.
- Hasil dilaporkan sebagai akurasi (dengan selang 95%), macro-F1, dan confusion
  matrix. Pembandingnya adalah selalu menebak kelas terbanyak, dan parameter lama
  (C = 10, ambang 0,4/0,7).
- Confusion matrix dibuat dua kali: dari hitungan YOLO dan dari hitungan buta.
  Selisihnya menunjukkan apakah kesalahan berasal dari deteksi atau dari
  parameter kepadatan.

### 4.3 Kalibrasi dan pengujian (W3)

| Kelompok | Klip | Alasan |
|---|---|---|
| Kalibrasi | k04 dan k01 | k04 sudah dipakai selama pengembangan, jadi tidak boleh menjadi klip uji |
| Uji | k02 dan k03 | Belum dipakai untuk menentukan parameter apa pun |

Langkahnya:

1. **C ditetapkan per ROI dari kapasitas yang terlihat**, yaitu perkiraan jumlah
   mobil setara yang muat di gambar saat ROI penuh. Nilainya ditentukan tanpa
   melihat label dan tidak diubah setelah hasil terlihat.
2. **Ambang rendah/sedang/tinggi dikalibrasi** dari label klip kalibrasi. Satu
   pasang ambang dipakai untuk semua ROI. Skor dihitung dari hitungan
   YOLO (sistem utuh), karena hitungan manual k01 dan k04 tidak independen dari
   YOLO. Pasangan yang dipilih adalah yang macro-F1-nya tertinggi. Kode baru diubah setelah Anda menyetujuinya.
3. C dan ambang dikunci, lalu klip uji dievaluasi satu kali. Kalau parameter
   diubah lagi setelah melihat hasil uji, klip itu bukan lagi data uji yang sah.

**Mengapa C tidak ikut dikalibrasi dari label.** Tingkat kepadatan ditentukan
dengan membandingkan S = beban / C dengan ambang. Itu sama dengan membandingkan
beban dengan C x ambang, sehingga label hanya memberi informasi tentang hasil
kali keduanya. Sebagai contoh, C = 10 dengan ambang 0,4 memberi tingkat yang
sama persis dengan C = 20 dengan ambang 0,2. C dan ambang karena itu tidak bisa
ditentukan bersamaan dari label, dan C perlu ditetapkan dari sumber lain.
Menetapkan C per ROI juga membuat S dapat dibandingkan antar-ROI yang luasnya
berbeda: S mendekati 1 berarti ROI tampak hampir penuh.

**Nilai C yang dipakai** (`data/klip/kapasitas_roi.json`):

| Klip | k01 | k02 | k03 | k04 |
|---|---|---|---|---|
| C | 28 | 14 | 19 | 40 |

C dihitung dari jumlah mobil yang muat berjajar di dalam ROI tanpa saling
menutupi di gambar, dengan jarak terapat 6,5 m. Taksirannya dibuat oleh Claude
Code dari gambar, lalu dipilih karena paling sesuai dengan definisi label yang
berbasis okupansi visual. Pilihan lain, jumlah lajur x panjang ROI / 6,5 m,
memberi 87, 65, 85, dan 51. Sebagian besar kapasitas tambahan itu berada di bagian
jauh ROI, tempat kendaraan terlalu kecil untuk dihitung.

**Keterbatasan:** C di k02 (14) lebih kecil daripada beban YOLO tertinggi di klip
itu (sekitar 19), karena truk berbobot 2 dan kendaraan yang tertutup sebagian tetap
terhitung. S di k02 bisa melebihi 1.

Bobot kelas tidak dikalibrasi karena datanya terlalu sedikit. Durasi lampu, batas
tunggu, dan laju keluar tidak bisa dikalibrasi dari label ini, sehingga nilainya
tetap SEMENTARA atau ASUMSI.

### 4.4 Simulasi persimpangan (W4)

YOLO dijalankan sekali pada tiap klip (`every_n = 30`, sekitar 2.000 frame untuk
keempat klip), lalu kotak deteksinya disimpan. Kalau ROI berubah, hitungan dibuat
ulang tanpa YOLO.

Klip tidak bisa bereaksi terhadap lampu virtual. Karena itu klip hanya
menentukan **kedatangan**, sedangkan **antrean** dihitung oleh simulasi.
Controller membaca skor dari antrean simulasi, bukan dari klip.

Untuk lengan *i*, setiap detik *t*:

```
lambda_i(t) = N_i(t) / T_i * f                                (hukum Little)

antrean_i(t+1) = max(0, antrean_i(t) + lambda_i(t) - keluar_i(t))

keluar_i(t) = mu_i   saat hijau
            = 0      saat merah, kuning, atau semua merah

rata-rata tunggu = jumlah seluruh antrean per detik / jumlah seluruh kedatangan
```

| Simbol | Arti | Status |
|---|---|---|
| `N_i(t)` | Kendaraan berbobot di dalam ROI klip pada detik *t* | Dari YOLO |
| `T_i` | Waktu lintas ROI, dalam detik | Diukur manual |
| `f` | Faktor permintaan untuk semua lengan | ASUMSI |
| `mu_i` | Laju keluar saat hijau, kendaraan berbobot per detik | **ASUMSI** sampai diverifikasi |

- Hukum Little berlaku untuk **nilai rata-rata**. Memakainya per detik adalah
  perkiraan, dan `T_i` yang tetap hanya masuk akal saat lalu lintas di klip
  mengalir dengan kecepatan yang kurang lebih sama.
- `T_i` diukur dari saat titik bawah-tengah kendaraan masuk ROI sampai keluar,
  karena titik itulah yang dipakai untuk menghitung `N_i`.
- Pemilihan lengan memakai `next_phase()` dan `update_waits()` yang sudah ada.
  Antrean disimpan per kelas supaya skornya tetap dihitung `density_score()`.
- C yang dipakai untuk skor tiap lengan adalah C milik ROI lengan itu.

**Lampu yang dibandingkan:**

| Lampu | Durasi hijau | Kegunaan |
|---|---|---|
| Adaptif A | Dari skor S, di dalam batas hijau (rumus lama) | Yang diuji |
| Adaptif B | Antrean berbobot / (μ x jumlah lajur), di dalam batas hijau; lengan tetap dipilih `next_phase()` | Yang diuji |
| Tetap terbaik | Nilai dengan rata-rata tunggu terendah dari pencarian 10 sampai 120 detik, kelipatan 5 | **Pembanding utama** |
| Tetap 30 detik | 30 detik | Acuan tambahan |

- Kedua lampu tetap menggilir semua lengan dengan durasi hijau yang sama untuk
  setiap lengan. Kuning dan semua merahnya sama dengan lampu adaptif.
- Durasi terbaik dicari pada kedatangan yang sama dengan yang dipakai untuk
  membandingkan. Ini menguntungkan lampu tetap, sehingga pembandingnya kuat.
  Hasil setiap nilai yang dicoba ikut ditampilkan.
- Lampu tetap dengan durasi berbeda untuk tiap lengan tidak diuji. Kalau
  kepadatan antar-lengan sangat berbeda, sebagian keunggulan lampu adaptif bisa
  berasal dari sini, dan laporan perlu menyebutkannya.

**Syarat agar hasilnya bermakna.** Karena hanya satu lengan yang hijau,
permintaan total harus lebih kecil daripada kapasitas simpang:

```
jumlah (lambda_i / mu_i)  <  waktu hijau per siklus / panjang siklus
```

Dengan empat lengan dan hijau 30 detik, batasnya 120/140 = 0,86. Di atas itu
antrean terus bertambah, dan rata-rata tunggu lebih ditentukan oleh lamanya
simulasi. Aplikasi memberi peringatan kalau syarat ini tidak terpenuhi.

Syarat itu belum cukup untuk lampu tetap. Karena hijaunya dibagi sama rata,
beban **setiap lengan** harus di bawah jatahnya, yaitu 30/140 = 0,214 pada hijau
30 detik. Nilai f karena itu ditetapkan dari lengan terpadat: 0,9 x 0,228,
dibulatkan menjadi 0,20.

**Keputusan setelah simulasi:** varian B menjadi rumus hijau utama di aplikasi dan
varian A tetap tersedia sebagai pembanding. Hijau minimum tetap 15 detik.

### 4.5 Data sintetis dan prediksi (W5)

- Skor S dibuat per 30 menit selama 8 minggu dengan seed 42: puncak pagi dan
  sore, perbedaan hari kerja dan akhir pekan, ditambah gangguan acak.
- Titiknya bernama generik, "Simpang Contoh 1..n", dan tidak mewakili simpang
  sungguhan.
- Ada dua model: M1, rata-rata skor pada jam dan hari yang sama dari 4 minggu
  terakhir, dan M2, regresi ridge yang dilatih. M2 adalah model utama.
- Pembanding naifnya adalah "sama seperti kemarin" dan "sama seperti minggu lalu".
- Pengujian dilakukan pada 14 hari terakhir. Setiap hari diprediksi hanya dengan
  data sebelum hari itu. Ukuran utamanya MAE, ditambah tingkat kepadatan dan jam
  padat.
- M2 dianggap lebih baik kalau MAE-nya lebih rendah dari kedua pembanding naif dan
  selang 95% selisihnya tidak memuat 0.

**Hasil ini tidak membuktikan akurasi di dunia nyata.** Pola mingguan sengaja
dimasukkan ke data sintetis, sehingga metode yang memakai pola mingguan memang
diuntungkan. Pembuat data ditetapkan sebelum prediksi diuji dan tidak
disesuaikan agar prediksi menang.

### 4.6 Tampilan web dan label (W6)

Tampilan utamanya ada di `web/` (HTML, CSS, JavaScript tanpa pustaka luar). Satu-satunya
bagian server adalah login (bagian 4.9). Rancangannya berasal dari prototipe UI yang dibuat dengan GPT. Semua
angka hasil dibaca dari berkas yang diekspor `ekspor_web.py`. Pengecualiannya dua:
halaman Video Sendiri dan Kamera Langsung menjalankan YOLO di browser (bagian 4.8), dan Kendali Operator
menghitung percobaannya sendiri.

| Halaman | Isi | Label wajib |
|---|---|---|
| Login | Nama akun dan password, atau pilihan mode demo di komputer sendiri | "Autentikasi prototipe: dua akun dummy, tanpa pendaftaran dan database" |
| Dashboard | Simpang virtual varian B yang bergerak, ringkasan hasil | **SIMULASI** |
| Deteksi Klip | 15 detik pertama tiap klip: video asli, replay kotak YOLO yang sudah diproses, hitungan, S, tingkat | "Bukan ukuran akurasi", kredit video |
| Video Sendiri | Simpang Langsung: deteksi 2 sampai 4 video unggahan di browser dan lampu simulasinya (bagian 4.8); hanya untuk akun operator | **PERCOBAAN**, "Bukan ukuran akurasi", "Deteksi nyata; lampu simulasi; tingkat kepadatan perkiraan, belum andal" |
| Kamera Langsung | Simpang Langsung dengan webcam atau kamera HP, bisa digabung dengan video unggahan (bagian 4.8); hanya untuk akun operator | Sama dengan Video Sendiri |
| Kendali | Aturan varian B, pembanding A, contoh keputusan | **SIMULASI**, **ASUMSI** |
| Simulasi | Putar ulang satu jam simulasi, pilihan beban dan lampu | **SIMULASI**, **ASUMSI** |
| Prediksi | Hasil W5 | **DATA SINTETIS**, **DATA CONTOH** |
| Kendali Operator | Mode Otomatis/Manual, override, batas hijau, dan catatan tindakan; hanya untuk akun operator | **SIMULASI**, **PERCOBAAN** |

- **Dua bagian menu** (keputusan pemilik proyek, 17 Desember 2026). "Mode Simulasi", hasil
  penelitian: Dashboard, Kendali, Simulasi, Prediksi, Kendali Operator. "Mode Langsung",
  deteksi nyata: Deteksi Klip, Video Sendiri, Kamera Langsung. Akun `pengguna` hanya melihat
  Deteksi Klip di bagian ini (bagian 4.9). Tiap halaman
  diawali pita kuning "SIMULASI" atau biru "DETEKSI NYATA". Pita biru menyatakan bahwa
  yang nyata hanya deteksi dan hitungannya; lampu dan rekomendasinya tetap simulasi.
  Dashboard tetap halaman pembuka setelah login.
- **Evaluasi tidak tampil di web.** Keputusan pemilik proyek, 17 Desember 2026: hasil W1
  sampai W3 dan uji konsistensi disajikan di laporan dan slide. Angkanya tetap diekspor ke
  `hasil/evaluasi/ringkasan.json`. Halaman Deteksi Klip dan jendela Tentang menyebut bahwa
  hasil evaluasi lengkap ada di laporan proyek.
- **Tingkat kepadatan** di halaman Deteksi Klip, Video Sendiri, dan Kamera Langsung selalu
  disertai kalimat "Tingkat kepadatan ini belum andal; lihat laporan proyek."
- **Jendela "Tentang"** dibuka dari bilah samping. Isinya kredit video (channel, tautan,
  izin), tautan kode sumber dan lisensi, serta batasan singkat: prototipe, bukan pengendali lampu sungguhan, klip bukan
  rekaman Indonesia, hasilnya simulasi atau data sintetis.
- **Ekspor dijaga.** Jejak simulasi disusun ulang detik demi detik, dan ekspor
  berhenti kalau rata-rata tunggunya berbeda dari hasil W4.
- **Beban** yang bisa dipilih hanya f = 0,15, 0,20, dan 0,25, karena ketiganya sudah
  dijalankan di W4.
- **C dan ambang** di halaman Deteksi Klip adalah C per ROI dan 0,2/0,4, sama dengan
  evaluasi.
- **Tema:** ruang kendali lalu lintas, latar gelap. Kuning dan merah hanya untuk lampu, bagian Mode Simulasi,
  tingkat kepadatan, dan peringatan. Angka penting dibuat besar untuk proyektor.
- **Animasi simpang:** tiap kendaraan tiba dan lepas menurut jejak simulasi, dan hanya
  lepas saat hijau (dijaga tes). Letak, jarak, dan arah lurusnya hanya ilustrasi, karena
  simulasinya tidak mencatat itu; halaman Dashboard menyatakannya. Di ponsel gambarnya
  mengikuti lebar layar.
- **Grafik kecil di kartu** hanya dipasang kalau deret datanya memang ada, dan selalu
  diberi keterangan. Angka kartu menghitung naik satu kali saat pertama terlihat.
- **Gerak dikurangi:** animasi dan putar otomatis mati kalau pengguna memilih "reduce
  motion" di perangkatnya. Tombol Putar tetap bisa dipakai.
- **Keterbacaan:** teks minimal 14 px dan kontras minimal 4,5:1. Font disimpan di
  `web/fonts/`. Internet hanya dibutuhkan untuk video YouTube di halaman Deteksi Klip.
- **`app.py`** (Streamlit) tetap ada sebagai alat deteksi langsung cadangan, hanya
  untuk klip k01 sampai k04. Gambar A/B/C dikeluarkan karena bukan milik sendiri.

**Video.** 15 detik pertama tiap klip, supaya potongannya tidak dipilih berdasarkan hasil.
Keputusan pemilik proyek, 17 Desember 2026:

- **k01 sampai k03** diputar dengan pemutar YouTube dan tidak disimpan di situs, karena bukti
  izinnya belum ada. **k04** disimpan di `web/media/` karena berlisensi Creative Commons
  Attribution: 854 piksel, 15 fps, H.264 dengan CRF 23, tanpa suara, 2,3 MB (batas 5 MB).
- **Kotak YOLO digambar di kanvas terpisah** di samping atau di bawah pemutar, mengikuti waktu
  video (IFrame Player API). Aturan YouTube melarang apa pun yang menutupi atau mengubah
  pemutarnya. Jumlah kotaknya sama dengan hitungannya (dijaga tes).
- **Hanya satu pemutar** di halaman, putar otomatis tanpa suara, detik 0 sampai 15, dan Referer
  dikirim.
- **Kalau YouTube tidak bisa dipakai** (dibuka sebagai berkas, tanpa internet, diblokir, atau
  dimatikan pemiliknya), halaman memutar replay kotaknya saja dan menyebut alasannya.
- Watermark asli dibiarkan, kredit dan tautan ada di halaman Deteksi Klip dan jendela Tentang,
  dan klip penuh tidak masuk git. Video tidak diburamkan; alasannya, dan cara mengubah tampilan
  satu klip, ada di [sumber data](sumber_data/README.md).

**Deploy.** `web/` di-deploy ke Vercel (paket Hobby) dari repo publik, dengan root directory
`web/` dan tanpa langkah build. Repo harus publik karena model YOLO11n di `web/` berlisensi
AGPL-3.0. Semua path relatif, sehingga situs yang sama juga berjalan lewat
`python -m http.server`, dalam mode demo.

### 4.7 Fitur Sebaiknya dan Kalau sempat

- **Login dan peran (S1):** bagian 4.9. Menggantikan tombol "Pilih peran (simulasi)".
- **Peta (S2):** dilewati.
- **Mode manual di browser (S3, S4):** aturan controller disalin ke JavaScript.
  Ini pengecualian dari aturan "logika tidak ditulis ulang", hanya untuk mode manual,
  dan dijaga tes yang membandingkannya dengan versi Python. Hasilnya berlabel
  "PERCOBAAN, bukan hasil W4" dan dibandingkan dengan varian B otomatis (15 sampai
  60 detik) pada waktu simulasi yang sama.
- **Mode (S3):** di mode Otomatis, fase mengikuti rekomendasi sistem. Di mode
  Manual, operator memilih lengan dan durasi, dan rekomendasi tetap tampil.
  Deteksinya memakai AI, tetapi pemilihan lengan dan durasi memakai aturan;
  halaman menjelaskan perbedaan ini.
- **Batas hijau (S3):** dapat diatur antara 10 dan 120 detik, dengan bawaan 15
  dan 60. Rentang ini **kebijakan prototipe, bukan standar**.
- **Override (S4):** satu lengan didahulukan selama satu fase, lalu kembali
  otomatis. Kuning, semua merah, dan batas hijau tetap berlaku.
- **Catatan tindakan (S7):** pergantian mode, beban, dan batas hijau, override, fase
  manual, dan pengulangan simulasi dicatat di browser (maksimal 500 baris) dan bisa
  diunduh sebagai CSV. Fase otomatis tidak dicatat karena bukan tindakan operator.
- **Saran berangkat (K1):** membandingkan kepadatan sintetis di satu titik saja,
  tanpa menghitung rute atau lama perjalanan.

### 4.8 Video Sendiri dan Kamera Langsung

Deteksi nyata pada video atau kamera pengguna, seluruhnya di browser, dengan tampilan "Simpang
Langsung": video diputar sambil dideteksi, hitungannya menjadi kedatangan, dan antrean serta lampunya
simulasi. Keputusan pemilik proyek, 17 Desember 2026.

| Hal | Ketentuan |
|---|---|
| Masukan | 2 sampai 4 lengan. Video Sendiri: satu video per lengan, paling lama 60 detik pertama. Kamera Langsung: satu kamera per lengan, atau video. Deteksi 1 sampai 3 frame per detik |
| ROI | Diklik pada frame pertama, disimpan sebagai pecahan 0..1 |
| Isian | Jumlah lajur, dan "berapa mobil yang muat di ROI saat penuh" (C); nilai awal C = lajur × 5, **SEMENTARA**; T, lama melintasi ROI, nilai awal 7 detik (rata-rata k01 sampai k04), **SEMENTARA** |
| Model | YOLO11n dalam ONNX, ONNX Runtime Web di CPU; 960 piksel, atau 640 sebagai "mode cepat" |
| Keluaran | Video berdampingan dengan kotak YOLO; jumlah per kelas, S, dan tingkat di sampingnya; antrean simulasi (angka, batang, grafik 2 menit); animasi simpang dengan hitung mundur; catatan keputusan |
| Kecepatan | 1x, 2x, 4x; video berulang, dan waktu simulasi mengikuti waktu video. Dengan kamera selalu 1x |
| Label | "Deteksi nyata; lampu simulasi; tingkat kepadatan perkiraan, belum andal" dan "Kedatangan dari deteksi nyata; antrean dan lampu simulasi" |
| Privasi | Video, gambar kamera, dan frame tidak dikirim, direkam, atau disimpan; halaman menyatakannya |

- **Antrean simulasi** memakai model W4, langkah 1 detik: kedatangan = hitungan terbaru di
  ROI / T, dan saat hijau berkurang paling banyak μ × lajur. Tes membandingkannya dengan
  `run_queue()`.
- **Faktor kedatangan f** (keputusan pemilik proyek, 17 Desember 2026). Bawaannya "Otomatis
  (aturan W4)": f = 0,9 × batas lengan terpadat pada lampu tetap 30 detik, paling besar 1,
  dihitung dari rata-rata isi ROI di video yang sedang dipakai. Halaman menampilkan nilai f,
  alasannya, dan label "kedatangan diskalakan agar simpang virtual tidak kelebihan beban;
  lihat laporan". Pilihan lain: 100%, atau isian sendiri 0,01 sampai 1. Pada 100%, klip k01
  sampai k04 melebihi dua kali kemampuan satu lampu bergantian, sehingga antreannya terus
  memanjang; halaman memperingatkannya. Nilai f tetap ASUMSI.
- **Pemeriksaan aturan f.** Dengan data W4 (satu jam, T terukur) aturannya memberi 0,2036,
  sama dengan 0,20 di W4, dan dijaga tes. Di halaman nilainya bergantung pada bagian video
  yang diulang dan T:

  | Bagian k01 sampai k04 yang diulang | T terukur | T bawaan 7 detik |
  |---|---|---|
  | 60 detik (bawaan) | 0,19 | 0,17 |
  | 30 detik | 0,27 | 0,24 |
  | 15 detik | 0,26 | 0,24 |

  Selama putaran pertama nilainya masih sementara dan halaman mengatakannya. Dengan kamera,
  rata-ratanya dihitung sejak mulai, jadi nilainya terus bergerak.
- **Dua skor S.** S di samping video dari hitungan ROI. S antrean = antrean berbobot / C,
  dan hanya S antrean yang dipakai lampu.
- **Lampu** memakai `pilihFase()` yang sama dengan Kendali Operator: μ = 0,5 per lajur
  (ASUMSI), hijau 15 sampai 60 detik, kuning 3, semua merah 2, batas tunggu 90 detik.
  Keputusan hanya diambil di akhir fase, dari antrean simulasi saat itu; hijau yang sedang
  berjalan tidak dipotong. Waktu tunggu dihitung dari lampu simulasinya. Tidak ada perataan.
- **Yang dihitung** semua kendaraan di ROI, dipakai untuk memperkirakan kedatangan. Video tidak
  bereaksi pada lampu, jadi halaman tidak menampilkan klaim penghematan dan menyatakannya.
- **Kendaraan di gambar simpang** sebanyak antrean simulasi dan hanya lepas saat hijau,
  sama dengan Dashboard. Letak dan geraknya ilustrasi.
- **Cara deteksi.** Deteksi berjalan selagi video diputar. Lajunya naik ke 2 atau 3 frame per
  detik selama memakai paling banyak 75% waktu putar, dan turun satu tingkat kalau 3 dari 12
  frame terakhir terlewat. Kalau 1 frame per detik pun tidak sempat, sisa frame diproses dulu
  lalu diputar tersinkron, dengan pesan. Kotak memudar sampai deteksi berikutnya, karena bisa
  tertinggal dari kendaraan yang cepat.
- **Satu penjalan untuk dua halaman.** `web/js/langsung.js` hanya mengenal "sumber" gambar.
  Kamera adalah sumber tanpa panjang: tidak diulang, tanpa pilihan kecepatan, dan frame yang
  tidak terkejar dilewati dengan pesan. Kalau digabung dengan video di perangkat lambat,
  videonya diproses dulu supaya waktu deteksinya cukup untuk kamera.
- **Kamera.** Satu kamera hanya untuk satu lengan. ROI ditandai pada gambar pertama. Kamera
  menyala hanya setelah pengguna menekan tombolnya, dan dimatikan saat pindah halaman.
  Browser hanya mengizinkannya lewat HTTPS atau localhost.
- **Kesamaan dengan Python** diuji `banding_web.py` pada 240 frame; hasilnya di
  laporan (hanya di repo arsip). Ini bukan ukuran akurasi.
- **Beberapa utas CPU** didapat lewat `web/sw.js`, dengan cadangan 1 utas. WebGPU ditunda.
- **CCTV publik** tidak didukung: browser umumnya dilarang membaca siaran dari situs lain,
  perlu server perantara, dan izinnya belum pasti. Alasannya ditulis di halaman.
- **Belum dikerjakan:** mencoba kamera sungguhan, termasuk kamera HP lewat HTTPS, dan saran batas lama video dari
  pengukuran di komputer tanpa GPU (tahap 4d).

### 4.9 Login (S1)

**Autentikasi prototipe: dua akun dummy, tanpa pendaftaran dan database.** Cara memasangnya
ada di [langkah login](langkah_login.md).

- **Password** tidak ada di repo. Yang disimpan adalah hash scrypt (N = 32768, r = 8, p = 3)
  di Environment Variables Vercel, dibuat pemilik proyek dengan `buat_hash.py`.
- **API:** `/api/login` memeriksa password dan memberi cookie sesi, `/api/logout` menghapusnya,
  dan `/api/me` mengembalikan akun dan perannya. Login dan logout hanya diterima dari halaman
  situs ini sendiri.
- **Cookie sesi** bertanda HttpOnly, Secure, dan SameSite=Lax, ditandatangani HMAC-SHA256 dengan
  secret dari Environment Variables, dan berlaku 8 jam.
- **Pembatasan akses** ada di `web/middleware.js`, yang berjalan sebelum setiap berkas dikirim.
  Daftarnya berisi yang terbuka, jadi berkas baru tertutup dengan sendirinya.
- **Halaman khusus operator:** Kendali Operator, Video Sendiri, dan Kamera Langsung. Untuk akun
  `pengguna`, server menjawab 403 pada `js/operator.js`, skrip kedua halaman deteksi
  (`sendiri.js`, `kamera.js`, `langsung.js`, `langsung_inti.js`, `mesin.js`, `deteksi_inti.js`,
  `deteksi_kerja.js`), `sw.js`, model di `model/`, dan pustaka ONNX Runtime di `pustaka/`.
  Halaman memuat skrip itu hanya setelah tahu yang masuk adalah operator. Menunya tidak
  tampil untuk akun `pengguna`, dan alamat `#operator`, `#sendiri`, atau `#kamera` menampilkan
  "Hanya untuk akun operator". Deteksi Klip tidak memakai berkas itu, karena kotaknya sudah
  dihitung sebelumnya.
- **Batas percobaan:** 5 kali gagal per alamat IP dalam 10 menit. Hitungannya di memori server,
  jadi bisa berbeda antar-instance; aturan Firewall Vercel menjadi batas kedua.
- **Kalau pengaturannya kosong atau salah,** semua orang ditolak.
- **Mode demo** hanya aktif kalau halaman dibuka sebagai berkas atau di `localhost` tanpa server
  login. Labelnya "MODE DEMO, tanpa server: bukan login".

| Terlindungi | Tetap publik |
|---|---|
| Akses ke situs yang di-deploy | Kode dan data di repo GitHub, termasuk `operator.js` |
| Kendali Operator, Video Sendiri, dan Kamera Langsung di situs itu | Isi halaman itu kalau repo dijalankan sendiri |
| Password dan secret | Nama kedua akun |

Batasnya: logout hanya menghapus cookie di browser itu, sehingga salinan cookie tetap berlaku
sampai 8 jam. Tidak ada aksi operator yang dikirim ke server, karena kendalinya simulasi di
browser masing-masing.

## 5. Struktur

### Modul baru di `src/`

| Modul | Isi | Fitur |
|---|---|---|
| `evaluation.py` | Baca anotasi, MAE, MAPE, confusion matrix, macro-F1, konsistensi diri | W1, W2 |
| `calibration.py` | Pembagian klip, C per ROI, pencarian ambang | W3 |
| `clip_data.py` | Simpan dan baca kotak deteksi, hitungan per ROI | W4 |
| `arrivals.py` | Laju datang per detik dari N dan T | W4 |
| `simulation.py` | Antrean, lampu adaptif, lampu tetap, pencarian durasi tetap terbaik, ringkasan tunggu | W4 |
| `synthetic.py` | Pembuat data sintetis dengan seed | W5 |
| `forecast.py` | Baca riwayat, prediksi, tebakan naif, pengujian | W5 |
| `advice.py` | Saran waktu berangkat | K1 |

Modul ini tidak bergantung pada Streamlit dan masing-masing punya tes. Modul
yang sudah ada dipakai tanpa mengubah perilakunya.

### Skrip baru di folder utama

| Skrip | Isi | Fitur |
|---|---|---|
| `evaluasi.py` | Perintah `deteksi`, `kalibrasi`, `uji`, dan `konsistensi`; laporan di `hasil/evaluasi/` | W1 sampai W3 |
| `siapkan_klip.py` | Jalankan YOLO sekali dan simpan hasilnya | W4 |
| `buat_sintetis.py` | Buat data multi-hari | W5 |
| `ekspor_web.py` | Perintah `data`, `video`, dan `model`; menulis `web/data/`, `web/media/`, dan `web/model/` | W6 |
| `banding_web.py` | Bandingkan hitungan browser dan Python; laporan di `hasil/web/` | W6 |

### Data dan konfigurasi

| Lokasi | Isi | Di git | Fitur |
|---|---|---|---|
| `data/klip/hitung_manual.csv` | Hitungan manual dan label rater (sudah ada) | ya | W1 sampai W3 |
| `data/klip/hitung_buta.csv` | Hitungan kendaraan k02 dan k03 tanpa melihat angka YOLO | ya | W1, W2 |
| `data/klip/kapasitas_roi.json` | C per ROI, asal, dan alasannya | ya | W2 sampai W4 |
| `data/klip/kalibrasi.json` | Ambang usulan dan status persetujuannya | ya | W2, W3 |
| `data/klip/waktu_lintas.csv` | Waktu lintas ROI per kendaraan | ya | W4 |
| `data/olahan/` | Kotak deteksi per klip | ya | W4 |
| `config/simpang_virtual.json` | Klip, ROI, jumlah lajur, dan T tiap lengan | ya | W4 |
| `data/sintetis/riwayat.csv` | Riwayat sintetis, dengan kolom `sumber` | ya | W5 |
| `data/klip/sumber.json` | Channel, tautan, dan izin tiap klip | ya | W6 |
| `docs/sumber_data/` | Bukti izin klip, diisi pemilik proyek | ya | W6 |
| `web/data/`, `web/media/` | Angka, kotak deteksi 15 detik, dan potongan video k04 untuk halaman web | ya | W6 |
| `web/model/`, `web/pustaka/` | YOLO11n ONNX dan ONNX Runtime Web | ya | W6 |
| `docs/pedoman_anotasi.md` | Pedoman menghitung dan melabeli | ya | W2 |

### Tampilan web

| Berkas | Isi |
|---|---|
| `web/index.html`, `web/style.css` | Kerangka kedelapan halaman, jendela Tentang, dan gayanya |
| `web/js/halaman.js` | Isi tiap halaman |
| `web/js/klip.js` | Pemutar YouTube, video situs, dan replay kotak di halaman Deteksi Klip |
| `web/js/simpang.js` | Animasi persimpangan dan pemutar waktu |
| `web/js/kendali.js` | Salinan aturan varian B dan antrean; dijaga `tests/test_kendali_js.py` |
| `web/js/operator.js` | Seluruh halaman Kendali Operator dan catatan tindakan; hanya dikirim ke akun operator, seperti berkas Video Sendiri dan Kamera Langsung di bawah |
| `web/login.html`, `web/js/login.js`, `web/js/sesi.js` | Halaman login, sesi yang sedang aktif, dan mode demo |
| `web/middleware.js`, `web/api/` | Login dan pembatasan akses di server; dijaga `tests/test_login.py` |
| `web/js/sendiri.js` | Halaman Video Sendiri dan Kamera Langsung: sumber, ROI, dan isian tiap lengan |
| `web/js/kamera.js` | Menyalakan dan mematikan kamera |
| `web/js/langsung.js`, `web/js/langsung_inti.js` | Mode Simpang Langsung; intinya dijaga `tests/test_langsung_js.py` |
| `web/js/mesin.js`, `web/js/deteksi_kerja.js` | Pengambil frame dan pekerja latar yang menjalankan model |
| `web/js/deteksi_inti.js` | Salinan letterbox, NMS, dan hitungan ROI; dijaga `tests/test_deteksi_js.py` |
| `web/sw.js` | Header isolasi untuk beberapa utas CPU |
| `web/js/grafik.js`, `web/js/util.js`, `web/js/utama.js` | Grafik, format angka, dan navigasi |
| `web/fonts/` | DM Sans dan Space Grotesk beserta lisensi OFL |

Paket tambahannya matplotlib untuk gambar laporan dan `imageio-ffmpeg` untuk
kompresi video.

## 6. Urutan pengerjaan

1. W1 dan W2: kode evaluasi, diuji dengan data palsu sambil label manual diisi.
2. W4: simpan hasil YOLO, simulasi, dan perbandingan lampu.
3. W5: data sintetis dan prediksi.
4. W3: tetapkan C per ROI, kalibrasi ambang setelah label lengkap, lalu uji.
   W4 dijalankan ulang dengan nilai yang disetujui.
5. W6: tampilan web.
6. Fitur Sebaiknya, lalu Kalau sempat.

## 7. Prasyarat dan risiko

| Hal | Dampak | Tindakan |
|---|---|---|
| Hanya satu rater | Hasil W2 bergantung pada penilaian satu orang | Sebutkan di laporan bersama konsistensi dirinya (bagian 4.2) |
| Hitungan manual berasal dari koreksi angka YOLO | Galat W1 tampak terlalu kecil | Hitung ulang k02 dan k03 secara buta; hitungan lama hanya catatan |
| Data sedikit: 54 frame kalibrasi (k01 33, k04 21) dan 43 frame uji (k02 21, k03 22) | Ambang dan hasil per kelas tidak stabil, terutama bus dan truk | Laporkan jumlah data dan selang kepercayaan |
| C ditaksir dari gambar, bukan diukur di lapangan | Perbandingan S antar-ROI bisa meleset | C tidak diubah setelah hasil terlihat |
| Skor k04 sering jenuh: 7 dari 11 frame contoh berstatus "tinggi" menurut hitungan YOLO | Durasi hijau sering maksimum | C per ROI menggantikan C = 10 setelah ambang disetujui |
| Lampu adaptif atau prediksi bisa kalah dari pembandingnya | Kesimpulan laporan berubah | Laporkan apa adanya |

Tiga pertanyaan ke dosen yang belum terjawab juga memengaruhi spesifikasi ini:

- **Akurasi 85%:** belum jelas ukuran mana di W1 atau W2 yang dimaksud.
- **Batas 50% GenAI:** cara menghitungnya akan ditanyakan ke dosen. Pemakaian AI
  dicatat di [catatan pengembangan](catatan_pengembangan.md), dan pekerjaan tidak
  ditunda.
- **Komponen AI:** kalau YOLO pretrained dan aturan dianggap belum cukup, K7
  atau fine-tuning perlu naik menjadi Wajib.

## 8. Keputusan

Kecuali disebutkan lain, angka di bawah adalah titik awal, bukan hasil pengukuran.

### Diisi dari data

| No | Hal | Isi | Keterangan |
|---|---|---|---|
| 2 | Jumlah lajur tiap lengan | k01 4, k02 4, k03 5, k04 3 | Dari `waktu_lintas.csv`. μ lengan = μ per lajur x jumlah lajur |
| 3 | Waktu lintas ROI (T) | Ada di `waktu_lintas.csv` | Diukur manual pada 10 atau 11 kendaraan per klip, lalu dipakai rata-ratanya. Kendaraan dipilih berantai: yang sedang masuk saat kendaraan sebelumnya keluar |
| 22 | Definisi rendah, sedang, tinggi bagi rater | Okupansi visual < 30%, 30 sampai 60%, > 60% | Ada di [pedoman anotasi](pedoman_anotasi.md). Tidak memakai rumus S |

### Simulasi (W4)

| No | Hal | Keputusan | Keterangan |
|---|---|---|---|
| 1 | Laju keluar μ | 0,5 kendaraan berbobot per detik per lajur | **ASUMSI** sampai diverifikasi. Bandingkan dengan arus jenuh di PKJI 2023 (perlu diverifikasi dari sumber asli) |
| 4 | Faktor permintaan f | 0,20 untuk semua lengan, dikunci sebelum simulasi | Nilainya ditulis di hasil. Beberapa nilai diuji di S6 |
| 5 | Pola kedatangan | Mengikuti klip tanpa pengacakan | Mudah diulang, tetapi tidak menunjukkan ketidakpastian |
| 6 | Lama simulasi | 1 jam, klip diulang dari awal kalau habis | Klip hanya 5 sampai 10,5 menit |
| 7 | Pembanding lampu adaptif | Utama: lampu tetap terbaik dari pencarian beberapa durasi. Tambahan: lampu tetap 30 detik | Rentang pencarian ada di bagian 4.4 |
| 8 | Jumlah dan isi lengan | 4 lengan; k04 memakai ROI `utama` | `kanan` searah dengan `utama` dan hampir selalu kosong |
| 9 | Bobot kelas | Tetap memakai bobot sekarang | Bandingkan dengan ekuivalensi kendaraan di PKJI 2023 (perlu diverifikasi dari sumber asli) |

### Evaluasi dan kalibrasi (W1 sampai W3)

| No | Hal | Keputusan | Keterangan |
|---|---|---|---|
| 18 | Pembagian klip | Kalibrasi: k04 dan k01. Uji: k02 dan k03 | Hasil dilaporkan per klip. ROI `kanan` di k04 tidak dilabeli dan diabaikan |
| 19 | Parameter yang dikalibrasi | C per ROI dari kapasitas yang terlihat (final); hanya ambang yang dikalibrasi dari label, dengan macro-F1 dan skor dari hitungan YOLO | Nilai dan alasannya ada di bagian 4.3 |
| 20 | Label acuan | `label_rater1`, satu rater | Keputusan awal (3 rater, median ordinal) tidak terlaksana |
| 21 | Konsistensi diri | Persentase sama, tabel silang, dan Cohen's kappa antara `label_rater1` dan `label_rater2` | Dihitung `python evaluasi.py konsistensi` |

### Data sintetis (W5, S2)

| No | Hal | Keputusan | Keterangan |
|---|---|---|---|
| 14 | Nama titik contoh | "Simpang Contoh 1..n" dengan label DATA CONTOH | Supaya tidak dikira kondisi simpang sungguhan |
| 15 | Jarak waktu data | 30 menit | |
| 16 | Panjang data dan seed | 8 minggu, seed 42 | Cukup untuk rata-rata 4 minggu dan pengujian 14 hari |
| 17 | Arti "besok" | Hari setelah tanggal terakhir di data | Tanggalnya selalu ditulis |

### Fitur Sebaiknya (S1, S3, S4)

| No | Hal | Keputusan | Keterangan |
|---|---|---|---|
| 10 | Login | Dua akun dummy, diperiksa di server; seluruh situs di balik login | Diputuskan pemilik proyek 17 Desember 2026, menggantikan pilihan peran tanpa password |
| 10a | Lama sesi dan batas percobaan | 8 jam; 5 kali gagal per 10 menit per IP | Diputuskan pemilik proyek 18 Desember 2026 |
| 10b | Video Sendiri dan Kamera Langsung | Hanya untuk akun operator, diperiksa di server; akun pengguna hanya Mode Simulasi dan Deteksi Klip | Diputuskan pemilik proyek 18 Desember 2026 |
| 11 | Lama override sementara | Satu fase, lalu kembali otomatis | |
| 12 | Rentang batas hijau | 10 sampai 120 detik, bawaan tetap 15 dan 60 | Kebijakan prototipe, bukan standar |
| 13 | Jalannya simulasi di halaman kendali | Maju satu fase setiap kali tombol ditekan | |

## 9. Perbedaan dari angka proposal

**Status: belum dikonfirmasi.** Prototipe UI menyebut angka di bawah berasal dari
proposal proyek. Pemilik proyek belum menyatakan apakah proposal itu sudah dikumpulkan.
Kalau sudah, tabel ini juga perlu masuk laporan akhir. Kalau belum, bagian ini dihapus.

| Hal | Di proposal | Sekarang | Alasan |
|---|---|---|---|
| Lama hijau | 18 / 35 / 55 detik menurut jumlah kendaraan | Varian B: antrean berbobot / laju keluar, 15 sampai 60 detik | Durasinya mengikuti waktu untuk mengosongkan antrean dan jumlah lajur. Varian B ditetapkan sebelum simulasi dan lebih singkat tunggunya daripada varian A. Aturan 18/35/55 sendiri tidak pernah diuji |
| Batas tunggu | 120 detik | 90 detik | Nilai awal controller, SEMENTARA. 120 detik tidak pernah diuji, jadi 90 tidak terbukti lebih baik |
| mAP@0.5 | Target 85% atau lebih | Tidak diukur, diganti MAE dan MAPE hitungan (1,44 kendaraan; 17,9%) | mAP memerlukan anotasi letak setiap kotak. Yang dianotasi hanya jumlah kendaraan, karena itu yang dipakai skor S |
| Akurasi kepadatan | Target 85% atau lebih | **Tidak tercapai: 41,9%** dari 43 frame | 23 dari 25 kesalahan terlalu tinggi. Labelnya juga belum stabil (konsistensi diri 11 dari 20). Penyebab pastinya belum diketahui |
