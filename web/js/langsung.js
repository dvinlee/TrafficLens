// Mode Simpang Langsung: video tiap lengan diputar dan dideteksi 1 sampai 3 kali per
// detik. Hitungannya menjadi kedatangan untuk antrean dan lampu simulasi. Dipakai halaman
// Video Sendiri dan Kamera Langsung.
//
// Bagian ini tidak tahu asal gambarnya. Tiap lengan membawa "sumber" dengan isi:
//   video                elemen <video> yang diputar
//   panjang              detik sebelum diulang, atau null kalau tidak bisa diulang (kamera)
//   mulai(cepat), jeda() putar dan hentikan
//   macet                true selagi gambarnya belum siap
//   selaras(t, cepat)    samakan letak video dengan waktu simulasi
// Sumber tanpa panjang tidak bisa diproses dulu: frame yang tidak terkejar dilewati.
// Keduanya boleh dicampur. l.ulang menandai lengan yang gambarnya bisa diulang.
"use strict";

const CEPAT = [1, 2, 4];
const BATAS_SIBUK = 0.9; // deteksi sambil memutar hanya dicoba kalau memakai paling banyak 90% waktunya
const KISI = 6; // letak frame dicatat per 1/6 detik, supaya 1, 2, dan 3 frame per detik memakai kisi yang sama
const NAIK_LAGI = 15000; // milidetik sebelum laju yang pernah terlalu berat dicoba lagi
// Bagian kedatangan yang dipakai, f
const BAGIAN = [{ nilai: "otomatis", teks: "Otomatis (aturan W4)" }, { nilai: "semua", teks: "100%" }, { nilai: "manual", teks: "Isi sendiri" }];
const F_MIN = 0.01;
const RIWAYAT = 120; // detik antrean di grafik kecil
const PERIKSA_LEWAT = 12, LEWAT_MAKS = 3; // pindah cara kalau 3 dari 12 frame terakhir tidak terkejar
const MACET_MAKS = 0.3; // detik; lebih lama dari ini, semua video menunggu
const MACET_LAPOR = 3; // detik; lebih lama dari ini, halaman mengatakan apa yang ditunggu

class SumberVideo {
  constructor(video, lama) {
    Object.assign(this, { video, panjang: Math.min(lama, Math.floor(video.duration)), jalan: false, lamaGeser: 0.1, geserLalu: 0 });
  }
  mulai(cepat) {
    this.jalan = true;
    this.video.playbackRate = cepat;
    this.video.play().catch(() => {}); // dibatalkan kalau langsung dijeda lagi
  }
  jeda() { this.jalan = false; this.video.pause(); }
  get macet() { return this.video.seeking || (this.video.readyState < 3 && !this.video.ended); }
  selaras(t, cepat) {
    const { video } = this, kini = performance.now();
    if (video.seeking) return;
    if (this.geserMulai) { this.lamaGeser = Math.min(0.5, (kini - this.geserMulai) / 1000); this.geserMulai = 0; }
    const tuju = t % this.panjang, beda = Math.abs(video.currentTime - tuju);
    // Geser kecil tidak diulang terus, supaya video tidak tersendat di perangkat lambat.
    if (beda > cepat || (beda > 0.25 * cepat && kini - this.geserLalu > 2000)) {
      this.geserMulai = this.geserLalu = kini;
      video.currentTime = tuju + (this.jalan ? this.lamaGeser * cepat : 0) + GESER;
    }
    if (this.jalan && video.paused) video.play().catch(() => {});
  }
}

// --------------------------------------------------------------- perhitungan bersama
// l: {roi, lajur, kapasitas, lebar, tinggi}; kotak: hasil YOLO satu frame.
function nilaiLengan(sim, l, kotak) {
  const hitung = hitungRoi(kotak, roiPiksel(l.roi, l.lebar, l.tinggi));
  const beban = KELAS.reduce((n, k) => n + sim.bobot[k] * hitung.jumlah[k], 0);
  return { ...hitung, beban, S: beban / l.kapasitas };
}

// Frame yang belum dideteksi pada r frame per detik, di bagian video yang diulang.
function frameKurang(simpanan, panjang, r = 1) {
  const kurang = [];
  for (let q = 0; q < panjang * KISI; q += KISI / r) if (!simpanan[q]) kurang.push(q);
  return kurang;
}

// Detik kerja deteksi yang dibutuhkan untuk tiap detik nyata.
const sibuk = (banyak, ms, cepat) => banyak * ms * cepat / 1000;

// "1 kamera dan 2 video"
const sebutSumber = (kamera, video) => [kamera && `${kamera} kamera`, video && `${video} video`].filter(Boolean).join(" dan ");

const perkiraan = detik => (detik < 60 ? `${Math.max(1, Math.round(detik))} detik` : `${angka(detik / 60)} menit`);

const alasanLampu = f => ({
  skor_tertinggi: `S antrean tertinggi (${angka(f.S, 2)})`,
  batas_tunggu: `sudah menunggu ${f.menunggu} detik`,
  semua_nol: "semua antrean kosong, giliran yang paling lama menunggu",
})[f.alasan];

