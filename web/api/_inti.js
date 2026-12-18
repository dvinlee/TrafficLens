// Inti login: hash password, sesi bertanda tangan, dan batas percobaan. Dipakai
// api/login, api/logout, api/me, dan middleware.js. Berkas berawalan _ tidak menjadi API.
//
// Password dan secret tidak ada di sini. Semuanya dari Environment Variables Vercel, dan
// kalau kosong atau bentuknya salah, login ditolak (bukan dibuka).
import { createHmac, randomBytes, scrypt, timingSafeEqual } from "node:crypto";
import { promisify } from "node:util";

export const AKUN = {
  pengguna: { peran: "user", env: "AKUN_PENGGUNA_HASH" },
  operator: { peran: "admin", env: "AKUN_OPERATOR_HASH" },
};
export const LAMA_SESI = 8 * 3600; // detik
export const MAKS_GAGAL = 5, JENDELA = 10 * 60; // 5 kali gagal per 10 menit per alamat IP
export const NAMA_COOKIE = "__Host-trafficlens"; // __Host-: browser mewajibkan Secure dan Path=/
const MAKS_ISI = 2000, MAKS_ALAMAT = 10000;

export class BelumDiatur extends Error {}
const sekarang = () => Math.floor(Date.now() / 1000);

// ---------------------------------------------------------------- Password
const scryptAsinkron = promisify(scrypt);

// "scrypt:N:r:p:garam:kunci", garam dan kunci base64url. Dibuat buat_hash.py.
export function bacaHash(teks) {
  const m = /^scrypt:(\d+):(\d+):(\d+):([\w-]{22,}):([\w-]{43})$/.exec(String(teks ?? "").trim());
  if (!m) return null;
  const [N, r, p] = m.slice(1, 4).map(Number);
  const wajar = N >= 2 ** 14 && N <= 2 ** 17 && Number.isInteger(Math.log2(N)) && r === 8 && p >= 1 && p <= 5;
  return wajar ? { N, r, p, garam: Buffer.from(m[4], "base64url"), kunci: Buffer.from(m[5], "base64url") } : null;
}

export async function cocok(password, { N, r, p, garam, kunci }) {
  const hasil = await scryptAsinkron(password.normalize("NFC"), garam, kunci.length, { N, r, p, maxmem: 256 * N * r });
  return timingSafeEqual(hasil, kunci);
}

function hashAkun(env) {
  return Object.fromEntries(Object.entries(AKUN).map(([akun, { env: nama }]) => {
    const hash = bacaHash(env[nama]);
    if (!hash) throw new BelumDiatur(`${nama} kosong atau bentuknya salah`);
    return [akun, hash];
  }));
}

// -------------------------------------------------------------------- Sesi
function rahasia(env) {
  const r = String(env.SESI_RAHASIA ?? "").trim();
  if (r.length < 32) throw new BelumDiatur("SESI_RAHASIA kosong atau kurang dari 32 karakter");
  return r;
}
const tandaTangan = (isi, env) => createHmac("sha256", rahasia(env)).update(`sesi.v1.${isi}`).digest();

export function buatSesi(akun, env, kini = sekarang()) {
  const isi = Buffer.from(JSON.stringify({ akun, habis: kini + LAMA_SESI, acak: randomBytes(8).toString("base64url") })).toString("base64url");
  return `${isi}.${tandaTangan(isi, env).toString("base64url")}`;
}

// { akun, peran, habis }, atau null kalau tidak sah. Peran diambil dari AKUN, bukan dari cookie.
export function periksaSesi(token, env, kini = sekarang()) {
  const benar = isi => tandaTangan(isi, env);
  const m = /^([\w-]{1,500})\.([\w-]{43})$/.exec(token ?? "");
  if (!m) { rahasia(env); return null; }
  if (!timingSafeEqual(Buffer.from(m[2], "base64url"), benar(m[1]))) return null;
  let isi;
  try { isi = JSON.parse(Buffer.from(m[1], "base64url")); } catch { return null; }
  if (!Object.hasOwn(AKUN, isi?.akun) || !Number.isInteger(isi.habis)) return null;
  if (isi.habis <= kini || isi.habis > kini + LAMA_SESI) return null;
  return { akun: isi.akun, peran: AKUN[isi.akun].peran, habis: isi.habis };
}

