"""Tes logika hitungan count_in_roi() dengan kotak buatan. Tidak menjalankan YOLO."""

import numpy as np

from src.pipeline import count_in_roi

# Persegi sederhana: x dari 100 sampai 300, y dari 100 sampai 300
SQUARE = np.array([[100, 100], [300, 100], [300, 300], [100, 300]], dtype=np.int32)


def make_box(class_name, x1, y1, x2, y2):
    """Kotak buatan dengan format yang sama seperti keluaran detect()."""
    return {"class_name": class_name, "confidence": 0.9,
            "x1": x1, "y1": y1, "x2": x2, "y2": y2}


def test_kotak_jelas_di_dalam():
    # titik bawah = (200, 250)
    result = count_in_roi([make_box("car", 180, 200, 220, 250)], SQUARE)
    assert result["inside"] == 1
    assert result["outside"] == 0
    assert result["counts"]["car"] == 1


def test_kotak_jelas_di_luar():
    # titik bawah = (400, 250)
    result = count_in_roi([make_box("car", 380, 200, 420, 250)], SQUARE)
    assert result["inside"] == 0
    assert result["outside"] == 1
    assert result["counts"]["car"] == 0


def test_kotak_tepat_di_tepi_dihitung_masuk():
    # titik bawah = (200, 300), tepat di garis bawah persegi
    result = count_in_roi([make_box("car", 180, 250, 220, 300)], SQUARE)
    assert result["inside"] == 1
    assert result["outside"] == 0


def test_hitungan_per_kelas():
    boxes = [
        make_box("car", 180, 200, 220, 250),         # dalam
        make_box("car", 120, 200, 160, 280),         # dalam
        make_box("motorcycle", 240, 200, 260, 290),  # dalam
        make_box("bus", 150, 150, 250, 260),         # dalam
        make_box("bus", 380, 200, 420, 250),         # luar
    ]
    result = count_in_roi(boxes, SQUARE)
    assert result["counts"] == {"car": 2, "motorcycle": 1, "bus": 1, "truck": 0}
    assert result["inside"] == 4
    assert result["outside"] == 1
    assert result["inside"] + result["outside"] == len(boxes)


def test_daftar_kosong():
    result = count_in_roi([], SQUARE)
    assert result == {"counts": {"car": 0, "motorcycle": 0, "bus": 0, "truck": 0},
                      "inside": 0, "outside": 0}


def test_titik_tengah_memakai_pembagian_bulat():
    # x1 + x2 = 601 (ganjil): 601 // 2 = 300 (tepat di tepi kanan, masuk).
    # Kalau memakai pembagian biasa, hasilnya 300.5 (di luar persegi).
    result = count_in_roi([make_box("truck", 290, 200, 311, 250)], SQUARE)
    assert result["inside"] == 1
    assert result["counts"]["truck"] == 1
