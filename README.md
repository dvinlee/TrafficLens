# TrafficLens

Prototipe pemantau kepadatan lalu lintas. YOLO (yolo11n) mendeteksi kendaraan
pada gambar atau video, kendaraan di dalam area jalan (ROI) dihitung, lalu
hitungan itu diubah menjadi skor kepadatan. Controller berbasis aturan memilih
lengan dari skor tersebut dan merekomendasikan durasi lampu hijau.

> **Peringatan**
> - Ini **simulasi**, bukan pengendali lampu lalu lintas sungguhan.
> - Angka yang ditampilkan adalah keluaran program pada data uji, **bukan
>   ukuran akurasi**.
> - Semua parameter di kode masih **sementara dan belum dikalibrasi**.

## Tentang repo ini

Repo ini berisi versi terakhir proyek, tanpa riwayat pengembangan. Riwayat lengkapnya
ada di repo arsip yang privat dan **bisa dibuka untuk dosen** yang ingin memeriksa urutan
kerjanya. Kode commit yang disebut di dokumen dan laporan merujuk ke repo arsip itu.

Yang tidak ikut di sini: laporan di `hasil/`, klip mentah, dan gambar uji yang bukan milik
proyek. Beberapa perintah membutuhkannya, dan sebagian tes dilewati kalau berkas itu
tidak ada.

## Alur data

```
gambar/frame (BGR)
  -> deteksi       daftar kotak: kelas, confidence, x1, y1, x2, y2
  -> hitung ROI    jumlah mobil, motor, bus, truk di dalam tiap ROI
  -> skor          S = sum(bobot kelas * jumlah kelas) / kapasitas
  -> tingkat       rendah / sedang / tinggi
  -> controller    lengan terpilih + durasi hijau, kuning, semua merah + alasan
```

- Kendaraan dianggap di dalam ROI kalau titik tengah sisi bawah kotaknya
  berada di dalam atau tepat di tepi poligon.
- Skor S tidak dipotong di 1. S > 1 berarti hitungan melebihi kapasitas.
- Durasi hijau utama (varian B) adalah antrean berbobot dibagi laju keluar, yaitu
  0,5 kendaraan per detik per lajur (ASUMSI), dibatasi 15 sampai 60 detik. Rumus
  lama dari skor S (varian A) tetap ditampilkan sebagai pembanding.
- Klip tidak punya antrean, jadi `app.py` dan `jalankan_klip.py` menganggap semua
  kendaraan di dalam ROI sebagai antrean. Jumlah lajur diambil dari
  `waktu_lintas.csv`.
- Pada video, satu frame diproses tiap N frame dan skornya diringkas per ROI
  dengan median (nilai utama) dan rata-rata.

## Instalasi

