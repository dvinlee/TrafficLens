"""Evaluasi hitungan kendaraan (W1) dan tingkat kepadatan (W2).

Sumber data: data/klip/hitung_manual.csv. Hanya ROI "utama" yang dipakai; ROI
"kanan" di k04 tidak dihitung manual dan tidak dilabeli.

Label acuan = label_rater1 (satu rater). Hitungan manual di berkas itu dibuat
dengan mengoreksi angka YOLO, jadi TIDAK independen. Acuan hitungan untuk klip
uji adalah data/klip/hitung_buta.csv, yang diisi dari gambar tanpa melihat angka
YOLO (lihat docs/spesifikasi.md bagian 4.1).
"""

import csv
import math
from collections import Counter
from pathlib import Path

from src.pipeline import VEHICLE_NAMES

LEVELS = ["rendah", "sedang", "tinggi"]
EVAL_ROI = "utama"
REFERENCE, REPEAT = "label_rater1", "label_rater2"


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------
def _count(row, column):
    text = (row[column] or "").strip()
    if not text.isdigit():
        raise ValueError(f"Kolom '{column}' pada {row['klip']} frame {row['frame']} "
                         f"harus bilangan bulat >= 0, didapat '{text}'")
    return int(text)


def read_annotations(path, clips=None, roi=EVAL_ROI):
    """Baca anotasi sebagai list of dict: clip, frame, manual, yolo, label, repeat.

    clips : hanya klip ini yang dibaca dan diperiksa (None = semua).
    manual dan yolo = {kelas: jumlah}; repeat = None kalau label ulang kosong.

    Error ValueError kalau ada hitungan atau label yang kosong/salah.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Berkas anotasi tidak ditemukan: {path}")
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        needed = ["klip", "frame", "roi", REFERENCE, REPEAT, *VEHICLE_NAMES,
                  *(f"yolo_{n}" for n in VEHICLE_NAMES)]
        missing = [c for c in needed if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"Kolom tidak ada di {path}: {missing}")
        raw = list(reader)

    rows = []
    for r in raw:
        if r["roi"] != roi or (clips is not None and r["klip"] not in clips):
            continue
        labels = {}
        for column in (REFERENCE, REPEAT):
            label = (r[column] or "").strip()
            if label not in LEVELS and not (column == REPEAT and label == ""):
                raise ValueError(f"Kolom '{column}' pada {r['klip']} frame {r['frame']} "
                                 f"harus salah satu dari {LEVELS}, didapat '{label}'")
            labels[column] = label or None
        rows.append({
            "clip": r["klip"], "frame": int(r["frame"]),
            "manual": {n: _count(r, n) for n in VEHICLE_NAMES},
            "yolo": {n: _count(r, f"yolo_{n}") for n in VEHICLE_NAMES},
            "label": labels[REFERENCE], "repeat": labels[REPEAT],
        })
    if not rows:
        raise ValueError(f"Tidak ada baris ROI '{roi}' untuk klip {clips} di {path}")
    return rows


def read_blind_counts(path):
    """Baca hitung_buta.csv: {(klip, frame): {kelas: jumlah}}.

    Error ValueError kalau ada sel yang belum diisi atau bukan bilangan bulat,
    kalau ada baris ganda, atau kalau berkasnya memuat kolom yolo_*/label.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Berkas hitungan buta tidak ditemukan: {path}")
    columns = ["klip", "frame", "roi", *VEHICLE_NAMES]
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != columns:
            raise ValueError(f"Kolom {path} tidak sesuai. Harus: {columns}, "
                             f"didapat: {reader.fieldnames}")
        raw = [r for r in reader if r["roi"] == EVAL_ROI]

    empty = sum(any(not (r[n] or "").strip() for n in VEHICLE_NAMES) for r in raw)
    if empty or not raw:
        raise ValueError(f"{path} belum lengkap: {empty} dari {len(raw)} baris masih kosong "
                         f"(isi 0 kalau tidak ada kendaraan)")
    counts = {}
    for r in raw:
        key = (r["klip"], int(r["frame"]))
        if key in counts:
            raise ValueError(f"Baris ganda di {path}: {r['klip']} frame {r['frame']}")
        counts[key] = {n: _count(r, n) for n in VEHICLE_NAMES}
    return counts