function gambarRoi(g, roi, L, T, titik) {
  if (!roi.length) return;
  const tebal = Math.max(2, L / 320);
  g.beginPath();
  roi.forEach(([x, y], i) => g[i ? "lineTo" : "moveTo"](x * L, y * T));
  if (roi.length > 2) { g.closePath(); if (titik) { g.fillStyle = "rgb(255 220 0 / .18)"; g.fill(); } }
  g.strokeStyle = "#ffdc00"; g.lineWidth = tebal; g.stroke();
  if (titik) roi.forEach(([x, y]) => { g.beginPath(); g.arc(x * L, y * T, tebal * 2.2, 0, 7); g.fillStyle = "#ffdc00"; g.fill(); });
}

// Penjelasan antrean dan aturan lampu, sama untuk semua halaman yang memakai mode ini.
const aturanLampu = sim => `<h2>Cara antrean dan lampu ini dihitung</h2>
  <ol class="langkah">
    <li><strong>Kedatangan.</strong> Isi ROI dari deteksi terbaru dibagi T, lama satu kendaraan melintasi ROI. Contoh: 7 mobil di ROI dengan T = 7 detik berarti 1 mobil datang tiap detik.</li>
    <li><strong>Penskalaan (f).</strong> Yang diamati biasanya ruas jalan yang jauh lebih ramai daripada yang sanggup dilayani satu lampu yang bergantian, jadi kedatangannya dikali f. Pilihan otomatis memakai aturan W4: cari lengan terpadat, hitung f terbesar yang masih terlayani lampu tetap ${sim.acuan} detik, lalu kalikan ${angka(AMAN)}. Nilai f adalah ASUMSI agar simpang virtualnya masuk akal, bukan hasil pengukuran.</li>
    <li><strong>Antrean simulasi.</strong> Mulai dari kosong. Tiap detik bertambah sebanyak kedatangan. Selama hijau, antrean berkurang paling banyak ${angka(sim.mu)} kendaraan berbobot per lajur per detik (ASUMSI). Modelnya sama dengan halaman Simulasi.</li>
    <li><strong>Kapan memutuskan.</strong> Hanya di akhir tiap fase, setelah hijau, kuning ${sim.kuning} detik, dan semua merah ${sim.semua_merah} detik selesai. Hijau yang sedang berjalan tidak pernah dipotong.</li>
    <li><strong>Lengan mana.</strong> Yang S antreannya tertinggi (antrean berbobot / kapasitas ROI). Lengan yang sudah menunggu ${sim.batas_tunggu} detik atau lebih didahulukan. Kalau semua antrean kosong, giliran yang paling lama menunggu.</li>
    <li><strong>Berapa lama.</strong> Antrean berbobot dibagi laju keluar, lalu dibatasi ${sim.hijau_min} sampai ${sim.hijau_maks} detik (varian B).</li>
  </ol>
  <p class="catatan">Ada dua skor S di halaman ini. S di samping gambar adalah kepadatan ROI dari deteksi nyata. S antrean berasal dari simulasi dan dipakai lampu. Video tidak bereaksi pada lampu, begitu juga jalan di depan kamera: kedatangannya tetap apa adanya. W4 menghitung f sekali dari satu jam empat klip dengan T terukur, hasilnya ${angka(sim.f, 2)}. Di sini f dihitung dari video atau kamera yang sedang dipakai, jadi nilainya bisa berbeda.</p>`;

// ------------------------------------------------------------------- penjalan simpang
class SimpangLangsung {
  // lengan: [{nama, sumber, lebar, tinggi, simpanan}] dan roi, lajur, kapasitas, T yang
  // boleh berubah selagi berjalan (lalu panggil berubah()). simpanan: kotak per 1/6 detik video.
  // salah(): pesan kalau isian lengan belum benar, atau null.
  constructor({ wadah, sim, mesin, sisi, ms, lengan, salah = () => null }) {
    Object.assign(this, { wadah, sim, mesin, sisi, ms, lengan, salah, t: 0, cepat: 1, keadaan: "siap", tutupkah: false,
      terlewat: [], diproses: false, macet: 0, caraF: "otomatis", fManual: 1, laju: 1, lajuMaks: LAJU_FRAME[0], cobaNaik: 0, simulasi: new SimulasiLangsung(sim, lengan.length) });
    lengan.forEach(l => { l.ulang = l.sumber.panjang !== null; });
    this.bisaUlang = lengan.every(l => l.ulang);
    this.sumber = sebutSumber(lengan.filter(l => !l.ulang).length, lengan.filter(l => l.ulang).length);
    this.sadap = new AbortController();
    this.susun();
    // Tab yang tersembunyi tidak menggambar, jadi videonya ikut berhenti.
    document.addEventListener("visibilitychange", () => {
      if (this.keadaan === "jalan") lengan.forEach(l => (document.hidden ? l.sumber.jeda() : l.sumber.mulai(this.cepat)));
    }, { signal: this.sadap.signal });
  }

