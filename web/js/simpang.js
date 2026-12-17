// Gambar persimpangan dan pemutar waktu. Antrean dan keputusan lampu dibaca dari
// jejak simulasi (data/jejak_*.json) atau percobaan operator, tidak dihitung di sini.
// Gerak kendaraan hanya ilustrasi: simulasinya mencatat jumlah, bukan letak atau arah.
"use strict";

const ALASAN = {
  skor_tertinggi: "S-nya paling tinggi saat itu",
  batas_tunggu: "sudah menunggu 90 detik atau lebih",
  semua_nol: "semua antrean kosong saat itu",
  tetap: "giliran tetap",
};

// Tahap lampu satu fase, "lewat" detik setelah fase itu dimulai.
function tahapFase(sim, fase, lewat) {
  const batas = { hijau: fase.hijau, kuning: fase.hijau + sim.kuning, merah: fase.hijau + sim.kuning + sim.semua_merah };
  const tahap = lewat < batas.hijau ? "hijau" : lewat < batas.kuning ? "kuning" : "merah";
  return { tahap, sisa: batas[tahap] - lewat };
}

// Keadaan simpang pada detik t.
function keadaan(sim, jejak, t) {
  const { fase, antrean, beban } = jejak;
  let a = 0, b = fase.length - 1;
  while (a < b) { const c = (a + b + 1) >> 1; if (fase[c].mulai <= t) a = c; else b = c - 1; }
  const f = fase[a], { tahap, sisa } = tahapFase(sim, f, t - f.mulai);
  return {
    t, fase: f, nomor: a + 1, tahap, sisa, aktif: f.lengan,
    alasan: ALASAN[sim.alasan[f.alasan]],
    lengan: sim.lengan.map((l, i) => {
      const S = beban[t][i] / 10 / l.C;
      return {
        nama: l.nama, antrean: antrean[t][i] / 10, S, tingkat: tingkatDari(S, sim.ambang),
        lampu: i === f.lengan ? tahap : "merah",
      };
    }),
  };
}

const namaTahap = k => ({ hijau: "hijau", kuning: "kuning", merah: "semua merah" })[k.tahap];

// Kendaraan satu per satu untuk gambar, disusun dari jumlah pecahan tiap detik.
const arusKosong = () => ({ tiba: [], lepas: [], kelas: [], jumlah: [0, 0, 0, 0], terpakai: [0, 0, 0, 0], masuk: 0, keluar: 0 });
// Detik t: masuk[k] kendaraan kelas k datang. Hasilnya banyak kendaraan baru.
function catatTiba(a, masuk, t) {
  const lalu = a.masuk, dulu = a.tiba.length;
  masuk.forEach((n, k) => { a.jumlah[k] += n; a.masuk += n; });
  for (; a.tiba.length + 0.5 <= a.masuk;) {
    const k = a.jumlah.reduce((m, j, c) => (j - a.terpakai[c] > a.jumlah[m] - a.terpakai[m] ? c : m), 0);
    a.terpakai[k]++;
    a.kelas.push(k);
    a.tiba.push(t + (a.tiba.length + 0.5 - lalu) / (a.masuk - lalu));
  }
  return a.tiba.length - dulu;
}
// Detik t, saat hijau: sampai akhir detik ini sudah "keluar" kendaraan yang lepas.
function catatLepas(a, keluar, t) {
  const baru = Math.max(a.keluar, keluar);
  for (; a.lepas.length + 0.5 <= baru;) {
    a.lepas.push(Math.max(a.tiba[a.lepas.length], t + (a.lepas.length + 0.5 - a.keluar) / (baru - a.keluar)));
  }
  a.keluar = baru;
}

