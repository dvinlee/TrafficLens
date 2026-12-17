"""Tes format keluaran detect(). Tidak menguji akurasi deteksi."""

import warnings
from pathlib import Path

import cv2
import pytest

from src import detector

IMAGE_PATH = Path(__file__).resolve().parent.parent / "data" / "raw" / "A.jpg"
EXPECTED_KEYS = {"class_name", "confidence", "x1", "y1", "x2", "y2"}
VEHICLE_NAMES = {"car", "motorcycle", "bus", "truck"}
CONF = 0.35


@pytest.fixture(scope="module")
def image():
    if not IMAGE_PATH.exists():
        pytest.skip("gambar uji A/B/C tidak ikut di repo publik")
    img = cv2.imread(str(IMAGE_PATH))
    assert img is not None, f"Gagal membuka {IMAGE_PATH}"
    return img


@pytest.fixture(scope="module")
def boxes(image):
    return detector.detect(image, conf=CONF)


def test_hasil_berupa_list(boxes):
    assert isinstance(boxes, list)
    print(f"\nJumlah kotak pada A.jpg: {len(boxes)} (informasi saja, bukan ukuran akurasi)")
    if len(boxes) == 0:
        warnings.warn("detect() mengembalikan 0 kotak; pemeriksaan format per kotak tidak teruji.")


def test_format_tiap_kotak(boxes, image):
    h, w = image.shape[:2]
    for box in boxes:
        assert isinstance(box, dict)
        assert set(box.keys()) == EXPECTED_KEYS
        assert box["class_name"] in VEHICLE_NAMES
        assert isinstance(box["confidence"], float)
        assert CONF <= box["confidence"] <= 1.0
        for key in ("x1", "y1", "x2", "y2"):
            assert isinstance(box[key], int)
        assert 0 <= box["x1"] < box["x2"] <= w
        assert 0 <= box["y1"] < box["y2"] <= h


def test_model_dimuat_sekali(image):
    detector.detect(image)
    first = detector.load_model()
    detector.detect(image)
    assert detector.load_model() is first
