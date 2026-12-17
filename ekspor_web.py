"""Ekspor hasil yang sudah ada ke web/ (W6). Halaman web hanya membaca berkas ini.

    python ekspor_web.py data     angka ke web/data/*.json (tanpa YOLO)
    python ekspor_web.py video    kotak deteksi 15 detik, dan video untuk web/media/ (dengan YOLO)
    python ekspor_web.py model    yolo11n.pt menjadi web/model/yolo11n.onnx

"data" menyusun ulang simulasi W4 detik demi detik dan BERHENTI kalau rata-rata
tunggunya berbeda dari hasil/simulasi/hasil.json. Prediksi hanya disalin dari hasil
yang sudah ada. Ringkasan evaluasi tidak tampil di web; berkasnya ditulis ke
hasil/evaluasi/ringkasan.json untuk laporan.

"video" memakai 15 detik PERTAMA tiap klip, supaya potongannya tidak dipilih dari
hasil yang bagus. Tiap frame kedua diproses, dan hitungannya dicocokkan dengan
data/olahan/. Kompresinya memerlukan paket imageio-ffmpeg. Di data/klip/sumber.json,
hanya klip dengan "putar": "situs" dan "tampil": true yang dibuatkan video; kotak dan
hitungannya diekspor untuk semua klip.

Tiap web/data/<nama>.json punya salinan <nama>.js dengan isi yang sama, karena browser
melarang halaman yang dibuka sebagai berkas (file://) membaca JSON.

"model" dipakai halaman Video Sendiri untuk deteksi di browser. Memerlukan paket onnx
dan onnxslim, dan hanya perlu dijalankan lagi kalau modelnya diganti.

S dan tingkat di web memakai C per ROI dan ambang yang disetujui (kalibrasi.json),
bukan nilai bawaan di src/density.py.
"""

import argparse
import json
import os
import shutil
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

import cv2
import numpy as np

from evaluasi import read_json
from prediksi import DAY_NAMES
from siapkan_klip import output_path
from simulasi import CLIP_DATA, CONFIG as SIM_CONFIG, build_arrivals, load_arms
from src.arrivals import read_crossing_times
from src.calibration import load_capacities
from src.clip_data import load_clip, roi_counts
from src.controller import discharge_rate, green_duration, queue_green
from src.density import DEFAULT_WEIGHTS, density_level, density_score
from src.detector import DEFAULT_MODEL_PATH, detect
from src.evaluation import EVAL_ROI
from src.pipeline import VEHICLE_NAMES, count_in_roi
from src.roi import scale_roi
from src.roi_file import rois_for_clip
from src.simulation import WEIGHTS, adaptive_light, fixed_light, run_queue
from src.visualize import draw_results

CLIP_DIR = Path("data") / "klip"
RESULTS = Path("hasil")
WEB = Path("web")
DATA, MEDIA, MODEL = WEB / "data", WEB / "media", WEB / "model" / "yolo11n.onnx"

CLIPS = ["k01.mp4", "k02.mp4", "k03.mp4", "k04.mp4"]
LIGHTS = ("B", "A", "best", "reference")
REASONS = ["skor_tertinggi", "batas_tunggu", "semua_nol", "tetap"]
LOADS = (0.15, 0.2, 0.25)  # ketiganya sudah dijalankan di W4
TOLERANCE = 1e-9
CONFIG_LIMITS = (10, 120)  # rentang batas hijau yang boleh diatur operator, kebijakan prototipe

VIDEO_SECONDS = 15
VIDEO_STEP = 2      # tiap frame kedua: 30 fps menjadi 15 fps
MAX_WIDTH = 854     # video yang lebih lebar diperkecil; deteksinya tetap pada ukuran asli
CRF = 23            # mutu H.264; makin kecil makin bagus dan makin besar berkasnya
MAX_BYTES = 5_000_000


def write_data(name, data, folder=None):
    """JSON ringkas, ditulis utuh supaya berkas lama tidak tersisa separuh."""
    folder = folder or DATA
    folder.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    (folder / name).write_text(text + "\n", encoding="utf-8", newline="\n")
    if folder == DATA:  # salinan untuk halaman yang dibuka sebagai berkas
        stem = Path(name).stem
        (folder / f"{stem}.js").write_text(f'dataLuring["{stem}"]={text};\n', encoding="utf-8", newline="\n")