export function sesiDari(request, env, kini) {
  const baris = (request.headers.get("cookie") ?? "").split(";").map(b => b.trim());
  const cookie = baris.find(b => b.startsWith(`${NAMA_COOKIE}=`));
  return periksaSesi(cookie?.slice(NAMA_COOKIE.length + 1), env, kini);
}
const cookieSesi = (nilai, umur) => `${NAMA_COOKIE}=${nilai}; Path=/; Max-Age=${umur}; HttpOnly; Secure; SameSite=Lax`;

// --------------------------------------------------------- Batas percobaan
// Hitungan ada di memori satu instance server: sederhana, tetapi hilang saat instance
// berganti. Batas yang lebih andal adalah aturan Firewall Vercel (docs/langkah_login.md).
export class Pembatas {
  constructor() { this.catatan = new Map(); }
  // Percobaan dicatat sebelum password diperiksa, supaya banyak permintaan sekaligus tetap
  // terhitung. Mengembalikan detik sampai boleh mencoba lagi, atau 0 kalau boleh.
  catat(alamat, kini = sekarang()) {
    const baru = (this.catatan.get(alamat) ?? []).filter(t => t > kini - JENDELA);
    if (baru.length >= MAKS_GAGAL) { this.catatan.set(alamat, baru); return baru[0] + JENDELA - kini; }
    this.catatan.delete(alamat); // dipindah ke urutan terbaru
    this.catatan.set(alamat, [...baru, kini]);
    if (this.catatan.size > MAKS_ALAMAT) this.catatan.delete(this.catatan.keys().next().value);
    return 0;
  }
  // Login berhasil hanya menghapus percobaannya sendiri. Kegagalan lama tetap dihitung,
  // supaya akun pengguna tidak bisa dipakai untuk mengulang tebakan password operator.
  berhasil(alamat) { this.catatan.get(alamat)?.pop(); }
}

// --------------------------------------------------------------------- API
export function jawab(status, isi, header = {}) {
  return new Response(JSON.stringify(isi), { status, headers: {
    "content-type": "application/json; charset=utf-8", "cache-control": "no-store", "x-content-type-options": "nosniff", ...header } });
}

// Login dan logout hanya boleh dikirim dari halaman situs ini sendiri.
function dariSitusIni(request) {
  try {
    return new URL(request.headers.get("origin")).host === (request.headers.get("host") ?? new URL(request.url).host);
  } catch { return false; }
}

// Alasan rincinya hanya masuk log server: pengunjung tidak perlu tahu variabel mana yang salah.
export async function lindungi(kerja) {
  try { return await kerja(); } catch (e) {
    console.error(e instanceof BelumDiatur ? `Login belum diatur: ${e.message}` : e);
    return jawab(503, { pesan: e instanceof BelumDiatur ? "Login belum diatur di server. Hubungi pengelola situs." : "Server login sedang bermasalah. Coba lagi nanti." });
  }
}

export async function login(request, env, pembatas, kini = sekarang()) {
  return lindungi(async () => {
    if (!dariSitusIni(request)) return jawab(403, { pesan: "Permintaan ditolak karena bukan dari halaman situs ini." });
    if (!/^application\/json\b/i.test(request.headers.get("content-type") ?? "")) return jawab(415, { pesan: "Bentuk permintaan tidak dikenal." });
    if (Number(request.headers.get("content-length")) > MAKS_ISI) return jawab(413, { pesan: "Permintaan terlalu besar." });
    const teks = await request.text();
    if (teks.length > MAKS_ISI) return jawab(413, { pesan: "Permintaan terlalu besar." });
    let isi;
    try { isi = JSON.parse(teks); } catch { isi = null; }
    if (typeof isi?.akun !== "string" || typeof isi.password !== "string" || !isi.akun || !isi.password)
      return jawab(400, { pesan: "Isi nama akun dan password." });

    const hash = hashAkun(env);
    rahasia(env); // diperiksa sebelum password, supaya jawabannya tidak membocorkan benar atau salah
    // Vercel menulis ulang x-forwarded-for, jadi pengunjung tidak bisa memalsukannya.
    const alamat = (request.headers.get("x-forwarded-for") ?? "").split(",")[0].trim() || "tidak-dikenal";
    const tunggu = pembatas.catat(alamat, kini);
    if (tunggu) return jawab(429, { pesan: `Terlalu banyak percobaan gagal. Coba lagi dalam ${Math.ceil(tunggu / 60)} menit.` }, { "retry-after": String(tunggu) });

    // Akun yang tidak ada tetap dihitung hash-nya, supaya lama jawabannya sama.
    const akun = isi.akun.trim().toLowerCase(), ada = Object.hasOwn(AKUN, akun);
    const sama = await cocok(isi.password, hash[ada ? akun : "pengguna"]);
    if (!ada || !sama) return jawab(401, { pesan: "Nama akun atau password salah." });
    pembatas.berhasil(alamat);
    return jawab(200, { akun, peran: AKUN[akun].peran }, { "set-cookie": cookieSesi(buatSesi(akun, env, kini), LAMA_SESI) });
  });
}

