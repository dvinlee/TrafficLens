"""Prediksi skor kepadatan satu hari ke depan, diuji pada DATA SINTETIS (W5).

Semua metode memprediksi seluruh slot hari d hanya dari skor hari 0 sampai d - 1.
Deret berbentuk array [hari, slot] dan hari 0 adalah hari Senin.

    kemarin     : sama seperti hari d - 1 (naif)
    minggu_lalu : sama seperti hari d - 7 (naif)
    M1          : rata-rata hari dan jam yang sama, paling banyak 4 minggu terakhir
    M2          : regresi ridge yang dilatih (model utama)
"""

import csv
from pathlib import Path

import numpy as np

from src.synthetic import day_type

KINDS = ["kerja", "sabtu", "minggu"]
FIRST_DAY = 8  # fitur M2 butuh skor sampai 8 hari sebelumnya
WEEKS_BACK = 4


def read_scores(path):
    """Baca skor dari riwayat.csv sebagai array [hari, slot], beserta waktu mulainya.

    Hanya kolom waktu dan skor yang dipakai. Kolom pola, libur, dan kejadian adalah
    jawaban pembuat data, jadi tidak dibaca di sini.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Data sintetis tidak ditemukan: {path}. Buat dengan: python buat_sintetis.py")
    with open(path, newline="", encoding="utf-8") as f:
        rows = [(r["waktu"], float(r["skor"])) for r in csv.DictReader(f)]
    times = [t for t, _ in rows]
    if times != sorted(set(times)):
        raise ValueError(f"Waktu di {path} harus urut dan tidak ganda")
    slots = sum(t[:10] == times[0][:10] for t in times)
    if len(rows) % slots:
        raise ValueError(f"Hari terakhir di {path} tidak lengkap")
    return np.array([s for _, s in rows]).reshape(-1, slots), times[0]


# ---------------------------------------------------------------------------
# Metode tanpa pelatihan
# ---------------------------------------------------------------------------
def yesterday(scores, day):
    return scores[day - 1]


def last_week(scores, day):
    return scores[day - 7]


def weekly_mean(scores, day):
    """M1. Memakai minggu yang tersedia kalau riwayatnya belum 4 minggu."""
    past = [day - 7 * w for w in range(1, WEEKS_BACK + 1) if day - 7 * w >= 0]
    if not past:
        raise ValueError(f"Hari {day} belum punya riwayat satu minggu")
    return scores[past].mean(axis=0)


# ---------------------------------------------------------------------------
# M2: regresi ridge
# ---------------------------------------------------------------------------
def features(scores, day):
    """Fitur tiap slot pada hari d: jam x jenis hari (0/1), lalu 3 fitur angka.

    Fitur angka: skor kemarin dan minggu lalu pada jam yang sama, dan seberapa ramai
    kemarin dibandingkan rata-rata hari yang sama pada minggu-minggu sebelumnya.
    """
    if day < FIRST_DAY:
        raise ValueError(f"Fitur baru tersedia mulai hari {FIRST_DAY}, didapat {day}")
    slots = scores.shape[1]
    calendar = np.zeros((slots, slots * len(KINDS)))
    calendar[np.arange(slots), KINDS.index(day_type(day % 7)) * slots + np.arange(slots)] = 1
    busy = scores[day - 1].mean() / weekly_mean(scores, day - 1).mean() - 1
    return np.column_stack([calendar, yesterday(scores, day), last_week(scores, day), np.full(slots, busy)])


def fit_ridge(scores, days, alpha):
    """Latih M2 pada hari-hari target ini. Intersep tidak ikut dihukum."""
    if alpha <= 0:
        raise ValueError(f"alpha harus > 0, didapat {alpha}")
    x = np.vstack([features(scores, d) for d in days])
    y = np.concatenate([scores[d] for d in days])
    mean, scale = x.mean(axis=0), np.ones(x.shape[1])
    mean[:-3] = 0  # kolom jam x jenis hari dibiarkan 0/1
    scale[-3:] = np.where(x[:, -3:].std(axis=0) > 0, x[:, -3:].std(axis=0), 1)
    z = np.column_stack([np.ones(len(x)), (x - mean) / scale])
    penalty = alpha * np.eye(z.shape[1])
    penalty[0, 0] = 0
    return {"alpha": alpha, "weights": np.linalg.solve(z.T @ z + penalty, z.T @ y), "mean": mean, "scale": scale}


def predict_ridge(model, scores, day):
    """Prediksi hari d. Skor tidak bisa negatif, jadi hasilnya dibatasi di 0."""
    z = (features(scores, day) - model["mean"]) / model["scale"]
    return np.maximum(model["weights"][0] + z @ model["weights"][1:], 0)


def choose_alpha(scores, test_start, validation_days, alphas):
    """Pilih alpha dari hari-hari terakhir masa latih. Masa uji tidak disentuh.

    Mengembalikan (alpha terpilih, {alpha: MAE validasi}).
    """
    first = test_start - validation_days
    errors = {}
    for alpha in alphas:
        model = fit_ridge(scores, range(FIRST_DAY, first), alpha)
        errors[alpha] = mae(scores, {d: predict_ridge(model, scores, d) for d in range(first, test_start)})
    return min(alphas, key=lambda a: (errors[a], a)), errors


def forecast_test(scores, test_start, validation_days, alphas):
    """Prediksi semua metode untuk setiap hari uji.

    M2 dilatih sekali pada masa latih. Selama masa uji hanya masukannya yang maju.
    Mengembalikan ({metode: array [hari uji, slot]}, keterangan M2).
    """
    alpha, errors = choose_alpha(scores, test_start, validation_days, alphas)
    model = fit_ridge(scores, range(FIRST_DAY, test_start), alpha)
    days = range(test_start, len(scores))
    methods = {"kemarin": yesterday, "minggu_lalu": last_week, "M1": weekly_mean,
               "M2": lambda s, d: predict_ridge(model, s, d)}
    # scores[:d] memastikan hari yang diprediksi dan sesudahnya tidak bisa terbaca
    predictions = {name: np.array([f(scores[:d], d) for d in days]) for name, f in methods.items()}
    return predictions, {"alpha": alpha, "validation_mae": errors, "weights": model["weights"]}


# ---------------------------------------------------------------------------
# Ukuran
# ---------------------------------------------------------------------------
def mae(scores, predictions):
    """MAE untuk prediksi {hari: array slot}."""
    return float(np.mean([np.abs(scores[d] - p).mean() for d, p in predictions.items()]))


def daily_mae(truth, predicted):
    return np.abs(np.asarray(truth) - np.asarray(predicted)).mean(axis=1)


def bootstrap_difference(a, b, rounds, seed):
    """Rata-rata selisih MAE harian a - b dan selang 95%, dengan hari diambil ulang.

    Negatif = a lebih baik. Selang dari sedikit hari cenderung terlalu sempit.
    """
    difference = np.asarray(a) - np.asarray(b)
    rng = np.random.default_rng(seed)
    means = difference[rng.integers(len(difference), size=(rounds, len(difference)))].mean(axis=1)
    low, high = np.percentile(means, [2.5, 97.5])
    return {"difference": float(difference.mean()), "low": float(low), "high": float(high)}


def busiest_window(day_scores, first_hour, last_hour, hours):
    """Jam mulai jendela tersibuk (rata-rata skor tertinggi) di antara dua jam.

    Seluruh jendela harus muat di dalam rentang. Kalau seri, yang paling awal.
    """
    per_hour = len(day_scores) / 24
    width = int(hours * per_hour)
    starts = range(int(first_hour * per_hour), int(last_hour * per_hour) - width + 1)
    best = max(starts, key=lambda s: (round(float(np.mean(day_scores[s:s + width])), 9), -s))
    return best / per_hour
