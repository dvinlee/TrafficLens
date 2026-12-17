"""Bandingkan hitungan deteksi browser (web/js) dengan Python pada frame yang sama.

    python banding_web.py                       semua klip, detik 0 sampai 59
    python banding_web.py --detik 10            lebih cepat, untuk mencoba

Ini uji KESAMAAN dua program, bukan ukuran akurasi: Python juga bisa salah hitung.
Ada dua jalur. "gambar" memberi browser piksel yang sama persis dengan Python, jadi
selisihnya murni dari program. "video" membuka klip di browser seperti halaman Video
Sendiri, jadi selisihnya juga memuat beda pembacaan video.

Chrome dijalankan tanpa jendela dan hanya mengakses komputer ini. Klip asli tidak ada
di git, jadi skrip ini dijalankan lokal. Hasilnya ditulis ke hasil/web/.
"""

import argparse
import json
import os
import shutil
import subprocess
import tempfile
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

from ekspor_web import CLIP_DIR, CLIPS, RESULTS, WEB, thresholds
from src import detector
from src.calibration import load_capacities
from src.density import density_level, density_score
from src.evaluation import EVAL_ROI
from src.pipeline import VEHICLE_NAMES, count_in_roi
from src.roi import scale_roi
from src.roi_file import rois_for_clip

OUT = RESULTS / "web"
SIZES = (960, 640)
SHIFT = 0.01  # sama dengan GESER di web/js/mesin.js
TIMEOUT = 1800

PAGE = """<!doctype html><meta charset="utf-8"><script src="js/deteksi_inti.js"></script><script src="js/mesin.js"></script><script>
(async () => {
  const rencana = await (await fetch("rencana.json")).json(), hasil = [], kanvas = document.createElement("canvas"), acuan = document.createElement("canvas");
  const mesin = new Mesin(), { utas } = await mesin.siap();
  for (const k of rencana.klip) {
    const video = await bukaVideo(await (await fetch(`asli/${k.nama}`)).blob());
    for (let t = 0; t < rencana.detik; t++) {
      const b = await createImageBitmap(await (await fetch(`frame/${k.nama}/${t}.png`)).blob(), { colorSpaceConversion: "none" });
      acuan.width = b.width; acuan.height = b.height;
      acuan.getContext("2d", { willReadFrequently: true }).drawImage(b, 0, 0);
      const mulai = performance.now();
      await ambilFrame(video, t, kanvas);
      const baris = { klip: k.nama, t, ambil_ms: performance.now() - mulai, jalur: {} };
      const A = pikselDari(acuan).data, B = pikselDari(kanvas).data;
      let beda = 0; for (let i = 0; i < A.length; i++) beda += Math.abs(A[i] - B[i]);
      baris.beda_piksel = beda / A.length * 4 / 3;
      for (const [nama, sumber] of [["gambar", acuan], ["video", kanvas]]) for (const sisi of rencana.sisi) {
        const { kotak, ms } = await mesin.deteksi(pikselDari(sumber), sisi);
        baris.jalur[`${nama}_${sisi}`] = { ms, jumlah: Object.values(hitungRoi(kotak, roiPiksel(k.roi, sumber.width, sumber.height)).jumlah) };
      }
      hasil.push(baris);
    }
  }
  return { utas, hasil };
})().catch(e => ({ galat: String(e?.stack ?? e) })).then(h => fetch("hasil", { method: "POST", body: JSON.stringify(h) }));
</script>"""


def chrome_path():
    places = [os.environ.get("CHROME"), shutil.which("chrome"), shutil.which("google-chrome"),
              r"C:\Program Files\Google\Chrome\Application\chrome.exe"]
    found = next((p for p in places if p and Path(p).is_file()), None)
    if found is None:
        raise FileNotFoundError("Chrome tidak ditemukan. Isi variabel lingkungan CHROME dengan lokasinya")
    return found


def detect_on(device, frame, size):
    """detect() apa adanya ("python"), atau dipaksa di CPU seperti browser ("python_cpu")."""
    if device == "python":
        return detector.detect(frame, imgsz=size)
    with mock.patch.object(detector, "get_device", lambda: "cpu"):
        return detector.detect(frame, imgsz=size)


def python_frames(clip, seconds):
    """Frame dan hitungan Python pada tiap detik, untuk kedua ukuran.

    Frame dipilih dari waktunya di dalam berkas, bukan dari nomornya, karena ada klip
    yang frame pertamanya tidak mulai tepat di 0 (k04: 0,033 detik).
    """
    cap = cv2.VideoCapture(str(CLIP_DIR / clip))
    if not cap.isOpened():
        raise ValueError(f"Video tidak bisa dibuka: {CLIP_DIR / clip}")
    fps, frames, counts, frame = cap.get(cv2.CAP_PROP_FPS), [], [], None
    try:
        while len(frames) < seconds:
            previous, (ok, frame) = frame, cap.read()
            if not ok:
                raise ValueError(f"{clip} lebih pendek dari {seconds} detik")
            if cap.get(cv2.CAP_PROP_PTS) / fps <= len(frames) + SHIFT:
                continue
            # frame ini sudah lewat, jadi yang sedang tampil adalah frame sebelumnya
            following, frame = frame, previous if previous is not None else frame
            polygon = scale_roi(rois_for_clip(clip)[EVAL_ROI], frame)
            frames.append(cv2.imencode(".png", frame, [cv2.IMWRITE_PNG_COMPRESSION, 1])[1].tobytes())
            counts.append({d: {s: list(count_in_roi(detect_on(d, frame, s), polygon)["counts"].values())
                               for s in SIZES} for d in ("python", "python_cpu")})
            frame = following
    finally:
        cap.release()
    return frames, counts