export function logout(request) {
  if (!dariSitusIni(request)) return jawab(403, { pesan: "Permintaan ditolak karena bukan dari halaman situs ini." });
  return jawab(200, { masuk: false }, { "set-cookie": cookieSesi("", 0) });
}

export async function saya(request, env) {
  return lindungi(() => {
    hashAkun(env);
    const sesi = sesiDari(request, env);
    return jawab(200, sesi ? { masuk: true, ...sesi } : { masuk: false });
  });
}

// --------------------------------------------------------- Pembatasan berkas
// Yang tidak tertulis di sini butuh login. Berkas baru jadi tertutup dengan sendirinya.
const TERBUKA = new Set(["/login.html", "/js/login.js", "/js/sesi.js", "/style.css", "/ikon.svg",
  "/fonts/dm-sans-latin.woff2", "/fonts/space-grotesk-latin.woff2", "/api/login", "/api/logout", "/api/me"]);
// Hanya untuk akun operator: Kendali Operator, lalu Video Sendiri dan Kamera Langsung (skrip
// halamannya, pekerja deteksi, service worker, model YOLO, dan pustaka ONNX Runtime-nya).
// Deteksi Klip tidak memakai satu pun, karena kotaknya sudah dihitung sebelumnya.
const KHUSUS_ADMIN = new Set(["/js/operator.js", "/js/sendiri.js", "/js/kamera.js", "/js/langsung.js",
  "/js/langsung_inti.js", "/js/mesin.js", "/js/deteksi_inti.js", "/js/deteksi_kerja.js", "/sw.js"]);
const FOLDER_ADMIN = ["/model", "/pustaka"];
const khususAdmin = jalur => KHUSUS_ADMIN.has(jalur) || FOLDER_ADMIN.some(f => jalur === f || jalur.startsWith(`${f}/`));

// Response kalau ditolak, atau undefined kalau boleh diteruskan.
export function jaga(request, env) {
  const tolak = (status, pesan) => new Response(pesan, { status, headers: { "content-type": "text/plain; charset=utf-8", "cache-control": "no-store" } });
  let jalur;
  try { jalur = decodeURIComponent(new URL(request.url).pathname); } catch { return tolak(400, "Alamat tidak sah"); }
  // Ejaan lain untuk berkas yang sama (%25, //, \, ..) ditolak, supaya tidak menjadi jalan pintas.
  if (/%|\\|\/\/|\/\.|[^\x20-\x7e]/.test(jalur)) return tolak(400, "Alamat tidak sah");
  if (TERBUKA.has(jalur)) return undefined;

  let sesi = null;
  try { sesi = sesiDari(request, env); } catch (e) { if (!(e instanceof BelumDiatur)) throw e; }
  if (!sesi) {
    const halaman = request.headers.get("sec-fetch-mode") === "navigate" || jalur === "/" || jalur.endsWith(".html");
    if (!halaman) return tolak(401, "Perlu login");
    return new Response(null, { status: 302, headers: { location: new URL("/login.html", request.url).href, "cache-control": "no-store" } });
  }
  if (khususAdmin(jalur.toLowerCase().replace(/\/+$/, "")) && sesi.peran !== "admin") return tolak(403, "Hanya untuk akun operator");
  return undefined;
}
