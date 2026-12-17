import json

import numpy as np
import pytest

from src.roi import ROI_PILOT_MAIN_N, ROI_PILOT_RIGHT_N, scale_roi
from src.roi_file import (DEFAULT_ROI_FILE, PILOT_ROIS_N, PILOT_VIDEO,
                          load_roi_file, rois_for_clip, rois_for_video)

SEGITIGA = [[0.0, 0.0], [1.0, 0.0], [0.5, 1.0]]


def tulis(tmp_path, isi):
    """Tulis isi (dict atau teks) ke roi.json sementara."""
    path = tmp_path / "roi.json"
    teks = isi if isinstance(isi, str) else json.dumps(isi)
    path.write_text(teks, encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# load_roi_file
# ---------------------------------------------------------------------------
def test_baca_format_benar(tmp_path):
    path = tulis(tmp_path, {"a.mp4": {"kiri": SEGITIGA}, "b.mp4": {}})
    data = load_roi_file(path)
    assert data == {"a.mp4": {"kiri": [(0.0, 0.0), (1.0, 0.0), (0.5, 1.0)]}, "b.mp4": {}}


def test_hasil_bisa_diskalakan(tmp_path):
    path = tulis(tmp_path, {"a.mp4": {"kiri": SEGITIGA}})
    poly = scale_roi(load_roi_file(path)["a.mp4"]["kiri"], np.zeros((480, 854, 3), np.uint8))
    assert poly.tolist() == [[0, 0], [853, 0], [426, 479]]


def test_berkas_tidak_ada(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_roi_file(tmp_path / "tidak_ada.json")


def test_json_rusak(tmp_path):
    with pytest.raises(ValueError, match="bukan JSON"):
        load_roi_file(tulis(tmp_path, '{"a.mp4": {'))


def test_kunci_ganda_ditolak(tmp_path):
    teks = '{"a.mp4": {"kiri": %s, "kiri": %s}}' % (json.dumps(SEGITIGA), json.dumps(SEGITIGA))
    with pytest.raises(ValueError, match="Kunci ganda.*kiri"):
        load_roi_file(tulis(tmp_path, teks))


def test_isi_bukan_objek(tmp_path):
    with pytest.raises(ValueError, match="harus objek"):
        load_roi_file(tulis(tmp_path, [1, 2]))


def test_roi_klip_bukan_objek(tmp_path):
    with pytest.raises(ValueError, match="a.mp4"):
        load_roi_file(tulis(tmp_path, {"a.mp4": SEGITIGA}))


@pytest.mark.parametrize("titik, pesan", [
    ([[0, 0], [1, 0]], "minimal 3 titik"),
    ([[0, 0], [1, 0], [1.2, 0.5]], "di luar 0..1"),
    ([[0, 0], [1, 0], [-0.1, 0.5]], "di luar 0..1"),
    ([[0, 0], [1, 0], [854, 480]], "di luar 0..1"),        # piksel, bukan pecahan
    ([[0, 0], [1, 0], [0.5]], r"\[x, y\]"),
    ([[0, 0], [1, 0], ["0.5", 0.5]], r"\[x, y\]"),
    ([[0, 0], [1, 0], [True, 0.5]], r"\[x, y\]"),
    ("bukan daftar", "daftar titik"),
])
def test_poligon_salah(tmp_path, titik, pesan):
    with pytest.raises(ValueError, match=pesan):
        load_roi_file(tulis(tmp_path, {"a.mp4": {"kiri": titik}}))


def test_nama_roi_kosong(tmp_path):
    with pytest.raises(ValueError, match="Nama ROI kosong"):
        load_roi_file(tulis(tmp_path, {"a.mp4": {" ": SEGITIGA}}))


# ---------------------------------------------------------------------------
# rois_for_clip
# ---------------------------------------------------------------------------
def test_klip_ada(tmp_path):
    path = tulis(tmp_path, {"a.mp4": {"kiri": SEGITIGA}})
    assert list(rois_for_clip("a.mp4", path)) == ["kiri"]


def test_klip_tidak_ada(tmp_path):
    path = tulis(tmp_path, {"a.mp4": {"kiri": SEGITIGA}})
    with pytest.raises(ValueError, match="tidak ada"):
        rois_for_clip("b.mp4", path)


def test_klip_belum_diisi(tmp_path):
    path = tulis(tmp_path, {"a.mp4": {}})
    with pytest.raises(ValueError, match="belum diisi"):
        rois_for_clip("a.mp4", path)


def test_urutan_roi_dipertahankan(tmp_path):
    path = tulis(tmp_path, {"a.mp4": {"z": SEGITIGA, "a": SEGITIGA, "m": SEGITIGA}})
    assert list(rois_for_clip("a.mp4", path)) == ["z", "a", "m"]


# ---------------------------------------------------------------------------
# rois_for_video
# ---------------------------------------------------------------------------
def test_video_memakai_nama_berkas(tmp_path):
    path = tulis(tmp_path, {"a.mp4": {"kiri": SEGITIGA}})
    assert list(rois_for_video("folder/mana/saja/a.mp4", path)) == ["kiri"]


def test_pilot_lama_tanpa_roi_json(tmp_path):
    rois = rois_for_video(PILOT_VIDEO, tmp_path / "tidak_ada.json")
    assert rois == PILOT_ROIS_N


def test_pilot_lama_tidak_ada_di_roi_json(tmp_path):
    path = tulis(tmp_path, {"a.mp4": {"kiri": SEGITIGA}})
    assert rois_for_video(PILOT_VIDEO, path) == PILOT_ROIS_N


def test_video_lain_tanpa_roi(tmp_path):
    path = tulis(tmp_path, {"a.mp4": {"kiri": SEGITIGA}})
    with pytest.raises(ValueError, match="Tidak ada ROI"):
        rois_for_video("data/klip/lain.mp4", path)


def test_video_lain_bernama_klip_bukan_pilot(tmp_path):
    """Nama sama dengan pilot (klip.mp4) di folder lain tidak boleh diam-diam
    memakai ROI pilot."""
    path = tulis(tmp_path, {"a.mp4": {"kiri": SEGITIGA}})
    with pytest.raises(ValueError, match="Tidak ada ROI"):
        rois_for_video(tmp_path / "klip.mp4", path)


def test_video_belum_diisi(tmp_path):
    path = tulis(tmp_path, {"a.mp4": {}})
    with pytest.raises(ValueError, match="belum diisi"):
        rois_for_video("data/klip/a.mp4", path)


# ---------------------------------------------------------------------------
# roi.json yang sebenarnya di repo
# ---------------------------------------------------------------------------
def test_roi_json_repo_terbaca():
    data = load_roi_file(DEFAULT_ROI_FILE)
    assert {"k01.mp4", "k02.mp4", "k03.mp4", "k04.mp4"} <= set(data)


def test_roi_json_k04_sama_dengan_pilot():
    """k04 identik dengan klip pilot, jadi ROI-nya harus sama persis."""
    rois = rois_for_clip("k04.mp4", DEFAULT_ROI_FILE)
    assert list(rois) == ["utama", "kanan"]
    assert rois["utama"] == [tuple(p) for p in ROI_PILOT_MAIN_N]
    assert rois["kanan"] == [tuple(p) for p in ROI_PILOT_RIGHT_N]
