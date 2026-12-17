import itertools
import json
import random

import pytest

from src.calibration import (CALIBRATION_CLIPS, TEST_CLIPS, bootstrap_thresholds,
                             calibrate_thresholds, load_capacities, predict_levels, row_scores)
from src.density import DEFAULT_HIGH, DEFAULT_LOW
from src.evaluation import LEVELS, level_metrics


def test_klip_kalibrasi_dan_uji_terpisah():
    assert not set(CALIBRATION_CLIPS) & set(TEST_CLIPS)


# --- kapasitas dan skor ----------------------------------------------------
def test_baca_kapasitas(tmp_path):
    path = tmp_path / "c.json"
    path.write_text(json.dumps({"kapasitas": {"k01.mp4": {"utama": 28}}}), encoding="utf-8")
    assert load_capacities(path) == {"k01.mp4": 28}


@pytest.mark.parametrize("nilai", [0, -1, "28", None, True])
def test_kapasitas_salah_ditolak(tmp_path, nilai):
    path = tmp_path / "c.json"
    path.write_text(json.dumps({"kapasitas": {"k01.mp4": {"utama": nilai}}}), encoding="utf-8")
    with pytest.raises(ValueError, match="k01.mp4"):
        load_capacities(path)


def baris(clip="k01.mp4", manual=4, yolo=2):
    kosong = {"motorcycle": 0, "bus": 0, "truck": 0}
    return {"clip": clip, "manual": {"car": manual, **kosong}, "yolo": {"car": yolo, **kosong}}


def test_skor_memakai_c_klip_dan_sumber_yang_benar():
    rows = [baris(), baris("k04.mp4")]
    c = {"k01.mp4": 10, "k04.mp4": 20}
    assert row_scores(rows, c, "manual") == [0.4, 0.2]
    assert row_scores(rows, c, "yolo") == [0.2, 0.1]


def test_skor_masukan_salah():
    with pytest.raises(ValueError, match="k01.mp4"):
        row_scores([baris()], {}, "manual")
    with pytest.raises(ValueError, match="tebakan"):
        row_scores([baris()], {"k01.mp4": 1}, "tebakan")


# --- pencarian ambang ------------------------------------------------------
def test_data_terpisah_sempurna():
    s = [0.1, 0.2, 0.4, 0.5, 0.8, 0.9]
    y = ["rendah"] * 2 + ["sedang"] * 2 + ["tinggi"] * 2
    r = calibrate_thresholds(s, y)
    assert 0.2 < r["low"] <= 0.4 and 0.5 < r["high"] <= 0.8
    assert r["metrics"]["macro_f1"] == 1
    assert r["ties"] == 1


def test_sama_dengan_pencarian_langsung():
    """Pencarian berbasis array harus setara dengan mencoba semua pasangan."""
    acak = random.Random(3)
    for _ in range(20):
        s = [round(acak.uniform(0, 1), 2) for _ in range(25)]
        y = [LEVELS[min(2, max(0, int(v * 3 + acak.gauss(0, 0.6))))] for v in s]
        if len(set(y)) < 3:
            continue
        nilai = sorted(set(s))
        potong = [(a + b) / 2 for a, b in zip(nilai, nilai[1:])]
        terbaik = max(level_metrics(y, predict_levels(s, a, b))["macro_f1"]
                      for a, b in itertools.combinations(potong, 2))
        assert calibrate_thresholds(s, y)["metrics"]["macro_f1"] == pytest.approx(terbaik)


def test_macro_f1_dipilih_walaupun_akurasinya_lebih_rendah():
    # 'tinggi' jarang: mengabaikannya memberi akurasi lebih tinggi
    s = [0.1] * 10 + [0.5] * 10 + [0.9] * 4
    y = ["rendah"] * 10 + ["sedang"] * 10 + ["sedang"] * 2 + ["tinggi"] * 2
    r = calibrate_thresholds(s, y)
    assert 0.5 < r["high"] <= 0.9
    assert r["metrics"]["f1"]["tinggi"] > 0


def test_tingkat_hilang_ditolak():
    with pytest.raises(ValueError, match="tinggi"):
        calibrate_thresholds([0.1, 0.2, 0.3], ["rendah", "sedang", "sedang"])


def test_ambang_pendek_tidak_mengubah_tingkat():
    s = [0.1, 0.2, 0.401, 0.402, 0.8]
    y = ["rendah", "rendah", "rendah", "sedang", "tinggi"]
    r = calibrate_thresholds(s, y)
    assert predict_levels(s, r["low"], r["high"]) == y
    assert 0.401 < r["low"] <= 0.402


def test_bootstrap_bisa_diulang_dan_masuk_akal():
    s = [i / 30 for i in range(30)]
    y = ["rendah"] * 10 + ["sedang"] * 10 + ["tinggi"] * 10
    grup = ["a", "b"] * 15
    b = bootstrap_thresholds(s, y, grup, rounds=50)
    assert b == bootstrap_thresholds(s, y, grup, rounds=50)
    assert b["low"][0] <= b["low"][1] <= b["low"][2] < b["high"][2]
    assert b["used"] == 50


def test_parameter_bawaan_tidak_berubah():
    assert (DEFAULT_LOW, DEFAULT_HIGH) == (0.4, 0.7)
