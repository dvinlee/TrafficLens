"""Tes src/clip_data.py dan siapkan_klip.py dengan video dan deteksi palsu."""

import cv2
import numpy as np
import pytest

from siapkan_klip import output_path, prepare
from src.clip_data import extract_clip, load_clip, roi_counts, save_clip

LEFT = [(0, 0), (0.5, 0), (0.5, 1), (0, 1)]


@pytest.fixture
def video(tmp_path):
    path = tmp_path / "a.mp4"
    out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10, (100, 60))
    for _ in range(7):
        out.write(np.zeros((60, 100, 3), np.uint8))
    out.release()
    return path


class FakeDetector:
    def __init__(self):
        self.calls = 0

    def __call__(self, frame, conf, imgsz):
        self.calls += 1
        car = {"class_name": "car", "confidence": 0.91234, "x1": 10, "y1": 10, "x2": 20, "y2": 30}
        truck = {**car, "class_name": "truck", "x1": 80, "x2": 90}
        return [car, truck] + [car] * (self.calls - 1)


def test_detects_once_per_sample_and_survives_saving(video, tmp_path):
    fake = FakeDetector()
    data = extract_clip(video, every_n=3, detect_fn=fake)
    assert fake.calls == 3  # frame 0, 3, 6
    assert (data["jumlah_frame"], data["fps"], data["tinggi"], data["lebar"]) == (7, 10, 60, 100)
    save_clip(data, tmp_path / "x" / "a.json")
    assert load_clip(tmp_path / "x" / "a.json") == data


def test_counts_only_inside_roi(video):
    data = extract_clip(video, every_n=3, detect_fn=FakeDetector())
    # kolom: car, motorcycle, bus, truck; truk berada di luar ROI kiri
    assert roi_counts(data, LEFT).tolist() == [[1, 0, 0, 0], [2, 0, 0, 0], [3, 0, 0, 0]]


def test_prepare_skips_existing(video, tmp_path):
    fake = FakeDetector()
    args = dict(clips=["a.mp4"], every_n=3, clip_dir=tmp_path, output=tmp_path / "olahan", detect_fn=fake)
    assert prepare(**args) == ["a.mp4"]
    assert output_path("a.mp4", tmp_path / "olahan").exists()
    assert prepare(**args) == []
    assert fake.calls == 3
    assert prepare(**args, again=True) == ["a.mp4"]


def test_missing_files(tmp_path):
    with pytest.raises(FileNotFoundError):
        extract_clip(tmp_path / "tidak_ada.mp4", 30, detect_fn=FakeDetector())
    with pytest.raises(FileNotFoundError, match="siapkan_klip"):
        load_clip(tmp_path / "tidak_ada.json")