def need(path):
    data = read_json(path)
    if data is None:
        raise FileNotFoundError(f"Berkas hasil tidak ditemukan: {path}")
    return data


# ---------------------------------------------------------------------------
# Simulasi (W4)
# ---------------------------------------------------------------------------
def tenths(array):
    """Bulatkan ke 0,1 dan simpan sebagai bilangan bulat (nilai x 10)."""
    return np.rint(np.asarray(array) * 10).astype(int).tolist()


def trace(arrivals, arms, light, config, expected):
    """Jejak satu lampu. expected = rata-rata tunggu di hasil W4."""
    yellow, all_red = config["kuning"], config["semua_merah"]
    decisions = []

    def recorded(phase, queue, waits):
        decisions.append((queue @ WEIGHTS, dict(waits)))
        return light(phase, queue, waits)

    history, phases, _ = run_queue(arrivals, arms, recorded, config["mu_per_lajur"], yellow, all_red)
    wait = float(history.sum() / arrivals.sum())
    if abs(wait - expected) > TOLERANCE:
        raise ValueError(f"Rata-rata tunggu {wait} berbeda dari hasil W4 {expected}. Ekspor dihentikan")

    names = [a["name"] for a in arms]
    capacity = np.array([a["capacity"] for a in arms])
    rows, start = [], 0
    for (name, green, reason), (load, waits) in zip(phases, decisions):
        rows.append({"lengan": names.index(name), "mulai": start, "hijau": green,
                     "alasan": REASONS.index(reason), "S": np.round(load / capacity, 3).tolist(),
                     "tunggu": [waits[n] for n in names], "beban": round(float(load[names.index(name)]), 2)})
        start += green + yellow + all_red
    return {"antrean": tenths(history.sum(axis=2)), "beban": tenths(history @ WEIGHTS), "fase": rows}


def light_for(name, arms, config, best_green):
    adaptive = config["adaptif"]
    if name in "AB":
        return adaptive_light(arms, name, config["mu_per_lajur"], adaptive["hijau_min"],
                              adaptive["hijau_maks"], adaptive["batas_tunggu"])
    return fixed_light(arms, best_green if name == "best" else config["tetap"]["acuan"])


def examples(phases, arms, config):
    """Contoh keputusan sungguhan dari varian B, dihitung ulang dengan fungsi controller."""
    adaptive, mu = config["adaptif"], config["mu_per_lajur"]
    limits = (adaptive["hijau_min"], adaptive["hijau_maks"])
    first = {
        "Antrean pendek": lambda p: p["alasan"] == 0 and p["hijau"] == limits[0],
        "Antrean panjang": lambda p: p["hijau"] == max(x["hijau"] for x in phases),
        "Batas tunggu tercapai": lambda p: p["alasan"] == 1,
    }
    result = []
    for title, match in first.items():
        p = next((p for p in phases if match(p)), None)
        if p is None:
            continue
        arm = arms[p["lengan"]]
        rate = discharge_rate(arm["lanes"], mu)
        green_b = queue_green(p["beban"], rate, *limits)
        if green_b != p["hijau"]:
            raise ValueError(f"Contoh '{title}' tidak cocok: {green_b} dan {p['hijau']}")
        result.append({"judul": title, **p, "laju": rate, "mentah": round(p["beban"] / rate, 2),
                       "hijau_A": round(green_duration(p["beban"] / arm["capacity"], *limits), 1)})
    return result