  // ---------------------------------------------------------------- susunan
  susun() {
    const { wadah, lengan } = this;
    wadah.innerHTML = `
      <p class="mode-deteksi" role="status"></p><progress hidden aria-label="Kemajuan deteksi"></progress>
      <div class="langsung-tata">
        <article class="panel panggung"><div class="tempat-simpang"></div>
          <div class="antre-riwayat"><p>Antrean simulasi ${RIWAYAT / 60} menit terakhir, skala sama</p><div>${lengan.map(() => "<div></div>").join("")}</div></div>
          <div class="panggung-kaki"><button class="btn btn-primary putar" type="button"></button>
            <div class="cepat-baris"><span class="nama-pilihan">Kecepatan</span><div class="pilihan kecil cepat" role="group" aria-label="Kecepatan"></div></div>
            <div><span class="nama-pilihan">Kedatangan yang dipakai (f)</span><div class="pilihan kecil bagian" role="group" aria-label="Kedatangan yang dipakai"></div>
              <label class="f-isi" hidden>f antara ${angka(F_MIN, 2)} dan 1 <input type="number" min="${F_MIN}" max="1" step="0.01"></label></div>
            <div class="panggung-waktu"><strong class="jam">Menit 00.00</strong><span>waktu simulasi</span></div>
            <div class="panggung-alasan"><strong class="fase"></strong><p class="mengapa"></p></div>
            <div class="panggung-alasan f-baris"><strong class="f-nilai"></strong> <span class="f-label">kedatangan diskalakan agar simpang virtual tidak kelebihan beban; lihat laporan</span><p class="f-ket"></p><p class="jenuh salah" hidden></p></div></div></article>
        <article class="panel langsung-catatan"><h2>Catatan keputusan</h2><ol class="catatan-lampu" role="log" tabindex="0" aria-label="Catatan keputusan"></ol></article>
        <div class="lengan-grid langsung">${lengan.map(l => `<article class="panel langsung-kartu">
        <div class="lengan-info"><span class="lampu-mini"><i></i><i></i><i></i></span><h3>${l.nama}</h3><span class="lengan-lampu">belum mulai</span></div>
        <div class="langsung-isi"><div class="bingkai-video" style="--rasio:${l.lebar / l.tinggi}"><canvas></canvas></div>
          <div class="langsung-angka"><dl>${KELAS.map(k => `<div><dt>${NAMA_KELAS[k]}</dt><dd></dd></div>`).join("")}</dl>
            <p class="langsung-s">S <strong></strong></p><div class="langsung-tingkat"></div></div></div>
        <div class="langsung-antre"><p><span>Antrean simulasi</span> <strong></strong> kendaraan <b></b></p><div class="progres tebal"><i></i>${garisBatas(this.sim.ambang)}</div><p class="arus-ket"></p></div></article>`).join("")}</div>
      </div>
      <p class="catatan bawah"><span class="kunci hijau"></span>di dalam ROI, dihitung &nbsp; <span class="kunci merah"></span>di luar ROI &nbsp; <span class="kunci kuning"></span>batas ROI. Kotaknya diperbarui 1 sampai 3 kali per detik lalu memudar, jadi wajar kalau tertinggal dari kendaraan yang bergerak. Batang antrean penuh = kapasitas ROI; garisnya batas sedang dan tinggi.</p>`;
    const q = s => wadah.querySelector(s);
    this.q = q;
    [...q(".langsung").children].forEach((e, i) => {
      const l = lengan[i], cari = s => e.querySelector(s);
      cari(".bingkai-video").prepend(l.sumber.video);
      Object.assign(l, { kini: null, kisi: -1, sejak: 0, sibuk: false, lukis: "", kanvas: cari("canvas"), mini: cari(".lampu-mini"), lampu: cari(".lengan-lampu"),
        dd: [...e.querySelectorAll("dd")], S: cari(".langsung-s strong"), tingkat: cari(".langsung-tingkat"),
        antre: cari(".langsung-antre strong"), sAntre: cari(".langsung-antre b"), batang: cari(".langsung-antre i"), arusKet: cari(".arus-ket") });
    });
    q(".putar").addEventListener("click", () => this.atur(this.keadaan !== "jalan"));
    q(".cepat-baris").hidden = !this.bisaUlang;
    pilihan(q(".cepat"), CEPAT.map(v => ({ nilai: v, teks: `${v}x` })), 1, v => this.aturCepat(v));
    pilihan(q(".bagian"), BAGIAN, this.caraF, v => {
      if (v === "manual") q(".f-isi input").value = this.fManual = Math.max(F_MIN, Math.round(this.f * 100) / 100); // mulai dari nilai yang sedang dipakai
      this.caraF = v;
      q(".f-isi").hidden = v !== "manual";
      this.tulisUlang();
    });
    q(".f-isi input").addEventListener("input", e => {
      const v = e.target.valueAsNumber, benar = v >= F_MIN && v <= 1;
      e.target.setAttribute("aria-invalid", String(!benar));
      if (benar) { this.fManual = v; this.tulisUlang(); } // isian yang salah tidak dipakai
    });
    lengan.forEach(l => this.isiMuatan(l));
    this.tandai();
  }

