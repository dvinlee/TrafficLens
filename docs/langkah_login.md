# Memasang login di Vercel

Langkah untuk pemilik proyek, dikerjakan berurutan. Kode login sudah ada di `web/`, tetapi
baru berfungsi setelah tiga Environment Variables diisi. Selama kosong, semua orang ditolak.

Password, hash, dan secret jangan dimasukkan ke git, chat, atau screenshot. Password cukup
disimpan di pengelola password Anda.

## 1. Buat dua hash dan satu secret

Di PowerShell, dari folder proyek:

```powershell
cd "C:\Ngoding ampe gila\TrafficLens"
.\venv\Scripts\Activate.ps1
python buat_hash.py pengguna
python buat_hash.py operator
python buat_hash.py rahasia
```

- Dua perintah pertama meminta password dua kali, tanpa menampilkannya. Minimal 12 karakter,
  dan kedua akun harus berbeda.
- Tiap perintah mencetak satu baris `Key` dan satu baris `Value`. Biarkan jendelanya terbuka
  sampai langkah 2 selesai, lalu tutup.

## 2. Isi Environment Variables

Di https://vercel.com, buka proyek TrafficLens, lalu **Environment Variables** di bilah samping.
Tambahkan tiga variabel:

| Key | Value | Type | Environment |
|---|---|---|---|
| `AKUN_PENGGUNA_HASH` | dari `buat_hash.py pengguna` | Secret | Production saja |
| `AKUN_OPERATOR_HASH` | dari `buat_hash.py operator` | Secret | Production saja |
| `SESI_RAHASIA` | dari `buat_hash.py rahasia` | Secret | Production saja |

Value disalin utuh, tanpa spasi atau tanda kutip. Hash diawali `scrypt:`. Situs yang sekarang
belum berubah, karena nilainya baru dipakai oleh deploy berikutnya.

## 3. Buat aturan Firewall

Di proyek yang sama: **Firewall**, **Configure**, **+ New Rule**.

| Isian | Nilai |
|---|---|
| Name | `batas login` |
| If | Request Path, Equals, `/api/login` |
| Then | Rate Limit |
| Strategy | Fixed Window |
| Time Window | 10 menit (600 detik) |
| Request Limit | 20 |
| Key | IP |
| Action | Too Many Requests (429) |

Tekan **Save Rule**, lalu **Review Changes** dan **Publish**. Paket Hobby hanya mendapat satu
aturan Rate Limit, dan ini memakainya. Batas ini menghitung semua percobaan, termasuk yang
berhasil, jadi lebih longgar daripada batas 5 kali gagal di kode.

## 4. Tutup deploy lama

Deploy sebelum ada login punya alamat sendiri dan isinya tetap terbuka. Buka **Settings**,
**Deployment Protection**, lalu pastikan **Vercel Authentication** menyala dengan pilihan
**Standard Protection**. Proyek baru biasanya sudah begitu.

Pilihan ini menutup semua alamat deploy kecuali alamat utama. Jangan memilih "All
Deployments", karena alamat utamanya ikut tertutup dan dosen harus punya akun Vercel.

Untuk memeriksanya: buka **Deployments**, salin alamat deploy terlama, lalu buka di jendela
penyamaran. Yang muncul harus halaman login Vercel, bukan Dashboard TrafficLens.

## 5. Perbarui repo publik

Perintahnya ada di rencana repo publik (hanya di repo arsip).
Setelah push, Vercel men-deploy sendiri. Tunggu sampai statusnya **Ready**.

## 6. Daftar periksa setelah deploy

Pakai jendela penyamaran, dan alamat utama situsnya.

Tanpa login:

- [ ] Alamat utama membuka halaman login, dengan tulisan "Autentikasi prototipe: dua akun
      dummy, tanpa pendaftaran dan database".
- [ ] Tidak ada tulisan "MODE DEMO".
- [ ] `/js/operator.js`, `/data/simulasi.json`, `/model/yolo11n.onnx`, dan `/index.html` di
      belakang alamat utama tidak menampilkan isinya. Keempatnya kembali ke halaman login.

Sebagai `pengguna`:

- [ ] Login berhasil. Menu Mode Simulasi tidak memuat Kendali Operator, dan Mode Langsung
      hanya memuat Deteksi Klip.
- [ ] `/js/operator.js`, `/js/sendiri.js`, `/js/kamera.js`, `/model/yolo11n.onnx`, dan
      `/pustaka/ort-wasm-simd-threaded.wasm` menampilkan "Hanya untuk akun operator".
- [ ] Alamat `#sendiri` dan `#kamera` membuka Deteksi Klip dengan pesan "Hanya untuk akun
      operator"; `#operator` membuka Dashboard dengan pesan yang sama.
- [ ] Deteksi Klip memutar video k01 (YouTube) dan k04.
- [ ] Setelah Keluar, tombol Kembali tidak membuka halaman lama.

Sebagai `operator`:

- [ ] Kendali Operator ada di menu, dan "Jalankan fase" bekerja.
- [ ] Video Sendiri dan Kamera Langsung ada di menu. Video Sendiri memuat model deteksi, dan
      Kamera Langsung meminta izin kamera setelah "Pakai kamera" ditekan.
- [ ] Di alat pengembang (F12), Application, Cookies: `__Host-trafficlens` bertanda HttpOnly,
      Secure, dan SameSite Lax.

Batas percobaan, dikerjakan terakhir karena memblokir jaringan Anda selama 10 menit:

- [ ] Salah password 5 kali, lalu percobaan ke-6 ditolak dengan "Terlalu banyak percobaan".
      Kalau baru ditolak sedikit lebih lama, penyebabnya server Vercel sedang berjalan di
      lebih dari satu instance; aturan Firewall tetap membatasi di 20.

## Kalau ada masalah

| Gejala | Penyebab dan tindakan |
|---|---|
| "Login belum diatur di server" | Salah satu nilai kosong, terpotong, atau bukan di Production. Nama variabelnya ada di **Logs**. Perbaiki, lalu **Redeploy** |
| Situs terbuka tanpa login | `web/middleware.js` tidak ikut ter-deploy. Pastikan Root Directory `web`, dan lihat log build |
| Dosen diminta login Vercel | Deployment Protection berisi "All Deployments"; ganti ke Standard Protection. Atau yang dibuka alamat satu deploy, bukan alamat utama |
| Password lupa | Buat hash baru, ganti nilainya di Vercel, lalu **Redeploy** |
| Semua orang harus dikeluarkan | Ganti `SESI_RAHASIA`, lalu **Redeploy**. Lakukan juga setelah mengganti password, karena sesi lama berlaku sampai 8 jam |

Jangan memakai Instant Rollback ke deploy sebelum login: alamat utamanya akan terbuka lagi.
