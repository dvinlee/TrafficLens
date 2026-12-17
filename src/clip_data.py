"""Simpan dan baca kotak deteksi YOLO per klip, supaya YOLO cukup dijalankan sekali.

Berkas data/olahan/<nama klip>.json berisi semua kotak (di dalam dan di luar ROI)
pada frame 0, N, 2N, ... Kalau ROI berubah, hitungannya bisa dibuat ulang dengan
roi_counts() tanpa YOLO.
"""

import json
from pathlib import Path

import cv2
import numpy as np

from src.detector import detect
from src.pipeline import VEHICLE_NAMES, count_in_roi
from src.roi import scale_roi
from src.video import select_frame

BOX_KEYS = ["class_name", "confidence", "x1", "y1", "x2", "y2"]


def extract_clip(path, every_n, conf=0.35, imgsz=960, detect_fn=detect):
    """Jalankan deteksi sekali per frame ke-0, N, 2N, ... sampai klip habis."""
    if every_n < 1:
        raise ValueError(f"every_n harus minimal 1, didapat {every_n}")
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Berkas video tidak ditemukan: {path}")
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise ValueError(f"Video tidak bisa dibuka: {path}")
    fps, size, boxes, index = cap.get(cv2.CAP_PROP_FPS), None, [], 0
    try:
        while cap.grab():  # frame yang dilewati tidak perlu didekode
            if select_frame(index, every_n):
                ok, frame = cap.retrieve()
                if not ok:
                    break
                size = frame.shape[:2]
                boxes.append([[b["class_name"], round(b["confidence"], 3),
                               b["x1"], b["y1"], b["x2"], b["y2"]]
                              for b in detect_fn(frame, conf=conf, imgsz=imgsz)])
            index += 1
    finally:
        cap.release()
    if not boxes:
        raise ValueError(f"Tidak ada frame yang bisa dibaca dari {path}")
    if fps <= 0:
        raise ValueError(f"fps tidak diketahui untuk {path}")
    return {"klip": path.name, "fps": fps, "jumlah_frame": index, "every_n": every_n,
            "tinggi": size[0], "lebar": size[1], "conf": conf, "imgsz": imgsz,
            "kolom_kotak": BOX_KEYS, "kotak": boxes}


def save_clip(data, path):
    """Tulis JSON dengan satu baris per frame."""
    head = json.dumps({k: v for k, v in data.items() if k != "kotak"}, ensure_ascii=False)
    lines = ",\n".join(json.dumps(b, separators=(",", ":")) for b in data["kotak"])
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'{head[:-1]}, "kotak": [\n{lines}\n]}}\n', encoding="utf-8")


def load_clip(path):
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Data deteksi tidak ditemukan: {path}. "
                                f"Buat dengan: python siapkan_klip.py")
    return json.loads(path.read_text(encoding="utf-8"))


def roi_counts(data, polygon_n):
    """Jumlah kendaraan di dalam ROI, array [sampel, kelas] dengan urutan VEHICLE_NAMES."""
    polygon = scale_roi(polygon_n, np.empty((data["tinggi"], data["lebar"])))
    rows = []
    for frame in data["kotak"]:
        counts = count_in_roi([dict(zip(BOX_KEYS, b)) for b in frame], polygon)["counts"]
        rows.append([counts[name] for name in VEHICLE_NAMES])
    return np.array(rows, float)
