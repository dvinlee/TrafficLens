import csv

import cv2
import numpy as np
import pytest

from ambil_frame import (CSV_COLUMNS, OLD_CSV_COLUMNS, extract_frames, frame_name,
                         target_frame, update_csv)

SEGITIGA = [(0.1, 0.1), (0.9, 0.1), (0.5, 0.9)]


class FakeDetector:
    """Pengganti detect(): mengembalikan kotak tetap dan mencatat panggilan."""

    def __init__(self, boxes=None):
        self.calls = 0
        self.boxes = boxes if boxes is not None else []

    def __call__(self, frame, conf=0.35, imgsz=960):
        self.calls += 1
        return list(self.boxes)


def kotak(class_name, x1, y1, x2, y2):
    return {"class_name": class_name, "confidence": 0.9, "x1": x1, "y1": y1, "x2": x2, "y2": y2}


def buat_video(path, n_frames, fps=10, size=(160, 120)):
    w, h = size
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    for _ in range(n_frames):
        writer.write(np.full((h, w, 3), 128, np.uint8))
    writer.release()


def baca_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


# ---------------------------------------------------------------------------
# Nomor frame dan nama berkas
# ---------------------------------------------------------------------------
def test_target_frame_29_97_fps():
    assert [target_frame(k, 30, 29.97) for k in range(4)] == [0, 899, 1798, 2697]


def test_target_frame_30_fps():
    assert [target_frame(k, 30, 30.0) for k in range(3)] == [0, 900, 1800]


@pytest.mark.parametrize("every_s, fps", [(0, 30), (-1, 30), (30, 0)])
def test_target_frame_salah(every_s, fps):
    with pytest.raises(ValueError):
        target_frame(1, every_s, fps)


def test_nama_berkas_memuat_nomor_frame():
    assert frame_name("k01", 899, 30, "roi") == "k01_f000899_t0030s_roi.jpg"


