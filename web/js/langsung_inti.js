// Inti mode Simpang Langsung: antrean dan lampu simulasi, detik demi detik. Tidak
// menyentuh halaman, jadi bisa diuji dengan Node (tests/test_langsung_js.py).
// Modelnya sama dengan W4, run_queue() di src/simulation.py. Bedanya, kedatangannya
// dari deteksi yang sedang berjalan.
"use strict";

class SimulasiLangsung {
  constructor(sim, banyak) {
    Object.assign(this, { sim, t: 0, fase: null, catatan: [], riwayat: [], tunggu: Array(banyak).fill(0),
      antrean: Array.from({ length: banyak }, () => KELAS.map(() => 0)), lengan: Array.from({ length: banyak }, arusKosong) });
  }
  get jumlah() { return this.antrean.map(a => a.reduce((x, y) => x + y, 0)); } // kendaraan
  get beban() { return this.antrean.map(a => bebanDari(a, this.sim.bobot)); } // kendaraan berbobot

  // Jalankan satu detik. isian, satu per lengan: {jumlah: hitungan terbaru di ROI, T: detik
  // untuk melintasi ROI, lajur, kapasitas}. f: bagian kedatangan yang dipakai (1 = semua).
  // Hasilnya true kalau detik ini dimulai dengan keputusan baru.
  detik(isian, f) {
    const { sim, t } = this, lama = this.fase && this.fase.hijau + sim.kuning + sim.semua_merah;
    const laju = isian.map(l => sim.mu * l.lajur), baru = !this.fase || t >= this.fase.mulai + lama;
    if (baru) { // hanya di akhir fase, jadi hijau yang berjalan tidak pernah dipotong
      if (this.fase) this.tunggu = this.tunggu.map((w, i) => (i === this.fase.lengan ? 0 : w + lama));
      const { beban } = this, skor = beban.map((b, i) => b / isian[i].kapasitas);
      const p = pilihFase({ skor, beban, laju, tunggu: this.tunggu, min: sim.hijau_min, maks: sim.hijau_maks, batasTunggu: sim.batas_tunggu });
      this.fase = { mulai: t, ...p, S: skor[p.lengan], beban: beban[p.lengan], laju: laju[p.lengan], menunggu: this.tunggu[p.lengan] };
      this.catatan.push(this.fase);
    }
    const masuk = isian.map(l => KELAS.map(k => l.jumlah[k] / l.T * f)); // hukum Little: kedatangan = isi / lama melintas
    const hijau = t - this.fase.mulai < this.fase.hijau ? this.fase.lengan : -1;
    langkahAntrean(this.antrean, masuk, hijau, laju, sim.bobot);
    const { jumlah } = this;
    this.lengan.forEach((a, i) => {
      for (let n = catatTiba(a, masuk[i], t); n > 0; n--) (a.muncul ??= []).push(t);
      if (i === hijau) catatLepas(a, a.masuk - jumlah[i], t);
    });
    this.riwayat.push(jumlah);
    this.t++;
    return baru;
  }
  lampu(t) { return tahapFase(this.sim, this.fase, Math.floor(t) - this.fase.mulai); }
}

// Faktor kedatangan f dengan aturan W4: 0,9 x batas lengan terpadat pada lampu tetap acuan.
// beban, T, lajur: satu nilai tiap lengan; beban = rata-rata kendaraan berbobot di ROI.
// perlu = bagian waktu hijau yang dibutuhkan lengan terpadat kalau semua kedatangan dipakai,
// jatah = bagian waktu hijau yang diberikan lampu tetap. Sama dengan arm_loads() dan
// fixed_share() di src/simulation.py. f tidak pernah lebih dari 1.
const AMAN = 0.9;
function bagianOtomatis(sim, beban, T, lajur) {
  const jatah = sim.acuan / (lajur.length * (sim.acuan + sim.kuning + sim.semua_merah));
  const semua = beban.map((b, i) => b / T[i] / (sim.mu * lajur[i])), perlu = Math.max(...semua);
  const batas = perlu > 0 ? jatah / perlu : Infinity;
  return { f: Math.min(1, AMAN * batas), batas, jatah, perlu, padat: semua.indexOf(perlu) };
}

// Frame per detik tertinggi yang masih sempat dideteksi. frame(r): banyak frame semua
// lengan yang harus dideteksi tiap detik video pada r frame per detik.
const LAJU_FRAME = [3, 2, 1];
const BATAS_NAIK = 0.75; // di atas 1 frame per detik, deteksi paling banyak memakai 75% waktunya
const lajuFrame = (frame, ms, cepat, maks) => LAJU_FRAME.find(r => r === 1 || (r <= maks && frame(r) * ms * cepat / 1000 <= BATAS_NAIK));
