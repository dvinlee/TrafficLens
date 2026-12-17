// Isi halaman, kecuali Kendali Operator. Semua angka hasil dibaca dari data/*.json.
"use strict";

const LAMPU = {
  B: { nama: "Adaptif B", ket: "rumus utama" },
  A: { nama: "Adaptif A", ket: "rumus lama" },
  best: { nama: "Tetap terbaik", ket: "" },
  reference: { nama: "Tetap 30 detik", ket: "acuan" },
};
const namaBeban = { 0.15: "Rendah", 0.2: "Normal", 0.25: "Tinggi" };
const berkasJejak = f => `jejak_${String(Math.round(f * 100)).padStart(3, "0")}`;
const NAMA_KELAS = { car: "Mobil", motorcycle: "Motor", bus: "Bus", truck: "Truk", total: "Semua" };

// Pemutar yang sedang terbuka dihentikan saat pindah halaman.
const pemutar = {};
// Fungsi gambar ulang tiap halaman, dipakai saat ukuran jendela berubah.
const gambarUlang = {};

// ---------------------------------------------------------------- Dashboard
async function halamanDashboard() {
  const [sim, pre, datang] = await Promise.all(["simulasi", "prediksi", "kedatangan"].map(muat));
  const jejak = (await muat(berkasJejak(sim.f))).lampu.B;
  const arus = arusJejak(sim, datang, sim.f, jejak);
  const gambar = buatSimpang(ambil("dashSimpang"), sim, { rinci: true });
  const antreTotal = jejak.antrean.map(a => a.reduce((x, y) => x + y, 0) / 10);
  const terpadat = jejak.beban.map(b => Math.max(...b.map((v, i) => v / 10 / sim.lengan[i].C)));
  let k = null;
  const kartuHasil = sim.beban.find(b => b.f === sim.f);

  const tampil = t => {
    k = keadaan(sim, jejak, t);
    const padat = k.lengan.reduce((a, b) => (b.S > a.S ? b : a)), dari = Math.max(0, t - 300);
    const lalu = deret => deret.slice(dari, t + 1).filter((_, i) => i % 5 === 0);
    isiKartu("dashKartu", [
      { judul: "Kendaraan antre", nilai: Math.round(antreTotal[t]), satuan: "di 4 lengan", percik: percik(lalu(antreTotal), "5 menit terakhir"), kaki: "Hasil simulasi, bukan hitungan video" },
      { judul: "Rata-rata tunggu sejauh ini", nilai: angka(arus.rata[t]), satuan: "detik", percik: percik(lalu(arus.rata), "5 menit terakhir"), kaki: `Satu jam penuh: ${angka(kartuHasil.lampu.B.tunggu)} detik` },
      { judul: "S tertinggi", nilai: angka(padat.S, 2), satuan: `${padat.nama}, ${padat.tingkat}`, percik: percik(lalu(terpadat), "5 menit terakhir"), kaki: "S = antrean berbobot / kapasitas C" },
      { judul: "Lama hijau fase ini", nilai: k.fase.hijau, satuan: "detik", percik: percik(jejak.fase.slice(Math.max(0, k.nomor - 12), k.nomor).map(p => p.hijau), "12 fase terakhir", { batang: true }), kaki: `Batasnya ${sim.hijau_min} sampai ${sim.hijau_maks} detik` },
    ]);
    ambil("dashWaktu").textContent = `Menit ${menit(t)} dari 60.00`;
    ambil("dashFase").textContent = `${sim.lengan[k.aktif].nama} ${namaTahap(k)}, sisa ${k.sisa} detik`;
    isi("dashAlasan", `<strong>Mengapa ${sim.lengan[k.aktif].nama}?</strong> Saat fase ini dimulai, ${k.fase.alasan === 1 ? "lengan ini" : ""} ${k.alasan.replace(" saat itu", "")}.`);
  };
  pemutar.dashboard = new Pemutar(sim.detik - 1, ambil("dashPutar"), tampil, t => gambar(k, t, arus));
  pemutar.dashboard.cepat = 3;
  pemutar.dashboard.ke(600);
  if (!gerakKurang) pemutar.dashboard.atur(true);

  const { B, best } = kartuHasil.lampu;
  isiKartu("dashHasil", [
    { judul: "Rata-rata tunggu, lampu adaptif B", nilai: angka(B.tunggu), satuan: "detik (simulasi)",
      percik: percik(arus.rata.filter((_, t) => t % 60 === 59), "rata-rata berjalan selama satu jam"),
      kaki: `Setara dengan lampu tetap terbaik, ${angka(best.tunggu)} detik. Pada beban rendah, B lebih lama.`, ke: "simulasi" },
    { judul: "Galat prediksi besok, M2", nilai: angka(pre.mae.M2, 3), satuan: "skor S (data sintetis)",
      percik: percik(pre.mae_harian.M2, "galat tiap hari uji, 14 hari", { batang: true }),
      kaki: `"Sama seperti minggu lalu" ${angka(pre.mae.minggu_lalu, 3)}. Bukan akurasi di dunia nyata.`, ke: "prediksi" },
  ]);
}