# ---------------------------------------------------------------------------
# extract_frames
# ---------------------------------------------------------------------------
def test_ambil_tiap_detik_dengan_roi(tmp_path):
    video = tmp_path / "v.mp4"
    buat_video(video, n_frames=35, fps=10)  # 3,5 detik
    out = tmp_path / "out"
    out.mkdir()
    fake = FakeDetector()
    frames = list(extract_frames(video, 1, {"kiri": SEGITIGA}, out, detect_fn=fake))
    assert frames == [0, 10, 20, 30]
    names = sorted(p.name for p in out.iterdir())
    assert names == sorted([frame_name("v", f, f // 10, kind)
                            for f in frames for kind in ("mentah", "roi", "deteksi")])


def test_yolo_sekali_per_frame_untuk_dua_roi(tmp_path):
    video = tmp_path / "v.mp4"
    buat_video(video, n_frames=35, fps=10)
    out = tmp_path / "out"
    out.mkdir()
    fake = FakeDetector()
    extract_frames(video, 1, {"kiri": SEGITIGA, "kanan": SEGITIGA}, out, detect_fn=fake)
    assert fake.calls == 4  # 4 frame diambil, bukan 4 x 2 ROI


def test_versi_roi_berbeda_dari_mentah(tmp_path):
    video = tmp_path / "v.mp4"
    buat_video(video, n_frames=5, fps=10)
    out = tmp_path / "out"
    out.mkdir()
    extract_frames(video, 1, {"kiri": SEGITIGA}, out, detect_fn=FakeDetector())
    mentah = cv2.imread(str(out / frame_name("v", 0, 0, "mentah")))
    roi = cv2.imread(str(out / frame_name("v", 0, 0, "roi")))
    assert mentah.shape == roi.shape
    assert np.abs(mentah.astype(int) - roi.astype(int)).max() > 50  # garis ROI tergambar


def test_versi_deteksi_memuat_kotak(tmp_path):
    """Kotak deteksi hanya ada di versi _deteksi, tidak di versi _roi."""
    video = tmp_path / "v.mp4"
    buat_video(video, n_frames=5, fps=10)
    out = tmp_path / "out"
    out.mkdir()
    # Kotak jauh dari garis ROI, supaya perbedaan pasti dari kotak
    fake = FakeDetector([kotak("car", 70, 30, 90, 50)])
    extract_frames(video, 1, {"kiri": SEGITIGA}, out, detect_fn=fake)
    roi = cv2.imread(str(out / frame_name("v", 0, 0, "roi"))).astype(int)
    deteksi = cv2.imread(str(out / frame_name("v", 0, 0, "deteksi"))).astype(int)
    tepi_kotak = (slice(30, 51), 70)  # sisi kiri kotak
    assert np.abs(deteksi[tepi_kotak] - roi[tepi_kotak]).max() > 50


def test_tanpa_roi_hanya_mentah_tanpa_yolo(tmp_path):
    video = tmp_path / "v.mp4"
    buat_video(video, n_frames=25, fps=10)
    out = tmp_path / "out"
    out.mkdir()
    fake = FakeDetector()
    hasil = extract_frames(video, 1, None, out, detect_fn=fake)
    assert hasil == {0: None, 10: None, 20: None}
    assert all(p.name.endswith("_mentah.jpg") for p in out.iterdir())
    assert len(list(out.iterdir())) == 3
    assert fake.calls == 0


def test_video_tidak_bisa_dibuka(tmp_path):
    path = tmp_path / "rusak.mp4"
    path.write_bytes(b"bukan video")
    with pytest.raises(ValueError, match="tidak bisa dibuka"):
        extract_frames(path, 1, None, tmp_path)


def test_hitungan_yolo_per_roi(tmp_path):
    """Satu kali deteksi, dihitung per ROI memakai titik bottom-center."""
    video = tmp_path / "v.mp4"
    buat_video(video, n_frames=5, fps=10)  # 160 x 120
    out = tmp_path / "out"
    out.mkdir()
    kiri = [(0.0, 0.0), (0.5, 0.0), (0.5, 1.0), (0.0, 1.0)]
    kanan = [(0.5, 0.0), (1.0, 0.0), (1.0, 1.0), (0.5, 1.0)]
    fake = FakeDetector([
        kotak("car", 10, 10, 30, 40),          # titik (20, 40)  -> kiri
        kotak("motorcycle", 20, 50, 30, 70),   # titik (25, 70)  -> kiri
        kotak("car", 110, 10, 130, 40),        # titik (120, 40) -> kanan
        kotak("truck", 120, 50, 150, 90),      # titik (135, 90) -> kanan
    ])
    hasil = extract_frames(video, 1, {"kiri": kiri, "kanan": kanan}, out, detect_fn=fake)
    assert hasil == {0: {
        "kiri": {"car": 1, "motorcycle": 1, "bus": 0, "truck": 0},
        "kanan": {"car": 1, "motorcycle": 0, "bus": 0, "truck": 1},
    }}
    assert fake.calls == 1


# ---------------------------------------------------------------------------
# update_csv
# ---------------------------------------------------------------------------
def hitung(car=0, motorcycle=0, bus=0, truck=0):
    return {"car": car, "motorcycle": motorcycle, "bus": bus, "truck": truck}


def tulis_csv(path, rows, columns=CSV_COLUMNS):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def test_urutan_kolom():
    assert CSV_COLUMNS == ["klip", "frame", "roi",
                           "yolo_car", "yolo_motorcycle", "yolo_bus", "yolo_truck",
                           "car", "motorcycle", "bus", "truck",
                           "label_rater1", "label_rater2", "label_rater3"]


def test_csv_baru(tmp_path):
    path = tmp_path / "h.csv"
    r = update_csv(path, "k04.mp4", {0: {"utama": hitung(car=5, truck=1), "kanan": hitung()},
                                     900: {"utama": hitung(motorcycle=2), "kanan": hitung(bus=1)}})
    assert (r["added"], r["updated"], r["locked"], r["stale"], r["migrated"]) == (4, 0, 0, [], False)
    rows = baca_csv(path)
    assert list(rows[0]) == CSV_COLUMNS
    assert [(x["klip"], x["frame"], x["roi"]) for x in rows] == [
        ("k04.mp4", "0", "utama"), ("k04.mp4", "0", "kanan"),
        ("k04.mp4", "900", "utama"), ("k04.mp4", "900", "kanan")]
    assert [rows[0][c] for c in ("yolo_car", "yolo_motorcycle", "yolo_bus", "yolo_truck")] == \
        ["5", "0", "0", "1"]
    assert rows[3]["yolo_bus"] == "1"
    assert all(x[c] == "" for x in rows for c in CSV_COLUMNS[7:])  # kolom manual kosong


def test_baris_belum_diisi_yolo_diperbarui(tmp_path):
    path = tmp_path / "h.csv"
    update_csv(path, "k04.mp4", {0: {"utama": hitung(car=5)}})
    r = update_csv(path, "k04.mp4", {0: {"utama": hitung(car=6)}})
    assert (r["added"], r["updated"], r["locked"]) == (0, 1, 0)
    assert baca_csv(path)[0]["yolo_car"] == "6"


def test_baris_sudah_diisi_tidak_tertimpa(tmp_path):
    path = tmp_path / "h.csv"
    update_csv(path, "k04.mp4", {0: {"utama": hitung(car=5)}, 900: {"utama": hitung()}})
    rows = baca_csv(path)
    rows[0].update(car="7", motorcycle="3", label_rater1="sedang")
    tulis_csv(path, rows)
    sebelum = dict(baca_csv(path)[0])

    r = update_csv(path, "k04.mp4", {0: {"utama": hitung(car=9)},
                                     900: {"utama": hitung()},
                                     1800: {"utama": hitung(bus=2)}})
    assert (r["added"], r["updated"], r["locked"]) == (1, 1, 1)
    assert r["conflicts"] == [("k04.mp4", "0", "utama")]
    rows = baca_csv(path)
    assert len(rows) == 3
    assert rows[0] == sebelum  # seluruh baris yang sudah diisi tetap, termasuk yolo_car = 5


def test_baris_sudah_diisi_yolo_kosong_diisi(tmp_path):
    """Baris yang diisi sebelum ada kolom yolo_*: yolo_* yang kosong diisi,
    kolom manual tidak berubah."""
    path = tmp_path / "h.csv"
    tulis_csv(path, [{"klip": "k04.mp4", "frame": "0", "roi": "utama", "car": "7",
                      "motorcycle": "", "bus": "", "truck": "", "label_rater1": "tinggi",
                      "label_rater2": "", "label_rater3": ""}], columns=OLD_CSV_COLUMNS)
    r = update_csv(path, "k04.mp4", {0: {"utama": hitung(car=6, truck=1)}})
    assert (r["migrated"], r["locked"], r["conflicts"]) == (True, 1, [])
    row = baca_csv(path)[0]
    assert (row["yolo_car"], row["yolo_truck"], row["car"], row["label_rater1"]) == \
        ("6", "1", "7", "tinggi")


def test_migrasi_kolom_lama(tmp_path):
    path = tmp_path / "h.csv"
    lama = [{"klip": "k04.mp4", "frame": "0", "roi": r, **{c: "" for c in OLD_CSV_COLUMNS[3:]}}
            for r in ("utama", "kanan")]
    tulis_csv(path, lama, columns=OLD_CSV_COLUMNS)
    r = update_csv(path, "k04.mp4", {0: {"utama": hitung(car=1), "kanan": hitung(car=2)}})
    assert (r["migrated"], r["added"], r["updated"]) == (True, 0, 2)
    rows = baca_csv(path)
    assert list(rows[0]) == CSV_COLUMNS
    assert [x["yolo_car"] for x in rows] == ["1", "2"]


def test_baris_lama_tidak_cocok_dilaporkan_tidak_dihapus(tmp_path):
    path = tmp_path / "h.csv"
    update_csv(path, "k01.mp4", {0: {"lama": hitung()}})
    r = update_csv(path, "k01.mp4", {0: {"baru": hitung()}})
    assert r["added"] == 1
    assert r["stale"] == [("k01.mp4", "0", "lama")]
    assert [x["roi"] for x in baca_csv(path)] == ["lama", "baru"]


def test_klip_lain_tidak_tersentuh(tmp_path):
    path = tmp_path / "h.csv"
    update_csv(path, "k01.mp4", {0: {"a": hitung(car=3)}})
    r = update_csv(path, "k02.mp4", {0: {"b": hitung()}})
    assert r["stale"] == []
    rows = baca_csv(path)
    assert [(x["klip"], x["roi"], x["yolo_car"]) for x in rows] == \
        [("k01.mp4", "a", "3"), ("k02.mp4", "b", "0")]


def test_kolom_csv_salah_ditolak(tmp_path):
    path = tmp_path / "h.csv"
    path.write_text("klip,frame\nk01.mp4,0\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Kolom"):
        update_csv(path, "k01.mp4", {0: {"a": hitung()}})
    assert path.read_text(encoding="utf-8") == "klip,frame\nk01.mp4,0\n"  # tidak diubah
