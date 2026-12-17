// Perhitungan di sekitar model YOLO: menyiapkan gambar, membaca keluaran, dan
// menghitung kendaraan di ROI. Tidak menyentuh halaman, jadi bisa diuji dengan Node.
//
// Meniru jalur Python: detect() di src/detector.py (letterbox, cv2.resize, dan NMS
// milik ultralytics), count_in_roi() di src/pipeline.py, dan scale_roi() di src/roi.py.
// Ubah Python-nya lebih dulu; tests/test_deteksi_js.py membandingkan hasilnya.
"use strict";

const YAKIN_MIN = 0.35; // conf di detect()
const TUMPANG_MAKS = 0.5; // iou bawaan predict() ultralytics
const KELAS_COCO = { 2: "car", 3: "motorcycle", 5: "bus", 7: "truck" };
const LANGKAH_MODEL = 32; // sisi masukan model harus kelipatan 32
const ABU = 114 / 255;

// Pembulatan Python: tepat setengah dibulatkan ke bilangan genap.
function bulat(x) {
  const b = Math.floor(x), sisa = x - b;
  return sisa > 0.5 || (sisa === 0.5 && b % 2 !== 0) ? b + 1 : b;
}

// Ukuran dan letak gambar di dalam masukan model. sisi: 960 atau 640.
function ukuranMasukan(lebar, tinggi, sisi) {
  const skala = Math.min(sisi / tinggi, sisi / lebar);
  const l = bulat(lebar * skala), t = bulat(tinggi * skala);
  const sisaX = ((sisi - l) % LANGKAH_MODEL) / 2, sisaY = ((sisi - t) % LANGKAH_MODEL) / 2;
  return { l, t, kiri: bulat(sisaX - 0.1), atas: bulat(sisaY - 0.1), L: l + 2 * sisaX, T: t + 2 * sisaY };
}

// Bobot interpolasi satu sumbu dalam 1/2048, meniru cv2.resize INTER_LINEAR termasuk
// pembulatannya: kedua bobot dibulatkan sendiri-sendiri, dan tepi hanya dijepit mendatar.
function bobotSumbu(asal, tujuan, mendatar) {
  const a = new Int32Array(tujuan), b = new Int32Array(tujuan), v = new Int32Array(tujuan), w = new Int32Array(tujuan);
  const skala = 1 / (tujuan / asal), jepit = k => Math.min(Math.max(k, 0), asal - 1);
  for (let i = 0; i < tujuan; i++) {
    const s = Math.fround((i + 0.5) * skala - 0.5), k = Math.floor(s);
    const f = mendatar && (k < 0 || k >= asal - 1) ? 0 : Math.fround(s - k);
    a[i] = jepit(k); b[i] = jepit(k + 1);
    v[i] = bulat(Math.fround(1 - f) * 2048); w[i] = bulat(f * 2048);
  }
  return { a, b, v, w };
}

// Piksel RGBA menjadi masukan model (RGB 0..1, saluran terpisah, tepi abu-abu).
function siapkan(rgba, lebar, tinggi, sisi) {
  const u = ukuranMasukan(lebar, tinggi, sisi), n = u.L * u.T;
  const x = new Float32Array(3 * n).fill(ABU);
  const X = bobotSumbu(lebar, u.l, true), Y = bobotSumbu(tinggi, u.t, false);
  // Baris yang sudah diregangkan mendatar dipakai lagi oleh baris hasil berikutnya.
  let atas = new Int32Array(3 * u.l), bawah = new Int32Array(3 * u.l), nAtas = -1, nBawah = -1;
  const datar = (baris, y) => {
    const awal = y * lebar * 4;
    for (let i = 0, o = 0; i < u.l; i++, o += 3) {
      const p = awal + X.a[i] * 4, q = awal + X.b[i] * 4, v = X.v[i], w = X.w[i];
      baris[o] = rgba[p] * v + rgba[q] * w;
      baris[o + 1] = rgba[p + 1] * v + rgba[q + 1] * w;
      baris[o + 2] = rgba[p + 2] * v + rgba[q + 2] * w;
    }
  };
  for (let j = 0; j < u.t; j++) {
    if (Y.a[j] !== nAtas) {
      if (Y.a[j] === nBawah) { [atas, bawah] = [bawah, atas]; [nAtas, nBawah] = [nBawah, nAtas]; }
      else { datar(atas, Y.a[j]); nAtas = Y.a[j]; }
    }
    if (Y.b[j] !== nBawah) { datar(bawah, Y.b[j]); nBawah = Y.b[j]; }
    const v = Y.v[j], w = Y.w[j];
    for (let i = 0, o = 0, k = (j + u.atas) * u.L + u.kiri; i < u.l; i++, o += 3, k++) {
      for (let s = 0; s < 3; s++) {
        x[k + s * n] = ((((v * (atas[o + s] >> 4)) >> 16) + ((w * (bawah[o + s] >> 4)) >> 16) + 2) >> 2) / 255;
      }
    }
  }
  return { x, ...u, lebar, tinggi };
}

