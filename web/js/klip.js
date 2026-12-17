// Sumber waktu untuk halaman Deteksi Klip, dan replay kotak YOLO-nya.
//
// Tiap sumber punya: waktu() detik yang sedang diputar, jalan, atur(jalan), dan tutup().
//   SumberYoutube  pemutar YouTube resmi (IFrame Player API)
//   SumberSitus    potongan video di web/media/
//   SumberReplay   jam biasa, kalau videonya tidak bisa atau tidak boleh diputar
//
// Aturan YouTube: tidak ada yang boleh menutupi atau mengubah pemutarnya. Karena itu kotak
// digambar di kanvas terpisah, dan pesan ditulis di luar pemutar.
"use strict";

// Alasan pemutar tidak bisa dipakai, ditulis untuk pengguna.
class TanpaVideo extends Error {}

const GALAT_YOUTUBE = {
  2: "Alamat videonya ditolak YouTube",
  5: "Browser ini tidak bisa memutar videonya lewat YouTube",
  100: "Videonya sudah dihapus atau dijadikan privat oleh pemiliknya",
  101: "Pemilik video mematikan pemutarannya di situs lain, atau videonya sudah tidak ada",
  150: "Pemilik video mematikan pemutarannya di situs lain, atau videonya sudah tidak ada",
  153: "YouTube menolak karena browser tidak mengirim alamat situs ini (Referer)",
};
const TUNGGU_YOUTUBE = 10000; // milidetik

const idYoutube = tautan => /^https:\/\/youtu\.be\/([\w-]{11})$/.exec(tautan ?? "")?.[1];

let apiYoutube = null;
function muatApiYoutube() {
  return apiYoutube ??= new Promise((terima, tolak) => {
    const s = document.createElement("script");
    const gagal = () => { apiYoutube = null; s.remove(); tolak(new TanpaVideo("Pemutar YouTube tidak bisa dimuat. Mungkin tidak ada internet, atau YouTube diblokir di jaringan ini")); };
    const waktu = setTimeout(gagal, TUNGGU_YOUTUBE);
    window.onYouTubeIframeAPIReady = () => { clearTimeout(waktu); terima(window.YT); };
    s.onerror = () => { clearTimeout(waktu); gagal(); };
    s.src = "https://www.youtube.com/iframe_api";
    document.head.append(s);
  });
}

class SumberYoutube {
  // lama: detik yang dipakai, dari awal video. batal(): true kalau pengguna sudah memilih
  // klip lain selagi ini dibuka. gagal(galat): kalau pemutarnya gagal setelah siap.
  static async buka(wadah, { tautan, judul, lama, gagal, batal }) {
    if (location.protocol === "file:") throw new TanpaVideo("Halaman ini dibuka sebagai berkas (file://), dan YouTube tidak bisa diputar dari berkas");
    if (!navigator.onLine) throw new TanpaVideo("Tidak ada koneksi internet, jadi video YouTube tidak bisa diputar");
    const id = idYoutube(tautan), iframe = document.createElement("iframe");
    if (!id) throw new TanpaVideo("Tautan YouTube klip ini belum benar");
    // Halaman yang terisolasi (lihat sw.js) hanya boleh memuat iframe "credentialless".
    if (window.crossOriginIsolated && !("credentialless" in HTMLIFrameElement.prototype)) throw Object.assign(new TanpaVideo("Browser ini tidak bisa menampilkan YouTube selama mode beberapa utas CPU aktif"), { isolasi: true });
    const YT = await muatApiYoutube();
    if (batal()) throw new TanpaVideo("Dibatalkan");
    const isian = new URLSearchParams({ enablejsapi: 1, origin: location.origin, start: 0, end: lama, playsinline: 1, rel: 0 });
    Object.assign(iframe, { title: judul, allow: "autoplay; encrypted-media; fullscreen; picture-in-picture", referrerPolicy: "strict-origin-when-cross-origin" });
    if (window.crossOriginIsolated) iframe.credentialless = true;
    iframe.src = `https://www.youtube-nocookie.com/embed/${id}?${isian}`;
    wadah.replaceChildren(iframe);
    const sumber = new SumberYoutube();
    Object.assign(sumber, { lama, jalan: false, dibaca: 0, pada: 0 });
    await new Promise((terima, tolak) => {
      let siap = false;
      const waktu = setTimeout(() => tolak(new TanpaVideo("Pemutar YouTube tidak merespons. Mungkin diblokir oleh browser atau jaringan ini")), TUNGGU_YOUTUBE);
      sumber.pemutar = new YT.Player(iframe, { events: {
        onReady: () => { siap = true; clearTimeout(waktu); terima(); },
        onStateChange: e => {
          sumber.jalan = e.data === YT.PlayerState.PLAYING;
          // Hanya potongan awal yang punya data deteksi: di luar itu kembali ke detik 0.
          const t = sumber.pemutar.getCurrentTime(), memuat = e.data === YT.PlayerState.BUFFERING;
          if ((sumber.jalan && t >= lama - 0.1) || (memuat && t > lama + 0.5)) sumber.pemutar.seekTo(0, true);
        },
        onError: e => {
          clearTimeout(waktu);
          const galat = new TanpaVideo(GALAT_YOUTUBE[e.data] ?? `YouTube menolak memutar video ini (kode ${e.data})`);
          if (siap) gagal(galat); else tolak(galat);
        },
      } });
    });
    return sumber;
  }
  // YouTube hanya melaporkan waktunya beberapa kali per detik; sela-selanya diperkirakan.
  waktu() {
    const t = this.pemutar.getCurrentTime() || 0, kini = performance.now();
    if (t !== this.dibaca) Object.assign(this, { dibaca: t, pada: kini });
    const perkiraan = this.jalan ? t + Math.min(0.5, (kini - this.pada) / 1000) * this.pemutar.getPlaybackRate() : t;
    if (this.jalan && t >= this.lama) this.pemutar.pauseVideo(); // batas "end" hilang setelah pengguna menggeser
    return Math.min(this.lama, perkiraan);
  }
  atur(jalan) {
    if (!jalan) return this.pemutar.pauseVideo();
    this.pemutar.mute(); // browser hanya mengizinkan putar otomatis tanpa suara
    this.pemutar.playVideo();
  }
  tutup() { this.pemutar.destroy(); }
}

