// Siapa yang sedang login. Yang menentukan adalah server (api/me dan middleware.js);
// berkas ini hanya menyesuaikan tampilan.
//
// Tanpa server, yaitu halaman dibuka sebagai berkas atau lewat http.server di komputer
// sendiri, dipakai mode demo: pilihan peran tanpa password, dan bukan login.
"use strict";

const DARI_BERKAS = location.protocol === "file:";
const DI_KOMPUTER_INI = DARI_BERKAS || ["localhost", "127.0.0.1", "[::1]"].includes(location.hostname);
const PERAN_DEMO = { pengguna: "user", operator: "admin" };
const KUNCI_DEMO = "trafficlens-demo";

function sesiDemo() {
  let akun = new URLSearchParams(location.search).get("demo");
  try { // diingat selama tab terbuka; kalau penyimpanan dimatikan, cukup dari alamatnya
    if (akun) sessionStorage.setItem(KUNCI_DEMO, akun);
    else akun = sessionStorage.getItem(KUNCI_DEMO);
  } catch { /* tidak disimpan */ }
  return Object.hasOwn(PERAN_DEMO, akun ?? "") ? { masuk: true, demo: true, akun, peran: PERAN_DEMO[akun] } : { masuk: false, demo: true };
}

// { masuk, demo, akun, peran }. Galat kalau server login tidak menjawab dengan benar: di
// situs yang di-deploy, mode demo tidak pernah menggantikannya.
async function bacaSesi() {
  if (DARI_BERKAS) return sesiDemo();
  let isi = null;
  try { isi = await (await fetch("api/me", { cache: "no-store" })).json(); } catch { /* bukan jawaban server login */ }
  if (typeof isi?.masuk === "boolean") return { ...isi, demo: false };
  if (!isi && DI_KOMPUTER_INI) return sesiDemo();
  throw new Error(isi?.pesan ?? "Server login tidak menjawab. Periksa koneksi, lalu muat ulang halaman ini.");
}

async function keluar(sesi) {
  if (sesi.demo) { try { sessionStorage.removeItem(KUNCI_DEMO); } catch { /* tidak disimpan */ } }
  else {
    const r = await fetch("api/logout", { method: "POST" });
    if (!r.ok) throw new Error("Server tidak menjawab, jadi Anda masih login. Coba lagi.");
  }
  location.replace("login.html");
}
