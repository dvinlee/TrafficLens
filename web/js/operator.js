// Halaman Kendali Operator. Hanya dimuat untuk akun operator: middleware.js menjawab 403
// untuk akun lain. Kendalinya simulasi di browser ini, jadi tidak ada data di server.
"use strict";

const RENTANG = [10, 120]; // batas hijau yang boleh diatur, kebijakan prototipe
const ALASAN_OPERATOR = { override: "didahulukan operator", manual: "dipilih operator" };

// Penyimpanan browser bisa dimatikan pengguna; halaman tetap harus jalan.
const ingatan = {
  ambil(kunci, bawaan) { try { return JSON.parse(localStorage.getItem(kunci)) ?? bawaan; } catch { return bawaan; } },
  simpan(kunci, nilai) { try { localStorage.setItem(kunci, JSON.stringify(nilai)); } catch { /* tidak disimpan */ } },
};

// Isi halaman dan menunya ada di berkas ini, bukan di index.html, supaya akun pengguna
// tidak menerimanya dari server.
const ISI_OPERATOR = `
    <header class="page-heading">
      <div><h1>Kendali operator</h1>
        <p class="subheading">Coba kendalikan simpang virtual sendiri, satu fase setiap kali tombol ditekan.</p></div>
      <div class="label-baris"><span class="label simulasi">SIMULASI</span><span class="label percobaan">PERCOBAAN</span></div>
    </header>
    <div class="kotak-info"><strong>Percobaan, bukan hasil W4.</strong> Angka di halaman ini dihitung di browser dan berubah menurut pilihan Anda. Hasil resmi ada di halaman <a href="#simulasi">Simulasi</a>.</div>
    <article class="panel kendali-simulasi">
      <div><span class="nama-pilihan">Beban lalu lintas</span><div class="pilihan" id="opBeban" role="group" aria-label="Beban lalu lintas"></div></div>
      <div><span class="nama-pilihan">Batas hijau minimum dan maksimum</span>
        <div class="baris-angka"><input type="number" id="opMin" aria-label="Hijau minimum, detik"> sampai <input type="number" id="opMaks" aria-label="Hijau maksimum, detik"> detik</div>
        <p class="catatan" id="opBatasKet"></p></div>
    </article>
    <div class="metric-grid tiga" id="opHasil"></div>
    <div class="content-grid">
      <article class="panel">
        <div class="panel-heading"><div><h2 id="opJam"></h2><p id="opTerakhir"></p></div><button class="btn btn-kecil" id="opUlang" type="button">Ulang dari awal</button></div>
        <div class="simpang" id="opSimpang"></div>
      </article>
      <article class="panel">
        <span class="nama-pilihan">Mode</span>
        <div class="pilihan" id="opMode" role="group" aria-label="Mode"></div>
        <div class="saran" id="opSaran"></div>
        <div id="opOtomatis">
          <span class="nama-pilihan">Override: dahulukan satu lengan</span>
          <div class="pilihan kecil" id="opDahulukan" role="group" aria-label="Override lengan"></div>
          <p class="catatan" id="opDahulukanKet"></p>
        </div>
        <div id="opManual" hidden>
          <span class="nama-pilihan">Lengan yang diberi hijau</span>
          <div class="pilihan kecil" id="opPilih" role="group" aria-label="Lengan yang diberi hijau"></div>
          <label class="nama-pilihan jarak" for="opHijau">Lama hijau (<span id="opHijauKet"></span>)</label>
          <div class="baris-angka"><input type="number" id="opHijau"> detik <button class="btn btn-kecil" id="opIkut" type="button">Pakai rekomendasi</button></div>
        </div>
        <p class="galat kecil" id="opPesan" role="alert" hidden></p>
        <div class="tombol-baris"><button class="btn btn-primary" id="opJalan" type="button">Jalankan fase</button><button class="btn btn-kecil" id="opSepuluh" type="button">Jalankan 10 fase</button></div>
        <p class="catatan">Setiap fase selalu diikuti kuning dan semua merah. Batas hijau berlaku di semua mode. Rekomendasinya berasal dari aturan varian B, bukan AI; AI hanya dipakai untuk mendeteksi kendaraan di video.</p>
      </article>
    </div>
    <article class="panel"><div class="panel-heading"><div><h2>Kepadatan tiap lengan</h2></div></div><div id="opLengan"></div></article>
    <article class="panel">
      <div class="panel-heading"><div><h2>Catatan tindakan</h2><p>Disimpan di browser ini saja, tidak dikirim ke mana pun.</p></div>
        <div class="tombol-baris rapat"><button class="btn btn-kecil" id="opUnduh" type="button">Unduh CSV</button><button class="btn btn-kecil" id="opHapus" type="button">Hapus</button></div></div>
      <div id="opCatatan"></div>
    </article>
`;
function pasangOperator() {
  const bagian = Object.assign(document.createElement("section"), { className: "page", id: "operator", innerHTML: ISI_OPERATOR });
  ambil("deteksi").before(bagian);
  document.querySelector(".nav-grup.simulasi").insertAdjacentHTML("beforeend",
    '<a class="nav-item" href="#operator"><svg><use href="#i-operator"/></svg><span>Kendali Operator</span></a>');
  HALAMAN.operator = ["Kendali Operator", halamanOperator];
}