class SumberSitus {
  static async buka(wadah, { berkas, klip, batal }) {
    const video = document.createElement("video"), tidakAda = () => new TanpaVideo(`Video ${klip} tidak ditemukan. Buat dengan: python ekspor_web.py video`);
    Object.assign(video, { controls: true, muted: true, playsInline: true });
    const sumber = Object.assign(new SumberSitus(), { video });
    if (location.protocol === "file:") video.src = berkas;
    else {
      // Dimuat utuh lebih dulu: http.server bawaan Python tidak bisa melayani sebagian
      // berkas, sehingga video tidak bisa digeser kalau dibuka langsung.
      const r = await fetch(berkas).catch(() => null);
      if (!r?.ok) throw tidakAda();
      video.src = sumber.alamat = URL.createObjectURL(await r.blob());
    }
    await new Promise((terima, tolak) => { video.onloadeddata = terima; video.onerror = () => tolak(tidakAda()); });
    if (!batal()) wadah.replaceChildren(video);
    return sumber;
  }
  get jalan() { return !this.video.paused && !this.video.ended; }
  waktu() { return this.video.currentTime; }
  atur(jalan) { if (jalan) this.video.play().catch(() => {}); else this.video.pause(); } // putar otomatis boleh ditolak browser
  tutup() { this.video.pause(); if (this.alamat) URL.revokeObjectURL(this.alamat); }
}

class SumberReplay {
  constructor(lama) { Object.assign(this, { lama, jalan: false, letak: 0, pada: 0 }); }
  waktu() { return this.jalan ? (this.letak + (performance.now() - this.pada) / 1000) % this.lama : this.letak; }
  atur(jalan) { Object.assign(this, { letak: this.waktu(), pada: performance.now(), jalan }); }
  tutup() { this.jalan = false; }
}

// Kotak satu frame di atas latar polos, tanpa gambar video. d: satu klip dari data/deteksi.json.
function gambarReplay(kanvas, d, n) {
  const skala = Math.min(2, devicePixelRatio || 1), lebar = kanvas.clientWidth;
  if (!lebar) return;
  const L = Math.round(lebar * skala), T = Math.round(L * d.tinggi / d.lebar), x = L / d.lebar, px = v => v * skala;
  if (kanvas.width !== L || kanvas.height !== T) Object.assign(kanvas, { width: L, height: T });
  const g = kanvas.getContext("2d");
  g.fillStyle = "#10171c";
  g.fillRect(0, 0, L, T);
  g.beginPath();
  d.roi.forEach(([a, b], i) => g[i ? "lineTo" : "moveTo"](a * L, b * T));
  g.closePath();
  g.fillStyle = "rgb(255 220 0 / .08)"; g.fill();
  g.strokeStyle = "#ffdc00"; g.lineWidth = px(1.5); g.stroke();
  g.font = `600 ${px(14)}px "DM Sans", sans-serif`;
  g.textBaseline = "bottom";
  for (const [kelas, , x1, y1, x2, y2, dalam] of d.kotak[n]) {
    const warna = dalam ? "#00c800" : "#ff4d4d", nama = NAMA_KELAS[KELAS[kelas]];
    g.strokeStyle = g.fillStyle = warna;
    g.lineWidth = px(1.5);
    g.strokeRect(x1 * x, y1 * x, (x2 - x1) * x, (y2 - y1) * x);
    g.beginPath(); g.arc((x1 + x2) / 2 * x, y2 * x, px(2.5), 0, 7); g.fill(); // titik yang diuji terhadap ROI
    if ((x2 - x1) * x > g.measureText(nama).width + px(6)) g.fillText(nama, x1 * x + px(3), Math.max(px(18), y2 * x - px(4)));
  }
}
