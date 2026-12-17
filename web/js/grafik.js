// Grafik SVG kecil tanpa pustaka luar.
"use strict";

const WARNA = { biru: "#5aa7f5", terang: "#e8eff3", tinta: "#f1f5f7", redup: "#aab8c2", garis: "#2b3740", pita: "#1c4a37" };

function skalaRapi(maks) {
  const kasar = maks / 4, pangkat = 10 ** Math.floor(Math.log10(kasar));
  const langkah = [1, 2, 2.5, 5, 10].map(k => k * pangkat).find(l => l >= kasar);
  const atas = Math.ceil(maks / langkah - 1e-9) * langkah;
  return { atas, tanda: Array.from({ length: Math.round(atas / langkah) + 1 }, (_, i) => i * langkah) };
}

// Grafik garis atau batang dengan sumbu x berupa bilangan.
// o: {x0, x1, seri:[{nama, warna, titik:[[x,y]], putus, tebal}], batang:[{x, lebar, y, teks}],
//     pita:[[dari,sampai]], acuan:[{y, teks}], tandaX:[], formatX, formatY, maks, tinggi, ket, jelaskan(x)}
// Mengembalikan {kursor(x)} untuk garis penunjuk waktu.
function grafik(wadah, o) {
  wadah.innerHTML = "";
  const L = Math.max(260, wadah.clientWidth), T = o.tinggi || 240;
  const m = { kiri: 46, kanan: 12, atas: 10, bawah: 26 };
  const sk = skalaRapi(o.maks), digit = sk.tanda[1] < 0.1 ? 2 : sk.tanda[1] < 1 || sk.tanda[1] % 1 ? 1 : 0;
  const fy = o.formatY || (v => angka(v, digit));
  const X = x => m.kiri + (x - o.x0) / (o.x1 - o.x0) * (L - m.kiri - m.kanan);
  const Y = y => T - m.bawah - y / sk.atas * (T - m.atas - m.bawah);
  let s = `<svg viewBox="0 0 ${L} ${T}" width="${L}" height="${T}" role="img" aria-label="${aman(o.ket)}">`;
  for (const [a, b] of o.pita || []) s += `<rect x="${X(a)}" y="${m.atas}" width="${Math.max(0.5, X(b) - X(a))}" height="${T - m.atas - m.bawah}" fill="${WARNA.pita}"/>`;
  for (const t of sk.tanda) s += `<line x1="${m.kiri}" x2="${L - m.kanan}" y1="${Y(t)}" y2="${Y(t)}" stroke="${WARNA.garis}"/><text x="${m.kiri - 8}" y="${Y(t) + 4}" text-anchor="end">${fy(t)}</text>`;
  for (const t of o.tandaX) s += `<text x="${X(t)}" y="${T - 7}" text-anchor="${X(t) > L - 40 ? "end" : "middle"}">${o.formatX(t)}</text>`;
  for (const a of o.acuan || []) s += `<line x1="${m.kiri}" x2="${L - m.kanan}" y1="${Y(a.y)}" y2="${Y(a.y)}" stroke="${WARNA.redup}" stroke-dasharray="4 4"/>`;
  for (const b of o.batang || []) s += `<rect x="${X(b.x)}" y="${Y(b.y)}" width="${Math.max(1, X(b.x + b.lebar) - X(b.x) - 1)}" height="${Y(0) - Y(b.y)}" fill="${WARNA.biru}"/>`;
  for (const g of o.seri || []) s += `<polyline fill="none" stroke="${g.warna}" stroke-width="${g.tebal || 2}" stroke-linejoin="round" ${g.putus ? 'stroke-dasharray="6 4"' : ""} points="${g.titik.map(([x, y]) => `${X(x).toFixed(1)},${Y(y).toFixed(1)}`).join(" ")}"/>`;
  for (const a of o.acuan || []) s += `<text x="${L - m.kanan}" y="${Y(a.y) - 5}" text-anchor="end">${a.teks}</text>`;
  s += `<line class="penunjuk" y1="${m.atas}" y2="${T - m.bawah}" stroke="${WARNA.tinta}" stroke-width="1.5" visibility="hidden"/>`;
  s += `<line class="silang" y1="${m.atas}" y2="${T - m.bawah}" stroke="${WARNA.redup}" visibility="hidden"/></svg>`;
  wadah.innerHTML = s + `<div class="tip" hidden></div>`;

  const svg = wadah.querySelector("svg"), tip = wadah.querySelector(".tip");
  const silang = svg.querySelector(".silang"), penunjuk = svg.querySelector(".penunjuk");
  const letak = (garis, x) => {
    garis.setAttribute("x1", X(x)); garis.setAttribute("x2", X(x));
    garis.setAttribute("visibility", x >= o.x0 && x <= o.x1 ? "visible" : "hidden");
  };
  if (o.jelaskan) {
    svg.addEventListener("pointermove", e => {
      const px = e.clientX - svg.getBoundingClientRect().left;
      const x = Math.min(o.x1, Math.max(o.x0, o.x0 + (px - m.kiri) / (L - m.kiri - m.kanan) * (o.x1 - o.x0)));
      const hasil = o.jelaskan(x);
      if (!hasil) return;
      letak(silang, hasil.x);
      tip.innerHTML = hasil.html;
      tip.hidden = false;
      const lebar = tip.offsetWidth, kiri = X(hasil.x) + 12;
      tip.style.left = `${kiri + lebar > L ? Math.max(0, X(hasil.x) - lebar - 12) : kiri}px`;
    });
    svg.addEventListener("pointerleave", () => { tip.hidden = true; silang.setAttribute("visibility", "hidden"); });
  }
  return { kursor: x => letak(penunjuk, x) };
}

// Batang mendatar dengan angka di ujungnya. baris: [{nama, nilai, teks, utama, ket}]
function batang(baris, maks) {
  const p = v => `${(100 * v / maks).toFixed(2)}%`;
  return `<div class="batang">${baris.map(b => `<div class="batang-baris${b.utama ? " utama" : ""}">
    <div class="batang-nama">${b.nama}${b.ket ? `<small>${b.ket}</small>` : ""}</div>
    <div class="batang-rel"><i style="width:${p(b.nilai)}"></i></div>
    <div class="batang-nilai">${b.teks}</div></div>`).join("")}</div>`;
}
