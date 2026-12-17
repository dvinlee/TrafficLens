"""Tes src/arrivals.py."""

import numpy as np
import pytest

from src.arrivals import arrivals_per_second, read_crossing_times

HEADER = "klip,kendaraan,jenis,lajur_total,roi,waktu_lintas_detik\n"


def test_little_law_and_factor():
    out = arrivals_per_second([[8, 4, 0, 0]], fps=30, frames=30, every_n=30, crossing_time=4,
                              factor=0.5, seconds=3)
    assert out.tolist() == [[1, 0.5, 0, 0]] * 3


def test_holds_sample_loops_and_starts_late():
    counts = [[1], [2], [3]]  # 3 sampel, tiap 2 detik; klip 6 detik
    args = dict(fps=10, frames=60, every_n=20, crossing_time=1, factor=1)
    assert arrivals_per_second(counts, seconds=8, **args)[:, 0].tolist() == [1, 1, 2, 2, 3, 3, 1, 1]
    assert arrivals_per_second(counts, seconds=4, start=4, **args)[:, 0].tolist() == [3, 3, 1, 1]


def test_fractional_fps_never_passes_last_sample():
    counts = np.arange(5.0).reshape(-1, 1)
    out = arrivals_per_second(counts, fps=29.97, frames=150, every_n=30, crossing_time=1,
                              factor=1, seconds=1000)
    assert out.min() == 0 and out.max() == 4


def test_bad_parameters():
    with pytest.raises(ValueError):
        arrivals_per_second([[1]], 30, 30, 30, 0, 1, 10)


def test_crossing_times(tmp_path):
    path = tmp_path / "w.csv"
    path.write_text(HEADER + "a.mp4,1,car,4,utama,5\na.mp4,2,bus,4,utama,9\na.mp4,3,car,2,kanan,99\n")
    assert read_crossing_times(path) == {"a.mp4": {"T": 7, "lanes": 4, "n": 2}}


def test_inconsistent_lanes(tmp_path):
    path = tmp_path / "w.csv"
    path.write_text(HEADER + "a.mp4,1,car,4,utama,5\na.mp4,2,car,3,utama,5\n")
    with pytest.raises(ValueError, match="konsisten"):
        read_crossing_times(path)
