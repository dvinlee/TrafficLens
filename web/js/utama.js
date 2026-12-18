// Navigasi lewat alamat (#dashboard, #simulasi, ...). Halaman dibuat saat pertama dibuka.
"use strict";

const HALAMAN = {
  // Mode Simulasi
  dashboard: ["Dashboard", halamanDashboard], kendali: ["Kendali", halamanKendali],
  simulasi: ["Simulasi", halamanSimulasi], prediksi: ["Prediksi", halamanPrediksi],
  // operator: ditambahkan pasangOperator() untuk akun operator
  // Mode Langsung
  deteksi: ["Deteksi Klip", halamanDeteksi], sendiri: ["Video Sendiri", halamanSendiri],
  kamera: ["Kamera Langsung", halamanKamera],
};
const sudahDibuat = new Set();
let terbuka = null;

async function buka(nama) {
  const ditolak = nama === "operator" && !HALAMAN.operator;
  if (!HALAMAN[nama]) nama = "dashboard";
  if (nama === terbuka) return;
  await pindah(() => tampilkan(nama));
  if (terbuka !== nama) return;
  if (ditolak) galat("Kendali Operator hanya untuk akun operator.");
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
  if (sesi.peran === "admin") { await muatSkrip("js/operator.js"); pasangOperator(); }
  siapkanTentang();
  buka(location.hash.slice(1));
})().catch(e => galat(e.message));
