// Tiruan kecil Vercel untuk tes: middleware.js, lalu api/*.js, lalu berkas statis. Bukan untuk
// dipakai sebagai server sungguhan. Nilai login dibaca dari environment variable.
//
//     node tests/server_tiruan.mjs [port]
import { createReadStream, existsSync, statSync } from "node:fs";
import { createServer } from "node:http";
import { extname, join } from "node:path";
import { Readable } from "node:stream";
import { fileURLToPath } from "node:url";
import middleware from "../web/middleware.js";

const WEB = fileURLToPath(new URL("../web/", import.meta.url));
const JENIS = { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".json": "application/json",
  ".svg": "image/svg+xml", ".woff2": "font/woff2", ".mp4": "video/mp4", ".wasm": "application/wasm", ".mjs": "text/javascript; charset=utf-8" };

async function layani(request) {
  const ditolak = await middleware(request);
  if (ditolak) return ditolak;
  const jalur = decodeURIComponent(new URL(request.url).pathname);
  const api = /^\/api\/([a-z]+)$/.exec(jalur);
  if (api && existsSync(join(WEB, "api", `${api[1]}.js`))) {
    const kerja = (await import(`../web/api/${api[1]}.js`))[request.method];
    return kerja ? kerja(request) : new Response(null, { status: 405 });
  }
  const berkas = join(WEB, jalur === "/" ? "index.html" : jalur);
  if (jalur.startsWith("/api/") || !existsSync(berkas) || !statSync(berkas).isFile()) return new Response("Tidak ada", { status: 404 });
  return new Response(Readable.toWeb(createReadStream(berkas)), { headers: {
    "content-type": JENIS[extname(berkas)] ?? "application/octet-stream", "cache-control": "public, max-age=0, must-revalidate" } });
}

const server = createServer(async (minta, balas) => {
  const header = new Headers(Object.entries(minta.headers).filter(([, v]) => typeof v === "string"));
  header.set("x-forwarded-for", minta.headers["x-tes-ip"] ?? minta.socket.remoteAddress); // seperti Vercel, kiriman pengunjung ditimpa
  const r = await layani(new Request(`http://${minta.headers.host}${minta.url}`, { method: minta.method, headers: header,
    ...(["GET", "HEAD"].includes(minta.method) ? {} : { body: Readable.toWeb(minta), duplex: "half" }) })).catch(e => {
    console.error(e);
    return new Response("Galat", { status: 500 });
  });
  balas.writeHead(r.status, Object.fromEntries(r.headers));
  if (r.body && minta.method !== "HEAD") Readable.fromWeb(r.body).on("error", () => balas.destroy()).pipe(balas);
  else balas.end();
});
server.listen(Number(process.argv[2] ?? 0), "127.0.0.1", () => console.log(`siap ${server.address().port}`));
