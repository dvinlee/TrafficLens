"""Tes ringkasan pembanding browser dan Python (tanpa YOLO dan tanpa Chrome)."""

import re
from pathlib import Path

import banding_web


def test_compare_counts_differences():
    def row(clip, python, browser):
        return {"klip": clip, "python": {960: python}, "browser": {"gambar_960": browser}}
    rows = [row("a", [2, 0, 0, 0], [2, 0, 0, 0]),
            row("a", [2, 0, 0, 1], [3, 0, 0, 0]),   # satu truk menjadi mobil: selisih 2, total sama
            row("b", [1, 4, 0, 0], [1, 0, 0, 0])]
    s = banding_web.compare(rows, {"a": 10, "b": 10}, 0.2, 0.4)["gambar_960"]
    assert (s["frame"], s["frame_sama"], s["selisih"]) == (3, 1, 6)
    assert (s["kendaraan_python"], s["kendaraan_browser"], s["selisih_total_maks"]) == (10, 6, 4)
    assert s["selisih_S_maks"] == 0.1
    assert s["tingkat_sama"] == 1  # 0,4 tinggi jadi 0,3 sedang; 0,2 sedang jadi 0,1 rendah
    assert s["per_klip"] == {"a": [1, 2], "b": [0, 1]}


def test_same_seek_offset_as_the_page():
    script = Path("web/js/mesin.js").read_text(encoding="utf-8")
    assert float(re.search(r"const GESER = ([\d.]+);", script)[1]) == banding_web.SHIFT
