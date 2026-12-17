# Lisensi dan pengecualian

Kode TrafficLens berlisensi **AGPL-3.0** ([LICENSE](LICENSE)). Alasannya: proyek ini
memakai YOLO11 dari Ultralytics, yang berlisensi AGPL-3.0.

Bagian di bawah ini **bukan** milik proyek dan tidak ikut lisensi tersebut.

| Bagian | Pemilik | Ketentuan |
|---|---|---|
| Potongan video k04 di `web/media/` | Karol Majek | Creative Commons Attribution di YouTube. Yang dipakai 15 detik pertama, diperkecil dan diberi kotak deteksi; lihat [catatan sumber](docs/sumber_data/README.md) |
| Video k01, k02, k03 | NV4RE | Tidak ada di repo ini. Situsnya memutar video itu dengan pemutar YouTube; lihat [catatan sumber](docs/sumber_data/README.md) |
| Klip asli k01 sampai k04 | NV4RE dan Karol Majek | Tidak ada di repo ini |
| `web/model/yolo11n.onnx` | Ultralytics | AGPL-3.0. Hasil konversi `yolo11n.pt` dengan `python ekspor_web.py model` |
| `web/pustaka/` | Microsoft (ONNX Runtime Web 1.31.1) | MIT, teksnya di [web/pustaka/LICENSE](web/pustaka/LICENSE) |
| `web/fonts/` | DM Sans dan Space Grotesk | SIL Open Font License, teksnya di folder yang sama |
