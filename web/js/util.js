// Alat bantu bersama: format angka, pemuatan data, dan elemen kecil.
"use strict";

const TINGKAT = ["rendah", "sedang", "tinggi"];

function angka(nilai, digit = 1) {
  if (nilai === null || nilai === undefined) return "-";
  return nilai.toFixed(digit).replace("-", "−").replace(".", ",");
}
const persen = (nilai, digit = 1) => `${angka(nilai * 100, digit)}%`;

function menit(detik) {
  const m = Math.floor(detik / 60), s = Math.floor(detik % 60);
  return `${String(m).padStart(2, "0")}.${String(s).padStart(2, "0")}`;
}

// Data dari JSON ditulis ke HTML, jadi teksnya selalu dilindungi lebih dulu.
function aman(teks) {
  return String(teks).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
}

const ambil = id => document.getElementById(id);
const isi = (id, html) => { ambil(id).innerHTML = html; };

// Halaman yang dibuka sebagai berkas (file://) tidak boleh membaca JSON, jadi di sana
// datanya diambil dari salinannya, data/<nama>.js, yang mengisi dataLuring.
const simpanan = {}, dataLuring = {};
const muatSkrip = alamat => new Promise((terima, tolak) => {
  const s = document.createElement("script");
  s.onload = terima;
  s.onerror = () => tolak(new Error(`${alamat} gagal dimuat`));
  s.async = false; // beberapa skrip sekaligus tetap dijalankan sesuai urutan dimuat
  s.src = alamat;
  document.head.append(s);
});
const muatLuring = nama => muatSkrip(`data/${nama}.js`).then(() => dataLuring[nama]);
function muat(nama) {
  if (!simpanan[nama]) {
    simpanan[nama] = location.protocol === "file:" ? muatLuring(nama) : fetch(`data/${nama}.json`).then(r => {
      if (r.status === 401) location.replace(`login.html${location.hash}`); // sesinya habis
      if (!r.ok) throw new Error(`data/${nama}.json tidak ditemukan`);
      return r.json();
    });
    simpanan[nama].catch(() => { delete simpanan[nama]; });
  }
  return simpanan[nama];
}

function tingkatDari(S, [rendah, tinggi]) {
  const s = Math.round(S * 1e6) / 1e6;
  return s < rendah ? "rendah" : s < tinggi ? "sedang" : "tinggi";
}
const pil = tingkat => `<b class="pil ${tingkat}">${tingkat}</b>`;

function tabel(kepala, baris, { angkaMulai = 1, tebal = [] } = {}) {
  const sel = (isiSel, i, tag) => `<${tag}${i >= angkaMulai ? ' class="angka"' : ""}>${isiSel}</${tag}>`;
  return `<div class="gulir"><table class="tabel"><thead><tr>${kepala.map((k, i) => sel(k, i, "th")).join("")}</tr></thead>
    <tbody>${baris.map((b, n) => `<tr${tebal.includes(n) ? ' class="tebal"' : ""}>${b.map((s, i) => sel(s, i, "td")).join("")}</tr>`).join("")}</tbody></table></div>`;
}

const gerakKurang = matchMedia("(prefers-reduced-motion: reduce)").matches;

const isiKartuHtml = ({ judul, nilai, satuan = "", kaki = "", ke = "", percik = "" }) =>
  `<div class="metric-judul">${judul}</div>
   <div class="metric-value"><span>${nilai}</span> <small>${satuan}</small></div>${percik}
   <div class="metric-foot">${kaki}${ke ? ` <a href="#${ke}">Lihat rincian</a>` : ""}</div>`;

// Isi deretan kartu metrik. Kartu yang sudah ada diperbarui di tempat, supaya angka
// yang sedang menghitung naik tidak terputus.
function isiKartu(id, daftar) {
  const wadah = ambil(id);
  if (wadah.children.length !== daftar.length) {
    wadah.innerHTML = daftar.map(d => `<article class="metric-card">${isiKartuHtml(d)}</article>`).join("");
    if (!gerakKurang) [...wadah.children].forEach(k => pengamat.observe(k));
    return;
  }
  daftar.forEach((d, i) => {
    const k = wadah.children[i];
    if (k.dataset.naik) { k.dataset.nanti = JSON.stringify(d); return; }
    k.innerHTML = isiKartuHtml(d);
  });
}

