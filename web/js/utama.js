// Navigasi lewat alamat (#dashboard, #simulasi, ...). Halaman dibuat saat pertama dibuka.
"use strict";

const HALAMAN = {
  // Mode Simulasi
  dashboard: ["Dashboard", halamanDashboard], kendali: ["Kendali", halamanKendali],
  simulasi: ["Simulasi", halamanSimulasi], prediksi: ["Prediksi", halamanPrediksi],
  // operator: ditambahkan pasangOperator() untuk akun operator
  // Mode Langsung
  deteksi: ["Deteksi Klip", halamanDeteksi],
  // sendiri dan kamera: dari HALAMAN_OPERATOR, untuk akun operator
};
// Hanya untuk akun operator. Server menolak skripnya untuk akun pengguna (api/_inti.js),
// jadi skripnya dimuat setelah sesinya diketahui, sesuai urutan di sini.
const SKRIP_OPERATOR = ["deteksi_inti", "mesin", "langsung_inti", "langsung", "kamera", "sendiri", "operator"];
const HALAMAN_OPERATOR = {
  sendiri: ["Video Sendiri", () => halamanSendiri()], kamera: ["Kamera Langsung", () => halamanKamera()],
};
// Halaman yang dibuka akun pengguna diganti dengan halaman ini, disertai pesan.
const GANTI_PENGGUNA = { operator: ["Kendali Operator", "dashboard"], sendiri: ["Video Sendiri", "deteksi"], kamera: ["Kamera Langsung", "deteksi"] };
const sudahDibuat = new Set();
let terbuka = null;

async function buka(nama) {
  const ganti = !HALAMAN[nama] && Object.hasOwn(GANTI_PENGGUNA, nama) ? GANTI_PENGGUNA[nama] : null;
  const pesan = ganti && `Hanya untuk akun operator. ${ganti[0]} tidak tersedia untuk akun pengguna.`;
  if (!HALAMAN[nama]) nama = ganti ? ganti[1] : "dashboard";
  if (nama === terbuka) { if (pesan) galat(pesan); return; }
  await pindah(() => tampilkan(nama));
  if (terbuka !== nama) return;
  if (pesan) galat(pesan);
  if (sudahDibuat.has(nama)) { gambarUlang[nama]?.(); return; }
  sudahDibuat.add(nama);
  try {
    await document.fonts.ready;
    await HALAMAN[nama][1]();
    // pengguna bisa sudah pindah halaman sebelum datanya selesai dimuat
    if (terbuka !== nama) pemutar[nama]?.atur(false);
  } catch (e) {
    sudahDibuat.delete(nama);
    console.error(e);
    if (terbuka !== nama) return;
    galat(`Halaman ini gagal dimuat: ${e.message}. Data dibuat dengan: python ekspor_web.py data`);
  }
}
function galat(teks) {
  ambil("galat").hidden = false;
  ambil("galat").textContent = teks;
}

// Halaman lama memudar ke halaman baru. Tanpa dukungan browser, langsung berganti.
async function pindah(ganti) {
  if (!terbuka || gerakKurang || document.hidden || !document.startViewTransition) return ganti();
  const transisi = document.startViewTransition(ganti);
  transisi.ready.catch(() => {}); // dilewati kalau pengguna sudah pindah lagi
  transisi.finished.catch(() => {});
  await transisi.updateCallbackDone;
}

function tampilkan(nama) {
  pemutar[terbuka]?.atur(false);
  terbuka = nama;
  document.querySelectorAll(".page").forEach(p => p.classList.toggle("active", p.id === nama));
  document.querySelectorAll(".nav-item").forEach(a => {
    if (a.hash !== `#${nama}`) { a.removeAttribute("aria-current"); return; }
    a.setAttribute("aria-current", "page");
    document.body.dataset.mode = a.closest("[data-mode]").dataset.mode; // warna dan pita mengikuti bagian menunya
  });
  document.title = `${HALAMAN[nama][0]} | TrafficLens`;
  scrollTo(0, 0);
  ambil("galat").hidden = true;
}

addEventListener("hashchange", () => { if (location.hash !== "#isi") buka(location.hash.slice(1)); });
let tunda;
addEventListener("resize", () => { clearTimeout(tunda); tunda = setTimeout(() => gambarUlang[terbuka]?.(), 150); });

// Halaman baru dibuka setelah sesinya diketahui.
function tampilkanSesi(sesi) {
  isi("sesiAkun", `${sesi.demo ? "Tampilan" : "Masuk sebagai"} <strong>${aman(sesi.akun)}</strong>`);
  ambil("sesiKet").textContent = sesi.demo ? "MODE DEMO, tanpa server: bukan login." : "Autentikasi prototipe: dua akun dummy.";
  ambil("sesiKeluar").textContent = sesi.demo ? "Ganti tampilan" : "Keluar";
  ambil("sesiKeluar").addEventListener("click", () => keluar(sesi).catch(e => galat(e.message)));
  // tombol Kembali setelah keluar bisa menampilkan halaman lama dari memori browser
  addEventListener("pageshow", e => { if (e.persisted) location.reload(); });
}
(async () => {
  const sesi = await bacaSesi();
  if (!sesi.masuk) return location.replace(`login.html${location.hash}`);
  tampilkanSesi(sesi);
  if (sesi.peran === "admin") {
    await Promise.all(SKRIP_OPERATOR.map(nama => muatSkrip(`js/${nama}.js`)));
    Object.assign(HALAMAN, HALAMAN_OPERATOR);
    document.querySelectorAll("[data-khusus-operator]").forEach(e => { e.hidden = false; });
    pasangOperator();
  } else document.querySelectorAll("[data-khusus-operator], #sendiri, #kamera").forEach(e => e.remove());
  siapkanTentang();
  buka(location.hash.slice(1));
})().catch(e => galat(e.message));