const arusJejak = (sim, datang, f, jejak) =>
  susunArus(sim, datang, f, (t, i) => jejak.antrean[t][i] / 10, jejak.fase, sim.detik);

// ------------------------------------------------------------------ Deteksi
async function halamanDeteksi() {
  const [det, klip] = await Promise.all([muat("deteksi"), muat("klip")]);
  const wadah = ambil("detPemutar");
  // putar: sumber waktu yang sedang dipakai (klip.js); urutan: nomor pembukaan terakhir
  let putar = null, urutan = 0, mengikuti = false, tanpaYoutube = false;
  let kini = klip.klip[0].klip, penunjuk = null, bingkaiLalu = -1, terbanyak = 1;

  isi("detHitungan", det.kelas.map(k => `<div class="kelas"><span>${NAMA_KELAS[k]} <small>bobot ${angka(klip.bobot[k], 2)}</small></span><b>0</b><div class="progres"><i></i></div></div>`).join(""));
  const hitung = [...ambil("detHitungan").children].map(e => ({ b: e.querySelector("b"), bar: e.querySelector("i") }));
  ambil("detBatas").innerHTML = garisBatas(klip.ambang);

  const baris = () => klip.klip.find(k => k.klip === kini);
  const data = () => det.klip[kini];

  function tampilFrame(paksa = false) {
    const d = data(), n = Math.min(d.S.length - 1, Math.floor((putar?.waktu() ?? 0) * d.fps + 1e-3));
    if (n === bingkaiLalu && !paksa) return;
    bingkaiLalu = n;
    const jumlah = d.hitungan[n];
    ambil("detWaktu").textContent = `Detik ${angka(n / d.fps)} dari ${det.detik}`;
    hitung.forEach((e, i) => {
      if (e.b.textContent !== String(jumlah[i])) e.b.textContent = jumlah[i];
      e.bar.style.width = `${jumlah[i] / terbanyak * 100}%`;
    });
    ambil("detS").textContent = angka(d.S[n], 2);
    isi("detTingkat", pil(d.tingkat[n]));
    ambil("detBar").className = d.tingkat[n];
    ambil("detBar").style.width = `${Math.min(100, d.S[n] * 100)}%`;
    penunjuk?.kursor(n / d.fps);
    gambarReplay(ambil("detReplay"), d, n);
  }

  function gambar() {
    terbanyak = Math.max(1, ...data().hitungan.flat());
    ambil("detKet").textContent = `S = jumlah berbobot / C, dengan C = ${baris().C} untuk ${kini}. Garis batas: ${angka(klip.ambang[0])} (sedang) dan ${angka(klip.ambang[1])} (tinggi).`;
    const d = data(), jumlahTinggi = t => d.tingkat.filter(x => x === t).length;
    ambil("detGrafikKet").textContent = `${kini}: ${d.S.length} frame, ${TINGKAT.map(t => `${jumlahTinggi(t)} ${t}`).join(", ")}`;
    penunjuk = grafik(ambil("detGrafik"), {
      x0: 0, x1: det.detik, maks: Math.max(0.5, ...d.S), tinggi: 220, ket: `Skor S klip ${kini} selama 15 detik`,
      seri: [{ warna: WARNA.biru, titik: d.S.map((s, i) => [i / d.fps, s]) }],
      acuan: [{ y: klip.ambang[0], teks: "batas sedang" }, { y: klip.ambang[1], teks: "batas tinggi" }],
      tandaX: [0, 5, 10, 15], formatX: t => `${t} dtk`,
      jelaskan: x => { const i = Math.min(d.S.length - 1, Math.round(x * d.fps)); return { x: i / d.fps, html: `<b>S ${angka(d.S[i], 2)}</b> ${d.tingkat[i]}<br>detik ${angka(i / d.fps)}` }; },
    });
    tampilFrame(true);
  }

  // Pemutar sesuai sumber.json: YouTube, potongan di situs ini, atau replay kotak saja.
  async function buka() {
    const { sumber, klip: nama } = baris(), d = data(), ke = ++urutan, tata = ambil("detTata");
    const youtube = sumber.putar === "youtube", judul = `Video ${nama}, channel ${sumber.channel}`;
    const tutupLama = () => { putar?.tutup(); putar = null; wadah.replaceChildren(); };
    const pakai = baru => { putar = baru; tombol(); ikuti(); if (!gerakKurang && terbuka === "deteksi" && !document.hidden) { baru.atur(true); tombol(); } };
    const replay = (alasan, isolasi) => {
      tutupLama();
      tata.classList.add("hanya-replay");
      isi("detPesan", `${aman(alasan)}. Yang diputar di sini replay kotaknya saja, tanpa gambar videonya.${isolasi ? ' <a href="?youtube#deteksi">Muat ulang dengan pemutar YouTube</a>' : ""}`);
      ambil("detYoutube").textContent = youtube ? "Coba putar dari YouTube" : "Coba lagi";
      ambil("detYoutube").hidden = !sumber.tampil || isolasi === true;
      pakai(new SumberReplay(d.S.length / d.fps));
    };
    tutupLama();
    tombol();
    tata.classList.remove("hanya-replay");
    ambil("detAsal").textContent = youtube ? "Video asli" : "Video dengan kotak YOLO";
    ambil("detYoutube").hidden = true;
    if (!sumber.tampil) return replay("Video klip ini tidak ditampilkan");
    if (youtube && tanpaYoutube) return replay("Anda memilih replay saja");
    isi("detPesan", youtube ? "Memuat pemutar YouTube..." : "Memuat video...");
    try {
      const gagal = e => { if (ke === urutan) replay(e.message); };
      const batal = () => ke !== urutan;
      const baru = youtube ? await SumberYoutube.buka(wadah, { tautan: sumber.tautan, judul, lama: det.detik, gagal, batal }) : await SumberSitus.buka(wadah, { berkas: d.berkas, klip: nama, batal });
      if (ke !== urutan) return baru.tutup();
      isi("detPesan", youtube ? `Hanya ${det.detik} detik pertama yang punya data deteksi, jadi videonya berhenti di situ. Pemutar ini menghubungi YouTube.` : "");
      ambil("detYoutube").textContent = "Pakai replay saja";
      ambil("detYoutube").hidden = !youtube;
      pakai(baru);
    } catch (e) {
      if (ke !== urutan) return;
      if (!(e instanceof TanpaVideo)) console.error(e);
      replay(e.message, e.isolasi);
    }
  }
  // Pemutar YouTube dan video punya tombolnya sendiri; replay memakai tombol ini.
  function tombol() {
    const b = ambil("detPutar");
    b.hidden = !(putar instanceof SumberReplay);
    b.innerHTML = putar?.jalan ? '<svg><use href="#i-jeda"/></svg>Jeda' : '<svg class="penuh"><use href="#i-putar"/></svg>Putar replay';
  }
  // Satu putaran gambar selama halaman ini terbuka; berhenti sendiri saat pindah halaman.
  function ikuti() {
    if (mengikuti) return;
    mengikuti = true;
    const langkah = () => {
      if (!putar || terbuka !== "deteksi") { mengikuti = false; return; }
      tampilFrame();
      requestAnimationFrame(langkah);
    };
    requestAnimationFrame(langkah);
  }
  function pilih(k) {
    kini = k;
    isi("detKredit", `<strong>Video:</strong> ${kredit(baris().sumber)}`);
    ambil("detReplay").style.aspectRatio = `${data().lebar} / ${data().tinggi}`;
    gambar();
    return buka();
  }

  ambil("detPutar").addEventListener("click", () => { putar.atur(!putar.jalan); tombol(); });
  ambil("detYoutube").addEventListener("click", () => {
    if (baris().sumber.putar === "youtube") tanpaYoutube = !(putar instanceof SumberReplay);
    buka();
  });
  pemutar.deteksi = { atur: jalan => { putar?.atur(jalan); tombol(); } }; // dijeda saat pindah halaman
  pilihan("detKlip", klip.klip.map(k => ({ nilai: k.klip, teks: k.klip })), kini, pilih);
  gambarUlang.deteksi = () => { gambar(); ikuti(); };
  await pilih(kini);
}

