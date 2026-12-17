// Pekerja latar: menjalankan YOLO11n dengan ONNX Runtime Web (CPU, WebAssembly),
// supaya halaman tidak macet. Semuanya dari situs ini; gambar tidak dikirim ke mana pun.
"use strict";
importScripts("deteksi_inti.js", "../pustaka/ort.wasm.min.js");

// Lebih dari 4 utas tidak lebih cepat di laptop uji. Tanpa isolasi lintas asal,
// browser hanya mengizinkan 1 utas.
const UTAS = self.crossOriginIsolated ? Math.max(1, Math.min(4, Math.floor(navigator.hardwareConcurrency / 2))) : 1;
ort.env.wasm.numThreads = UTAS;
ort.env.wasm.wasmPaths = new URL("../pustaka/", self.location.href).href;

let sesi = null;
const muatSesi = () => (sesi ??= ort.InferenceSession.create(new URL("../model/yolo11n.onnx", self.location.href).href, { executionProviders: ["wasm"] })
  .catch(e => { sesi = null; throw e; }));

let kanvas = null;
function piksel(bitmap) {
  const { width: lebar, height: tinggi } = bitmap;
  if (kanvas?.width !== lebar || kanvas.height !== tinggi) kanvas = new OffscreenCanvas(lebar, tinggi);
  const g = kanvas.getContext("2d", { willReadFrequently: true });
  g.drawImage(bitmap, 0, 0);
  bitmap.close();
  return { rgba: g.getImageData(0, 0, lebar, tinggi).data, lebar, tinggi };
}

async function deteksi({ sisi, bitmap, ...gambar }) {
  const s = await muatSesi(), mulai = performance.now();
  const { rgba, lebar, tinggi } = bitmap ? piksel(bitmap) : gambar;
  const p = siapkan(new Uint8ClampedArray(rgba), lebar, tinggi, sisi);
  const keluaran = (await s.run({ [s.inputNames[0]]: new ort.Tensor("float32", p.x, [1, 3, p.T, p.L]) }))[s.outputNames[0]];
  const kotak = bacaKeluaran(keluaran.data, keluaran.dims[2], p);
  return { kotak, ms: performance.now() - mulai };
}

self.onmessage = async ({ data: { id, ...minta } }) => {
  try {
    postMessage({ id, hasil: minta.sisi ? await deteksi(minta) : (await muatSesi(), { utas: UTAS }) });
  } catch (e) {
    postMessage({ id, galat: String(e?.message ?? e) });
  }
};