// Angka menghitung naik satu kali, saat kartunya pertama terlihat. Nilai akhirnya
// selalu teks aslinya, dan jumlah digitnya tetap selama berjalan.
const pengamat = new IntersectionObserver(daftar => daftar.forEach(({ isIntersecting, target }) => {
  if (!isIntersecting) return;
  pengamat.unobserve(target);
  const e = target.querySelector(".metric-value span"), asli = e.textContent;
  const [, depan, bulat, pecahan = ""] = asli.match(/^([+−]?)(\d+)(?:,(\d+))?/) || [];
  if (!bulat) return;
  const tujuan = Number(`${bulat}.${pecahan || 0}`), sisa = asli.slice(depan.length + bulat.length + (pecahan && pecahan.length + 1));
  const mulai = performance.now(), LAMA = 800;
  target.dataset.naik = "1";
  const selesai = () => {
    if (!target.dataset.naik) return;
    delete target.dataset.naik;
    e.textContent = asli;
    if (target.dataset.nanti) target.innerHTML = isiKartuHtml(JSON.parse(target.dataset.nanti));
    delete target.dataset.nanti;
  };
  const langkah = kini => {
    const p = Math.min(1, Math.max(0, kini - mulai) / LAMA);
    if (p >= 1 || !target.dataset.naik) return selesai();
    e.textContent = depan + angka(tujuan * (1 - (1 - p) ** 3), pecahan.length) + sisa;
    requestAnimationFrame(langkah);
  };
  requestAnimationFrame(langkah);
  setTimeout(selesai, LAMA + 300); // tab yang tersembunyi tidak menjalankan animasi
}), { threshold: 0.4 });

// Grafik kecil di kartu. nilai: deret angka yang memang ada di data; batang untuk
// nilai per fase. Keterangannya wajib, karena grafiknya tanpa sumbu.
// maks: skala bersama untuk beberapa grafik.
function percik(nilai, ket, { batang = false, acuan = null, maks: batas = 0 } = {}) {
  if (nilai.length < 2) return `<div class="percik"><svg viewBox="0 0 100 30"></svg><span>${ket}</span></div>`;
  const maks = Math.max(...nilai, ...(acuan || []), batas, 1e-9), n = nilai.length;
  const y = v => (28 - v / maks * 25).toFixed(2);
  const garis = (a, kelas) => `<polyline class="${kelas}" points="${a.map((v, i) => `${(i / (a.length - 1) * 100).toFixed(2)},${y(v)}`).join(" ")}"/>`;
  const gambar = batang
    ? nilai.map((v, i) => `<rect x="${(i / n * 100 + 0.6).toFixed(2)}" width="${(100 / n - 1.2).toFixed(2)}" y="${y(v)}" height="${(28 - y(v)).toFixed(2)}"${i === n - 1 ? ' class="kini"' : ""}/>`).join("")
    : (acuan ? garis(acuan, "acuan") : "") + garis(nilai, "garis");
  return `<div class="percik"><svg viewBox="0 0 100 30" preserveAspectRatio="none" aria-hidden="true">${gambar}</svg><span>${ket}</span></div>`;
}

// Tombol pilihan. daftar = [{nilai, teks, judul}]; panggil(nilai) saat berubah.
function pilihan(id, daftar, terpilih, panggil) {
  const wadah = typeof id === "string" ? ambil(id) : id;
  wadah.innerHTML = "";
  const tandai = nilai => [...wadah.children].forEach((b, i) =>
    b.setAttribute("aria-pressed", String(daftar[i].nilai === nilai)));
  daftar.forEach(d => {
    const tombol = document.createElement("button");
    tombol.type = "button";
    tombol.innerHTML = d.teks;
    if (d.judul) tombol.title = d.judul;
    tombol.addEventListener("click", () => { tandai(d.nilai); panggil(d.nilai); });
    wadah.append(tombol);
  });
  tandai(terpilih);
}