1. Siapkan Python 3.12, lalu buat dan aktifkan venv:
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```
2. Pasang PyTorch sesuai komputer Anda (GPU NVIDIA atau CPU saja) lewat
   petunjuk resmi di pytorch.org. GPU dipakai otomatis kalau CUDA tersedia.
3. Pasang paket lain:
   ```powershell
   pip install -r requirements.txt
   ```
4. Siapkan berkas yang tidak ikut di git:
   - `yolo11n.pt` di folder utama. Ultralytics biasanya mengunduhnya otomatis
     saat pertama kali dipakai. Kalau gagal, unduh manual dari rilis
     ultralytics.
   - `data/klip/k01.mp4` sampai `k04.mp4` (klip penelitian).
   - `data/pilot/klip.mp4` (klip pilot; isinya sama dengan k04).
5. Periksa pemasangan:
   ```powershell
   python -m pytest tests
   ```

Dikembangkan di Windows 11 dengan Python 3.12, GPU NVIDIA RTX 3050 Laptop, dan
torch 2.15.0+cu134. Hanya tampilan di `web/` yang di-deploy
(Vercel, dengan login untuk dua akun dummy); program Python dijalankan lokal.

## Menjalankan

Aktifkan venv dulu, lalu jalankan semua perintah dari folder utama.

**Tampilan web.** Cukup Python dan browser, tanpa YOLO. Internet hanya dibutuhkan untuk
memutar video k01 sampai k03 dari YouTube; tanpa itu halamannya menampilkan replay kotaknya:

```powershell
python -m http.server 8000 --bind 127.0.0.1 --directory web
```

Di komputer sendiri tidak ada server login, jadi halamannya memakai mode demo tanpa password.

Lalu buka http://127.0.0.1:8000. `web/index.html` juga bisa dibuka langsung sebagai berkas,
tanpa deteksi di browser dan tanpa pemutar YouTube. Setelah hasil atau `data/klip/sumber.json` berubah,
perbarui isinya. Perintah kedua menjalankan YOLO dan membutuhkan klip asli:

```powershell
python ekspor_web.py data
python ekspor_web.py video
```

**Video Sendiri** (akun operator saja, seperti Kamera Langsung). Halaman ini menjalankan YOLO11n langsung di browser pada 2 sampai 4
video unggahan, lalu menampilkannya sebagai "Simpang Langsung": video berkotak YOLO
diputar berdampingan, hitungannya menjadi kedatangan untuk antrean simulasi (model yang
sama dengan simulasi simpang virtual), dan antrean itu menggerakkan lampu varian B. Videonya tidak
dikirim ke mana pun. Kedatangannya dikali faktor f, yang bawaannya dihitung otomatis dengan
aturan W4 supaya simpangnya tidak kelebihan beban.

**Kamera Langsung.** Simpang yang sama dengan webcam atau kamera HP sebagai sumber. Satu
kamera menjadi satu lengan, dan lengan lain boleh memakai video unggahan. Gambarnya tidak
direkam atau dikirim, dan kamera hanya bisa dipakai lewat HTTPS atau localhost.

Kesamaan hitungannya dengan Python
diperiksa dengan perintah berikut (membutuhkan Chrome dan klip asli, sekitar 7 menit):

```powershell
python banding_web.py
```

**Deteksi langsung pada klip (cadangan)**, lewat Streamlit:

```powershell
streamlit run app.py
```

**Satu klip lewat terminal.** Frame beranotasi disimpan ke `hasil/<klip>/`
(klip pilot ke `hasil/pilot/`):

```powershell
python jalankan_klip.py data/klip/k04.mp4 --every-n 30 --max-frames 20
```

Tambahkan `--simpan-mentah` untuk menyimpan juga frame tanpa kotak deteksi di
`hasil/<klip>_mentah/`.

**Membuat ROI untuk klip.** Klik titik-titik poligon pada frame pertama, lalu
tempel hasil cetaknya ke `data/klip/roi.json`:

```powershell
python pilih_roi.py data/klip/k01.mp4 --nama utara selatan
```

**Mengambil frame untuk hitung manual**, di contoh ini tiap 30 detik:

```powershell
python ambil_frame.py data/klip/k01.mp4 data/klip/k02.mp4 --setiap 30
```

Tiap frame disimpan ke `hasil/anotasi/<klip>/` dalam tiga versi: `_mentah`,
`_roi` (garis dan nama ROI), dan `_deteksi` (ROI dan kotak YOLO). Hitungan YOLO
per ROI ditulis ke kolom `yolo_*` di `data/klip/hitung_manual.csv`. Kolom
hitungan manual dan label rater diisi sendiri dan tidak pernah ditulis oleh
skrip ini. Kalau ROI klip belum diisi, hanya versi `_mentah` yang dibuat.

**Mengukur waktu lintas ROI** secara manual, tanpa YOLO. Tandai saat kendaraan
masuk (`m`) dan keluar (`k`) dari ROI, lalu pilih jenisnya (`1` sampai `4`).
Hasilnya ditambahkan ke `data/klip/waktu_lintas.csv`:

```powershell
python ukur_lintas.py data/klip/k01.mp4 --lajur 3
```

Jumlah lajur di atas hanya contoh. Daftar tombol lengkap tampil di jendela.

**Simulasi simpang virtual.** Langkah pertama menjalankan YOLO dan cukup sekali.
Langkah kedua membandingkan lampu adaptif dengan lampu tetap:

```powershell
python siapkan_klip.py
python simulasi.py jalankan
```

**Prediksi kepadatan pada DATA SINTETIS.** Datanya sudah ada di
`data/sintetis/riwayat.csv` dan dikunci. Perintah ini menguji prediksi untuk hari
berikutnya:

```powershell
python prediksi.py jalankan
```

`jalankan_klip.py` dan `ambil_frame.py` mengganti gambar lama di folder keluaran
klip yang sama.

## Struktur berkas

| Berkas | Isi |
|---|---|
| [web/](web/README.md) | Tampilan utama: login dan delapan halaman, termasuk deteksi video unggahan dan kamera di browser |
| [ekspor_web.py](ekspor_web.py) | Ekspor hasil, kotak deteksi, video k04, dan model ONNX ke `web/` |
| [buat_hash.py](buat_hash.py) | Buat hash password dan secret untuk [login di Vercel](docs/langkah_login.md) |
| [banding_web.py](banding_web.py) | Bandingkan hitungan deteksi browser dengan Python |
| [app.py](app.py) | Deteksi langsung pada klip (Streamlit, cadangan) |
| [jalankan_klip.py](jalankan_klip.py) | Proses satu klip lewat terminal |
| [ambil_frame.py](ambil_frame.py) | Ambil frame tiap N detik dan perbarui `hitung_manual.csv` |
| [pilih_roi.py](pilih_roi.py) | Buat ROI dengan klik pada frame pertama |
| [ukur_lintas.py](ukur_lintas.py) | Ukur waktu lintas ROI secara manual |
| [evaluasi.py](evaluasi.py) | Kalibrasi ambang dan evaluasi terhadap hitungan dan label manual |
| [siapkan_klip.py](siapkan_klip.py) | Jalankan YOLO sekali pada tiap klip dan simpan kotaknya |
| [simulasi.py](simulasi.py) | Simulasi simpang virtual: lampu adaptif dan lampu tetap |
| [buat_sintetis.py](buat_sintetis.py) | Buat data sintetis; tidak menimpa data yang sudah ada |
| [prediksi.py](prediksi.py) | Evaluasi prediksi pada data sintetis |
| [src/detector.py](src/detector.py) | Muat model dan deteksi kendaraan |
| [src/roi.py](src/roi.py) | Poligon ROI, uji titik di dalam ROI, konversi pecahan ke piksel |
| [src/roi_file.py](src/roi_file.py) | Baca dan periksa `roi.json` |
| [src/pipeline.py](src/pipeline.py) | Hitung kendaraan per ROI |
| [src/density.py](src/density.py) | Skor dan tingkat kepadatan |
| [src/controller.py](src/controller.py) | Pilih lengan hijau dan hitung durasinya |
| [src/clip_data.py](src/clip_data.py) | Simpan dan baca deteksi per klip |
| [src/arrivals.py](src/arrivals.py) | Laju kedatangan virtual dari hitungan klip |
| [src/simulation.py](src/simulation.py) | Antrean dan lampu pada simpang virtual |
| [src/synthetic.py](src/synthetic.py) | Pembuat data sintetis |
| [src/forecast.py](src/forecast.py) | Prediksi hari berikutnya dan ukurannya |
| [src/video.py](src/video.py) | Proses video dan ringkas skor per ROI |
| [src/visualize.py](src/visualize.py) | Gambar ROI dan kotak (hijau = di dalam, merah = di luar) |
| [tests/](tests/) | Tes otomatis |
| [eksperimen/](eksperimen/) | Skrip percobaan di luar pipeline, termasuk tracking ByteTrack |
| [docs/catatan_pengembangan.md](docs/catatan_pengembangan.md) | Aturan kerja, status, dan rencana pengembangan |

Skrip eksperimen dijalankan sebagai modul, misalnya
`python -m eksperimen.coba_tracking`.

### Data

| Lokasi | Isi | Di git |
|---|---|---|
| `data/klip/roi.json` | ROI tiap klip | ya |
| `data/klip/hitung_manual.csv` | Hitungan YOLO, hitungan manual, dan label rater per frame dan ROI | ya |
| `data/klip/hitung_buta.csv` | Hitungan manual k02 dan k03 tanpa melihat angka YOLO | ya |
| `data/klip/kapasitas_roi.json`, `data/klip/kalibrasi.json` | Kapasitas per ROI dan ambang untuk evaluasi | ya |
| `data/klip/waktu_lintas.csv` | Waktu lintas ROI per kendaraan, dibuat oleh `ukur_lintas.py` | ya |
| `data/klip/sumber.json` | Channel, tautan, dan izin tiap klip | ya |
| `data/klip/*.mp4`, `data/pilot/` | Klip asli | tidak |
| `web/data/`, `web/media/` | Angka, kotak deteksi 15 detik, dan potongan video k04 untuk halaman web | ya |
| `data/olahan/` | Deteksi YOLO per klip untuk simulasi | ya |
| `config/simpang_virtual.json` | Nilai simulasi simpang virtual, dikunci | ya |
| `config/data_sintetis.json`, `config/prediksi.json` | Resep data sintetis dan aturan evaluasinya, dikunci | ya |
| `data/sintetis/riwayat.csv` | **DATA SINTETIS** skor per 30 menit, 8 minggu | ya |

Format `roi.json` adalah `{"<nama berkas>": {"<nama ROI>": [[x, y], ...]}}`,
dengan koordinat pecahan 0..1 dan minimal 3 titik per ROI. Klip yang berisi `{}`
belum punya ROI.

## Lisensi

Kode berlisensi AGPL-3.0 ([LICENSE](LICENSE)), mengikuti YOLO11 dari Ultralytics. Video
klip, gambar uji, font, dan pustaka punya pemilik dan ketentuan sendiri; lihat
[LISENSI_PIHAK_KETIGA.md](LISENSI_PIHAK_KETIGA.md).

## Batasan

- **Parameter di kode belum dikalibrasi.** Bobot kelas, kapasitas, ambang
  kepadatan, dan durasi lampu adalah nilai awal, bukan hasil eksperimen.
- **Tingkat kepadatan belum andal.** Dengan kapasitas per ROI dan ambang hasil
  kalibrasi, tingkat dari sistem cocok dengan label rater pada 41,9% dari 43
  frame uji. Selalu menebak "sedang" cocok pada 58,1%. Label rater sendiri juga
  belum stabil: saat 20 frame dilabeli ulang oleh orang yang sama, 11 yang sama
  (55,0%, Cohen's kappa 0,21). Rinciannya ada di
  laporan evaluasi (hanya di repo arsip).
- **Klip pilot (k04) adalah ruas jalan, bukan persimpangan.** Kedua ROI-nya
  searah, sehingga hanya ROI `utama` yang masuk controller. Rekomendasi
  hijaunya hanya menunjukkan cara kerja perhitungan.
- **Prediksi hanya diuji pada DATA SINTETIS.** Pola harian dan jam puncaknya adalah
  ASUMSI, jadi hasilnya menunjukkan bahwa metode berjalan, bukan akurasi di dunia
  nyata. Rinciannya ada di laporan prediksi (hanya di repo arsip).
- **Lampu adaptif tidak selalu lebih baik.** Pada simulasi simpang virtual, varian
  B setara dengan lampu tetap terbaik pada beban normal, lebih baik pada beban
  tinggi, dan 28% lebih lama pada beban rendah. Lampu tetap terbaik di sana
  dioptimalkan dengan mengetahui kedatangan. Rinciannya ada di
  laporan simulasi (hanya di repo arsip).
- **Controller disederhanakan.** Hanya satu lengan yang hijau pada satu waktu.
  Batas tunggu 90 detik memicu prioritas, tetapi tidak menjamin waktu tunggu
  maksimum 90 detik.
- **Tingkat kepadatan di halaman Video Sendiri dan Kamera Langsung adalah perkiraan.** Kapasitasnya diisi
  pengguna dan ambangnya dari klip lain, jadi belum dikalibrasi untuk kamera itu. Video
  juga tidak bereaksi pada lampu simulasinya, jadi halaman itu tidak bisa menunjukkan
  lampu mana yang lebih baik.
- **Login hanya prototipe.** Ada dua akun dummy, tanpa pendaftaran dan database. Login
  membatasi akses ke situs, bukan ke kode dan data, karena keduanya publik di GitHub.
- **Hitungan bersifat sesaat per frame.** Kendaraan tidak dilacak antar-frame,
  jadi hasilnya bukan jumlah kendaraan unik atau arus.
- **Video yang rusak di tengah** hanya diproses sampai bagian yang rusak, tanpa
  pesan error.