  // Gambar simpang disusun ulang kalau jumlah lajurnya berubah.
  susunSimpang() {
    const lajur = this.lengan.map(l => l.lajur), kunci = String(lajur);
    if (kunci === this.kunciSimpang) return;
    this.kunciSimpang = kunci;
    const tempat = document.createElement("div");
    tempat.className = "simpang belum-mulai";
    this.q(".tempat-simpang").replaceChildren(tempat);
    this.gambar = buatSimpang(tempat, { ...this.sim, lengan: this.lengan.map(l => ({ nama: l.nama, lajur: l.lajur })) }, 
      { tinggiMaks: () => Math.max(300, innerHeight * 0.42) });
    this.gambar({ t: 0, tahap: "merah", sisa: 0, lengan: this.lengan.map(() => ({ antrean: 0, S: 0, lampu: "merah" })) });
  }

  // ---------------------------------------------------------------- faktor kedatangan f
  // Beban ROI tiap detik yang sudah dideteksi, untuk rata-ratanya. Detik yang sama di
  // putaran berikutnya tidak dihitung dua kali. Disusun ulang kalau ROI-nya berubah.
  isiMuatan(l) {
    Object.assign(l, { muatan: new Set(), total: 0, roiMuatan: String(l.roi) });
    if (!l.ulang) return;
    for (let q = 0; q < l.sumber.panjang * KISI; q += KISI) if (l.simpanan[q]) this.catatMuatan(l, q, nilaiLengan(this.sim, l, l.simpanan[q]).beban);
  }
  catatMuatan(l, q, beban) {
    const k = l.ulang ? this.kunci(l, q) : q;
    if (k % KISI || l.muatan.has(k)) return;
    l.muatan.add(k);
    l.total += beban;
  }
  rataBeban(l) { return l.muatan.size ? l.total / l.muatan.size : l.nilai?.beban ?? 0; }
  get otomatis() { return bagianOtomatis(this.sim, this.lengan.map(l => this.rataBeban(l)), this.lengan.map(l => l.T), this.lengan.map(l => l.lajur)); }
  get f() { return this.caraF === "semua" ? 1 : this.caraF === "manual" ? this.fManual : this.otomatis.f; }
  ketF() {
    if (this.caraF === "semua") return "Semua kedatangan dari video dipakai.";
    if (this.caraF === "manual") return "Nilai ini Anda isi sendiri.";
    const { f, batas, jatah, perlu, padat } = this.otomatis, { acuan } = this.sim, persen = v => `${angka(v * 100, 0)}%`;
    const ada = this.lengan.reduce((n, l) => n + l.muatan.size, 0), semua = this.lengan.reduce((n, l) => n + l.sumber.panjang, 0);
    const asal = !this.bisaUlang ? "Dihitung dari rata-rata isi ROI sejak mulai, jadi nilainya bergerak dan makin stabil setelah beberapa menit."
      : ada < semua ? `Masih sementara: baru ${ada} dari ${semua} detik video yang dideteksi.` : "Dihitung dari semua detik video yang diputar.";
    if (f === 1) return `Aturan W4: kedatangannya cukup sepi, jadi tidak perlu dikurangi. ${asal}`;
    return `Aturan W4: ${angka(AMAN)} × batas lengan terpadat (${angka(batas, 2)}). ${this.lengan[padat].nama} paling padat: kalau semua kedatangan dipakai, hijaunya harus ${persen(perlu)} dari waktu, sedangkan lampu tetap ${acuan} detik hanya memberinya ${persen(jatah)}. ${asal}`;
  }

  pesan(teks, { salah = false, kemajuan = null } = {}) {
    const p = this.q(".mode-deteksi"), k = this.q("progress");
    if (p.textContent !== teks) p.textContent = teks;
    p.classList.toggle("salah", salah);
    k.hidden = kemajuan === null;
    if (kemajuan !== null) k.value = kemajuan;
  }

  tandai() {
    const jalan = this.keadaan === "jalan", b = this.q(".putar");
    b.innerHTML = jalan ? '<svg><use href="#i-jeda"/></svg>Jeda' : '<svg class="penuh"><use href="#i-putar"/></svg>Lanjutkan';
    b.disabled = !["jalan", "jeda"].includes(this.keadaan);
  }

  // ---------------------------------------------------------------- frame dan deteksi
  // Lengan ke-i dipotret i/banyak detik setelah lengan pertama, supaya deteksinya bergiliran.
  geser(i) { return i / this.lengan.length; }
  kunci(l, q) { return q % (l.sumber.panjang * KISI); }
  // Frame [l, i, q] yang belum ada pada r frame per detik, urut waktu.
  belum(r = 1) {
    return this.lengan.flatMap((l, i) => (l.ulang ? frameKurang(l.simpanan, l.sumber.panjang, r).map(q => [l, i, q]) : [])).sort((a, b) => a[2] - b[2] || a[1] - b[1]);
  }
  async ambil([l, i, q]) { await keDetik(l.sumber.video, q / KISI + this.geser(i)); return potret(l.sumber.video); }

