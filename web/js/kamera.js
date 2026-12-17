// Kamera di perangkat pengguna (webcam atau kamera HP) sebagai sumber gambar satu lengan.
// Gambarnya hanya dipakai di halaman ini: tidak direkam, tidak disimpan, tidak dikirim.
"use strict";

class SumberKamera { // isinya dijelaskan di awal langsung.js
  constructor(video) { Object.assign(this, { video, panjang: null }); }
  mulai() { this.video.play().catch(() => {}); } // dibatalkan kalau langsung dijeda lagi
  jeda() { this.video.pause(); }
  get macet() { return this.video.readyState < 3 || jalurKamera(this.video)?.muted !== false; }
  selaras() {} // kamera selalu "sekarang"
}

const jalurKamera = video => video.srcObject?.getVideoTracks()[0];
const idKamera = video => jalurKamera(video)?.getSettings().deviceId;

const GALAT_KAMERA = {
  NotAllowedError: "Izin kamera ditolak. Izinkan kamera untuk situs ini di pengaturan browser, lalu coba lagi",
  NotFoundError: "Tidak ada kamera di perangkat ini",
  OverconstrainedError: "Kamera yang dipilih tidak ditemukan lagi",
  NotReadableError: "Kamera tidak bisa dibuka, mungkin sedang dipakai aplikasi lain. Banyak HP juga hanya bisa membuka satu kamera pada satu waktu",
};
const KAMERA_PENUH = "Semua kamera di perangkat ini sudah dipakai lengan lain. Satu kamera hanya untuk satu lengan; pakai video untuk lengan ini";

async function daftarKamera() {
  if (!navigator.mediaDevices?.enumerateDevices) return [];
  return (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === "videoinput");
}

// Nyalakan kamera. id: kamera yang diminta, atau null supaya dipilihkan. terpakai(): id
// kamera yang sedang dipakai lengan lain. Hasilnya elemen <video> yang sudah menampilkan gambar.
async function bukaKamera(id, terpakai) {
  if (!isSecureContext) throw new Error("Browser hanya mengizinkan kamera lewat HTTPS atau localhost");
  if (!navigator.mediaDevices?.getUserMedia) throw new Error("Browser ini tidak mendukung kamera");
  if (!id && terpakai().length) { // izinnya sudah ada, jadi daftar kameranya bisa dibaca
    id = (await daftarKamera()).find(d => d.deviceId && !terpakai().includes(d.deviceId))?.deviceId;
    if (!id) throw new Error(KAMERA_PENUH);
  }
  const video = document.createElement("video");
  Object.assign(video, { muted: true, playsInline: true, autoplay: true });
  try {
    video.srcObject = await navigator.mediaDevices.getUserMedia({ audio: false,
      video: { width: { ideal: 1280 }, height: { ideal: 720 }, ...(id ? { deviceId: { exact: id } } : { facingMode: { ideal: "environment" } }) } });
    video.play().catch(() => {});
    if (video.readyState < 2) await tunggu(video, "loadeddata").catch(() => { throw new Error("Kameranya menyala tetapi tidak mengirim gambar"); });
    await new Promise(r => setTimeout(r, 500)); // gambar pertama webcam sering masih gelap
    if (terpakai().includes(idKamera(video))) throw new Error(KAMERA_PENUH);
    return video;
  } catch (e) {
    tutupKamera(video);
    throw GALAT_KAMERA[e.name] ? new Error(GALAT_KAMERA[e.name]) : e;
  }
}

function tutupKamera(video) {
  video.srcObject?.getTracks().forEach(j => j.stop());
  video.srcObject = null;
}
