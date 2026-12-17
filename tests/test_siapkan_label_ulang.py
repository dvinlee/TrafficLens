"""Tes eksperimen/siapkan_label_ulang.py dengan berkas palsu."""

import csv

import pytest

from eksperimen.siapkan_label_ulang import pick_frames, prepare


@pytest.fixture
def paths(tmp_path):
    source, images = tmp_path / "hitung_manual.csv", tmp_path / "anotasi"
    with open(source, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["klip", "frame", "roi", "yolo_car", "label_rater1"])
        for clip in ("a", "b"):
            (images / clip).mkdir(parents=True)
            for frame in range(0, 900, 100):
                writer.writerow([f"{clip}.mp4", frame, "utama", 77, "RAHASIA"])
                writer.writerow([f"{clip}.mp4", frame, "kanan", 77, "RAHASIA"])
                picture = images / clip / f"{clip}_f{frame:06d}_t0000s_roi.jpg"
                picture.write_text(f"{clip}.mp4,{frame}")
    return {"source": source, "images": images, "sheet": tmp_path / "ulang.csv",
            "mapping": tmp_path / "peta.csv", "output": tmp_path / "gambar"}


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_sheet_has_no_old_label_and_matches_images(paths):
    assert prepare(**paths) == 10
    sheet, mapping = read(paths["sheet"]), read(paths["mapping"])
    assert list(sheet[0]) == ["klip", "frame", "roi", "label"]
    assert all(r["label"] == "" and r["roi"] == "utama" for r in sheet)
    for path in (paths["sheet"], paths["mapping"]):
        assert "RAHASIA" not in path.read_text() and "77" not in path.read_text()
    for row, m in zip(sheet, mapping, strict=True):
        assert (row["klip"], row["frame"]) == (m["klip"], m["frame"])
        assert (paths["output"] / m["gambar"]).read_text() == f"{row['klip']},{row['frame']}"


def test_refuses_to_overwrite(paths):
    prepare(**paths)
    paths["sheet"].write_text("sudah diisi")
    with pytest.raises(FileExistsError):
        prepare(**paths)
    assert paths["sheet"].read_text() == "sudah diisi"


def test_missing_image_writes_nothing(paths):
    for picture in paths["images"].rglob("*.jpg"):
        picture.unlink()
    with pytest.raises(FileNotFoundError):
        prepare(**paths)
    assert not paths["sheet"].exists() and not paths["mapping"].exists()


def test_pick_is_repeatable_balanced_and_shuffled():
    keys = [(c, str(f), "utama") for c in ("a", "b") for f in range(20)]
    chosen = pick_frames(keys)
    assert chosen == pick_frames(list(reversed(keys)))
    assert len(set(chosen)) == 10
    assert [sum(k[0] == c for k in chosen) for c in ("a", "b")] == [5, 5]
    assert chosen != sorted(chosen, key=lambda k: (k[0], int(k[1])))


def test_too_few_frames():
    with pytest.raises(ValueError, match="hanya punya"):
        pick_frames([("a", "0", "utama")])