class Handler(SimpleHTTPRequestHandler):
    """web/ ditambah halaman uji, dengan header isolasi seperti yang dipasang web/sw.js."""

    def __init__(self, *args, files, done, **kwargs):
        self.files, self.done = files, done
        super().__init__(*args, directory=str(WEB), **kwargs)

    def end_headers(self):
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Embedder-Policy", "require-corp")
        super().end_headers()

    def do_GET(self):
        body = self.files.get(self.path)
        if body is None:
            return super().do_GET()
        self.send_response(200)
        self.send_header("Content-Type", "text/html" if self.path == "/uji.html" else "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        self.done.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(204)
        self.end_headers()
        self.done[0]["event"].set()

    def log_message(self, *args):
        pass


def browser_counts(files):
    done = [{"event": threading.Event()}]
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, files=files, done=done))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        browser = subprocess.Popen([chrome_path(), "--headless=new", "--disable-gpu", "--no-first-run",
                                    f"--user-data-dir={profile}",
                                    f"http://127.0.0.1:{server.server_port}/uji.html"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            if not done[0]["event"].wait(TIMEOUT):
                raise ValueError("Browser tidak selesai")
        finally:
            browser.terminate()
            browser.wait()
            server.shutdown()
    if "galat" in done[1]:
        raise ValueError(f"Galat di browser: {done[1]['galat']}")
    return done[1]


def compare(rows, capacity, low, high):
    """Ringkasan selisih per jalur. rows: [{klip, python: {...}, browser: {...}}]"""
    result = {}
    for route in rows[0]["browser"]:
        size = int(route.split("_")[1])
        a = np.array([r["python"][size] for r in rows])
        b = np.array([r["browser"][route] for r in rows])
        scores = [[density_score(dict(zip(VEHICLE_NAMES, map(int, x))), capacity=capacity[r["klip"]]) for x in pair]
                  for r, *pair in zip(rows, a, b)]
        levels = [[density_level(s, low, high) for s in pair] for pair in scores]
        result[route] = {
            "frame": len(rows), "frame_sama": int((a == b).all(axis=1).sum()),
            "kendaraan_python": int(a.sum()), "kendaraan_browser": int(b.sum()), "selisih": int(np.abs(a - b).sum()),
            "selisih_total_maks": int(np.abs(a.sum(axis=1) - b.sum(axis=1)).max()),
            "selisih_S_maks": round(max(abs(x - y) for x, y in scores), 4),
            "tingkat_sama": sum(x == y for x, y in levels),
            "per_klip": {c: [int(sum((a[i] == b[i]).all() for i in idx)), len(idx)] for c in capacity
                         if (idx := [i for i, r in enumerate(rows) if r["klip"] == c])},
        }
    return result


NAMES = {"gambar": "Gambar sama persis", "video": "Video dibaca browser"}


def comma(value, digits=1):
    return f"{value:.{digits}f}".replace(".", ",")


def report(data):
    def line(route, s):
        kind, size = route.split("_")[:2]
        device = "CPU" if route.endswith("_cpu") else data["alat_python"]
        return (f"| {NAMES[kind]} | {device} | {size} | {s['frame_sama']} dari {s['frame']} | {s['selisih']} "
                f"| {s['kendaraan_python']} | {s['kendaraan_browser']} | {s['tingkat_sama']} dari {s['frame']} |")
    clips = list(next(iter(data["ringkasan"].values()))["per_klip"])
    size_note = data["beda_ukuran"]
    return "\n".join([
        "# Deteksi browser dibandingkan dengan Python", "",
        "Uji kesamaan dua program, **bukan ukuran akurasi**. Dibuat oleh `python banding_web.py`.", "",
        f"Frame: {len(clips)} klip, satu frame per detik, detik 0 sampai {data['detik'] - 1}. Python memakai",
        "`detect()` dan `count_in_roi()` dengan YOLO11n asli; browser memakai model yang sama dalam bentuk",
        "ONNX di Chrome, hanya CPU. ROI dan C memakai nilai yang sudah ada.", "",
        "| Jalur | Python di | Ukuran | Frame dengan hitungan sama | Selisih hitungan | Total Python | Total browser | Tingkat sama |",
        "|---|---|---|---|---|---|---|---|",
        *(line(r, s) for r, s in data["ringkasan"].items()), "",
        "- **Gambar sama persis**: browser menerima piksel yang sama dengan Python. Beda kecil antara GPU",
        "  dan CPU bisa memindahkan kendaraan yang keyakinannya tepat di sekitar batas 0,35.",
        "- **Video dibaca browser**: browser membuka klip sendiri, seperti di halaman Video Sendiri. Warna",
        f"  pikselnya berbeda rata-rata {comma(data['beda_piksel'])} dari 255, karena Chrome dan OpenCV mengubah",
        "  warna video dengan cara yang tidak sama.",
        f"  Pada {sum(r['beda_piksel'] > 3 for r in data['frame'])} frame bedanya di atas 3; di sana browser bisa jadi menampilkan frame tetangganya.",
        "- Selisih hitungan dijumlahkan per frame dan per kelas, jadi mobil yang berubah menjadi truk",
        "  dihitung dua.", "",
        "## Per klip", "", f"Frame dengan hitungan sama, Python di {data['alat_python']}:", "",
        "| Jalur | Ukuran | " + " | ".join(Path(c).stem for c in clips) + " |", "|---" * (len(clips) + 2) + "|",
        *(f"| {NAMES[r.split('_')[0]]} | {r.split('_')[1]} | " +
          " | ".join(f"{a} dari {n}" for a, n in s["per_klip"].values()) + " |"
          for r, s in data["ringkasan"].items() if not r.endswith("_cpu")), "",
        "## Mode cepat (640)", "",
        f"Di Python sendiri, ukuran 640 menghitung {size_note['total_640']} kendaraan dan ukuran 960 menghitung",
        f"{size_note['total_960']}. Hitungannya sama pada {size_note['frame_sama']} dari {size_note['frame']} frame, dan tingkatnya sama pada",
        f"{size_note['tingkat_sama']}. Jadi memilih mode cepat mengubah hasil lebih banyak daripada pindah ke browser.", "",
        "## Waktu di komputer ini", "",
        f"Median dengan {data['utas']} utas CPU: " + ", ".join(
            f"{s} piksel {comma(data['ms'][str(s)] / 1000, 2)} detik per frame" for s in SIZES) +
        f", ditambah {comma(data['ambil_ms'] / 1000, 2)} detik untuk mengambil frame dari video.", ""])


def main():
    parser = argparse.ArgumentParser(description="Bandingkan hitungan browser dan Python.")
    parser.add_argument("--detik", type=int, default=60)
    args = parser.parse_args()
    try:
        if args.detik < 1:
            raise ValueError("--detik harus minimal 1")
        capacity, (low, high) = load_capacities(CLIP_DIR / "kapasitas_roi.json"), thresholds()
        files, python = {"/uji.html": PAGE.encode()}, {}
        for clip in CLIPS:
            frames, python[clip] = python_frames(clip, args.detik)
            files[f"/asli/{clip}"] = (CLIP_DIR / clip).read_bytes()
            files.update({f"/frame/{clip}/{t}.png": f for t, f in enumerate(frames)})
            print(f"{clip}: {len(frames)} frame dihitung Python")
        files["/rencana.json"] = json.dumps({"detik": args.detik, "sisi": SIZES, "klip": [
            {"nama": c, "roi": [list(map(float, p)) for p in rois_for_clip(c)[EVAL_ROI]]} for c in CLIPS]}).encode()
        browser = browser_counts(files)
    except (FileNotFoundError, ValueError) as e:
        parser.error(str(e))
    rows = [{"klip": h["klip"], "t": h["t"], "beda_piksel": round(h["beda_piksel"], 1), **python[h["klip"]][h["t"]],
             "browser": {r: v["jumlah"] for r, v in h["jalur"].items()}} for h in browser["hasil"]]
    sizes = compare([{"klip": r["klip"], "python": {960: r["python"][960]},
                      "browser": {"ukuran_960": r["python"][640]}} for r in rows], capacity, low, high)["ukuran_960"]
    median = lambda values: round(float(np.median(values)), 1)
    data = {
        "detik": args.detik, "alat_python": "CPU" if detector.get_device() == "cpu" else "GPU", "utas": browser["utas"], "ringkasan": {
            **{f"{route}_cpu": s for route, s in compare(
                [{"klip": r["klip"], "python": r["python_cpu"],
                  "browser": {k: v for k, v in r["browser"].items() if k.startswith("gambar")}} for r in rows],
                capacity, low, high).items()},
            **compare(rows, capacity, low, high)},
        "beda_ukuran": {"frame": sizes["frame"], "frame_sama": sizes["frame_sama"], "tingkat_sama": sizes["tingkat_sama"],
                        "total_960": sizes["kendaraan_python"], "total_640": sizes["kendaraan_browser"]},
        "beda_piksel": median([h["beda_piksel"] for h in browser["hasil"]]),
        "beda_piksel_maks": round(max(h["beda_piksel"] for h in browser["hasil"]), 1),
        "ambil_ms": median([h["ambil_ms"] for h in browser["hasil"]]),
        "ms": {str(s): median([h["jalur"][f"video_{s}"]["ms"] for h in browser["hasil"]]) for s in SIZES},
        "frame": rows,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "banding.json").write_text(json.dumps(data, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    (OUT / "laporan.md").write_text(report(data), encoding="utf-8", newline="\n")
    print(report(data))
    print(f"Ditulis ke {OUT}")


if __name__ == "__main__":
    main()