def export_simulation():
    config, saved = need(SIM_CONFIG), need(RESULTS / "simulasi" / "hasil.json")
    if saved["config"] != config:
        raise ValueError(f"{SIM_CONFIG} berbeda dari konfigurasi di hasil W4")
    arms, samples = load_arms(config)
    export_arrivals(config, arms, samples)
    summary = []
    for f in LOADS:
        if f == config["f"]:
            full = saved["main"]
        else:
            full = next(x for x in saved["f"] if x["f"] == f)
        arrivals = build_arrivals(config, arms, samples, f)
        lights = {n: trace(arrivals, arms, light_for(n, arms, config, full["best_green"]), config,
                           full[n]["wait"]) for n in LIGHTS}
        write_data(f"jejak_{round(f * 100):03d}.json", {"f": f, "lampu": lights})
        if f == config["f"]:
            chosen = examples(lights["B"]["fase"], arms, config)
        summary.append({"f": f, "tetap_terbaik": full["best_green"],
                        "lampu": {n: light_summary(lights[n], full[n]["wait"]) for n in LIGHTS}})
    low, high = thresholds()
    write_data("simulasi.json", {
        "lengan": [{"nama": a["name"], "lajur": a["lanes"], "T": round(a["T"], 2), "C": a["capacity"]}
                   for a in arms],
        "ambang": [low, high], "mu": config["mu_per_lajur"], "f": config["f"],
        "detik": config["lama_detik"], "kuning": config["kuning"], "semua_merah": config["semua_merah"],
        "hijau_min": config["adaptif"]["hijau_min"], "hijau_maks": config["adaptif"]["hijau_maks"],
        "batas_tunggu": config["adaptif"]["batas_tunggu"], "acuan": config["tetap"]["acuan"],
        "alasan": REASONS, "bobot": DEFAULT_WEIGHTS, "beban": summary, "contoh": chosen,
        "dicoba": {g: round(s["wait"], 2) for g, s in saved["main"]["fixed"].items()},
        "titik_mulai": {"menang": sum(s["B"]["wait"] < s["best"]["wait"] for s in saved["starts"]),
                        "n": len(saved["starts"])},
    })


def export_arrivals(config, arms, samples):
    """Hitungan klip tiap detik simulasi, untuk mode operator (kedatangan = N / T x f)."""
    unit = [{**a, "T": 1.0} for a in arms]  # T = 1 dan f = 1: hasilnya N apa adanya
    counts = build_arrivals(config, unit, samples, 1)
    write_data("kedatangan.json", {"T": [a["T"] for a in arms], "N": counts.astype(int).tolist()})


def light_summary(light, wait):
    greens = [p["hijau"] for p in light["fase"]]
    return {"tunggu": round(wait, 2), "fase": len(greens), "hijau_rata": round(sum(greens) / len(greens), 1),
            "hijau_min": min(greens), "hijau_maks": max(greens),
            "fase_terpendek": greens.count(min(greens)),
            "antrean_maks": max(max(row) for row in light["antrean"]) / 10,
            "alasan": {r: sum(p["alasan"] == i for p in light["fase"]) for i, r in enumerate(REASONS)}}


def thresholds():
    c = need(CLIP_DIR / "kalibrasi.json")
    return c["low"], c["high"]


# ---------------------------------------------------------------------------
# Evaluasi (W1-W3) dan prediksi (W5): disalin, tidak dihitung ulang
# ---------------------------------------------------------------------------
def export_evaluation():
    folder = RESULTS / "evaluasi"
    detection, test = need(folder / "deteksi.json"), need(folder / "uji.json")
    calibration, repeat = need(folder / "kalibrasi.json"), need(folder / "konsistensi.json")
    if detection["blind"] is None:
        raise ValueError("Hitungan buta belum ada di deteksi.json")
    write_data("ringkasan.json", {
        "hitungan": detection["blind"], "hitungan_lama": {k: detection["old"][k] for k in ("identical", "n")},
        "uji": {k: test[k] for k in ("clips", "low", "high", "labels", "levels", "majority", "old", "points")},
        "kalibrasi": {k: calibration[k] for k in ("clips", "low", "high", "labels", "levels", "bootstrap",
                                                  "majority", "old")},
        "konsistensi": repeat,
    }, folder)


