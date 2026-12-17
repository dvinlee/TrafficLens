"""Kalibrasi ambang rendah/sedang/tinggi dari label manual (W3).

C per ROI TIDAK dikalibrasi di sini: nilainya ditetapkan dari gambar sebelum
label dianalisis (data/klip/kapasitas_roi.json). C dan ambang tidak bisa
ditentukan bersamaan dari label, karena tingkat hanya bergantung pada hasil
kali keduanya.

Modul ini hanya mengusulkan ambang. DEFAULT_LOW/DEFAULT_HIGH di src/density.py
tidak diubah.
"""

import json
from pathlib import Path

import numpy as np

from src.density import ROUND_DIGITS, density_level, density_score
from src.evaluation import EVAL_ROI, LEVELS, level_metrics

CALIBRATION_CLIPS = ["k01.mp4", "k04.mp4"]
TEST_CLIPS = ["k02.mp4", "k03.mp4"]

BOOTSTRAP_ROUNDS = 1000
BOOTSTRAP_SEED = 42


def load_capacities(path, roi=EVAL_ROI):
    """Baca {klip: C} dari kapasitas_roi.json untuk satu ROI."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Berkas kapasitas tidak ditemukan: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    capacities = {}
    for clip, per_roi in data["kapasitas"].items():
        value = per_roi.get(roi)
        if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
            raise ValueError(f"Kapasitas ROI '{roi}' pada '{clip}' harus angka > 0, didapat {value!r}")
        capacities[clip] = value
    return capacities


def row_scores(rows, capacities, source):
    """Skor S tiap baris. source = "manual" atau "yolo"."""
    if source not in ("manual", "yolo"):
        raise ValueError(f"source harus 'manual' atau 'yolo', didapat '{source}'")
    for r in rows:
        if r["clip"] not in capacities:
            raise ValueError(f"Kapasitas untuk klip '{r['clip']}' belum ada")
    return [density_score(r[source], capacity=capacities[r["clip"]]) for r in rows]


def predict_levels(scores, low, high):
    return [density_level(s, low, high) for s in scores]


def _search(scores, truth):
    """Semua pasangan ambang (titik tengah antar-skor) dan nilainya.

    Mengembalikan (low, high, macro_f1, accuracy), masing-masing array.
    """
    s = np.round(np.asarray(scores, float), ROUND_DIGITS)
    t = np.asarray([LEVELS.index(x) for x in truth])
    values = np.unique(s)
    if len(values) < 3:
        raise ValueError(f"Minimal 3 nilai skor yang berbeda, didapat {len(values)}")
    cuts = (values[:-1] + values[1:]) / 2
    # below[k, c] = jumlah frame berlabel k dengan skor di bawah ambang ke-c
    below = np.array([[np.sum((t == k) & (s < c)) for c in cuts] for k in range(3)], float)
    totals = np.array([np.sum(t == k) for k in range(3)], float)
    i, j = np.triu_indices(len(cuts), k=1)  # low < high

    hits = [below[0, i], below[1, j] - below[1, i], totals[2] - below[2, j]]
    size = [below[:, i].sum(0), below[:, j].sum(0) - below[:, i].sum(0),
            len(s) - below[:, j].sum(0)]
    # Tiap tingkat selalu diprediksi minimal sekali, jadi penyebut tidak pernah 0
    macro = sum(2 * h / (n + m) for h, n, m in zip(hits, totals, size)) / 3
    return cuts[i], cuts[j], macro, sum(hits) / len(s)


def _choose(low, high, macro, accuracy):
    """Indeks pasangan terpilih dan indeks semua yang seri.

    macro-F1 tertinggi, lalu akurasi tertinggi, lalu yang paling dekat ke tengah
    rentang pasangan yang seri.
    """
    best = np.flatnonzero(np.isclose(macro, macro.max(), atol=1e-12))
    best = best[np.isclose(accuracy[best], accuracy[best].max(), atol=1e-12)]
    middle_low = (low[best].min() + low[best].max()) / 2
    middle_high = (high[best].min() + high[best].max()) / 2
    distance = np.abs(low[best] - middle_low) + np.abs(high[best] - middle_high)
    return best[np.argmin(distance)], best


def _shorten(low, high, scores):
    """Bulatkan ambang sependek mungkin tanpa mengubah tingkat frame mana pun."""
    target = predict_levels(scores, low, high)
    for digits in (2, 3, 4, 5):
        a, b = round(float(low), digits), round(float(high), digits)
        if a < b and predict_levels(scores, a, b) == target:
            return a, b
    return float(low), float(high)


def calibrate_thresholds(scores, truth):
    """Cari pasangan ambang dengan macro-F1 tertinggi.

    Mengembalikan dict: low, high, metrics (level_metrics), ties (jumlah pasangan
    yang seri), low_range dan high_range (rentang pasangan yang seri).

    Error ValueError kalau salah satu tingkat tidak ada di label.
    """
    if len(scores) != len(truth):
        raise ValueError(f"Panjang data berbeda: {len(scores)} dan {len(truth)}")
    missing = [level for level in LEVELS if level not in truth]
    if missing:
        raise ValueError(f"Ambang tidak bisa ditentukan: tidak ada frame berlabel {missing}")
    found = _search(scores, truth)
    chosen, best = _choose(*found)
    low, high = _shorten(found[0][chosen], found[1][chosen], scores)
    return {
        "low": low, "high": high,
        "metrics": level_metrics(truth, predict_levels(scores, low, high)),
        "ties": len(best),
        "low_range": [float(found[0][best].min()), float(found[0][best].max())],
        "high_range": [float(found[1][best].min()), float(found[1][best].max())],
    }


def bootstrap_thresholds(scores, truth, groups, rounds=BOOTSTRAP_ROUNDS, seed=BOOTSTRAP_SEED):
    """Rentang 95% ambang kalau frame diambil ulang secara acak di dalam tiap klip.

    Frame yang berdekatan waktunya mirip, jadi rentang ini cenderung terlalu
    sempit. Putaran yang tidak memuat ketiga tingkat dilewati dan dihitung.
    """
    rng = np.random.default_rng(seed)
    groups = np.asarray(groups)
    members = [np.flatnonzero(groups == g) for g in sorted(set(groups.tolist()))]
    lows, highs = [], []
    for _ in range(rounds):
        pick = np.concatenate([rng.choice(m, len(m)) for m in members])
        s, t = [scores[i] for i in pick], [truth[i] for i in pick]
        if len(set(t)) < 3 or len(set(s)) < 3:
            continue
        found = _search(s, t)
        chosen, _ = _choose(*found)
        lows.append(found[0][chosen])
        highs.append(found[1][chosen])
    if not lows:
        raise ValueError("Tidak ada putaran bootstrap yang memuat ketiga tingkat")
    return {
        "rounds": rounds, "used": len(lows), "seed": seed,
        "low": [float(x) for x in np.percentile(lows, [2.5, 50, 97.5])],
        "high": [float(x) for x in np.percentile(highs, [2.5, 50, 97.5])],
    }