  // Naik ke 2 atau 3 frame per detik kalau deteksi 3 detik ke depan masih sempat, atau turun.
  aturLaju() {
    if (performance.now() > this.cobaNaik) this.lajuMaks = LAJU_FRAME[0];
    const DEPAN = 3, perDetik = r => this.lengan.reduce((n, l) => {
      for (let j = 1; j <= DEPAN * r; j++) {
        const q = (Math.floor(Math.max(0, l.kisi) * r / KISI) + j) * KISI / r;
        if (!l.ulang || !l.simpanan[this.kunci(l, q)]) n++;
      }
      return n;
    }, 0) / DEPAN;
    const laju = lajuFrame(perDetik, this.ms, this.cepat, this.lajuMaks);
    if (laju !== this.laju) { this.laju = laju; this.ketMode(); }
  }
  async deteksi(gambar) {
    const { kotak, ms } = await this.mesin.deteksi(gambar, this.sisi);
    this.ms += (ms - this.ms) * 0.1; // rata-rata berjalan, termasuk beban memutar video
    return kotak;
  }

  // Deteksi semua frame video yang belum ada, sambil menampilkan kemajuannya.
  async lengkapi(alasan) {
    const tugas = this.belum(), awal = performance.now();
    if (!tugas.length) return;
    this.keadaan = "proses";
    this.tandai();
    this.lengan.forEach(l => { l.sumber.jeda(); if (l.ulang) l.kini = null; });
    this.lukis();
    const lapor = n => {
      const sisa = (n ? (performance.now() - awal) / n : this.ms * 1.2) * (tugas.length - n) / 1000;
      this.pesan(`${alasan} Frame ${n} dari ${tugas.length}, sisa sekitar ${perkiraan(sisa)}.`, { kemajuan: n / tugas.length });
    };
    lapor(0);
    let berikut = this.ambil(tugas[0]); // frame berikutnya disiapkan selagi frame ini dideteksi
    for (let n = 0; n < tugas.length && !this.selesai; n++) {
      const [l, , q] = tugas[n], gambar = await berikut;
      if (n + 1 < tugas.length) { berikut = this.ambil(tugas[n + 1]); berikut.catch(() => {}); }
      l.simpanan[q] = await this.deteksi(gambar);
      lapor(n + 1);
    }
    await berikut.catch(() => {});
    this.diproses = true;
    this.lengan.forEach(l => this.isiMuatan(l));
  }

  alasanLambat(tertinggal = false) {
    const apa = this.bisaUlang ? `mendeteksi sambil memutar ${this.sumber} pada ${this.cepat}x` : `mendeteksi ${this.sumber} sekaligus`;
    if (tertinggal) return `Perangkat ini terlalu lambat untuk ${apa}, beberapa frame sudah terlewat. Sisa frame videonya diproses dulu, lalu diputar tersinkron dari detik yang sama.`;
    return `Perangkat ini terlalu lambat untuk ${apa} (deteksinya butuh ${angka(sibuk(this.perluDeteksi, this.ms, 1), 2)} detik untuk tiap ${angka(1 / this.cepat, 2)} detik putar), jadi videonya diproses dulu, lalu diputar tersinkron.`;
  }
  // Banyak lengan yang masih butuh deteksi: kamera selalu, video selama framenya belum lengkap.
  get perluDeteksi() { return this.lengan.filter(l => !l.ulang || frameKurang(l.simpanan, l.sumber.panjang).length).length; }
  get terlaluLambat() { return sibuk(this.perluDeteksi, this.ms, this.cepat) > BATAS_SIBUK; }

  // Waktu berjalan sampai kisi q: pakai hasil yang sudah ada, dan deteksi yang belum.
  lewati(l, q) {
    let ada = null, giliran = null;
    for (let x = Math.max(l.kisi + 1, q - KISI); x <= q; x++) {
      if (l.ulang && l.simpanan[this.kunci(l, x)]) ada = x;
      else if (x % (KISI / this.laju) === 0) giliran = x;
    }
    l.kisi = q;
    if (ada !== null) this.pakai(l, l.simpanan[this.kunci(l, ada)], ada);
    if (giliran === null || l.sumber.video.seeking) return;
    if (giliran === q) this.cuplik(l, q); else this.catatLewat(true); // halaman sempat tersendat
  }
  catatLewat(lewat) { this.terlewat = [...this.terlewat, lewat].slice(-PERIKSA_LEWAT); }
  async cuplik(l, q) {
    const k = l.ulang ? this.kunci(l, q) : null;
    this.catatLewat(l.sibuk);
    if (l.sibuk) return;
    l.sibuk = true;
    try {
      const kotak = await this.deteksi(await potret(l.sumber.video));
      if (k !== null) l.simpanan[k] = kotak;
      if (this.keadaan === "jalan" || this.keadaan === "jeda") this.pakai(l, kotak, q);
    } catch (e) { this.gagal(e); }
    l.sibuk = false;
  }
  pakai(l, kotak, q) { Object.assign(l, { kini: kotak, sejak: q / KISI + this.geser(this.lengan.indexOf(l)), lukis: "" }); l.nilai = nilaiLengan(this.sim, l, kotak); this.catatMuatan(l, q, l.nilai.beban); }

