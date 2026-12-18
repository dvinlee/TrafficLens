# Tampilan web TrafficLens

Halaman login, lalu delapan halaman dalam dua bagian menu dan jendela Tentang:

| Bagian | Halaman | Pita di atas halaman |
|---|---|---|
| **Mode Simulasi** (hasil penelitian) | Dashboard, Kendali, Simulasi, Prediksi, Kendali Operator (akun operator saja) | kuning, "SIMULASI" |
| **Mode Langsung** (deteksi nyata) | Deteksi Klip, Video Sendiri dan Kamera Langsung (keduanya akun operator saja) | biru, "DETEKSI NYATA" |

Di Mode Langsung yang nyata hanya deteksi dan hitungan kendaraannya. Deteksi Klip memutar
hasil YOLO yang sudah disimpan; Video Sendiri dan Kamera Langsung mendeteksi saat itu juga. Lampunya
**simulasi**; tidak ada lampu sungguhan yang dikendalikan. Hasil evaluasi tidak tampil di sini,
melainkan di laporan evaluasi (hanya di repo arsip). Rancangan awalnya prototipe UI yang dibuat dengan GPT.

## Menjalankan

Dari folder utama proyek:

```powershell
python -m http.server 8000 --bind 127.0.0.1 --directory web
```

Buka http://127.0.0.1:8000. Tanpa server login, halamannya memakai **mode demo**: pilihan
tampilan pengguna atau operator, tanpa password. `index.html` juga bisa dibuka langsung sebagai berkas: semua
halaman tampil, tetapi Video Sendiri dan Kamera Langsung tidak bisa mendeteksi, dan Deteksi
Klip memutar replay kotak sebagai ganti video YouTube.

## Deteksi Klip

Video k01 sampai k03 diputar dengan pemutar YouTube resmi dan tidak disimpan di situs ini;
k04 diputar dari `media/`. Kotak YOLO-nya digambar di kanvas terpisah (`js/klip.js`) dan
mengikuti waktu pemutarnya.

- **Aturan YouTube:** tidak ada yang digambar di atas pemutar, gayanya tidak diubah, ukurannya
  minimal 200 piksel, dan hanya ada satu pemutar di halaman. Referer selalu dikirim.
- **Potongan:** detik 0 sampai 15, sama dengan data deteksinya. Kalau pengguna menggeser ke
  luar itu, videonya kembali ke awal.
- **Tanpa YouTube:** replay kotak diputar sendiri dengan alasannya, kalau halaman dibuka
  sebagai berkas, tidak ada internet, YouTube diblokir, atau pemiliknya mematikan embed.
- **Halaman terisolasi:** setelah Video Sendiri dibuka, `sw.js` mengisolasi halaman, dan
  YouTube hanya bisa tampil di iframe `credentialless` (Chrome dan Edge). Di browser lain
  halaman menawarkan tautan `?youtube` untuk memuat ulang tanpa isolasi.

## Video Sendiri

Pengguna mengunggah 2 sampai 4 video, menandai ROI dengan klik, lalu mengisi jumlah
lajur dan kapasitas. Video lalu diputar berdampingan dan berulang (paling lama 60 detik
pertama) dengan kotak YOLO di atasnya. Hitungannya menjadi kedatangan untuk antrean dan lampu
simulasi. YOLO11n berjalan di browser itu sendiri, 1 sampai 3 frame per detik. Video dan frame tidak dikirim atau
disimpan.

- **Simpang Langsung:** `js/langsung.js` menjalankan video, deteksi, dan lampu;
  `js/langsung_inti.js` berisi antrean dan urutan fase, dan
  `tests/test_langsung_js.py` membandingkannya dengan `src/simulation.py`. Aturan memilih lengannya tetap `pilihFase()` di
  `js/kendali.js`. Keduanya tidak tahu asal gambarnya: video dan kamera sama-sama "sumber",
  bentuknya dijelaskan di awal `js/langsung.js`.
- **Faktor kedatangan f:** bawaannya otomatis dengan aturan W4, `bagianOtomatis()` di
  `js/langsung_inti.js`. Pilihan lain: 100% atau isian sendiri.
- **Laju deteksi** naik ke 2 atau 3 frame per detik kalau perangkat sempat, dan turun
  sendiri kalau tidak.
- **Perangkat lambat:** pada 1 frame per detik, kalau deteksi butuh lebih dari 90% waktu putar, atau 3 dari 12
  frame terakhir terlewat, halaman beralih ke "proses dulu lalu putar tersinkron" dan
  mengatakannya. Setelah semua frame dideteksi, putaran berikutnya memakai hasil yang sama.

- **Mesin:** model ONNX (`model/`) dijalankan ONNX Runtime Web (`pustaka/`) di CPU, pada
  pekerja latar. `js/deteksi_inti.js` adalah salinan jalur deteksi Python. Ubah
  Python-nya dulu, lalu jalankan `tests/test_deteksi_js.py` dan `python banding_web.py`.
  Hasil perbandingannya ada di laporan (hanya di repo arsip).
- **Kecepatan:** browser hanya mengizinkan beberapa utas CPU kalau halamannya
  terisolasi. `sw.js` menambah header isolasinya, jadi halaman memuat ulang sekali saat
  pertama dibuka. Kalau gagal, deteksi tetap jalan dengan 1 utas, lebih lambat.
- **Alamat:** `sw.js` hanya bekerja di HTTPS, `localhost`, atau `127.0.0.1`.
- **SEMENTARA:** nilai awal kapasitas adalah lajur × 5, dan T 7 detik. Laju keluar 0,5 per lajur dan
  ambang 0,2/0,4 sama dengan simulasi, dan belum dikalibrasi untuk kamera pengguna.

