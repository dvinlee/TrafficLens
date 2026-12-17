// Hanya menambah dua header isolasi ke berkas situs ini, supaya browser mengizinkan
// beberapa utas CPU untuk deteksi. Dipasang saat halaman Video Sendiri dibuka. Tidak
// menyimpan apa pun dan tidak menghubungi situs lain.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", e => {
  const minta = e.request;
  const alamat = new URL(minta.url);
  if (alamat.origin !== self.location.origin) return;
  // "?youtube": browser yang tidak bisa menampilkan YouTube di halaman terisolasi
  if (minta.mode === "navigate" && alamat.searchParams.has("youtube")) return;
  if (minta.cache === "only-if-cached" && minta.mode !== "same-origin") return;
  e.respondWith(fetch(minta).then(r => {
    if (!r.status) return r;
    const header = new Headers(r.headers);
    header.set("Cross-Origin-Opener-Policy", "same-origin");
    header.set("Cross-Origin-Embedder-Policy", "require-corp");
    return new Response(r.body, { status: r.status, statusText: r.statusText, headers: header });
  }));
});