// Ubah jumlah per detik menjadi kendaraan satu per satu: kapan tiba dan kapan lepas.
// antrean(t, i) = isi antrean lengan i pada akhir detik t, untuk t < sampai.
// Jumlah datang dikurangi jumlah lepas selalu sama dengan antrean (dibulatkan).
// rata[t] = rata-rata tunggu sampai detik t, dengan rumus ringkasan W4.
function susunArus(sim, datang, f, antrean, fase, sampai) {
  const semuaDatang = new Float64Array(sim.detik);
  const lengan = sim.lengan.map((_, i) => {
    const a = arusKosong(), A = [];
    for (let t = 0; t < sim.detik; t++) {
      catatTiba(a, datang.N[t][i].map(n => n / datang.T[i] * f), t);
      semuaDatang[t] += a.masuk;
      A.push(a.masuk);
    }
    for (const p of fase) {
      if (p.lengan !== i) continue;
      for (let t = p.mulai; t < Math.min(p.mulai + p.hijau, sampai); t++) {
        catatLepas(a, Math.min(A[t], A[t] - antrean(t, i)), t);
      }
    }
    return a;
  });
  const rata = [];
  for (let t = 0, jumlah = 0; t < sampai; t++) {
    for (let i = 0; i < sim.lengan.length; i++) jumlah += antrean(t, i);
    rata.push(semuaDatang[t] ? jumlah / semuaDatang[t] : 0);
  }
  return { lengan, rata };
}

// Letak lengan: hanya untuk tampilan. Kendaraan berjalan di kiri.
// maju = arah gerak, samping = sisi kiri pengemudi.
const LETAK = [
  { maju: [1, 0], samping: [0, -1], sudut: "kiri atas" },
  { maju: [0, 1], samping: [1, 0], sudut: "kanan atas" },
  { maju: [0, -1], samping: [-1, 0], sudut: "kiri bawah" },
  { maju: [-1, 0], samping: [0, 1], sudut: "kanan bawah" },
];
const CAHAYA = { hijau: "#3ddc91", kuning: "#ffbe3d", merah: "#ff6b66" };
// Ukuran relatif terhadap jarak antre satu kendaraan: panjang, lebar, warna.
const RUPA = [[0.74, 0.46, "#c3d2dd"], [0.42, 0.22, "#e9f1f6"], [0.95, 0.56, "#7fa6c9"], [0.9, 0.54, "#93a1ab"]];

