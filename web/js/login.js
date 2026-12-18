// Halaman login. Password hanya dikirim ke api/login dan tidak disimpan di browser oleh halaman ini.
"use strict";

(async () => {
  const e = id => document.getElementById(id);
  const pesan = teks => { e("loginPesan").textContent = teks; e("loginPesan").hidden = !teks; };
  const masuk = (tambahan = "") => location.replace(`index.html${tambahan}${location.hash}`);

  e("loginForm").addEventListener("submit", async acara => {
    acara.preventDefault();
    pesan("");
    e("loginTombol").disabled = true;
    e("loginTombol").textContent = "Memeriksa...";
    let teks = "Server login tidak menjawab. Periksa koneksi, lalu coba lagi.";
    try {
      const r = await fetch("api/login", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ akun: e("loginAkun").value, password: e("loginPassword").value }) });
      if (r.ok) return masuk();
      teks = r.status === 429 && !/json/.test(r.headers.get("content-type") ?? "")
        ? "Terlalu banyak percobaan. Coba lagi dalam 10 menit." // dari Firewall, bukan dari api/login
        : (await r.json()).pesan ?? teks;
    } catch { /* pesan bawaan */ }
    e("loginTombol").disabled = false;
    e("loginTombol").textContent = "Masuk";
    e("loginPassword").value = "";
    pesan(teks);
    e("loginPassword").focus();
  });
  document.querySelectorAll("[data-demo]").forEach(t => t.addEventListener("click", () => masuk(`?demo=${t.dataset.demo}`)));

  try {
    const sesi = await bacaSesi();
    if (sesi.masuk) return masuk();
    e("loginDemo").hidden = !sesi.demo;
    e("loginForm").hidden = sesi.demo;
  } catch (galat) { pesan(galat.message); }
  if (!e("loginForm").hidden) e("loginAkun").focus();
})();
