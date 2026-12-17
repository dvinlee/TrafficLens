// Penghubung halaman dengan pekerja deteksi, dan pengambil frame dari video.
"use strict";

class Mesin {
  constructor() {
    this.menunggu = new Map();
    this.nomor = 0;
    this.pekerja = new Worker("js/deteksi_kerja.js");
    this.pekerja.onmessage = ({ data }) => {
      const { terima, tolak } = this.menunggu.get(data.id);
      this.menunggu.delete(data.id);
      if (data.galat) tolak(new Error(data.galat)); else terima(data.hasil);
    };
    this.pekerja.onerror = e => {
      this.menunggu.forEach(({ tolak }) => tolak(new Error(e.message || "Pekerja deteksi berhenti")));
      this.menunggu.clear();
    };
  }
  minta(pesan, pindahkan = []) {
    return new Promise((terima, tolak) => {
      const id = ++this.nomor;
      this.menunggu.set(id, { terima, tolak });
      this.pekerja.postMessage({ id, ...pesan }, pindahkan);
    });
  }
  // Unduh dan siapkan model. Hasilnya {utas}.
  siap() { return this.minta({}); }
  // gambar: ImageData atau ImageBitmap. Hasilnya {kotak, ms}.
  deteksi(gambar, sisi) {
    if (!gambar.data) return this.minta({ bitmap: gambar, sisi }, [gambar]);
    return this.minta({ rgba: gambar.data.buffer, lebar: gambar.width, tinggi: gambar.height, sisi }, [gambar.data.buffer]);
  }
}

const tunggu = (sasaran, acara, batas = 15000) => new Promise((terima, tolak) => {
  const henti = new AbortController(), selesai = (f, nilai) => { henti.abort(); clearTimeout(waktu); f(nilai); };
  const waktu = setTimeout(() => selesai(tolak, new Error("Video terlalu lama merespons")), batas);
  sasaran.addEventListener(acara, () => selesai(terima), { signal: henti.signal });
  sasaran.addEventListener("error", () => selesai(tolak, new Error("Video tidak bisa dibaca browser")), { signal: henti.signal });
});

// Geser sedikit ke dalam detiknya, supaya tidak jatuh tepat di batas dua frame.
const GESER = 0.01;

// Pindahkan video ke detik t, lalu tunggu sampai gambarnya siap.
async function keDetik(video, t) {
  const datang = tunggu(video, "seeked");
  video.currentTime = t + GESER;
  await datang;
}

// Gambar video pada detik t ke kanvas, dengan ukuran aslinya.
async function ambilFrame(video, t, kanvas) {
  await keDetik(video, t);
  gambarKe(video, kanvas);
}
function gambarKe(video, kanvas) {
  if (kanvas.width !== video.videoWidth || kanvas.height !== video.videoHeight) {
    kanvas.width = video.videoWidth;
    kanvas.height = video.videoHeight;
  }
  kanvas.getContext("2d", { willReadFrequently: true }).drawImage(video, 0, 0);
}

// Gambar yang sedang tampil di video, juga selagi diputar. Pikselnya dibaca di pekerja
// supaya halaman tidak tersendat; browser lama membacanya di sini.
async function potret(video) {
  if (typeof OffscreenCanvas !== "undefined") {
    const b = await createImageBitmap(video);
    if (b.width === video.videoWidth && b.height === video.videoHeight) return b;
    b.close();
  }
  const kanvas = document.createElement("canvas");
  gambarKe(video, kanvas);
  return pikselDari(kanvas);
}
const pikselDari = kanvas => kanvas.getContext("2d", { willReadFrequently: true }).getImageData(0, 0, kanvas.width, kanvas.height);

async function bukaVideo(berkas) {
  const video = document.createElement("video");
  Object.assign(video, { muted: true, playsInline: true, preload: "auto", src: URL.createObjectURL(berkas) });
  try {
    await tunggu(video, "loadeddata");
    if (!video.videoWidth) throw new Error("Tidak ada gambar di berkas ini");
    if (!Number.isFinite(video.duration)) throw new Error("Lama video tidak terbaca");
    return video;
  } catch (e) {
    tutupVideo(video);
    throw e;
  }
}
function tutupVideo(video) {
  URL.revokeObjectURL(video.src);
  video.removeAttribute("src");
  video.load();
}