// Mengembalikan gambar(k, t, arus): k dari keadaan(), t boleh pecahan detik.
// rinci = kartu tiap lengan memuat S dan tingkat (Dashboard). ket = arti angka di kartunya.
// tinggiMaks() = batas tinggi gambar di layar lebar.
function buatSimpang(wadah, sim, { rinci = false, ket = "antre", tinggiMaks = () => Math.max(430, innerHeight - 230) } = {}) {
  wadah.classList.toggle("rinci", rinci);
  wadah.innerHTML = `<canvas role="img" aria-label="Persimpangan virtual dengan ${sim.lengan.length} lengan: ${sim.lengan.map(l => l.nama).join(", ")}"></canvas>
    <div class="info-lengan">${sim.lengan.map((l, i) => `<div class="info ${LETAK[i].sudut}">
      <div class="info-nama"><span class="lampu-mini"><i></i><i></i><i></i></span><strong>${l.nama}</strong><span class="info-lampu"></span></div>
      <div class="info-antre"><b></b> <span>${ket}</span></div>
      ${rinci ? `<div class="progres"><i></i>${garisBatas(sim.ambang)}</div><div class="info-s"><span></span><b class="pil"></b></div>` : ""}
      <div class="info-luar"></div></div>`).join("")}</div>`;
  const kanvas = wadah.querySelector("canvas"), g = kanvas.getContext("2d"), dasar = document.createElement("canvas");
  const info = [...wadah.querySelectorAll(".info")].map(e => ({
    lampuMini: e.querySelector(".lampu-mini"), lampu: e.querySelector(".info-lampu"), n: e.querySelector(".info-antre b"),
    bar: e.querySelector(".progres i"), S: e.querySelector(".info-s span"), pil: e.querySelector(".info-s .pil"), luar: e.querySelector(".info-luar"),
  }));
  let L = 0, T = 0, h = 0, henti = 0, jarak = 0, laju = 0, akhir = null, teksLalu = "";

  function ukur() {
    const lebar = Math.round(wadah.clientWidth);
    if (!lebar || lebar === L) return false;
    L = lebar;
    wadah.classList.toggle("sempit", L < 480);
    T = Math.round(L < 480 ? L : Math.min(L * (rinci ? 0.52 : 0.68), tinggiMaks()));
    h = Math.round(Math.min(140, Math.max(46, Math.min(L, T) * 0.17)));
    henti = Math.round(h + h * 0.24);
    jarak = h * 0.3;
    laju = jarak * 4.4;
    const skala = Math.min(2, devicePixelRatio || 1);
    for (const k of [kanvas, dasar]) { k.width = L * skala; k.height = T * skala; }
    kanvas.style.height = `${T}px`;
    g.setTransform(skala, 0, 0, skala, 0, 0);
    gambarDasar(dasar.getContext("2d"), skala);
    return true;
  }

  // Titik pada lintasan lengan i: s = jarak dari garis henti, geser = dari garis tengah jalan.
  const titik = (i, s, geser) => {
    const { maju: [ux, uy], samping: [nx, ny] } = LETAK[i], d = s - henti;
    return [L / 2 + ux * d + nx * geser, T / 2 + uy * d + ny * geser];
  };

  function gambarDasar(c, skala) {
    c.setTransform(skala, 0, 0, skala, 0, 0);
    c.fillStyle = "#0f1519";
    c.fillRect(0, 0, L, T);
    c.fillStyle = "#29343c";
    c.fillRect(0, T / 2 - h, L, 2 * h);
    c.fillRect(L / 2 - h, 0, 2 * h, T);
    const garis = (a, b, warna, tebal, putus = []) => {
      c.strokeStyle = warna; c.lineWidth = tebal; c.setLineDash(putus);
      c.beginPath(); c.moveTo(...a); c.lineTo(...b); c.stroke();
    };
    sim.lengan.forEach((l, i) => {
      const jauh = -Math.max(L, T);
      for (const tepi of [h, -h]) garis(titik(i, jauh, tepi), titik(i, henti - h, tepi), "#6d7d88", 1.5);
      garis(titik(i, jauh, 0), titik(i, 0, 0), "#b9a15c", 2);
      for (let n = 1; n < l.lajur; n++) garis(titik(i, jauh, h * n / l.lajur), titik(i, 0, h * n / l.lajur), "#64747f", 1, [jarak * 0.45, jarak * 0.55]);
      for (let x = -h + 5; x < h - 3; x += 11) garis(titik(i, henti - h - 3, x + 2), titik(i, 5, x + 2), "#55646e", 4);
    });
    c.setLineDash([]);
    if (!rinci || !matchMedia("(max-width: 760px)").matches) return;
    // di ponsel kartunya pindah ke bawah gambar, jadi namanya ditulis di sudut
    c.fillStyle = "#f1f5f7";
    c.font = '700 18px "Space Grotesk", sans-serif';
    c.textBaseline = "middle";
    sim.lengan.forEach((l, i) => {
      const kiri = LETAK[i].sudut.startsWith("kiri");
      c.textAlign = kiri ? "left" : "right";
      c.fillText(l.nama, kiri ? 12 : L - 12, LETAK[i].sudut.endsWith("atas") ? 20 : T - 20);
    });
  }

  const halus = x => (x <= 0 ? 0 : x >= 1 ? 1 : x * x * (3 - 2 * x));
  const JEDA = 1.4, AWAL = 0.35; // detik untuk maju satu baris; laju awal saat lampu hijau

  function letakDepan(t, tiba, lepas, baris) {
    const langsung = lepas - tiba < 0.8; // tiba saat hijau dan antrean kosong: tidak berhenti
    const x = t - lepas;
    if (x > 0) {
      const v0 = langsung ? 1 : AWAL, naik = (1 - v0) * 1.5;
      return laju * (x < naik ? v0 * x + x * x / 3 : x - naik + v0 * naik + naik * naik / 3);
    }
    const sisa = (langsung ? lepas : tiba) - t, ekor = -baris * jarak;
    if (sisa <= 0) return ekor;
    return ekor - laju * (langsung ? sisa : sisa < 1.2 ? sisa * sisa / 2.4 : sisa - 0.6);
  }

  function kendaraan(i, depan, lajur, jenis, rem) {
    const [p, lb, warna] = RUPA[jenis], lebarLajur = h / sim.lengan[i].lajur;
    const panjang = p * jarak, lebar = Math.min(lb * jarak, lebarLajur * (jenis === 1 ? 0.32 : 0.72));
    const [x, y] = titik(i, depan, lebarLajur * (lajur + 0.5)), [ux, uy] = LETAK[i].maju;
    if (x < -60 || x > L + 60 || y < -60 || y > T + 60) return;
    g.save();
    g.transform(ux, uy, -uy, ux, x, y);
    g.fillStyle = warna;
    g.beginPath(); g.roundRect(-panjang, -lebar / 2, panjang, lebar, Math.min(3.5, lebar / 2)); g.fill();
    if (jenis !== 1) {
      g.fillStyle = "#1c262d";
      g.fillRect(-panjang * (jenis === 0 ? 0.42 : 0.2), -lebar * 0.36, panjang * 0.13, lebar * 0.72);
    }
    g.fillStyle = "#fff6d8";
    g.fillRect(-2, -lebar / 2 + 1, 2, 2); g.fillRect(-2, lebar / 2 - 3, 2, 2);
    g.fillStyle = rem ? "#ff5a54" : "#8e3b3a";
    g.fillRect(-panjang, -lebar / 2 + 1, 2, 2.5); g.fillRect(-panjang, lebar / 2 - 3.5, 2, 2.5);
    g.restore();
  }

  // Gambar semua kendaraan satu lengan; mengembalikan jumlah antrean yang tak muat di gambar.
  // muncul (hanya mode langsung): detik kendaraan mulai terlihat, supaya tidak mendadak ada.
  function gambarArus(i, { tiba, lepas, kelas, muncul }, t) {
    const n = sim.lengan[i].lajur, muat = ((LETAK[i].maju[0] ? L : T) / 2 - henti) / jarak;
    let a = 0, b = lepas.length, luar = 0;
    while (a < b) { const c = (a + b) >> 1; if (lepas[c] < t - 14) a = c + 1; else b = c; }
    const mulai = a - a % n;
    for (let j = 0; j < n; j++) {
      let baris = 0;
      for (let m = mulai + j; m < tiba.length && tiba[m] < t + 10; m += n) {
        const d = lepas[m] ?? Infinity, depan = letakDepan(t, tiba[m], d, baris);
        if (tiba[m] <= t && t < d && baris + 0.5 > muat) luar++;
        if (muncul) g.globalAlpha = halus((t - muncul[m]) / 0.6);
        kendaraan(i, depan, j, kelas[m], t < d);
        baris += 1 - halus((t - d) / JEDA);
      }
    }
    g.globalAlpha = 1;
    return luar;
  }

  function gambarLampu(i, lampu, sisa) {
    const r = Math.max(5, h * 0.085), { maju: [ux], sudut } = LETAK[i], warna = CAHAYA[lampu];
    const [x, y] = titik(i, -r * (ux ? 1.2 : 3.6), h + r * (ux ? 5 : 2.6));
    g.strokeStyle = warna; g.lineWidth = Math.max(3, h * 0.05);
    g.shadowColor = warna; g.shadowBlur = 12;
    g.beginPath(); g.moveTo(...titik(i, 1, 3)); g.lineTo(...titik(i, 1, h - 2)); g.stroke();
    g.shadowBlur = 0;
    g.fillStyle = "#05080a"; g.strokeStyle = "#5d6c77"; g.lineWidth = 1.5;
    g.beginPath(); g.roundRect(x - r * 1.5, y - r * 3.9, r * 3, r * 7.8, r * 1.2); g.fill(); g.stroke();
    ["merah", "kuning", "hijau"].forEach((w, n) => {
      g.fillStyle = w === lampu ? CAHAYA[w] : "#27323a";
      g.shadowColor = CAHAYA[w]; g.shadowBlur = w === lampu ? 16 : 0;
      g.beginPath(); g.arc(x, y + (n - 1) * r * 2.4, r, 0, 7); g.fill();
    });
    g.shadowBlur = 0;
    if (sisa === null) return;
    const kiri = sudut.startsWith("kiri");
    g.fillStyle = warna;
    g.font = `700 ${Math.round(Math.max(24, h * 0.5))}px "Space Grotesk", sans-serif`;
    g.textAlign = kiri ? "right" : "left"; g.textBaseline = "middle";
    g.fillText(sisa, x + (kiri ? -1 : 1) * r * 2.8, y);
  }

  function tulis(k, luar) {
    const teks = JSON.stringify([k.tahap, k.lengan.map(l => [Math.round(l.antrean), l.S.toFixed(3), l.lampu]), luar]);
    if (teks === teksLalu) return;
    teksLalu = teks;
    k.lengan.forEach((l, i) => {
      const e = info[i];
      e.lampuMini.className = `lampu-mini ${l.lampu}`;
      e.lampu.textContent = l.lampu;
      e.n.textContent = Math.round(l.antrean);
      e.luar.textContent = luar[i] ? `${luar[i]} di luar gambar` : "";
      if (!rinci) return;
      e.bar.className = l.tingkat;
      e.bar.style.width = `${Math.min(100, l.S * 100).toFixed(1)}%`;
      e.S.textContent = `S ${angka(l.S, 2)}`;
      e.pil.className = `pil ${l.tingkat}`;
      e.pil.textContent = l.tingkat;
    });
  }

  function gambar(k, t = k.t, arus = null) {
    akhir = [k, t, arus];
    ukur();
    if (!L) return;
    g.drawImage(dasar, 0, 0, L, T);
    const luar = sim.lengan.map((_, i) => (arus ? gambarArus(i, arus.lengan[i], t) : 0));
    k.lengan.forEach((l, i) => gambarLampu(i, l.lampu, l.lampu !== "merah" ? k.sisa : null));
    tulis(k, luar);
  }
  new ResizeObserver(() => { if (akhir && wadah.clientWidth !== L) gambar(...akhir); }).observe(wadah);
  return gambar;
}