## Kamera Langsung

Halaman ini memakai penyiapan lengan (`js/sendiri.js`) dan penjalan simpang yang sama.
Bedanya, tiap lengan boleh memakai kamera (`js/kamera.js`).

- **Satu kamera = satu lengan**, minimal 2 lengan. Kalau hanya ada satu kamera, isi lengan
  lain dengan video.
- **ROI** ditandai pada gambar pertama. Tombol "Ambil gambar baru" mengganti gambarnya
  tanpa menghapus ROI. Kalau ukuran gambar berubah (misalnya HP diputar), ROI dihapus.
- **Perangkat lambat:** frame kamera yang tidak terkejar dilewati, dengan pesan. Video
  unggahan di lengan lain diproses dulu, supaya waktu deteksinya cukup untuk kamera.
- **Privasi:** gambar tidak direkam, disimpan, atau dikirim. Kamera dimatikan saat pengguna
  pindah halaman.
- **Alamat:** browser hanya mengizinkan kamera di HTTPS, `localhost`, atau `127.0.0.1`.
  Jadi HP belum bisa memakainya lewat alamat jaringan lokal seperti `http://192.168.x.x`.
- **CCTV publik tidak didukung.** Alasannya ditulis di halaman.

## Login dan Kendali Operator

Di Vercel, seluruh situs ada di balik login. **Autentikasi prototipe: dua akun dummy, tanpa
pendaftaran dan database.** Cara memasangnya ada di [langkah login](../docs/langkah_login.md).

| Akun | Peran | Yang bisa dibuka |
|---|---|---|
| `pengguna` | `user` | Mode Simulasi tanpa Kendali Operator, dan Deteksi Klip |
| `operator` | `admin` | Semua halaman: ditambah Kendali Operator, Video Sendiri, dan Kamera Langsung |

- **Pemeriksaannya di server.** `middleware.js` berjalan sebelum setiap berkas dikirim. Tanpa
  sesi, yang terbuka hanya berkas di daftar `TERBUKA` (`api/_inti.js`). Berkas di daftar
  `KHUSUS_ADMIN` dan folder `FOLDER_ADMIN` ditolak untuk akun `pengguna`: `js/operator.js`
  (seluruh halaman Kendali Operator), skrip Video Sendiri dan Kamera Langsung, `sw.js`,
  `model/`, dan `pustaka/`. `js/utama.js` baru memuat skrip itu setelah tahu yang masuk
  adalah operator, dan untuk akun `pengguna` menghapus menu serta bagian halamannya.
- **Yang terlindungi** adalah akses ke situsnya, password, dan secret. **Yang tetap publik**
  adalah kode dan data di repo GitHub, termasuk `js/operator.js`. Tidak ada aksi operator di
  server: kendalinya simulasi di browser masing-masing.
- **Mode demo** hanya ada di `file://`, `localhost`, dan `127.0.0.1` saat server login tidak
  ada. Di alamat lain, server yang gagal menghasilkan pesan galat, bukan mode demo.

Angka di Kendali Operator dihitung di browser sebagai percobaan, bukan hasil W4. Catatan
tindakannya hanya tersimpan di browser yang dipakai.

Aturan controller di `js/kendali.js` adalah salinan dari `src/controller.py` dan
`src/simulation.py`. Ubah Python-nya dulu, lalu jalankan `tests/test_kendali_js.py`
(membutuhkan Node.js).

## Memperbarui isi

Jangan mengubah `data/` atau `media/` dengan tangan. Dari folder utama:

```powershell
python ekspor_web.py data     # angka dari hasil/, tanpa YOLO; juga hasil/evaluasi/ringkasan.json
python ekspor_web.py video    # kotak 15 detik dan video k04, dengan YOLO dan klip asli
python ekspor_web.py model    # model ONNX; hanya kalau yolo11n.pt diganti
```

## Deploy ke Vercel

Vercel men-deploy dari [repo publik](https://github.com/dvinlee/TrafficLens), bukan dari repo
arsip. Halaman Video Sendiri memuat model berlisensi AGPL-3.0, jadi kode sumbernya harus bisa
dibuka pengunjung; tautannya ada di halaman login dan jendela Tentang.

Root directory `web`, framework "Other", tanpa perintah build dan tanpa pustaka tambahan.
Login membutuhkan tiga Environment Variables; selama kosong, semua orang ditolak. Semua path
relatif. Satu-satunya situs lain yang dihubungi adalah YouTube, dari halaman Deteksi Klip.

## Berkas

| Lokasi | Isi |
|---|---|
| `index.html`, `login.html`, `style.css` | Kerangka halaman, halaman login, dan gaya |
| `middleware.js`, `api/` | Login dan pembatasan akses, dijalankan Vercel; aturannya di `api/_inti.js` |
| `package.json`, `js/package.json` | Penanda jenis modul JavaScript, tanpa pustaka |
| `js/` | Navigasi, isi halaman, persimpangan, grafik, mode operator, dan deteksi di browser |
| `sw.js` | Menambah header isolasi untuk beberapa utas CPU; tidak menyimpan apa pun |
| `model/`, `pustaka/` | YOLO11n ONNX (AGPL-3.0) dan ONNX Runtime Web 1.31.1 (MIT) |
| `data/` | Angka hasil dan kotak deteksi dalam JSON, dengan salinan `.js` untuk halaman yang dibuka sebagai berkas |
| `media/` | Potongan video k04; kredit semua video ada di halaman Deteksi Klip dan jendela Tentang |
| `fonts/` | DM Sans dan Space Grotesk, lisensi OFL |