def with_blind_counts(rows, blind):
    """Salinan rows dengan "manual" diganti hitungan buta.

    Error ValueError kalau frame-nya tidak sama persis.
    """
    keys = {(r["clip"], r["frame"]) for r in rows}
    if keys != set(blind):
        raise ValueError(f"Frame hitungan buta tidak cocok. Kurang: {sorted(keys - set(blind))}, "
                         f"berlebih: {sorted(set(blind) - keys)}")
    return [{**r, "manual": blind[(r["clip"], r["frame"])]} for r in rows]


# ---------------------------------------------------------------------------
# W1: hitungan kendaraan
# ---------------------------------------------------------------------------
def count_errors(manual, predicted):
    """Galat hitungan YOLO terhadap hitungan manual pada frame yang sama.

    mae  : rata-rata |prediksi - manual|, semua frame
    bias : rata-rata (prediksi - manual); negatif = YOLO kurang menghitung
    mape : rata-rata |selisih| / manual dalam persen, HANYA frame dengan
           manual > 0 (n_mape frame); None kalau tidak ada
    wape : total |selisih| / total manual dalam persen; None kalau total 0
    """
    if len(manual) != len(predicted):
        raise ValueError(f"Panjang data berbeda: {len(manual)} dan {len(predicted)}")
    if not manual:
        raise ValueError("Data kosong: tidak ada frame yang dievaluasi")
    diffs = [p - m for m, p in zip(manual, predicted)]
    ratios = [abs(d) / m for m, d in zip(manual, diffs) if m > 0]
    total = sum(manual)
    return {
        "n": len(manual), "total_manual": total, "total_yolo": sum(predicted),
        "mae": sum(map(abs, diffs)) / len(diffs),
        "bias": sum(diffs) / len(diffs),
        "mape": 100 * sum(ratios) / len(ratios) if ratios else None,
        "n_mape": len(ratios), "n_zero": len(manual) - len(ratios),
        "wape": 100 * sum(map(abs, diffs)) / total if total else None,
    }


def detection_table(rows):
    """Galat per klip (dan "gabungan") untuk tiap kelas dan "total".

    Mengembalikan {klip: {kelas: count_errors(...)}}.
    """
    groups = {clip: [r for r in rows if r["clip"] == clip]
              for clip in sorted({r["clip"] for r in rows})}
    groups["gabungan"] = rows
    table = {}
    for name, group in groups.items():
        table[name] = {c: count_errors([r["manual"][c] for r in group],
                                       [r["yolo"][c] for r in group]) for c in VEHICLE_NAMES}
        table[name]["total"] = count_errors([sum(r["manual"].values()) for r in group],
                                            [sum(r["yolo"].values()) for r in group])
    return table


def identical_frames(rows):
    """Jumlah frame yang hitungan manualnya sama persis dengan YOLO di semua kelas.

    Kalau hampir semua frame identik, hitungan manual kemungkinan besar hanya
    menyalin YOLO, sehingga galatnya tidak bisa dipakai sebagai ukuran akurasi.
    """
    return sum(r["manual"] == r["yolo"] for r in rows)


# ---------------------------------------------------------------------------
# W2: tingkat kepadatan
# ---------------------------------------------------------------------------
def confusion_matrix(truth, predicted):
    """Matriks 3x3 [label acuan][prediksi], urutan LEVELS."""
    if len(truth) != len(predicted):
        raise ValueError(f"Panjang data berbeda: {len(truth)} dan {len(predicted)}")
    for value in (*truth, *predicted):
        if value not in LEVELS:
            raise ValueError(f"Tingkat '{value}' tidak dikenal. Pilihan: {LEVELS}")
    pairs = Counter(zip(truth, predicted))
    return [[pairs[(t, p)] for p in LEVELS] for t in LEVELS]