// Keluaran model [1, 84, N] menjadi kotak dalam piksel gambar asli, urut dari yang paling yakin.
function bacaKeluaran(o, N, p) {
  const K = o.length / N - 4, calon = [];
  for (let i = 0; i < N; i++) {
    let yakin = 0, kelas = -1; // kelas terbaik dicari dari semua kelas COCO dulu
    for (let k = 0; k < K; k++) { const v = o[(4 + k) * N + i]; if (v > yakin) { yakin = v; kelas = k; } }
    if (yakin <= YAKIN_MIN || !KELAS_COCO[kelas]) continue;
    const x = o[i], y = o[N + i], l = o[2 * N + i] / 2, t = o[3 * N + i] / 2;
    calon.push({ kelas: KELAS_COCO[kelas], yakin, b: [x - l, y - t, x + l, y + t].map(Math.fround) });
  }
  calon.sort((a, b) => b.yakin - a.yakin);
  const pakai = [];
  for (const c of calon) if (!pakai.some(d => d.kelas === c.kelas && tumpang(c.b, d.b) > TUMPANG_MAKS)) pakai.push(c);
  // Python menghitungnya dengan float32, dan skalanya dari ukuran yang sudah dibulatkan.
  const f = Math.fround, skalaX = p.l / p.lebar, skalaY = p.t / p.tinggi;
  const jepit = (v, tepi, skala, maks) => bulat(Math.min(Math.max(f(f(v - tepi) / f(skala)), 0), maks));
  return pakai.map(({ kelas, yakin, b }) => ({
    kelas, yakin,
    x1: jepit(b[0], p.kiri, skalaX, p.lebar), y1: jepit(b[1], p.atas, skalaY, p.tinggi),
    x2: jepit(b[2], p.kiri, skalaX, p.lebar), y2: jepit(b[3], p.atas, skalaY, p.tinggi),
  }));
}

function tumpang(a, b) {
  const l = Math.min(a[2], b[2]) - Math.max(a[0], b[0]), t = Math.min(a[3], b[3]) - Math.max(a[1], b[1]);
  if (l <= 0 || t <= 0) return 0;
  return l * t / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - l * t);
}

// --- ROI: titik pecahan 0..1 [[x, y], ...] ---
const roiPiksel = (roi, lebar, tinggi) =>
  roi.map(([x, y]) => [bulat(Math.fround(Math.fround(x) * (lebar - 1))), bulat(Math.fround(Math.fround(y) * (tinggi - 1)))]);

// Titik tepat di tepi dihitung di dalam, sama dengan is_inside_roi().
function diDalam([x, y], poligon) {
  let dalam = false;
  for (let i = 0, j = poligon.length - 1; i < poligon.length; j = i++) {
    const [ax, ay] = poligon[i], [bx, by] = poligon[j];
    const silang = (bx - ax) * (y - ay) - (by - ay) * (x - ax);
    if (silang === 0 && x >= Math.min(ax, bx) && x <= Math.max(ax, bx) && y >= Math.min(ay, by) && y <= Math.max(ay, by)) return true;
    if ((ay > y) !== (by > y) && x < (bx - ax) * (y - ay) / (by - ay) + ax) dalam = !dalam;
  }
  return dalam;
}

// Tandai kotak yang titik bawah-tengahnya di dalam ROI, lalu hitung per kelas.
function hitungRoi(kotak, poligon) {
  const jumlah = { car: 0, motorcycle: 0, bus: 0, truck: 0 };
  const hasil = kotak.map(k => {
    const dalam = diDalam([Math.floor((k.x1 + k.x2) / 2), k.y2], poligon);
    if (dalam) jumlah[k.kelas]++;
    return { ...k, dalam };
  });
  return { kotak: hasil, jumlah };
}

// Pesan kalau ROI tidak bisa dipakai, atau null.
function salahRoi(roi) {
  if (roi.length < 3) return "Klik minimal 3 titik untuk batas ROI.";
  const n = roi.length, arah = (a, b, c) => Math.sign((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]));
  for (let i = 0; i < n; i++) for (let j = i + 2; j < n; j++) {
    if (i === 0 && j === n - 1) continue; // dua sisi yang bersebelahan
    const [a, b, c, d] = [roi[i], roi[i + 1], roi[j], roi[(j + 1) % n]];
    if (arah(a, b, c) * arah(a, b, d) < 0 && arah(c, d, a) * arah(c, d, b) < 0) return "Garis ROI bersilangan. Klik titiknya berurutan mengelilingi jalan.";
  }
  const luas = Math.abs(roi.reduce((s, [x, y], i) => s + x * roi[(i + 1) % n][1] - y * roi[(i + 1) % n][0], 0)) / 2;
  return luas < 0.001 ? "ROI terlalu kecil." : null;
}

if (typeof module !== "undefined") {
  module.exports = { YAKIN_MIN, TUMPANG_MAKS, ukuranMasukan, siapkan, bacaKeluaran, roiPiksel, diDalam, hitungRoi, salahRoi };
}