def export_forecast():
    saved = need(RESULTS / "prediksi" / "hasil.json")
    m, first = saved["main"], datetime.strptime(saved["start"], "%Y-%m-%d %H:%M")
    n = len(m["truth"])
    days = [first + timedelta(days=saved["days"] - n + i) for i in range(n)]
    write_data("prediksi.json", {
        "titik": saved["recipe"]["titik"], "minggu": saved["recipe"]["minggu"], "seed": saved["recipe"]["seed"],
        "hari": [{"tanggal": d.strftime("%Y-%m-%d"), "nama": DAY_NAMES[d.weekday()],
                  "libur": i in m["holiday"]} for i, d in enumerate(days)],
        "data": m["truth"],
        "prediksi": {k: np.round(v, 4).tolist() for k, v in m["predictions"].items()},
        "mae": m["mae"], "mae_harian": m["daily_mae"], "selisih": m["comparison"],
        "akurasi_tingkat": {k: v["accuracy"] for k, v in m["levels"].items()},
        "selalu_terbanyak": {"tingkat": m["majority"]["level"], "akurasi": m["majority"]["accuracy"]},
        "puncak": {k: {p: v[p]["mean_minutes"] for p in ("pagi", "sore")} for k, v in m["peaks"].items()},
        "slot_kejadian": m["incident_slots"],
        "seed_lain": {"terpenuhi": sum(s["better"] for s in saved["seeds"]), "n": len(saved["seeds"]),
                      "mae_M2": sorted(round(s["mae"]["M2"], 4) for s in saved["seeds"])},
    })


def export_clips():
    """Keterangan klip untuk halaman Deteksi Klip dan jendela Tentang."""
    sources = need(CLIP_DIR / "sumber.json")["klip"]
    crossing, capacity = read_crossing_times(CLIP_DIR / "waktu_lintas.csv"), load_capacities(
        CLIP_DIR / "kapasitas_roi.json")
    low, high = thresholds()
    rows = []
    for clip in CLIPS:
        data = load_clip(output_path(clip, CLIP_DATA))
        rows.append({"klip": Path(clip).stem, "lebar": data["lebar"], "tinggi": data["tinggi"],
                     "menit": round(data["jumlah_frame"] / data["fps"] / 60, 1), "C": capacity[clip],
                     "lajur": crossing[clip]["lanes"], "T": round(crossing[clip]["T"], 2),
                     "n_T": crossing[clip]["n"], "sumber": sources[clip]})
    write_data("klip.json", {"klip": rows, "ambang": [low, high], "bobot": DEFAULT_WEIGHTS})


# ---------------------------------------------------------------------------
# Video deteksi
# ---------------------------------------------------------------------------
def encode(frames, fps, path):
    """Simpan frame BGR sebagai H.264 yang bisa diputar browser."""
    try:
        import imageio_ffmpeg
    except ImportError as e:
        raise ImportError("Paket imageio-ffmpeg belum ada. Pasang: pip install imageio-ffmpeg") from e
    h, w = frames[0].shape[:2]
    path.parent.mkdir(parents=True, exist_ok=True)
    command = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo",
               "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-", "-an",
               "-vf", f"scale='min({MAX_WIDTH},iw)':-2:flags=area",
               "-c:v", "libx264", "-preset", "slow", "-crf", str(CRF), "-pix_fmt", "yuv420p",
               "-movflags", "+faststart", str(path)]
    subprocess.run(command, input=b"".join(f.tobytes() for f in frames), check=True)


def box_row(box, polygon):
    """Satu kotak untuk replay: [kelas, keyakinan dalam persen, x1, y1, x2, y2, 1 kalau di dalam ROI]."""
    return [VEHICLE_NAMES.index(box["class_name"]), round(box["confidence"] * 100),
            box["x1"], box["y1"], box["x2"], box["y2"], count_in_roi([box], polygon)["inside"]]


def process_clip(clip, capacity, low, high, detect_fn=detect):
    """Deteksi 15 detik pertama. Mengembalikan (frame beranotasi, fps keluaran, hitungan dan kotak)."""
    cap = cv2.VideoCapture(str(CLIP_DIR / clip))
    if not cap.isOpened():
        raise ValueError(f"Video tidak bisa dibuka: {CLIP_DIR / clip}")
    fps = cap.get(cv2.CAP_PROP_FPS)
    frames, counts, replay, polygon = [], [], [], None
    try:
        for index in range(round(VIDEO_SECONDS * fps)):
            ok, frame = cap.read()
            if not ok:
                raise ValueError(f"{clip} lebih pendek dari {VIDEO_SECONDS} detik")
            if index % VIDEO_STEP:
                continue
            if polygon is None:
                polygon = scale_roi(rois_for_clip(clip)[EVAL_ROI], frame)
            boxes = detect_fn(frame)  # SEKALI per frame
            frames.append(draw_results(frame, boxes, [polygon])[0])
            counts.append(count_in_roi(boxes, polygon)["counts"])
            replay.append([box_row(b, polygon) for b in boxes])
    finally:
        cap.release()
    scores = [density_score(c, capacity=capacity) for c in counts]
    height, width = frames[0].shape[:2]
    return frames, fps / VIDEO_STEP, {
        "lebar": width, "tinggi": height, "roi": np.round(rois_for_clip(clip)[EVAL_ROI], 4).tolist(), "kotak": replay,
        "hitungan": [[c[n] for n in VEHICLE_NAMES] for c in counts],
        "S": [round(s, 3) for s in scores], "tingkat": [density_level(s, low, high) for s in scores]}