const BUKTI = "https://github.com/dvinlee/TrafficLens/blob/main/docs/sumber_data/"; // terbuka setelah repo publik
function kredit(s) {
  const kosong = '<span class="belum">belum diisi</span>';
  const tautan = s.tautan && /^https:\/\//.test(s.tautan) ? `<a href="${aman(s.tautan)}" rel="noopener" target="_blank">buka video asli di YouTube</a>` : `tautan ${kosong}`;
  const bukti = s.bukti ? `<a href="${aman(BUKTI + s.bukti)}" rel="noopener" target="_blank">lihat bukti izin</a>` : 'bukti izin <span class="belum">belum ada</span>';
  // Video yang diputar lewat YouTube tidak disalin ke situs ini, jadi tidak memakai izin itu.
  const pakai = s.putar === "youtube" ? "Diputar dari YouTube pemiliknya; tidak disimpan di situs ini." : `Potongan 15 detiknya disimpan di situs ini. Izin: ${aman(s.izin)} (${bukti}).`;
  return `channel ${s.channel ? aman(s.channel) : kosong}, ${tautan}. ${pakai}`;
}

// ------------------------------------------------------------------ Kendali
async function halamanKendali() {
  const s = await muat("simulasi");
  const lajur = s.lengan[3];
  isi("kenB", `Laju keluar = ${angka(s.mu)} kendaraan berbobot per detik untuk tiap lajur. Hasilnya dibulatkan, lalu dibatasi <strong>${s.hijau_min} sampai ${s.hijau_maks} detik</strong>. Contoh: antrean 36 di ${lajur.nama} (${lajur.lajur} lajur) memerlukan 36 / ${angka(s.mu * lajur.lajur)} = 24 detik.`);
  isi("kenA", `Hijau mengikuti seberapa penuh area jalan, bukan waktu yang dibutuhkan untuk mengosongkannya. Pada simulasi hampir semua fasenya menjadi ${s.hijau_maks} detik, sehingga lengan lain menunggu terlalu lama.`);
  isi("kenUrutan", [
    `<strong>Batas tunggu.</strong> Lengan yang sudah menunggu ${s.batas_tunggu} detik atau lebih didahulukan. Kalau lebih dari satu, yang paling lama menunggu.`,
    "<strong>Skor S tertinggi.</strong> Kalau tidak ada yang melewati batas tunggu, pilih lengan terpadat. Kalau sama, yang paling lama menunggu.",
    `<strong>Semua antrean kosong.</strong> Pilih yang paling lama menunggu, dengan hijau ${s.hijau_min} detik.`,
    `<strong>Pergantian.</strong> Setelah hijau: kuning ${s.kuning} detik, lalu semua merah ${s.semua_merah} detik.`,
  ].map(x => `<li>${x}</li>`).join("") + `<li class="tanpa-nomor">Batas ${s.batas_tunggu} detik hanya memicu prioritas. Tunggu yang sebenarnya bisa lebih lama, karena fase yang sedang berjalan diselesaikan dulu.</li>`);
  isi("kenContoh", tabel(["Keadaan", "Terpilih", "Alasan", "Antrean berbobot", "Antrean / laju", "Hijau B", "Hijau A"],
    s.contoh.map(c => [c.judul, s.lengan[c.lengan].nama, ALASAN[s.alasan[c.alasan]], angka(c.beban, 1),
      `${angka(c.mentah, 1)} dtk`, `<b>${c.hijau} dtk</b>`, `${angka(c.hijau_A, 1)} dtk`]), { angkaMulai: 3 })
    + `<p class="catatan">Hijau B tidak pernah di bawah ${s.hijau_min} detik. Karena itu antrean pendek pun tetap mendapat ${s.hijau_min} detik.</p>`);
  const b = s.bobot;
  isi("kenNilai", tabel(["Nilai", "Besar", "Status"], [
    ["Laju keluar per lajur", `${angka(s.mu)} per detik`, "ASUMSI, belum diverifikasi"],
    ["Batas hijau", `${s.hijau_min} sampai ${s.hijau_maks} detik`, "Kebijakan prototipe"],
    ["Batas tunggu", `${s.batas_tunggu} detik`, "Kebijakan prototipe"],
    ["Kuning dan semua merah", `${s.kuning} dan ${s.semua_merah} detik`, "Kebijakan prototipe"],
    ["Bobot mobil, motor, bus, truk", [b.car, b.motorcycle, b.bus, b.truck].map(x => angka(x, 2)).join("; "), "SEMENTARA, belum dikalibrasi"],
    ["Batas sedang dan tinggi", s.ambang.map(x => angka(x)).join(" dan "), "Dikalibrasi dari k01 dan k04"],
    ["Kapasitas C tiap lengan", s.lengan.map(l => `${l.nama} ${l.C}`).join(", "), "Ditaksir dari gambar"],
  ], { angkaMulai: 9 }));
}

