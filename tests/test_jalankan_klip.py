from pathlib import Path

import pytest

from jalankan_klip import controller_rois, demo_decisions, lanes_for_video, output_dirs
from src.roi_file import PILOT_VIDEO


def test_pilot_hanya_utama():
    assert controller_rois(["utama", "kanan"]) == ["utama"]
    assert controller_rois(["kanan", "utama"]) == ["utama"]


def test_klip_lain_semua_roi():
    assert controller_rois(["utara", "selatan", "timur"]) == ["utara", "selatan", "timur"]
    assert controller_rois(["utama"]) == ["utama"]


def test_folder_pilot_lama_tetap():
    assert output_dirs(PILOT_VIDEO) == (Path("hasil") / "pilot", Path("hasil") / "pilot_mentah")


def test_folder_klip_lain():
    assert output_dirs("data/klip/k01.mp4") == (Path("hasil") / "k01", Path("hasil") / "k01_mentah")


@pytest.fixture
def crossing_times(tmp_path):
    path = tmp_path / "waktu_lintas.csv"
    path.write_text("klip,kendaraan,jenis,lajur_total,roi,waktu_lintas_detik\n"
                    "k04.mp4,1,car,3,utama,5\nk01.mp4,1,car,4,utama,5\n")
    return path


def test_lajur_dari_waktu_lintas(crossing_times, tmp_path):
    assert lanes_for_video("data/klip/k01.mp4", "utama", crossing_times) == 4
    assert lanes_for_video(PILOT_VIDEO, "utama", crossing_times) == 3  # identik dengan k04
    assert lanes_for_video("data/klip/lain.mp4", "utama", crossing_times) is None
    assert lanes_for_video("data/klip/k01.mp4", "kanan", crossing_times) is None
    assert lanes_for_video("data/klip/k01.mp4", "utama", tmp_path / "tidak_ada.csv") is None


def test_keputusan_utama_varian_b():
    # skor 2 x C 10 = antrean 20; laju keluar 0,5 x 1 lajur -> 40 detik
    d = demo_decisions("utama", 2.0, lanes=1)
    assert d["B"]["green"] == 40
    assert d["A"]["green"] == 60


def test_tanpa_lajur_hanya_varian_a():
    d = demo_decisions("utama", 0.5, lanes=None)
    assert d["B"] is None
    assert d["A"]["green"] == pytest.approx(37.5)
