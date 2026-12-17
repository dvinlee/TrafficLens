// Halaman Video Sendiri dan Kamera Langsung: menyiapkan 2 sampai 4 lengan, masing-masing
// dari satu video unggahan atau satu kamera, lalu menjalankannya di mode Simpang Langsung
// (langsung.js). Yang disimpan hanya kotak tiap detik video, jadi mengubah ROI, lajur,
// kapasitas, atau T tidak mengulang deteksi.
"use strict";

const LENGAN_MIN = 2, LENGAN_MAKS = 4;
const LAMA_MIN = 2, LAMA_MAKS = 60; // detik per video
const MUAT_PER_LAJUR = 5; // SEMENTARA: nilai awal kapasitas = lajur x 5 mobil
const T_AWAL = 7, T_MIN = 0.5, T_MAKS = 60; // SEMENTARA: detik melintasi ROI, rata-rata k01 sampai k04 (7,3) dibulatkan
const MENYALAKAN = "Menyalakan kamera. Pilih izinkan kalau browser bertanya.";
const LAJUR_AWAL = 2, LAJUR_MAKS = 8, KAPASITAS_MAKS = 300;

// Pasang web/sw.js lalu muat ulang SATU kali, supaya deteksi boleh memakai beberapa
// utas CPU. Kalau tidak bisa, halaman tetap jalan dengan 1 utas.
async function pasangIsolasi() {
  if (location.protocol === "file:") return;
  const tanda = "trafficlens-isolasi";
  try {
    if (crossOriginIsolated) { sessionStorage.removeItem(tanda); return; }
    if (new URLSearchParams(location.search).has("youtube")) { // alamat tanpa isolasi, lihat sw.js
      sessionStorage.removeItem(tanda);
      location.replace(location.pathname + location.hash);
      await new Promise(() => {});
    }
    if (!navigator.serviceWorker || sessionStorage.getItem(tanda)) return;
    sessionStorage.setItem(tanda, "1");
    await navigator.serviceWorker.register("sw.js");
    const aktif = new Promise(terima => {
      if (navigator.serviceWorker.controller) terima(true);
      navigator.serviceWorker.addEventListener("controllerchange", () => terima(true));
      setTimeout(() => terima(false), 4000);
    });
    if (!await aktif) return;
  } catch { return; }
  location.reload();
  await new Promise(() => {});
}

// Model deteksi dan kecepatannya, dipakai bersama oleh kedua halaman.
const perangkat = { mesin: null, utas: null, ms: {} }; // ms: waktu deteksi satu frame, per ukuran

const halamanSendiri = () => halamanLengan("sendiri", "sen", false);
const halamanKamera = () => halamanLengan("kamera", "kam", true);

