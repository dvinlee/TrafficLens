import cv2
import numpy as np
import pytest

from pilih_roi import format_entry, read_first_frame, roi_name, to_fraction
from src.roi import scale_roi
from src.roi_file import load_roi_file


def buat_video(path, n_frames=3, size=(854, 480)):
    w, h = size
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 30, (w, h))
    for i in range(n_frames):
        writer.write(np.full((h, w, 3), i * 50, np.uint8))
    writer.release()


def test_frame_pertama_video(tmp_path):
    path = tmp_path / "k.mp4"
    buat_video(path)
    frame = read_first_frame(path)
    assert frame.shape == (480, 854, 3)
    assert frame.mean() < 10  # frame 0 hitam, bukan frame berikutnya


def test_gambar(tmp_path):
    path = tmp_path / "g.png"
    cv2.imwrite(str(path), np.zeros((40, 60, 3), np.uint8))
    assert read_first_frame(path).shape == (40, 60, 3)


def test_berkas_tidak_ada(tmp_path):
    with pytest.raises(FileNotFoundError):
        read_first_frame(tmp_path / "x.mp4")


def test_berkas_rusak(tmp_path):
    path = tmp_path / "rusak.mp4"
    path.write_bytes(b"bukan video")
    with pytest.raises(ValueError, match="Tidak bisa dibuka"):
        read_first_frame(path)


def test_pecahan_sudut_dan_batas():
    assert to_fraction(0, 0, 854, 480) == [0.0, 0.0]
    assert to_fraction(853, 479, 854, 480) == [1.0, 1.0]
    assert to_fraction(-5, 600, 854, 480) == [0.0, 1.0]  # klik di luar dibatasi


def test_pecahan_kembali_ke_piksel_yang_sama():
    """Untuk 854x480, 3 desimal cukup: scale_roi mengembalikan piksel klik."""
    image = np.zeros((480, 854, 3), np.uint8)
    klik = [(0, 0), (1, 1), (427, 240), (600, 333), (853, 479)]
    poly = scale_roi([to_fraction(x, y, 854, 480) for x, y in klik], image)
    assert [tuple(p) for p in poly.tolist()] == klik


def test_nama_roi():
    assert roi_name(["utara"], 0) == "utara"
    assert roi_name(["utara"], 1) == "roi2"


def test_keluaran_bisa_ditempel_ke_roi_json(tmp_path):
    rois = {"utara": [[0.1, 0.2], [0.3, 0.2], [0.2, 0.5]],
            "selatan": [[0.5, 0.5], [0.9, 0.5], [0.7, 0.9]]}
    teks = "{\n" + format_entry("k01.mp4", rois) + ",\n" + format_entry("k02.mp4", {}) + "\n}\n"
    path = tmp_path / "roi.json"
    path.write_text(teks, encoding="utf-8")
    data = load_roi_file(path)
    assert list(data["k01.mp4"]) == ["utara", "selatan"]
    assert data["k01.mp4"]["utara"][2] == (0.2, 0.5)
    assert data["k02.mp4"] == {}