// ------------------------------------------------------------------ Catatan
const catatan = {
  KUNCI: "trafficlens-catatan", MAKS: 500,
  baris: [],
  muat() { const b = ingatan.ambil(this.KUNCI, []); this.baris = Array.isArray(b) ? b : []; },
  tambah(simulasi, tindakan, rincian) {
    this.baris.push({ waktu: new Date().toISOString(), simulasi: menit(simulasi), tindakan, rincian });
    this.baris = this.baris.slice(-this.MAKS);
    ingatan.simpan(this.KUNCI, this.baris);
    this.tampil();
  },
  hapus() { this.baris = []; ingatan.simpan(this.KUNCI, []); this.tampil(); },
  tampil() {
    ambil("opUnduh").disabled = ambil("opHapus").disabled = !this.baris.length;
    isi("opCatatan", this.baris.length
      ? tabel(["Jam", "Menit simulasi", "Tindakan", "Rincian"], this.baris.slice(-50).reverse().map(b =>
        [aman(new Date(b.waktu).toLocaleTimeString("id-ID")), aman(b.simulasi), aman(b.tindakan), aman(b.rincian)]), { angkaMulai: 9 })
        + (this.baris.length > 50 ? `<p class="catatan">50 dari ${this.baris.length} catatan terakhir. Unduhan berisi semuanya.</p>` : "")
      : '<p class="catatan">Belum ada tindakan. Yang dicatat hanya tindakan operator, bukan fase otomatis.</p>');
  },
  csv() {
    const kutip = s => `"${String(s).replaceAll('"', '""')}"`;
    return "\ufeff" + [["keterangan", "waktu", "menit_simulasi", "tindakan", "rincian"],
      ...this.baris.map(b => ["PERCOBAAN simulasi", b.waktu, b.simulasi, b.tindakan, b.rincian])]
      .map(r => r.map(kutip).join(",")).join("\r\n") + "\r\n";
  },
  unduh() {
    const alamat = URL.createObjectURL(new Blob([this.csv()], { type: "text/csv;charset=utf-8" }));
    Object.assign(document.createElement("a"), { href: alamat, download: "catatan_operator_percobaan.csv" }).click();
    setTimeout(() => URL.revokeObjectURL(alamat), 1000);
  },
};

