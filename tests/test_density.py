"""Tes density_score() dan density_level(). Tidak menjalankan YOLO.

Angka bobot, kapasitas, dan ambang di sini adalah nilai SEMENTARA dari
density.py, bukan hasil eksperimen.
"""

import pytest

from src.density import density_level, density_score


def counts(car=0, motorcycle=0, bus=0, truck=0):
    """Dict hitungan dengan format yang sama seperti count_in_roi()["counts"]."""
    return {"car": car, "motorcycle": motorcycle, "bus": bus, "truck": truck}


# ---------- density_score ----------

def test_skor_kosong():
    assert density_score({}) == 0.0
    assert density_score(counts()) == 0.0


def test_skor_satu_mobil():
    # 1 * 1 / 10
    assert density_score(counts(car=1)) == pytest.approx(0.1)


def test_skor_campuran_kelas():
    # (2*1 + 4*0.25 + 1*2 + 1*2) / 10 = 7 / 10
    assert density_score(counts(car=2, motorcycle=4, bus=1, truck=1)) == pytest.approx(0.7)


def test_skor_lebih_dari_1_tidak_dipotong():
    # 15 / 10 = 1.5
    assert density_score(counts(car=15)) == pytest.approx(1.5)


def test_kelas_tidak_dikenal_error():
    with pytest.raises(ValueError, match="'Car'.*car, motorcycle, bus, truck"):
        density_score({"Car": 2})


def test_kelas_tidak_dikenal_error_walau_jumlahnya_0():
    with pytest.raises(ValueError, match="'bicycle'"):
        density_score({"car": 1, "bicycle": 0})


def test_kapasitas_0_error():
    with pytest.raises(ValueError, match="capacity harus lebih dari 0"):
        density_score(counts(car=1), capacity=0)


def test_kapasitas_negatif_error():
    with pytest.raises(ValueError, match="capacity harus lebih dari 0"):
        density_score(counts(car=1), capacity=-5)


def test_parameter_bisa_diganti():
    weights = {"car": 2.0, "motorcycle": 1.0, "bus": 3.0, "truck": 3.0}
    # (1*2 + 2*1) / 4 = 1.0
    assert density_score(counts(car=1, motorcycle=2), weights=weights, capacity=4) == pytest.approx(1.0)


# ---------- density_level ----------

def test_level_rendah_sedang_tinggi():
    assert density_level(0.0) == "rendah"
    assert density_level(0.39) == "rendah"
    assert density_level(0.5) == "sedang"
    assert density_level(0.69) == "sedang"
    assert density_level(0.9) == "tinggi"


def test_level_tepat_di_batas():
    # Batas bawah ambang termasuk kategori di atasnya
    assert density_level(0.4) == "sedang"
    assert density_level(0.7) == "tinggi"


def test_level_tepat_di_batas_dari_skor():
    # 4 mobil -> 4/10 = 0.4 ; 7 mobil -> 7/10 = 0.7
    assert density_level(density_score(counts(car=4))) == "sedang"
    assert density_level(density_score(counts(car=7))) == "tinggi"


def test_level_pembulatan_galat_desimal():
    # Tanpa pembulatan, 0.6999999999999999 akan menjadi "sedang"
    assert density_level(0.6999999999999999) == "tinggi"
    assert density_level(0.39999999999999997) == "sedang"


def test_level_skor_lebih_dari_1():
    assert density_level(1.5) == "tinggi"


def test_level_ambang_bisa_diganti():
    assert density_level(0.5, low=0.2, high=0.5) == "tinggi"
    assert density_level(0.3, low=0.2, high=0.5) == "sedang"


def test_level_ambang_tidak_masuk_akal_error():
    with pytest.raises(ValueError, match="low"):
        density_level(0.5, low=0.7, high=0.4)
