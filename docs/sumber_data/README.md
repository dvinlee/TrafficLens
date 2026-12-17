# Sumber klip

| Klip | Channel YouTube | Tautan video | Di situs | Dasar |
|---|---|---|---|---|
| k01 | NV4RE | https://youtu.be/zxKFAsQzmTY | pemutar YouTube | videonya tidak disimpan di situs |
| k02 | NV4RE | https://youtu.be/HbCRYokpqvs | pemutar YouTube | sama dengan k01 |
| k03 | NV4RE | https://youtu.be/NMiODkKuMM4 | pemutar YouTube | sama dengan k01 |
| k04 | Karol Majek | https://youtu.be/MNn9qKG2UFI | potongan 15 detik di `web/media/` | "Just download this video and use it!" di deskripsi video ([tangkapan layar](izin_karol_majek.png)), dan lisensi Creative Commons Attribution di halaman videonya |

Tautannya dicocokkan dengan klip pada 17 Desember 2026: channel, lama video, dan gambarnya
sama. Data yang dibaca program ada di [data/klip/sumber.json](../../data/klip/sumber.json).

**Mengapa NV4RE lewat YouTube.** Pemilik proyek mencatat izinnya "free to use", tetapi
buktinya belum ada. Saat diperiksa pada hari yang sama, deskripsi ketiga videonya dan profil
channel-nya kosong, dan ketiganya tidak ditandai Creative Commons. Jadi situs ini tidak
menyimpan videonya. Pemiliknya mengizinkan videonya diputar di situs lain, dan bisa
mematikannya kapan saja; halaman lalu beralih ke replay kotak.

## Mengubah cara satu klip ditampilkan

Di `data/klip/sumber.json`:

- `"putar": "youtube"`: diputar dengan pemutar YouTube. Videonya tidak boleh ada di git.
- `"putar": "situs"`: potongan 15 detiknya disimpan di `web/media/`. Butuh bukti izin.
- `"tampil": false`: videonya tidak ditampilkan sama sekali. Replay kotak, hitungan, dan
  grafiknya tetap ada.

Setelah itu jalankan `python ekspor_web.py data` dan `python ekspor_web.py video`. Kalau
klipnya tidak lagi `"situs"`, keluarkan videonya dari repo, misalnya
`git rm web/media/k04.mp4`, dan sesuaikan `.gitignore`. Tes gagal kalau langkah ini terlewat.

**Riwayat git tidak ikut bersih.** Video yang pernah di-commit tetap ada di commit lama.
Karena itu repo publik dibuat baru tanpa riwayat.

## Keputusan: video tidak diburamkan

Diputuskan pemilik proyek pada 17 Desember 2026.

**Yang dipertimbangkan.** Sebagian pelat nomor kendaraan dan wajah pengendara motor
bisa terlihat di klip. Situsnya akan publik. Repo publiknya baru, tanpa
riwayat, dan dibuat sebelum situs di-deploy.

**Keputusan.** Video ditampilkan tanpa diburamkan, dengan alasan:

- Video sumbernya sudah publik di YouTube dengan isi yang sama.
- Yang ditampilkan hanya 15 detik pertama tiap klip. Hanya potongan k04 yang disimpan di
  situs, diperkecil menjadi lebar 854 piksel.
- Channel pembuatnya dicantumkan di halaman Deteksi Klip dan jendela Tentang.

**Catatan.** Izin "free to use" berasal dari pembuat video, bukan dari orang yang terekam.
Kalau ada keberatan, ubah `tampil` klipnya menjadi `false` dan hapus potongannya dari
`web/media/`; halaman Deteksi Klip tetap berjalan dengan replay kotak. Salinannya masih ada di riwayat git.