  // Ditutup pengguna, atau gagal. Halaman juga memanggil gagal() kalau kameranya terputus.
  get selesai() { return this.tutupkah || this.keadaan === "gagal"; }
  gagal(e) {
    if (this.selesai) return;
    console.error(e);
    this.atur(false);
    this.keadaan = "gagal";
    this.tandai();
    this.pesan(`Deteksi berhenti: ${e.message}. Tekan Hentikan, lalu mulai lagi.`, { salah: true });
  }

  // ---------------------------------------------------------------- jalannya waktu
  async mulai() {
    this.susunSimpang();
    try {
      this.lengan.forEach(l => { if (!l.ulang) l.sumber.mulai(1); }); // gambar kamera harus yang terbaru
      if (this.terlaluLambat) await this.lengkapi(this.alasanLambat());
      // Lampu baru mulai setelah tiap lengan punya hitungan detik pertama.
      for (const [i, l] of this.lengan.entries()) {
        if (this.selesai) return;
        this.pesan(`Menyiapkan ${l.nama}...`);
        const ada = l.ulang && l.simpanan[0];
        const kotak = ada || await this.deteksi(l.ulang ? await this.ambil([l, i, 0]) : await potret(l.sumber.video));
        if (l.ulang) l.simpanan[0] = kotak;
        this.pakai(l, kotak, 0);
        l.kisi = 0;
      }
    } catch (e) { return this.gagal(e); }
    if (this.selesai) return;
    this.keadaan = "jeda";
    this.atur(true);
  }

  // Pindah dari "deteksi sambil diputar" ke "proses dulu", lalu lanjut dari detik yang sama.
  async beralih(tertinggal) {
    const jalan = this.keadaan === "jalan";
    try { await this.lengkapi(this.alasanLambat(tertinggal)); } catch (e) { return this.gagal(e); }
    if (this.selesai) return;
    this.keadaan = "jeda";
    this.lengan.forEach(l => { if (!l.ulang) return; const q = Math.max(0, l.kisi - l.kisi % KISI); this.pakai(l, l.simpanan[this.kunci(l, q)], q); });
    if (jalan && !this.lengan.some(this.salah)) this.atur(true); else { this.tandai(); this.ketMode(); this.tulis(); }
  }

  atur(jalan) {
    if (!["jalan", "jeda"].includes(this.keadaan) || jalan === (this.keadaan === "jalan")) return;
    if (jalan && this.lengan.some(this.salah)) return this.berubah();
    this.keadaan = jalan ? "jalan" : "jeda";
    this.tandai();
    this.lengan.forEach(l => { l.sumber.selaras(this.t, this.cepat); if (jalan) l.sumber.mulai(this.cepat); else l.sumber.jeda(); });
    this.ketMode();
    if (!jalan) return;
    const putaran = this.putaran = (this.putaran ?? 0) + 1;
    let lalu = performance.now();
    const langkah = kini => {
      if (this.keadaan !== "jalan" || putaran !== this.putaran || this.tutupkah) return;
      const dt = Math.max(0, Math.min(0.25, (kini - lalu) / 1000));
      lalu = kini;
      this.maju(dt);
      requestAnimationFrame(langkah);
    };
    requestAnimationFrame(langkah);
  }

  aturCepat(v) {
    this.cepat = v;
    if (this.keadaan === "jalan") this.lengan.forEach(l => l.sumber.mulai(v));
    if (["jalan", "jeda"].includes(this.keadaan)) {
      if (this.terlaluLambat && this.belum().length) this.beralih(); else this.ketMode();
    }
  }