// ----------------------------------------------------------------- Simulasi
async function halamanSimulasi() {
  const [sim, datang] = await Promise.all([muat("simulasi"), muat("kedatangan")]);
  const gambarJalan = buatSimpang(ambil("simSimpang"), sim);
  const geser = ambil("simWaktu");
  let f = sim.f, lampu = "B", jejak = null, arus = null, k = null, jendela = -1, kursorAntre = [], kursorHijau = null;
  const LEBAR = 600; // grafik antrean menampilkan 10 menit

  const ringkas = () => sim.beban.find(b => b.f === f);
  const namaLampu = k => (k === "best" ? `Tetap terbaik (${ringkas().tetap_terbaik} detik)` : LAMPU[k].nama);

  function gambarAntre(awal) {
    jendela = awal;
    const akhir = Math.min(sim.detik, awal + LEBAR), mulai = jejak.fase;
    const maks = Math.max(10, ringkas().lampu[lampu].antrean_maks);
    ambil("simAntreanKet").textContent = `Menit ${awal / 60} sampai ${akhir / 60}, dalam kendaraan. ${namaLampu(lampu)}.`;
    ambil("simAntrean").innerHTML = sim.lengan.map(l => `<div><h3>${l.nama} <small>${l.lajur} lajur</small></h3><div class="grafik"></div></div>`).join("");
    kursorAntre = [...ambil("simAntrean").querySelectorAll(".grafik")].map((w, i) => {
      const titik = [];
      for (let t = awal; t < akhir; t += 2) titik.push([t, jejak.antrean[t][i] / 10]);
      return grafik(w, {
        x0: awal, x1: akhir, maks, tinggi: 170, ket: `Antrean ${sim.lengan[i].nama}`,
        pita: mulai.filter(p => p.lengan === i && p.mulai < akhir && p.mulai + p.hijau > awal).map(p => [Math.max(awal, p.mulai), Math.min(akhir, p.mulai + p.hijau)]),
        seri: [{ warna: WARNA.biru, titik }], tandaX: [awal + 120, awal + 300, awal + 480], formatX: t => `menit ${t / 60}`,
        jelaskan: x => { const t = Math.min(akhir - 1, Math.round(x)); return { x: t, html: `<b>${angka(jejak.antrean[t][i] / 10)} kendaraan</b><br>menit ${menit(t)}` }; },
      });
    });
  }

  function gambarHijau() {
    const r = ringkas().lampu[lampu];
    ambil("simHijauKet").textContent = r.hijau_min === r.hijau_maks
      ? `${namaLampu(lampu)}: selalu ${r.hijau_min} detik, ${r.fase} fase dalam satu jam.`
      : `${namaLampu(lampu)}: ${r.fase} fase, dari ${r.hijau_min} sampai ${r.hijau_maks} detik. ${lampu === "B" ? `${r.fase_terpendek} fase lamanya ${r.hijau_min} detik, karena antrean saat fase dimulai hanya perlu ${r.hijau_min} detik atau kurang.` : `Rata-ratanya ${angka(r.hijau_rata)} detik.`}`;
    kursorHijau = grafik(ambil("simHijau"), {
      x0: 0, x1: sim.detik, maks: sim.hijau_maks, tinggi: 200, ket: "Lama hijau tiap fase",
      batang: jejak.fase.map((p, i) => ({ x: p.mulai, lebar: (jejak.fase[i + 1]?.mulai ?? sim.detik) - p.mulai, y: p.hijau })),
      tandaX: [600, 1200, 1800, 2400, 3000], formatX: t => `menit ${t / 60}`, formatY: v => `${v}`,
      jelaskan: x => { const p = jejak.fase.findLast(q => q.mulai <= x); return p && { x: p.mulai, html: `<b>${sim.lengan[p.lengan].nama}: ${p.hijau} detik</b><br>${ALASAN[sim.alasan[p.alasan]]}` }; },
    });
  }

  function gambarHasil() {
    const r = ringkas(), semua = Object.values(r.lampu).map(l => l.tunggu), B = r.lampu.B.tunggu, T = r.lampu.best.tunggu;
    ambil("simHasilKet").textContent = `Detik per kendaraan, selama satu jam simulasi. Beban ${namaBeban[f].toLowerCase()} (f = ${angka(f, 2)}).`;
    isi("simHasil", batang(Object.keys(LAMPU).map(k => ({
      nama: namaLampu(k), ket: LAMPU[k].ket, nilai: r.lampu[k].tunggu, teks: `${angka(r.lampu[k].tunggu)} dtk`, utama: k === lampu,
    })), Math.max(...semua)));
    const beda = (B - T) / T;
    const hasil = Math.abs(beda) < 0.05 ? `<strong>B setara dengan lampu tetap terbaik</strong> (selisih ${persen(Math.abs(beda))}).`
      : beda < 0 ? `<strong>B lebih baik</strong>: ${persen(-beda)} lebih singkat daripada lampu tetap terbaik.`
        : `<strong>B lebih buruk</strong>: ${persen(beda)} lebih lama daripada lampu tetap terbaik.`;
    isi("simSimpulan", `${hasil} Durasi lampu tetap terbaik dicari dengan sudah mengetahui semua kedatangan, jadi pembandingnya sengaja kuat.`);
  }

  function tampil(t) {
    k = keadaan(sim, jejak, t);
    geser.value = t;
    ambil("simJam").textContent = `${menit(t)} / 60.00`;
    ambil("simFase").textContent = `${sim.lengan[k.aktif].nama}: ${namaTahap(k)}, sisa ${k.sisa} detik`;
    ambil("simAlasan").textContent = `Fase ke-${k.nomor}, hijau ${k.fase.hijau} detik. Dipilih karena ${k.alasan}.`;
    isi("simLengan", daftarLengan(k, sim.ambang));
    const awal = Math.floor(t / LEBAR) * LEBAR;
    if (awal !== jendela) gambarAntre(awal);
    kursorAntre.forEach(g => g.kursor(t));
    kursorHijau?.kursor(t);
  }

  async function ganti() {
    const f0 = f, lampu0 = lampu, baru = (await muat(berkasJejak(f))).lampu[lampu];
    if (f0 !== f || lampu0 !== lampu) return; // pilihan sudah berubah lagi
    jejak = baru;
    arus = arusJejak(sim, datang, f, jejak);
    jendela = -1;
    gambarHasil();
    gambarHijau();
    p.ke(p.t);
  }

  const p = pemutar.simulasi = new Pemutar(sim.detik - 1, ambil("simPutar"), tampil, t => gambarJalan(k, t, arus));
  geser.addEventListener("input", () => p.ke(+geser.value));
  pilihan("simBeban", sim.beban.map(b => ({ nilai: b.f, teks: `${namaBeban[b.f]} <small>f = ${angka(b.f, 2)}</small>` })), f, v => { f = v; ganti(); });
  pilihan("simLampu", Object.keys(LAMPU).map(k => ({ nilai: k, teks: LAMPU[k].nama })), lampu, v => { lampu = v; ganti(); });
  pilihan("simCepat", [1, 5, 20, 60].map(v => ({ nilai: v, teks: `${v}×` })), p.cepat, v => { p.cepat = v; });
  gambarUlang.simulasi = () => { if (jejak) { jendela = -1; gambarHijau(); p.ke(p.t); } };
  p.t = 600;
  await ganti();
}

