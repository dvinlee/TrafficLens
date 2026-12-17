"""Tes eksperimen/pindahkan_label_ulang.py dengan berkas palsu."""

import pytest

from eksperimen.pindahkan_label_ulang import transfer

MANUAL = """klip,frame,roi,yolo_car,car,label_rater1,label_rater2,label_rater3
a.mp4,0,utama,7,7,rendah,,
a.mp4,0,kanan,0,,,,
a.mp4,900,utama,10,9,sedang,,
b.mp4,0,utama,3,3,tinggi,,
"""
SHEET = "klip,frame,roi,label\nb.mp4,0,utama,sedang\na.mp4,0,utama,rendah\n"
MAPPING = "gambar,klip,frame,roi\n01.jpg,b.mp4,0,utama\n02.jpg,a.mp4,0,utama\n"


@pytest.fixture
def paths(tmp_path):
    files = {"target": MANUAL, "sheet": SHEET, "mapping": MAPPING}
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    return {name: tmp_path / name for name in files}


def test_only_repeat_labels_change(paths):
    assert transfer(**paths) == 2
    expected = (MANUAL.replace("a.mp4,0,utama,7,7,rendah,,", "a.mp4,0,utama,7,7,rendah,rendah,")
                .replace("b.mp4,0,utama,3,3,tinggi,,", "b.mp4,0,utama,3,3,tinggi,sedang,"))
    assert paths["target"].read_text(encoding="utf-8") == expected
    assert paths["sheet"].read_text(encoding="utf-8") == SHEET
    assert transfer(**paths) == 2  # diulang: hasilnya sama
    assert paths["target"].read_text(encoding="utf-8") == expected


@pytest.mark.parametrize("name, old, new, message", [
    ("sheet", "sedang", "", "harus salah satu"),
    ("sheet", "sedang", "agak", "harus salah satu"),
    ("sheet", "b.mp4,0", "b.mp4,900", "tidak cocok"),
    ("target", "b.mp4,0", "b.mp4,900", "tidak ada"),
    ("target", "tinggi,,", "tinggi,tinggi,", "tidak ditimpa"),
])
def test_refuses_and_writes_nothing(paths, name, old, new, message):
    paths[name].write_text(paths[name].read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
    before = paths["target"].read_text(encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        transfer(**paths)
    assert paths["target"].read_text(encoding="utf-8") == before