  maju(dt) {
    const macet = this.lengan.some(l => l.sumber.macet), dulu = this.macet;
    this.macet = macet ? dulu + dt : 0;
    if (this.macet > MACET_MAKS) { // semua menunggu video yang belum siap, supaya tetap selaras
      if (dulu <= MACET_MAKS) this.lengan.forEach(l => { if (l.ulang) l.sumber.jeda(); });
      if (dulu <= MACET_LAPOR && this.macet > MACET_LAPOR) this.pesan(`Menunggu gambar dari ${this.lengan.filter(l => l.sumber.macet).map(l => l.nama).join(" dan ")}. Simulasinya berhenti sementara.`);
      return;
    }
    if (dulu > MACET_MAKS) { this.lengan.forEach(l => l.sumber.mulai(this.cepat)); this.ketMode(); }
    this.t += dt * this.cepat;
    this.lengan.forEach((l, i) => {
      l.sumber.selaras(this.t, this.cepat);
      const q = Math.max(0, Math.floor((this.t - this.geser(i)) * KISI + 1e-6));
      if (q > l.kisi) this.lewati(l, q);
    });
    const lewat = this.terlewat.filter(Boolean).length;
    if (lewat >= LEWAT_MAKS && this.laju > 1) { // turun dulu satu tingkat
      Object.assign(this, { terlewat: [], lajuMaks: LAJU_FRAME.find(r => r < this.laju), cobaNaik: performance.now() + NAIK_LAGI });
      this.aturLaju();
    } else if (lewat >= LEWAT_MAKS) {
      this.terlewat = [];
      if (this.belum().length) return this.beralih(true);
      this.ketLewat = performance.now() + NAIK_LAGI; // tinggal kamera: framenya dilewati
      this.ketMode();
    } else if (this.ketLewat && performance.now() > this.ketLewat) { this.ketLewat = 0; this.ketMode(); }
    while (this.simulasi.t <= Math.floor(this.t)) {
      const baru = this.simulasi.detik(this.lengan.map(l => ({ jumlah: l.nilai.jumlah, T: l.T, lajur: l.lajur, kapasitas: l.kapasitas })), this.f);
      if (baru) this.tulisCatatan();
      this.aturLaju();
    }
    this.tulis();
  }

  ketMode() {
    if (this.keadaan === "jeda") return this.pesan("Dijeda.");
    const laju = `${this.laju} frame per detik tiap lengan`;
    if (!this.bisaUlang) return this.pesan([`Mendeteksi langsung dari ${this.sumber}, ${this.ketLewat ? "paling banyak " : ""}${laju}.`,
      this.diproses && "Videonya sudah diproses dulu, supaya waktu deteksinya cukup untuk kamera.",
      this.ketLewat && "Perangkat ini tidak sempat mendeteksi semua frame kamera, jadi yang tidak terkejar dilewati."].filter(Boolean).join(" "));
    this.lengkap = !this.belum(this.laju).length;
    this.pesan(this.diproses ? "Video sudah diproses dulu, karena perangkat ini tidak sempat mendeteksi sambil memutar. Sekarang video, kotak, dan lampunya diputar tersinkron."
      : this.lengkap ? `Semua frame sudah dideteksi, ${laju}. Putaran berikutnya memakai hasil yang sama.`
        : `Mendeteksi sambil memutar video, ${laju}.`);
  }

  // ---------------------------------------------------------------- tampilan
  tulisUlang() { this.kunciTulis = ""; this.tulis(); }
  tulis() {
    const { t, simulasi, simulasi: { fase, jumlah, beban }, lengan } = this;
    if (!fase) return;
    const { tahap, sisa } = simulasi.lampu(t);
    const k = { tahap, sisa, lengan: lengan.map((l, i) => ({ nama: l.nama, antrean: jumlah[i], S: beban[i] / l.kapasitas, lampu: i === fase.lengan ? tahap : "merah" })) };
    this.q(".simpang").classList.remove("belum-mulai");
    this.gambar(k, t, simulasi);
    this.lukis();
    const kunci = `${Math.floor(t)} ${lengan.map(l => [l.sejak, l.nilai.S, l.T, l.kapasitas])}`;
    if (kunci === this.kunciTulis) return;
    this.kunciTulis = kunci;
    if (this.keadaan === "jalan" && !this.lengkap && !this.diproses && this.bisaUlang && !this.belum(this.laju).length) this.ketMode();
    this.q(".jam").textContent = `Menit ${menit(t)}`;
    this.q(".fase").textContent = `${lengan[fase.lengan].nama} ${namaTahap(k)}, sisa ${sisa} detik`;
    this.q(".mengapa").textContent = `Hijau ${fase.hijau} detik: antrean ${angka(fase.beban)} kendaraan berbobot / ${angka(fase.laju)} per detik = ${angka(fase.beban / fase.laju, 0)} detik, dibatasi ${this.sim.hijau_min} sampai ${this.sim.hijau_maks}. Dipilih karena ${alasanLampu(fase)}.`;
    const riwayat = simulasi.riwayat.slice(-RIWAYAT), maks = Math.max(1, ...riwayat.flat()), grafikBaru = simulasi.t !== this.tGrafik;
    this.tGrafik = simulasi.t;
    const { f } = this;
    this.q(".f-nilai").textContent = `f = ${angka(f, 2)}${f < 1 ? ":" : ""}`;
    this.q(".f-label").hidden = f === 1;
    this.q(".f-ket").textContent = this.ketF();
    let berat = 0;
    lengan.forEach((l, i) => {
      const { lampu, S } = k.lengan[i], n = l.nilai, tingkat = tingkatDari(n.S, this.sim.ambang);
      l.mini.className = `lampu-mini ${lampu}`;
      l.lampu.textContent = lampu === "merah" ? "merah" : `${lampu}, ${sisa} detik`;
      KELAS.forEach((kelas, j) => { l.dd[j].textContent = n.jumlah[kelas]; });
      l.S.textContent = angka(n.S, 2);
      l.tingkat.innerHTML = pil(tingkat);
      const masuk = n.beban / l.T * f, keluar = this.sim.mu * l.lajur;
      berat += this.rataBeban(l) / l.T * f / keluar;
      l.antre.textContent = Math.round(jumlah[i]);
      l.sAntre.textContent = `S antrean ${angka(S, 2)}`;
      l.batang.className = tingkatDari(S, this.sim.ambang);
      l.batang.style.width = `${Math.min(100, S * 100).toFixed(1)}%`;
      l.arusKet.textContent = `Datang ${angka(masuk, 2)} berbobot per detik (${angka(n.beban, 2)} di ROI / ${angka(l.T)} detik${f === 1 ? "" : ` × f ${angka(f, 2)}`}); keluar sampai ${angka(keluar)} saat hijau.`;
      if (grafikBaru) this.q(".antre-riwayat > div").children[i].innerHTML = percik(riwayat.map(r => r[i]), `${l.nama}: ${Math.round(jumlah[i])}`, { maks });
    });
    // Lampu bergantian, dan sebagian waktunya habis untuk kuning dan semua merah.
    const { hijau_maks: hijau, kuning, semua_merah: merah } = this.sim, persenBeban = berat * (hijau + kuning + merah) / hijau * 100, jenuh = this.q(".jenuh");
    jenuh.hidden = persenBeban <= 100;
    jenuh.textContent = `Kedatangan sekitar ${angka(persenBeban, 0)}% dari yang sanggup dilayani satu lampu yang bergantian, jadi antrean akan terus memanjang.${this.caraF === "otomatis" ? "" : " Pilih Otomatis untuk menguranginya."}`;
  }

