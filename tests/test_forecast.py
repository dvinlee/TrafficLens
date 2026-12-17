"""Tes src/forecast.py dengan deret buatan, bukan data sintetis yang terkunci."""

import numpy as np
import pytest

from src.forecast import (FIRST_DAY, bootstrap_difference, busiest_window, choose_alpha, daily_mae, features,
                          fit_ridge, forecast_test, last_week, predict_ridge, read_scores, weekly_mean, yesterday)

HEADER = "waktu,titik,sumber,skor,pola,libur,kejadian\n"


def toy(days=56, slots=6, noise=0.02, seed=0):
    """Pola mingguan sederhana: hari kerja tinggi, akhir pekan rendah."""
    rng = np.random.default_rng(seed)
    base = np.array([np.linspace(0.1, 0.6, slots) * (1 if d % 7 < 5 else 0.5) for d in range(days)])
    return base + rng.normal(0, noise, base.shape)


def test_simple_methods():
    scores = np.arange(40.0).reshape(-1, 1)  # skor = nomor hari
    assert yesterday(scores, 30)[0] == 29
    assert last_week(scores, 30)[0] == 23
    assert weekly_mean(scores, 30)[0] == np.mean([23, 16, 9, 2])
    assert weekly_mean(scores, 15)[0] == np.mean([8, 1])
    with pytest.raises(ValueError, match="riwayat"):
        weekly_mean(scores, 6)


def test_features():
    scores = toy()
    x = features(scores, 12)  # hari Sabtu
    assert x.shape == (6, 6 * 3 + 3)
    assert np.array_equal(x[:, :-3].sum(axis=1), np.ones(6))
    assert x[2, 6 + 2] == 1  # kelompok Sabtu, slot 2
    assert np.array_equal(x[:, -3], scores[11]) and np.array_equal(x[:, -2], scores[5])
    assert x[0, -1] == pytest.approx(scores[11].mean() / scores[4].mean() - 1)
    with pytest.raises(ValueError, match="Fitur"):
        features(scores, FIRST_DAY - 1)


def test_ridge_learns_and_strong_penalty_flattens():
    scores = toy(noise=0.01)
    model = fit_ridge(scores, range(FIRST_DAY, 42), 0.1)
    assert np.abs(predict_ridge(model, scores, 44) - scores[44]).mean() < 0.02
    flat = fit_ridge(scores, range(FIRST_DAY, 42), 1e9)
    assert predict_ridge(flat, scores, 44) == pytest.approx(np.full(6, scores[8:42].mean()), abs=1e-3)
    with pytest.raises(ValueError, match="alpha"):
        fit_ridge(scores, range(8, 42), 0)


def test_prediction_is_never_negative():
    scores = toy(noise=0)
    model = fit_ridge(scores, range(FIRST_DAY, 42), 0.1)
    model["weights"][0] -= 5
    assert predict_ridge(model, scores, 44).min() == 0


def test_no_method_sees_the_future():
    scores = toy()
    full, info = forecast_test(scores, 42, 7, [0.1, 1])
    changed = scores.copy()
    changed[45:] = 99  # hari 45 dan sesudahnya diganti
    other, other_info = forecast_test(changed, 42, 7, [0.1, 1])
    for name in full:
        assert np.array_equal(full[name][:4], other[name][:4])  # hari 42-45 memakai data sampai hari 44
    assert info["alpha"] == other_info["alpha"]
    assert np.array_equal(info["weights"], other_info["weights"])


def test_alpha_chosen_from_validation_week():
    alpha, errors = choose_alpha(toy(), 42, 7, [0.1, 1e6])
    assert alpha == 0.1 and errors[0.1] < errors[1e6]


def test_daily_mae_and_bootstrap():
    assert daily_mae([[1, 2], [3, 4]], [[1, 1], [5, 4]]).tolist() == [0.5, 1]
    clear = bootstrap_difference([1, 1.1, 0.9, 1], [2, 2, 2, 2], 2000, 1)
    assert clear["difference"] == pytest.approx(-1) and clear["high"] < 0
    unclear = bootstrap_difference([1, 3, 1, 3], [2, 2, 2, 2], 2000, 1)
    assert unclear["low"] < 0 < unclear["high"]


def test_busiest_window():
    day = np.zeros(48)
    day[[15, 16, 17, 18]] = 1  # 07.30 sampai 09.30
    day[30] = 9
    assert busiest_window(day, 5, 12, 2) == 7.5
    assert busiest_window(np.ones(48), 14, 21, 2) == 14  # seri: paling awal
    late = np.arange(48.0)
    assert busiest_window(late, 14, 21, 2) == 19  # jendela harus selesai pukul 21


def test_read_scores_ignores_answer_columns(tmp_path):
    path = tmp_path / "r.csv"
    rows = [f"2026-10-{19 + d} {h:02d}:00,X,SINTETIS,0.{d}{h // 12},9,1,1\n" for d in range(2) for h in (0, 12)]
    path.write_text(HEADER + "".join(rows))
    scores, start = read_scores(path)
    assert scores.tolist() == [[0.0, 0.01], [0.1, 0.11]]
    assert start == "2026-10-19 00:00"
    path.write_text(HEADER + "".join(rows[:3]))
    with pytest.raises(ValueError, match="lengkap"):
        read_scores(path)
    path.write_text(HEADER + rows[1] + rows[0])
    with pytest.raises(ValueError, match="urut"):
        read_scores(path)
    with pytest.raises(FileNotFoundError, match="buat_sintetis"):
        read_scores(tmp_path / "tidak_ada.csv")
