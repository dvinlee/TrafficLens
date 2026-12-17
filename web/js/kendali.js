// Salinan aturan controller varian B dan antrean simulasi untuk mode operator.
//
// Sumbernya src/controller.py (next_phase, queue_green, update_waits) dan
// src/simulation.py (run_queue). Ini satu-satunya logika Python yang disalin, dan
// tests/test_kendali_js.py membandingkan hasilnya. Ubah Python-nya lebih dulu.
"use strict";

const KELAS = ["car", "motorcycle", "bus", "truck"];

const bebanDari = (antrean, bobot) => KELAS.reduce((n, k, i) => n + bobot[k] * antrean[i], 0);

function hijauB(beban, laju, min, maks) {
  return Math.min(Math.max(Math.floor(beban / laju + 0.5), min), maks);
}

// Lengan berikutnya menurut sistem. skor, tunggu, beban, laju: satu nilai per lengan.
function pilihFase({ skor, tunggu, beban, laju, min, maks, batasTunggu }) {
  // indeks pertama dengan kunci terbesar; kunci dibandingkan berurutan
  const terbaik = (calon, ...kunci) => calon.reduce((a, b) => {
    for (const k of kunci) if (k[a] !== k[b]) return k[b] > k[a] ? b : a;
    return a;
  });
  const semua = skor.map((_, i) => i), lewat = semua.filter(i => tunggu[i] >= batasTunggu);
  const [lengan, alasan] = lewat.length ? [terbaik(lewat, tunggu, skor), "batas_tunggu"]
    : skor.every(s => s === 0) ? [terbaik(semua, tunggu), "semua_nol"]
      : [terbaik(semua, skor, tunggu), "skor_tertinggi"];
  return { lengan, hijau: hijauB(beban[lengan], laju[lengan], min, maks), alasan };
}

// Satu detik antrean: kedatangan masuk, lalu lengan yang hijau berkurang paling banyak
// sebesar laju keluarnya. hijau: indeks lengan hijau, atau -1. Mengubah antrean.
function langkahAntrean(antrean, masuk, hijau, laju, bobot) {
  antrean.forEach((a, i) => KELAS.forEach((_, k) => { a[k] += masuk[i][k]; }));
  if (hijau < 0) return;
  const a = antrean[hijau], beban = bebanDari(a, bobot), keluar = Math.min(beban, laju[hijau]);
  if (beban > 0) KELAS.forEach((_, k) => { a[k] *= 1 - keluar / beban; });
}

// Satu percobaan selama satu jam simulasi.
// sim: data/simulasi.json; datang: data/kedatangan.json; f: beban lalu lintas.
class Percobaan {
  constructor(sim, datang, f) {
    const n = sim.lengan.length;
    Object.assign(this, {
      sim, datang, f, t: 0, min: sim.hijau_min, maks: sim.hijau_maks,
      antrean: sim.lengan.map(() => KELAS.map(() => 0)), tunggu: Array(n).fill(0),
      riwayat: [], fase: [], jumlahAntrean: 0, jumlahDatang: 0,
      laju: sim.lengan.map(l => sim.mu * l.lajur),
    });
  }
  get selesai() { return this.t >= this.sim.detik; }
  // Sama dengan ringkasan W4: jumlah antrean tiap detik / jumlah kedatangan.
  get rataTunggu() { return this.jumlahDatang ? this.jumlahAntrean / this.jumlahDatang : null; }
  get beban() { return this.antrean.map(a => bebanDari(a, this.sim.bobot)); }
  get skor() { return this.beban.map((b, i) => b / this.sim.lengan[i].C); }
  saran() {
    return pilihFase({ skor: this.skor, beban: this.beban, tunggu: this.tunggu, laju: this.laju,
      min: this.min, maks: this.maks, batasTunggu: this.sim.batas_tunggu });
  }
  hijauUntuk(lengan) { return hijauB(this.beban[lengan], this.laju[lengan], this.min, this.maks); }

  // Jalankan satu fase: hijau, kuning, lalu semua merah. Batas hijau selalu berlaku.
  jalankan(lengan, hijau, alasan) {
    if (this.selesai) throw new Error("Satu jam simulasi sudah selesai");
    if (!(lengan in this.antrean)) throw new Error(`Lengan ${lengan} tidak ada`);
    if (!Number.isInteger(hijau) || hijau < this.min || hijau > this.maks) {
      throw new Error(`Lama hijau harus bilangan bulat ${this.min} sampai ${this.maks} detik`);
    }
    const { kuning, semua_merah: merah, bobot, detik } = this.sim, lama = hijau + kuning + merah;
    this.fase.push({ lengan, mulai: this.t, hijau, alasan });
    const akhir = Math.min(detik, this.t + lama), mulai = this.t;
    for (; this.t < akhir; this.t++) {
      const masuk = this.datang.N[this.t].map((n, i) => n.map(v => v / this.datang.T[i] * this.f));
      this.jumlahDatang += masuk.flat().reduce((x, y) => x + y, 0);
      langkahAntrean(this.antrean, masuk, this.t - mulai < hijau ? lengan : -1, this.laju, bobot);
      const jumlah = this.antrean.map(a => a.reduce((x, y) => x + y, 0));
      this.jumlahAntrean += jumlah.reduce((x, y) => x + y, 0);
      this.riwayat.push({ antrean: jumlah, beban: this.beban, rata: this.rataTunggu });
    }
    this.tunggu = this.tunggu.map((w, i) => (i === lengan ? 0 : w + lama));
  }
}

if (typeof module !== "undefined") module.exports = { pilihFase, hijauB, Percobaan };