def f1_scores(matrix):
    """F1 per tingkat. None untuk tingkat yang tidak muncul di acuan maupun prediksi."""
    result = {}
    for i, level in enumerate(LEVELS):
        appearances = sum(matrix[i]) + sum(row[i] for row in matrix)
        result[level] = 2 * matrix[i][i] / appearances if appearances else None
    return result


def wilson_interval(correct, n, z=1.96):
    """Selang kepercayaan Wilson 95% untuk proporsi."""
    if n < 1:
        raise ValueError(f"n minimal 1, didapat {n}")
    p = correct / n
    center = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z / (1 + z * z / n) * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, center - half), min(1.0, center + half)


def level_metrics(truth, predicted):
    """Confusion matrix, akurasi (dengan selang 95%), F1 per tingkat, macro-F1.

    macro-F1 = rata-rata F1 tingkat yang muncul di acuan atau prediksi.
    """
    if not truth:
        raise ValueError("Data kosong: tidak ada frame yang dievaluasi")
    matrix = confusion_matrix(truth, predicted)
    correct = sum(matrix[i][i] for i in range(len(LEVELS)))
    f1 = f1_scores(matrix)
    present = [v for v in f1.values() if v is not None]
    return {
        "n": len(truth), "matrix": matrix, "accuracy": correct / len(truth),
        "interval": list(wilson_interval(correct, len(truth))),
        "f1": f1, "macro_f1": sum(present) / len(present),
    }


def majority_level(labels):
    """Tingkat terbanyak; kalau seri, yang lebih rendah di urutan LEVELS."""
    if not labels:
        raise ValueError("Data kosong: tidak ada label")
    counts = Counter(labels)
    return max(LEVELS, key=lambda level: counts[level])


def cohen_kappa(matrix):
    """Cohen's kappa (tanpa bobot) dan selang 95% perkiraan dari tabel silang.

    kappa = (po - pe) / (1 - pe); po = bagian yang sama, pe = kesamaan yang
    diharapkan secara kebetulan. 1 = sama semua, 0 = setara kebetulan.
    (None, None) kalau pe = 1, yaitu semua label hanya satu tingkat.
    """
    n = sum(map(sum, matrix))
    if n < 1:
        raise ValueError("Tabel silang kosong")
    observed = sum(matrix[i][i] for i in range(len(matrix))) / n
    expected = sum(sum(row) * sum(r[i] for r in matrix) for i, row in enumerate(matrix)) / n ** 2
    if expected == 1:
        return None, None
    kappa = (observed - expected) / (1 - expected)
    half = 1.96 * math.sqrt(observed * (1 - observed) / n) / (1 - expected)
    return kappa, [max(-1.0, kappa - half), min(1.0, kappa + half)]


def self_consistency(rows):
    """Kecocokan label ulang rater yang sama. None kalau label ulang kosong.

    lower/higher = jumlah label ulang yang lebih rendah/tinggi dari label pertama.
    """
    pairs = [(r["label"], r["repeat"]) for r in rows if r["repeat"] is not None]
    if not pairs:
        return None
    matrix = confusion_matrix(*zip(*pairs))
    same = sum(a == b for a, b in pairs)
    kappa, kappa_interval = cohen_kappa(matrix)
    steps = [LEVELS.index(b) - LEVELS.index(a) for a, b in pairs]
    return {"n": len(pairs), "same": same, "percent": 100 * same / len(pairs),
            "interval": list(wilson_interval(same, len(pairs))), "matrix": matrix,
            "kappa": kappa, "kappa_interval": kappa_interval,
            "lower": sum(s < 0 for s in steps), "higher": sum(s > 0 for s in steps)}
