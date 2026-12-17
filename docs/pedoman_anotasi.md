# Pedoman Anotasi TrafficLens

## A. Aturan menghitung kendaraan
1. Kendaraan dihitung jika titik tengah bawahnya berada di dalam garis ROI.
2. Kendaraan yang tertutup sebagian: Dihitung jika minimal 50% badannya terlihat, jenisnya bisa dikenali, dan estimasi titik tengah bawahnya di dalam ROI.
3. Kendaraan parkir / berhenti di bahu jalan: tetap dihitung selama titik tengah bawahnya masuk di dalam garis ROI.
4. Sepeda, becak, pejalan kaki: tidak dihitung (hanya kendaraan bermotor).
5. Pickup dan mobil boks masuk kelas: truk.
6. Minibus / van masuk kelas: mobil.
7. Kendaraan yang terlalu kecil atau buram untuk dikenali: tidak dihitung.

## B. Arti label kepadatan (dinilai hanya di dalam ROI)
- rendah: sebagian besar ROI kosong (perkiraan okupansi < 30%), jarak antar-kendaraan lebar.
- sedang: ROI cukup terisi (±30–60%), kendaraan beriringan tetapi masih ada celah jelas.
- tinggi: ROI hampir penuh (> 60%), kendaraan rapat/berhimpitan atau mengantre.
- Okupansi = perkiraan visual seberapa banyak permukaan jalan di dalam ROI tertutup kendaraan.
- Jika ragu di antara dua label, pilih yang paling mendekati; jangan dikosongkan.

## C. Cara mengisi
- Rater 2 dan 3 hanya melihat gambar _roi.jpg dan pedoman ini.
- Label diisi tanpa berdiskusi dengan rater lain.
- Tulis label persis: rendah / sedang / tinggi.