// awalan: awalan id bagian halaman. pakaiKamera: lengan boleh memakai kamera.
async function halamanLengan(halaman, awalan, bolehKamera) {
  await pasangIsolasi();
  const sim = await muat("simulasi");
  const bagian = nama => ambil(awalan + nama);
  const lengan = [];
  let msAmbil = 0; // waktu mencari dan mengambil satu frame dari video; diukur di ukur()
  const berkas = location.protocol === "file:" ? "Deteksi di browser tidak bisa berjalan kalau halaman dibuka sebagai berkas (file://). Buka lewat situsnya, atau jalankan dari folder proyek: python -m http.server 8000 --bind 127.0.0.1 --directory web" : null;
  let galatMesin = berkas, mengukur = false, kameraAda = []; // kameraAda: daftar kamera di perangkat
  let sisi = 960, lama = LAMA_MAKS, simpang = null; // simpang: yang sedang berjalan

  // ---------------------------------------------------------- tiap lengan
  function tambahLengan() {
    // asal: "video", "kamera", atau "" kalau belum dipilih; judul: nama berkas atau kamera;
    // muat: isian kapasitas pengguna, atau null selama masih memakai nilai awal
    const l = { video: null, asal: "", judul: "", idKamera: null, roi: [], lajur: LAJUR_AWAL, muat: null, T: T_AWAL, awal: null, simpanan: {}, galat: null, muatKe: 0,
      get nama() { return `Lengan ${lengan.indexOf(l) + 1}`; },
      get kapasitas() { return l.muat ?? l.lajur * MUAT_PER_LAJUR; } };
    const e = document.createElement("article");
    e.className = "panel lengan-kartu";
    e.innerHTML = `
      <div class="panel-heading"><div><h3></h3><p class="nama-berkas"></p></div>
        <div class="tombol-baris rapat"><button class="btn btn-kecil nyala" type="button"></button>
          <label class="btn btn-kecil unggah"><span>Pilih video</span><input type="file" accept="video/*"></label>
          <button class="btn btn-kecil hapus" type="button">Hapus</button></div></div>
      <div class="kamera-baris"><label>Kamera <select class="pilih-kamera"></select></label>
        <button class="btn btn-kecil potret" type="button">Ambil gambar baru</button></div>
      <div class="bingkai-roi"><canvas></canvas><p class="video-pesan">${bolehKamera ? "Pakai kamera perangkat ini, atau pilih video jalan." : "Pilih video jalan, misalnya MP4 dari HP."}</p></div>
      <div class="roi-baris"><p class="catatan petunjuk"></p>
        <div class="tombol-baris rapat"><button class="btn btn-kecil mundur" type="button">Hapus titik terakhir</button>
          <button class="btn btn-kecil ulang" type="button">Ulangi</button><button class="btn btn-kecil penuh" type="button">Seluruh gambar</button></div></div>
      <div class="isian">
        <label>Jumlah lajur di ROI<input type="number" class="lajur" min="1" max="${LAJUR_MAKS}" step="1" value="${LAJUR_AWAL}"></label>
        <label>Berapa mobil yang muat di ROI saat penuh?<input type="number" class="muat" min="1" max="${KAPASITAS_MAKS}" step="1"></label>
        <label>T: berapa detik satu kendaraan melintasi ROI?<input type="number" class="lintas" min="${T_MIN}" max="${T_MAKS}" step="0.1" value="${T_AWAL}"></label>
        <p class="catatan"><span class="label simulasi">SEMENTARA</span> Nilai awal kapasitas: lajur × ${MUAT_PER_LAJUR}. Nilai awal T: ${T_AWAL} detik, rata-rata waktu lintas klip k01 sampai k04. Ganti keduanya dengan perkiraan Anda dari gambarnya: kapasitas menentukan skor S, T menentukan kedatangan.</p>
      </div>`;
    const q = s => e.querySelector(s);
    Object.assign(l, { e, q });
    q("input[type=file]").addEventListener("change", ev => { const f = ev.target.files[0]; ev.target.value = ""; if (f) pilihVideo(l, f); });
    q(".nyala").hidden = !bolehKamera;
    q(".nyala").addEventListener("click", () => { if (l.video && l.asal === "kamera") { matikan(l); perbarui(); } else nyalakan(l, l.idKamera); });
    q(".pilih-kamera").addEventListener("change", ev => nyalakan(l, ev.target.value));
    q(".potret").addEventListener("click", () => { gambarKe(l.video, l.awal); perbarui(); });
    q(".hapus").addEventListener("click", () => {
      tutup(l);
      lengan.splice(lengan.indexOf(l), 1);
      e.remove();
      if (lengan.length < LENGAN_MIN) tambahLengan();
      perbarui();
    });
    q("canvas").addEventListener("click", ev => {
      if (!l.awal) return;
      const r = ev.target.getBoundingClientRect(), jepit = v => Math.min(1, Math.max(0, v));
      l.roi.push([jepit((ev.clientX - r.left) / r.width), jepit((ev.clientY - r.top) / r.height)]);
      perbarui();
    });
    q(".mundur").addEventListener("click", () => { l.roi.pop(); perbarui(); });
    q(".ulang").addEventListener("click", () => { l.roi = []; perbarui(); });
    q(".penuh").addEventListener("click", () => { l.roi = [[0, 0], [1, 0], [1, 1], [0, 1]]; perbarui(); });
    q(".lajur").addEventListener("input", ev => { l.lajur = ev.target.valueAsNumber; perbarui(); });
    q(".lintas").addEventListener("input", ev => { l.T = ev.target.valueAsNumber; perbarui(); });
    q(".muat").addEventListener("input", ev => { l.muat = ev.target.value === "" ? null : ev.target.valueAsNumber; perbarui(); });
    q(".muat").addEventListener("change", perbarui);
    lengan.push(l);
    bagian("Lengan").append(e);
  }
  // id kamera yang sedang dipakai lengan selain l
  const terpakai = l => lengan.filter(x => x !== l && x.video && x.asal === "kamera").map(x => x.idKamera);
  function tutup(l) {
    if (l.video) (l.asal === "kamera" ? tutupKamera : tutupVideo)(l.video);
    l.video = null;
  }

  async function pilihVideo(l, berkas) {
    const ke = ++l.muatKe;
    tutup(l);
    Object.assign(l, { asal: "video", judul: berkas.name, idKamera: null, awal: null, roi: [], simpanan: {}, galat: "Membuka video..." });
    perbarui();
    try {
      const video = await bukaVideo(berkas);
      const awal = document.createElement("canvas");
      await ambilFrame(video, 0, awal);
      if (ke !== l.muatKe || !lengan.includes(l)) return tutupVideo(video);
      if (video.duration < LAMA_MIN) { tutupVideo(video); throw new Error(`Videonya terlalu pendek, minimal ${LAMA_MIN} detik`); }
      Object.assign(l, { video, awal, lebar: awal.width, tinggi: awal.height, galat: null });
    } catch (e) {
      if (ke !== l.muatKe) return;
      l.galat = `${e.message}. Coba MP4 dengan kode H.264. Rekaman iPhone biasanya HEVC; ubah dulu atau pilih format "Paling Kompatibel" di pengaturan kamera.`;
    }
    perbarui();
    ukur();
  }

  // Kamera yang sama dinyalakan lagi: ROI-nya tetap. Kamera lain: mulai dari awal.
  async function nyalakan(l, id) {
    const ke = ++l.muatKe, dulu = l.asal === "kamera" && l.awal ? l.idKamera : null;
    tutup(l);
    Object.assign(l, { asal: "kamera", simpanan: {}, galat: MENYALAKAN }, dulu ? {} : { awal: null, roi: [] });
    perbarui();
    try {
      const video = await bukaKamera(terpakai(l).includes(id) ? null : id, () => terpakai(l));
      if (ke !== l.muatKe || !lengan.includes(l)) return tutupKamera(video);
      const awal = document.createElement("canvas");
      gambarKe(video, awal);
      const sama = dulu === idKamera(video) && l.lebar === awal.width && l.tinggi === awal.height;
      Object.assign(l, { video, awal, idKamera: idKamera(video), judul: jalurKamera(video).label || "Kamera", lebar: awal.width, tinggi: awal.height, galat: null }, sama ? {} : { roi: [] });
      jalurKamera(video).addEventListener("ended", () => {
        if (l.video !== video) return;
        simpang?.gagal(new Error(`kamera ${l.nama} terputus`));
        matikan(l, "terputus");
        perbarui();
      });
      video.addEventListener("resize", () => {
        if (l.video !== video || (video.videoWidth === l.lebar && video.videoHeight === l.tinggi)) return;
        simpang?.gagal(new Error(`gambar kamera ${l.nama} berubah ukuran, misalnya karena HP diputar, jadi ROI-nya harus ditandai ulang`));
        gambarKe(video, l.awal);
        Object.assign(l, { lebar: l.awal.width, tinggi: l.awal.height, roi: [] });
        perbarui();
      });
      kameraAda = await daftarKamera();
    } catch (e) {
      if (ke !== l.muatKe) return;
      l.galat = `${e.message}.`;
    }
    perbarui();
    ukur();
  }
  function matikan(l, alasan = "mati") {
    if (l.asal !== "kamera") return;
    l.muatKe++; // kamera yang masih dibuka langsung ditutup lagi
    tutup(l);
    l.galat = alasan;
  }

  function kartu(l) {
    const { q } = l, k = q("canvas"), siap = !!l.awal, jalan = !!simpang, kamera = l.asal === "kamera";
    q("h3").textContent = l.nama;
    q(".nama-berkas").textContent = kamera && siap ? `${l.judul}: ${l.video ? "menyala" : l.galat}` : siap ? `${l.judul}, ${angka(l.video.duration, 0)} detik` : l.judul;
    q(".nyala").textContent = !kamera ? "Pakai kamera" : l.video ? "Matikan kamera" : "Nyalakan kamera";
    q(".unggah span").textContent = l.asal === "video" ? "Ganti video" : "Pilih video";
    q(".unggah").classList.toggle("mati", jalan);
    for (const s of [".nyala", ".pilih-kamera", ".potret", ".unggah input", ".hapus"]) q(s).disabled = jalan;
    q(".kamera-baris").hidden = !kamera || !l.video;
    q(".kamera-baris label").hidden = kameraAda.length < 2;
    const lain = terpakai(l);
    q(".pilih-kamera").replaceChildren(...kameraAda.map((d, i) => {
      const o = new Option(`${d.label || `Kamera ${i + 1}`}${lain.includes(d.deviceId) ? " (dipakai lengan lain)" : ""}`, d.deviceId, false, d.deviceId === l.idKamera);
      o.disabled = lain.includes(d.deviceId);
      return o;
    }));
    q(".hapus").hidden = lengan.length <= LENGAN_MIN && !l.asal;
    q(".video-pesan").hidden = siap;
    if (l.asal) q(".video-pesan").textContent = l.galat || "";
    q(".roi-baris").hidden = q(".isian").hidden = !siap;
    if (!siap) return;
    k.width = Math.min(l.awal.width, 1280);
    k.height = Math.round(k.width * l.awal.height / l.awal.width);
    const g = k.getContext("2d");
    g.drawImage(l.awal, 0, 0, k.width, k.height);
    gambarRoi(g, l.roi, k.width, k.height, true);
    const salah = salahRoi(l.roi);
    q(".petunjuk").textContent = !l.roi.length ? "Klik pada gambar untuk menandai batas jalan yang diamati (ROI), berurutan mengelilinginya."
      : salah || `ROI siap, ${l.roi.length} titik. Klik lagi untuk menambah titik.`;
    q(".petunjuk").classList.toggle("salah", l.roi.length > 2 && !!salah);
    if (document.activeElement !== q(".muat") && l.muat === null) q(".muat").value = l.lajur > 0 ? l.kapasitas : "";
  }

  // ---------------------------------------------------------- syarat dan perkiraan waktu
  const bulatAntara = (v, maks) => Number.isInteger(v) && v >= 1 && v <= maks;
  function kurang(l) {
    if (!l.video) return l.asal === "kamera" ? "kameranya mati" : bolehKamera ? "belum punya kamera atau video" : "belum punya video";
    if (salahRoi(l.roi)) return l.roi.length < 3 ? "belum punya ROI" : "ROI-nya belum benar";
    if (!bulatAntara(l.lajur, LAJUR_MAKS)) return `jumlah lajurnya harus 1 sampai ${LAJUR_MAKS}`;
    if (!bulatAntara(l.kapasitas, KAPASITAS_MAKS)) return `isian kapasitasnya harus 1 sampai ${KAPASITAS_MAKS}`;
    if (!(l.T >= T_MIN && l.T <= T_MAKS)) return `isian T-nya harus ${angka(T_MIN)} sampai ${T_MAKS} detik`;
    return null;
  }
  async function ukur() {
    const l = lengan.find(x => x.awal);
    if (!l || berkas || simpang || mengukur || (perangkat.mesin && perangkat.ms[sisi])) return perbarui();
    mengukur = true;
    const s = sisi;
    perbarui();
    try {
      const mesin = perangkat.mesin ??= new Mesin();
      perangkat.utas = (await mesin.siap()).utas;
      await mesin.deteksi(pikselDari(l.awal), s); // putaran pertama selalu lebih lambat
      const coba = [];
      for (let i = 0; i < 3; i++) coba.push((await mesin.deteksi(pikselDari(l.awal), s)).ms);
      perangkat.ms[s] = coba.sort((a, b) => a - b)[1];
      try { // videonya bisa baru diganti
        const { video } = lengan.find(x => x.video && x.asal === "video"), awal = performance.now();
        for (const t of [0.4, 0.8]) { await keDetik(video, video.duration * t); (await potret(video)).close?.(); }
        msAmbil = (performance.now() - awal) / 2;
      } catch { /* perkiraannya cukup dari waktu deteksi */ }
      galatMesin = null;
    } catch (e) {
      console.error(e);
      galatMesin = `Model deteksi gagal dimuat: ${e.message}`;
      perangkat.mesin?.pekerja.terminate();
      perangkat.mesin = null;
    }
    mengukur = false;
    if (sisi !== s && !galatMesin) return ukur();
    perbarui();
  }

  // Yang akan terjadi saat tombol mulai ditekan, menurut kecepatan yang diukur.
  function rencana() {
    const ms = perangkat.ms[sisi], video = lengan.filter(l => l.asal === "video"), kamera = lengan.length - video.length;
    const panjang = video.map(l => Math.min(lama, Math.floor(l.video.duration)));
    const ulang = new Set(panjang).size > 1 ? `paling lama ${Math.max(...panjang)}` : panjang[0];
    const sisa = video.map((l, i) => frameKurang(l.simpanan, panjang[i]).length), kurangFrame = sisa.reduce((a, b) => a + b, 0);
    const siap = `Siap: ${sebutSumber(kamera, video.length)}${!video.length ? "" : kamera ? `, videonya diulang tiap ${ulang} detik` : `, diulang tiap ${ulang} detik`}.`;
    if (!kurangFrame && !kamera) return `${siap} Semua framenya sudah dideteksi.`;
    if (sibuk(kamera + sisa.filter(Boolean).length, ms, 1) <= BATAS_SIBUK) return `${siap} Deteksi bisa berjalan ${kamera ? "langsung" : "sambil video diputar"} (${angka(ms, 0)} milidetik per frame, ${perangkat.utas} utas CPU).`;
    return [`${siap} Perangkat ini butuh ${angka(ms / 1000, 2)} detik per frame, terlalu lambat untuk mendeteksi ${kamera ? "semuanya sekaligus" : "sambil memutar"}.`,
      kurangFrame && `Videonya akan diproses dulu, sekitar ${perkiraan(kurangFrame * Math.max(ms * 1.2, msAmbil) / 1000)}, lalu diputar tersinkron.`,
      sibuk(kamera, ms, 1) > BATAS_SIBUK && `Kamera hanya sempat dideteksi sekitar tiap ${angka(sibuk(kamera, ms, 1))} detik, frame di antaranya dilewati.`,
      sisi === 960 && (video.length ? "Mode cepat atau bagian video yang lebih pendek mempersingkatnya." : "Mode cepat membantu.")].filter(Boolean).join(" ");
  }

  function perbarui() {
    lengan.forEach(kartu);
    const masalah = lengan.map(l => [l, kurang(l)]).filter(([, m]) => m), jalan = !!simpang;
    bagian("Tambah").hidden = lengan.length >= LENGAN_MAKS;
    bagian("Tambah").disabled = jalan;
    for (const s of ["Sisi", "Lama"]) bagian(s).querySelectorAll("button").forEach(b => { b.disabled = jalan; });
    bagian("Lama").parentElement.hidden = bolehKamera && !lengan.some(l => l.asal === "video");
    bagian("Mulai").hidden = jalan;
    bagian("Henti").hidden = !jalan;
    bagian("Mulai").disabled = !!masalah.length || !perangkat.mesin || !perangkat.ms[sisi];
    bagian("Status").classList.toggle("salah", !!galatMesin);
    bagian("Status").textContent = jalan ? `Sedang berjalan di bawah. ROI, lajur, kapasitas, dan T boleh diubah selagi berjalan; isian baru langsung dipakai tanpa mengubah fase yang sedang berjalan. Hentikan dulu untuk mengganti ${bolehKamera ? "kamera atau " : ""}video.`
      : galatMesin || (mengukur ? "Memuat model deteksi (sekitar 26 MB, sekali saja) dan mengukur kecepatan perangkat ini..."
        : masalah.length ? `Belum bisa dimulai: ${masalah.map(([l, m]) => `${l.nama} ${m}`).join("; ")}.`
          : perangkat.ms[sisi] ? rencana() : "");
    simpang?.berubah();
  }

  // ---------------------------------------------------------- jalankan
  function mulai() {
    if (!perangkat.mesin) return ukur(); // dimatikan karena gagal di halaman lain
    lengan.forEach(l => { l.sumber = l.asal === "kamera" ? new SumberKamera(l.video) : new SumberVideo(l.video, lama); });
    simpang = new SimpangLangsung({ wadah: bagian("Langsung"), sim, mesin: perangkat.mesin, sisi, ms: perangkat.ms[sisi], lengan, salah: kurang });
    perbarui();
    bagian("Langsung").scrollIntoView({ behavior: gerakKurang ? "auto" : "smooth", block: "start" });
    simpang.mulai();
  }
  function hentikan() {
    if (!simpang) return;
    perangkat.ms[sisi] = simpang.ms;
    simpang.tutup();
    simpang = null;
    lengan.forEach(l => { if (l.video && l.asal === "kamera") l.video.play().catch(() => {}); }); // supaya gambar barunya bisa diambil
    perbarui();
  }

  // ---------------------------------------------------------- susun halaman
  pilihan(bagian("Sisi"), [{ nilai: 960, teks: "Teliti (960)" }, { nilai: 640, teks: "Mode cepat (640)" }], sisi, v => {
    sisi = v;
    lengan.forEach(l => { l.simpanan = {}; });
    perbarui();
    ukur();
  });
  pilihan(bagian("Lama"), [15, 30, 60].map(v => ({ nilai: v, teks: `${v} detik` })), lama, v => { lama = v; perbarui(); });
  bagian("Tambah").addEventListener("click", () => { tambahLengan(); perbarui(); });
  bagian("Mulai").addEventListener("click", mulai);
  bagian("Henti").addEventListener("click", hentikan);
  bagian("Aturan").innerHTML = aturanLampu(sim);
  // Saat pindah halaman, video dijeda. Kamera dimatikan, jadi simpangnya dihentikan.
  pemutar[halaman] = { atur: jalan => {
    if (!lengan.some(l => l.asal === "kamera")) return simpang?.atur(jalan);
    if (jalan) return;
    hentikan();
    lengan.forEach(l => { matikan(l, l.video || l.galat === MENYALAKAN ? "dimatikan saat Anda meninggalkan halaman ini" : l.galat); });
    perbarui();
  } };
  gambarUlang[halaman] = () => simpang?.lukis();
  if (bolehKamera) navigator.mediaDevices?.addEventListener("devicechange", async () => { kameraAda = await daftarKamera(); perbarui(); });
  for (let i = 0; i < LENGAN_MIN; i++) tambahLengan();
  perbarui();
}
