"""Proses video: ambil satu frame tiap N frame, hitung skor kepadatan per ROI.

Memakai modul yang sudah ada: detect() (detector), count_in_roi() (pipeline),
density_score() (density), dan scale_roi() (roi). Logika itu tidak ditulis ulang.

Catatan:
- N dihitung dalam FRAME, bukan detik. N = 30 berarti 1 detik pada video
  30 fps, tetapi 0,5 detik pada video 60 fps.
- Video rusak: kalau video rusak di tengah, cap.read() mengembalikan False,
  sama seperti di akhir video. Kode tidak bisa membedakan keduanya, sehingga
  video seperti itu diproses sampai bagian yang rusak saja, TANPA error.
- Hasil ini hanya angka keluaran program, bukan ukuran akurasi.
"""

import statistics
from pathlib import Path

import cv2

from src.density import DEFAULT_CAPACITY, DEFAULT_WEIGHTS, density_score
from src.detector import detect
from src.pipeline import count_in_roi
from src.roi import scale_roi

DEFAULT_EVERY_N = 30  # SEMENTARA: ambil 1 frame tiap 30 frame


def select_frame(index, every_n):
    """True kalau frame ke-index diproses: frame 0, N, 2N, ..."""
    if every_n < 1:
        raise ValueError(f"every_n harus minimal 1, didapat {every_n}")
    return index % every_n == 0


def summarize_scores(scores):
    """Ringkas daftar skor: median (nilai utama), rata-rata, dan jumlah.

    Median dipakai sebagai nilai utama karena tidak mudah terpengaruh lonjakan
    sesaat. Untuk jumlah genap, median = rata-rata dua nilai tengah.
    """
    if not scores:
        raise ValueError("Daftar skor kosong: tidak bisa dihitung median dan rata-ratanya")
    return {
        "scores": list(scores),
        "median": statistics.median(scores),
        "mean": statistics.mean(scores),
        "n_frames": len(scores),
    }


def process_video(path, rois_n, every_n=DEFAULT_EVERY_N, max_frames=None,
                  conf=0.35, imgsz=960,
                  weights=DEFAULT_WEIGHTS, capacity=DEFAULT_CAPACITY,
                  detect_fn=detect):
    """Proses video dan kembalikan ringkasan skor per ROI.

    path       : path berkas video
    rois_n     : dict {nama_roi: polygon pecahan}, mis. {"kiri": ROI_B_LEFT_N}
    every_n    : proses frame ke-0, N, 2N, ... (lihat catatan fps di atas)
    max_frames : batas jumlah frame yang DIPROSES (None = sampai video habis)
    detect_fn  : fungsi deteksi; bawaan detect(). Bisa diganti fungsi palsu
                 untuk tes tanpa YOLO.

    Mengembalikan:
        {nama_roi: {"scores": [...], "median": ..., "mean": ...,
                    "n_frames": ..., "frame_indices": [...]}}
    scores[i] berasal dari frame nomor frame_indices[i].

    Error:
        FileNotFoundError kalau berkas tidak ada.
        ValueError kalau video tidak bisa dibuka atau tidak ada frame yang diproses.
    """
    if not rois_n:
        raise ValueError("rois_n kosong: minimal harus ada satu ROI")
    if every_n < 1:
        raise ValueError(f"every_n harus minimal 1, didapat {every_n}")
    if max_frames is not None and max_frames < 1:
        raise ValueError(f"max_frames harus minimal 1 atau None, didapat {max_frames}")

    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Berkas video tidak ditemukan: {path}")

    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise ValueError(f"Video tidak bisa dibuka: {path}")

    scores = {name: [] for name in rois_n}
    frame_indices = []
    polygons = None  # diskalakan sekali, memakai ukuran frame pertama
    index = 0

    try:
        while max_frames is None or len(frame_indices) < max_frames:
            ok, frame = cap.read()
            if not ok:
                break  # akhir video (atau bagian rusak, lihat catatan di atas)

            if select_frame(index, every_n):
                if polygons is None:
                    polygons = {name: scale_roi(poly_n, frame) for name, poly_n in rois_n.items()}

                boxes = detect_fn(frame, conf=conf, imgsz=imgsz)  # SEKALI per frame
                for name, polygon in polygons.items():
                    result = count_in_roi(boxes, polygon)
                    scores[name].append(density_score(result["counts"], weights, capacity))
                frame_indices.append(index)

            index += 1
    finally:
        cap.release()

    if not frame_indices:
        raise ValueError(f"Tidak ada frame yang diproses dari {path}")

    return {
        name: {**summarize_scores(scores[name]), "frame_indices": list(frame_indices)}
        for name in rois_n
    }