// ------------------------------------------------------------------ Halaman
async function halamanOperator() {
  const [sim, datang] = await Promise.all([muat("simulasi"), muat("kedatangan")]);
  const gambar = buatSimpang(ambil("opSimpang"), sim);
  const susun = () => susunArus(sim, datang, f, (t, i) => p.riwayat[t].antrean[i], p.fase, p.t);
  const nama = i => sim.lengan[i].nama;
  let f = sim.f, p, arus, acuan, mode = "otomatis", dahulukan = null, pilih = null, gerak = 0, detikLalu = -1;

  const alasanTeks = a => ALASAN[a] || ALASAN_OPERATOR[a];

  // Varian B otomatis tanpa campur tangan, pada kedatangan yang sama.
  function jalankanAcuan() {
    const a = new Percobaan(sim, datang, f);
    while (!a.selesai) { const s = a.saran(); a.jalankan(s.lengan, s.hijau, s.alasan); }
    return a.riwayat;
  }

  // waktu boleh pecahan detik; angkanya dari detik yang sedang berjalan.
  function gambarDetik(waktu, fase) {
    const t = fase ? Math.floor(waktu) + 1 : waktu;
    const r = t > 0 ? p.riwayat[t - 1] : null, lewat = fase ? t - 1 - fase.mulai : 0;
    const tahap = !fase ? "siap" : lewat < fase.hijau ? "hijau" : lewat < fase.hijau + sim.kuning ? "kuning" : "merah";
    const k = {
      aktif: fase?.lengan, tahap,
      sisa: !fase ? null : tahap === "hijau" ? fase.hijau - lewat : fase.hijau + sim.kuning - lewat,
      lengan: sim.lengan.map((l, i) => {
        const S = r ? r.beban[i] / l.C : 0;
        return { nama: l.nama, antrean: r ? r.antrean[i] : 0, S, tingkat: tingkatDari(S, sim.ambang),
          lampu: fase && i === fase.lengan && tahap !== "merah" ? tahap : "merah" };
      }),
    };
    gambar(k, waktu, arus);
    if (t === detikLalu && fase) return;
    detikLalu = t;
    isi("opLengan", daftarLengan(k, sim.ambang));
    ambil("opJam").textContent = `Menit ${menit(t)} dari 60.00`;
  }

  function tampilHasil() {
    const t = p.t, milik = p.rataTunggu, b = t ? acuan[t - 1].rata : null;
    const beda = t ? milik - b : 0;
    const jarang = r => r.filter((_, i) => i % Math.ceil(t / 60 || 1) === 0).map(x => x.rata ?? 0);
    isiKartu("opHasil", [
      { judul: "Rata-rata tunggu percobaan ini", nilai: t ? angka(milik) : "-", satuan: "detik", percik: percik(jarang(p.riwayat), "sejak menit 00.00"), kaki: "PERCOBAAN, bukan hasil W4" },
      { judul: "Varian B otomatis, waktu yang sama", nilai: t ? angka(b) : "-", satuan: "detik", percik: percik(jarang(acuan.slice(0, t)), "sejak menit 00.00"), kaki: `Batas hijau ${sim.hijau_min} sampai ${sim.hijau_maks} detik` },
      { judul: "Selisih", nilai: t ? (beda > 0.05 ? "+" : "") + angka(Math.abs(beda) < 0.05 ? 0 : beda) : "-", satuan: "detik",
        kaki: !t ? "Jalankan fase pertama" : Math.abs(beda) < 0.05 ? "Sama dengan varian B otomatis" : beda > 0 ? "Percobaan ini lebih lama" : "Percobaan ini lebih singkat" },
    ]);
  }

  // Tombol dan rekomendasi untuk keputusan berikutnya.
  function tampilKendali() {
    const selesai = p.selesai, s = selesai ? null : p.saran(), manual = mode === "manual";
    isi("opSaran", selesai ? "<strong>Satu jam simulasi selesai.</strong> Tekan Ulang dari awal untuk mencoba lagi."
      : `<span>Rekomendasi sistem</span><strong>${nama(s.lengan)}, hijau ${s.hijau} detik</strong><span>Karena ${alasanTeks(s.alasan).replace(" saat itu", "")}.</span>`);
    ambil("opOtomatis").hidden = manual;
    ambil("opManual").hidden = !manual;
    ambil("opSepuluh").hidden = manual;
    for (const id of ["opJalan", "opSepuluh"]) ambil(id).disabled = selesai;
    if (selesai) return;
    if (!manual) {
      pilihan("opDahulukan", [{ nilai: null, teks: "Tidak ada" }, ...sim.lengan.map((l, i) => ({ nilai: i, teks: l.nama }))], dahulukan,
        v => { dahulukan = v; tampilKendali(); });
      ambil("opDahulukanKet").textContent = dahulukan === null ? "Fase berikutnya mengikuti rekomendasi."
        : `Fase berikutnya ${nama(dahulukan)}, hijau ${p.hijauUntuk(dahulukan)} detik dari aturan varian B. Sesudah itu kembali otomatis.`;
    } else {
      if (pilih === null) { pilih = s.lengan; ambil("opHijau").value = s.hijau; }
      pilihan("opPilih", sim.lengan.map((l, i) => ({ nilai: i, teks: l.nama })), pilih, v => { pilih = v; tampilKendali(); });
      Object.assign(ambil("opHijau"), { min: p.min, max: p.maks });
      ambil("opHijauKet").textContent = `${p.min} sampai ${p.maks} detik`;
    }
  }

  function tampil() { gambarDetik(p.t, null); tampilHasil(); tampilKendali(); pesan(""); }
  function pesan(teks) { ambil("opPesan").textContent = teks; ambil("opPesan").hidden = !teks; }

  // Putar fase yang baru dijalankan dalam waktu singkat, lalu tampilkan hasilnya.
  function putar(fase, dari, ke) {
    const giliran = ++gerak;
    if (gerakKurang) return tampil();
    tampilHasil();
    tampilKendali();
    const mulai = performance.now(), lama = 2600;
    const langkah = kini => {
      if (giliran !== gerak) return;
      const t = dari + Math.max(0, kini - mulai) / lama * (ke - dari);
      if (t >= ke) { gambarDetik(ke, null); return; }
      gambarDetik(t, fase);
      requestAnimationFrame(langkah);
    };
    requestAnimationFrame(langkah);
  }

  function satuFase() {
    const s = p.saran(), dari = p.t;
    if (mode === "manual") {
      const hijau = ambil("opHijau").valueAsNumber;
      try { p.jalankan(pilih, hijau, "manual"); } catch (e) { pesan(`${e.message}.`); return null; }
      const sama = pilih === s.lengan && hijau === s.hijau;
      catatan.tambah(dari, "Fase manual", `${nama(pilih)} hijau ${hijau} detik; rekomendasi ${nama(s.lengan)} ${s.hijau} detik${sama ? " (sama)" : ""}`);
      pilih = null;
    } else if (dahulukan !== null) {
      const hijau = p.hijauUntuk(dahulukan);
      p.jalankan(dahulukan, hijau, "override");
      catatan.tambah(dari, "Override", `${nama(dahulukan)} hijau ${hijau} detik; rekomendasi ${nama(s.lengan)} ${s.hijau} detik`);
      dahulukan = null;
    } else {
      p.jalankan(s.lengan, s.hijau, s.alasan);
    }
    return { fase: p.fase.at(-1), dari };
  }

  function jalankan(kali) {
    pesan("");
    let hasil = null, awal = p.t;
    for (let i = 0; i < kali && !p.selesai; i++) { hasil = satuFase(); if (!hasil) return; }
    if (!hasil) return;
    const { fase } = hasil;
    arus = susun();
    isi("opTerakhir", `Fase terakhir: <strong>${nama(fase.lengan)}, hijau ${fase.hijau} detik</strong>, ${alasanTeks(fase.alasan)}.`);
    putar(fase, kali === 1 ? awal : hasil.dari, p.t);
  }

  function mulaiUlang() {
    gerak++;
    const batas = p && [p.min, p.maks];
    p = new Percobaan(sim, datang, f);
    if (batas) [p.min, p.maks] = batas;
    arus = susun();
    dahulukan = pilih = null;
    isi("opTerakhir", "Belum ada fase yang dijalankan.");
    tampil();
  }

  function ubahBatas() {
    const min = ambil("opMin").valueAsNumber, maks = ambil("opMaks").valueAsNumber;
    const sah = [min, maks].every(v => Number.isInteger(v) && v >= RENTANG[0] && v <= RENTANG[1]) && min <= maks;
    if (!sah) {
      pesan(`Batas hijau harus bilangan bulat ${RENTANG[0]} sampai ${RENTANG[1]} detik, dan minimum tidak boleh lebih besar dari maksimum.`);
      ambil("opMin").value = p.min;
      ambil("opMaks").value = p.maks;
      return;
    }
    if (min === p.min && maks === p.maks) return;
    catatan.tambah(p.t, "Batas hijau diubah", `${p.min}-${p.maks} menjadi ${min}-${maks} detik`);
    Object.assign(p, { min, maks });
    pilih = null;
    tampil();
  }

  pilihan("opBeban", sim.beban.map(b => ({ nilai: b.f, teks: `${namaBeban[b.f]} <small>f = ${angka(b.f, 2)}</small>` })), f, v => {
    if (v === f) return;
    catatan.tambah(p.t, "Beban diganti", `f ${angka(f, 2)} menjadi ${angka(v, 2)}, simulasi diulang`);
    f = v;
    acuan = jalankanAcuan();
    mulaiUlang();
  });
  pilihan("opMode", [{ nilai: "otomatis", teks: "Otomatis" }, { nilai: "manual", teks: "Manual" }], mode, v => {
    if (v === mode) return;
    mode = v;
    dahulukan = pilih = null;
    catatan.tambah(p.t, "Mode diganti", v === "manual" ? "Otomatis menjadi Manual" : "Manual menjadi Otomatis");
    pesan("");
    tampilKendali();
  });
  for (const [id, nilai] of [["opMin", sim.hijau_min], ["opMaks", sim.hijau_maks]]) {
    Object.assign(ambil(id), { min: RENTANG[0], max: RENTANG[1], value: nilai });
    ambil(id).addEventListener("change", ubahBatas);
  }
  ambil("opBatasKet").textContent = `Boleh ${RENTANG[0]} sampai ${RENTANG[1]} detik. Rentang ini kebijakan prototipe, bukan standar.`;
  ambil("opJalan").addEventListener("click", () => jalankan(1));
  ambil("opSepuluh").addEventListener("click", () => jalankan(10));
  ambil("opIkut").addEventListener("click", () => { pilih = null; tampilKendali(); });
  ambil("opUlang").addEventListener("click", () => { if (p.t) catatan.tambah(p.t, "Simulasi diulang", "Kembali ke menit 00.00"); mulaiUlang(); });
  ambil("opUnduh").addEventListener("click", () => catatan.unduh());
  ambil("opHapus").addEventListener("click", () => { if (confirm("Hapus semua catatan tindakan di browser ini?")) catatan.hapus(); });

  catatan.muat();
  catatan.tampil();
  acuan = jalankanAcuan();
  mulaiUlang();
}