def check_against_saved(clip, counts):
    """Hitungan video harus sama dengan data/olahan/ pada frame yang sama."""
    data = load_clip(output_path(clip, CLIP_DATA))
    saved = roi_counts(data, rois_for_clip(clip)[EVAL_ROI]).astype(int).tolist()
    step = data["every_n"] // VIDEO_STEP
    mine = counts[::step]
    if mine != saved[:len(mine)]:
        raise ValueError(f"{clip}: hitungan video berbeda dari {CLIP_DATA}")
    return len(mine)


def export_video():
    capacity, (low, high) = load_capacities(CLIP_DIR / "kapasitas_roi.json"), thresholds()
    sources = need(CLIP_DIR / "sumber.json")["klip"]
    result = {"detik": VIDEO_SECONDS, "kelas": VEHICLE_NAMES, "klip": {}}
    for clip in CLIPS:
        frames, fps, counted = process_clip(clip, capacity[clip], low, high)
        matched = check_against_saved(clip, counted["hitungan"])
        stem = Path(clip).stem
        path = MEDIA / f"{stem}.mp4"
        hosted = sources[clip]["tampil"] and sources[clip]["putar"] == "situs"
        result["klip"][stem] = {"berkas": f"media/{stem}.mp4" if hosted else None, "fps": round(fps, 4), **counted}
        if not hosted:
            print(f"{stem}: {matched} frame cocok dengan data/olahan, videonya tidak disimpan di web/")
            continue
        encode(frames, fps, path)
        size = path.stat().st_size
        if size > MAX_BYTES:
            raise ValueError(f"{path} berukuran {size / 1e6:.1f} MB, lebih dari {MAX_BYTES / 1e6:.0f} MB")
        print(f"{path}: {len(frames)} frame, {size / 1e6:.1f} MB, "
              f"{matched} frame cocok dengan data/olahan")
    write_data("deteksi.json", result)


# ---------------------------------------------------------------------------
# Model untuk deteksi di browser
# ---------------------------------------------------------------------------
def export_model():
    """Ukuran masukannya dinamis, supaya satu berkas cukup untuk 960, 640, dan video tegak."""
    os.environ.setdefault("YOLO_AUTOINSTALL", "false")  # jangan memasang paket diam-diam
    try:
        import onnx, onnxslim  # noqa: E401, F401
    except ImportError as e:
        raise ImportError("Paket ekspor belum ada. Pasang: pip install onnx onnxslim") from e
    from ultralytics import YOLO
    made = YOLO(str(DEFAULT_MODEL_PATH)).export(format="onnx", imgsz=960, opset=17, simplify=True, dynamic=True)
    MODEL.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(made, MODEL)
    print(f"{MODEL}: {MODEL.stat().st_size / 1e6:.1f} MB")


def export_data():
    for step in (export_simulation, export_evaluation, export_forecast, export_clips):
        step()
    total = sum(p.stat().st_size for p in DATA.glob("*.json"))
    print(f"{DATA}: {len(list(DATA.glob('*.json')))} berkas JSON, {total / 1e6:.1f} MB. "
          f"Rata-rata tunggu sama dengan hasil W4")


def main():
    commands = {"data": export_data, "video": export_video, "model": export_model}
    parser = argparse.ArgumentParser(description="Ekspor hasil ke web/.")
    parser.add_argument("perintah", choices=commands)
    try:
        commands[parser.parse_args().perintah]()
    except (FileNotFoundError, ImportError, ValueError) as e:
        parser.error(str(e))


if __name__ == "__main__":
    main()
