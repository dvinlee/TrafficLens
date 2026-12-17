"""Laju kedatangan virtual dari hitungan klip: lambda(t) = N(t) / T * f (hukum Little).

Hukum Little berlaku untuk nilai rata-rata. Memakainya per detik adalah perkiraan.
f (faktor permintaan) adalah ASUMSI, bukan hasil pengukuran.
"""

import csv
from pathlib import Path

import numpy as np

from src.evaluation import EVAL_ROI


def read_crossing_times(path, roi=EVAL_ROI):
    """Baca waktu_lintas.csv: {klip: {"T": rata-rata detik, "lanes": lajur, "n": jumlah}}."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Berkas waktu lintas tidak ditemukan: {path}")
    times, lanes = {}, {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r["roi"] != roi:
                continue
            value = float(r["waktu_lintas_detik"])
            if value <= 0:
                raise ValueError(f"Waktu lintas harus > 0: {r['klip']} kendaraan {r['kendaraan']}")
            times.setdefault(r["klip"], []).append(value)
            lanes.setdefault(r["klip"], set()).add(int(r["lajur_total"]))
    for clip, values in lanes.items():
        if len(values) != 1:
            raise ValueError(f"Jumlah lajur '{clip}' tidak konsisten: {sorted(values)}")
    return {c: {"T": sum(v) / len(v), "lanes": lanes[c].pop(), "n": len(v)} for c, v in times.items()}


def arrivals_per_second(counts, fps, frames, every_n, crossing_time, factor, seconds, start=0):
    """Kedatangan tiap detik simulasi, array [detik, kelas].

    counts : N per sampel, baris ke-k berasal dari frame k * every_n.
    Hitungan sampel terakhir dipakai sampai sampel berikutnya. Klip diulang dari
    awal kalau habis. start = detik klip saat simulasi dimulai.
    """
    if crossing_time <= 0 or factor < 0:
        raise ValueError(f"T harus > 0 dan f >= 0, didapat T={crossing_time}, f={factor}")
    clip_time = (np.arange(seconds) + start) % (frames / fps)
    index = np.floor(clip_time * fps / every_n + 1e-9).astype(int)
    return np.asarray(counts, float)[np.minimum(index, len(counts) - 1)] / crossing_time * factor
