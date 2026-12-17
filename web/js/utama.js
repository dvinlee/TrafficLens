// Navigasi lewat alamat (#dashboard, #simulasi, ...). Halaman dibuat saat pertama dibuka.
"use strict";

const HALAMAN = {
  // Mode Simulasi
  dashboard: ["Dashboard", halamanDashboard], kendali: ["Kendali", halamanKendali],
  simulasi: ["Simulasi", halamanSimulasi], prediksi: ["Prediksi", halamanPrediksi],
  operator: ["Kendali Operator", halamanOperator],
  // Mode Langsung
  deteksi: ["Deteksi Klip", halamanDeteksi], sendiri: ["Video Sendiri", halamanSendiri],
  kamera: ["Kamera Langsung", halamanKamera],
};
const sudahDibuat = new Set();
let terbuka = null;

async function buka(nama) {
  if (!HALAMAN[nama]) nama = "dashboard";
  if (nama === terbuka) return;
  await pindah(() => tampilkan(nama));
  if (terbuka !== nama || (nama === "operator" && document.body.dataset.peran !== "operator")) return;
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
    ambil("galat").hidden = false;
    ambil("galat").textContent = `Halaman ini gagal dimuat: ${e.message}. Data dibuat dengan: python ekspor_web.py data`;
  }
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
siapkanPeran();
siapkanTentang();
saatPeranBerubah = () => { if (terbuka === "operator") { terbuka = null; buka("operator"); } };
buka(location.hash.slice(1));