  tulisCatatan() {
    const { simulasi: { fase }, lengan } = this, e = document.createElement("li");
    e.innerHTML = `<time>${menit(fase.mulai)}</time><span><strong>${lengan[fase.lengan].nama} hijau ${fase.hijau} dtk</strong>: ${alasanLampu(fase)}</span>`;
    const daftar = this.q(".catatan-lampu");
    daftar.prepend(e);
    if (daftar.children.length > 100) daftar.lastChild.remove();
  }

  // Kotak di atas video. Digambar ulang hanya kalau isinya berubah.
  lukis() {
    const skala = Math.min(2, devicePixelRatio || 1);
    for (const l of this.lengan) {
      const L = Math.round(l.kanvas.clientWidth * skala), T = Math.round(l.kanvas.clientHeight * skala);
      const pudar = Math.max([, 2, 5, 7][this.laju], 10 - Math.round(16 * Math.max(0, this.t - l.sejak))); // per sepuluh
      const kunci = [L, T, pudar, !!l.kini].join();
      if (kunci === l.lukis || !L) continue;
      l.lukis = kunci;
      if (l.kanvas.width !== L || l.kanvas.height !== T) { l.kanvas.width = L; l.kanvas.height = T; }
      const g = l.kanvas.getContext("2d"), x = L / l.lebar, y = T / l.tinggi;
      g.clearRect(0, 0, L, T);
      gambarRoi(g, l.roi, L, T, false);
      if (!l.kini) continue;
      g.globalAlpha = pudar / 10;
      g.lineWidth = Math.max(1.5, L / 280);
      for (const o of l.nilai.kotak) { g.strokeStyle = o.dalam ? "#00c800" : "#f00"; g.strokeRect(o.x1 * x, o.y1 * y, (o.x2 - o.x1) * x, (o.y2 - o.y1) * y); }
      g.globalAlpha = 1;
    }
  }

  // ---------------------------------------------------------------- perubahan dari luar
  // Panggil setelah ROI, lajur, kapasitas, atau T berubah. Fase yang sedang berjalan tetap;
  // kedatangan memakai isian baru mulai detik berikutnya, lampu mulai keputusan berikutnya.
  berubah() {
    if (!["jalan", "jeda"].includes(this.keadaan)) return;
    const salah = this.lengan.map(l => [l, this.salah(l)]).filter(([, m]) => m);
    if (salah.length) {
      this.atur(false);
      return this.pesan(`Dijeda: ${salah.map(([l, m]) => `${l.nama} ${m}`).join("; ")}. Perbaiki di bagian 1, lalu tekan Lanjutkan.`, { salah: true });
    }
    this.lengan.forEach(l => { if (String(l.roi) !== l.roiMuatan) this.isiMuatan(l); if (l.kini) l.nilai = nilaiLengan(this.sim, l, l.kini); l.lukis = ""; });
    if (this.keadaan === "jeda") this.pesan("Dijeda.");
    this.susunSimpang();
    this.tulisUlang();
  }

  tutup() {
    this.tutupkah = true;
    this.sadap.abort();
    this.lengan.forEach(l => l.sumber.jeda());
    this.wadah.innerHTML = "";
  }
}