const garisBatas = ambang => ambang.map(a => `<u style="left:${a * 100}%"></u>`).join("");

function daftarLengan(k, ambang) {
  return `<div class="lengan-daftar">${k.lengan.map(l => `<div class="lengan-baris">
    <div class="lengan-info"><span class="lampu-mini ${l.lampu}"><i></i><i></i><i></i></span><strong>${l.nama}</strong><span class="lengan-lampu">${l.lampu}</span>
    <span class="lengan-antre">${Math.round(l.antrean)} kendaraan</span>${pil(l.tingkat)}<b class="lengan-s">S ${angka(l.S, 2)}</b></div>
    <div class="progres"><i class="${l.tingkat}" style="width:${Math.min(100, l.S * 100).toFixed(1)}%"></i>${garisBatas(ambang)}</div></div>`).join("")}</div>`;
}

// Pemutar: saatBerubah(detik) tiap kali detik simulasi berganti, saatGerak(t) tiap bingkai.
class Pemutar {
  constructor(akhir, tombol, saatBerubah, saatGerak = () => {}) {
    Object.assign(this, { akhir, tombol, saatBerubah, saatGerak, t: 0, cepat: 5, jalan: false });
    tombol.addEventListener("click", () => this.atur(!this.jalan));
    this.tandai();
  }
  tandai() {
    this.tombol.innerHTML = this.jalan ? '<svg><use href="#i-jeda"/></svg>Jeda' : '<svg class="penuh"><use href="#i-putar"/></svg>Putar';
  }
  atur(jalan) {
    if (jalan === this.jalan) return;
    this.jalan = jalan;
    this.tandai();
    if (!jalan) return;
    if (this.t >= this.akhir) this.ke(0);
    let lalu = performance.now();
    const langkah = kini => {
      if (!this.jalan) return;
      const sebelum = Math.floor(this.t);
      // tab yang lama tersembunyi tidak membuat waktu melompat jauh
      this.t = Math.min(this.akhir, this.t + Math.max(0, Math.min(0.25, (kini - lalu) / 1000)) * this.cepat);
      lalu = kini;
      if (Math.floor(this.t) !== sebelum) this.saatBerubah(Math.floor(this.t));
      this.saatGerak(this.t);
      if (this.t >= this.akhir) this.atur(false); else requestAnimationFrame(langkah);
    };
    requestAnimationFrame(langkah);
  }
  ke(t) { this.t = t; this.saatBerubah(Math.floor(t)); this.saatGerak(t); }
}

if (typeof module !== "undefined") module.exports = { susunArus };