// ----------------------------------------------------------------- Prediksi
async function halamanPrediksi() {
  const p = await muat("prediksi");
  const METODE = {
    M2: ["M2, regresi ridge", "model utama"], M1: ["M1, rata-rata 4 minggu", "tanpa pelatihan"],
    minggu_lalu: ["Sama seperti minggu lalu", "tebakan sederhana"], kemarin: ["Sama seperti kemarin", "tebakan sederhana"],
  };
  const BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"];
  const tgl = h => { const [, b, t] = h.tanggal.split("-").map(Number); return `${t} ${BULAN[b - 1]}`; };
  const jam = s => `${String(Math.floor(s / 2)).padStart(2, "0")}.${s % 2 ? "30" : "00"}`;
  let hari = 0, metode = "M2";

  ambil("preKet").textContent = `${p.titik}, skor S tiap 30 menit. Setiap hari diprediksi hanya dari data sebelum hari itu.`;
  isiKartu("preKartu", [
    { judul: "Galat M2 (MAE)", nilai: angka(p.mae.M2, 3), satuan: "skor S", percik: percik(p.mae_harian.M2, "galat tiap hari uji, 14 hari", { batang: true }), kaki: `Tebakan "sama seperti minggu lalu": ${angka(p.mae.minggu_lalu, 3)}` },
    { judul: "Tingkat kepadatan cocok", nilai: persen(p.akurasi_tingkat.M2), satuan: "pada data sintetis", kaki: `Selalu menebak "${p.selalu_terbanyak.tingkat}": ${persen(p.selalu_terbanyak.akurasi)}` },
    { judul: "Lebih baik dari tebakan sederhana", nilai: `${p.seed_lain.terpenuhi} dari ${p.seed_lain.n}`, satuan: "data acak lain", kaki: "Pada sisanya, perbedaannya tidak jelas" },
  ]);

  function gambar() {
    const h = p.hari[hari], data = p.data[hari], tebakan = p.prediksi[metode][hari];
    const maks = Math.max(...p.data.flat(), ...Object.keys(METODE).flatMap(k => p.prediksi[k].flat()));
    ambil("preJudul").textContent = `${h.nama}, ${tgl(h)} ${h.tanggal.slice(0, 4)}`;
    ambil("preSub").textContent = h.libur
      ? "Hari libur contoh. Semua metode memprediksi jam sibuk yang tidak terjadi, karena hari libur tidak dikenali."
      : `Galat ${METODE[metode][0]} pada hari ini: ${angka(p.mae_harian[metode][hari], 3)}`;
    isi("preLegenda", `<span><i style="background:${WARNA.terang}"></i>Data sintetis</span><span><i class="putus" style="border-color:${WARNA.biru}"></i>Prediksi ${METODE[metode][0]}</span>`);
    const titik = a => a.map((v, s) => [s / 2, v]);
    grafik(ambil("preGrafik"), {
      x0: 0, x1: 24, maks, tinggi: 280, ket: "Prediksi dan data sintetis selama satu hari",
      seri: [{ warna: WARNA.terang, titik: titik(data), tebal: 2.5 }, { warna: WARNA.biru, titik: titik(tebakan), putus: true, tebal: 2.5 }],
      tandaX: [0, 6, 12, 18, 24].map(x => (x === 24 ? 23.5 : x)), formatX: x => jam(x * 2),
      jelaskan: x => { const s = Math.min(47, Math.round(x * 2)); return { x: s / 2, html: `<b>${jam(s)}</b><br>data ${angka(data[s], 3)}<br>prediksi ${angka(tebakan[s], 3)}` }; },
    });
  }

  pilihan("preHari", p.hari.map((h, i) => ({ nilai: i, teks: `${h.nama.slice(0, 3)}<small>${tgl(h)}${h.libur ? ", libur" : ""}</small>` })), hari, v => { hari = v; gambar(); });
  pilihan("preMetode", Object.entries(METODE).map(([k, [n]]) => ({ nilai: k, teks: n })), metode, v => { metode = v; gambar(); });
  gambarUlang.prediksi = gambar;
  gambar();

  isi("preMae", batang(Object.entries(METODE).map(([k, [nama, ket]]) => ({ nama, ket, nilai: p.mae[k], teks: angka(p.mae[k], 4), utama: k === "M2" }))
    .concat({ nama: "Acuan: pola asli diketahui", ket: "tidak tersedia di dunia nyata", nilai: p.mae.pola_asli, teks: angka(p.mae.pola_asli, 4) }), p.mae.kemarin));
  const s = p.selisih, libur = p.hari.findIndex(h => h.libur), biasa = p.mae_harian.M2.filter((_, i) => i !== libur);
  const rata = biasa.reduce((a, b) => a + b, 0) / biasa.length;
  isi("preTeks", `<ul class="daftar">
    <li><strong>M2 lebih baik dari kedua tebakan sederhana.</strong> Selang 95% selisihnya tidak memuat 0.</li>
    <li><strong>M2 tidak terbukti lebih baik dari M1,</strong> yang jauh lebih sederhana. Selang 95% selisihnya ${angka(s.M1.low, 4)} sampai ${angka(s.M1.high, 4)}, jadi memuat 0.</li>
    <li><strong>Hari libur gagal diprediksi.</strong> Galat M2 pada ${tgl(p.hari[libur])} ${angka(p.mae_harian.M2[libur], 3)}, sedangkan rata-rata hari lain ${angka(rata, 3)}.</li>
    <li><strong>Dua minggu ini lebih mudah dari biasanya.</strong> Tidak ada kejadian tak terduga di dalamnya. Pada data acak lain, galat M2 berkisar ${angka(p.seed_lain.mae_M2[0], 3)} sampai ${angka(p.seed_lain.mae_M2.at(-1), 3)}.</li></ul>`);
}

// ------------------------------------------------------------------ Tentang
// Jendela kecil dari bilah samping, bukan halaman.
function siapkanTentang() {
  const jendela = ambil("tentang");
  ambil("tentangBuka").addEventListener("click", async () => {
    pemutar[terbuka]?.atur(false); // jendela ini menutupi halaman, termasuk pemutar YouTube
    jendela.showModal();
    try {
      const { klip } = await muat("klip");
      isi("tentangKredit", klip.map(x => `<li><strong>${x.klip}</strong>: ${kredit(x.sumber)}</li>`).join(""));
    } catch {
      isi("tentangKredit", "<li>Data kredit gagal dimuat.</li>");
    }
  });
  // klik di luar jendela juga menutupnya
  jendela.addEventListener("click", e => { if (e.target === jendela) jendela.close(); });
}
