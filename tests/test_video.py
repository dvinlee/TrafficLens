"""Tes src/video.py tanpa YOLO.

- select_frame dan summarize_scores dites dengan data buatan.
- process_video dites dengan video buatan (cv2.VideoWriter) dan detect_fn palsu.
  Kalau codec tidak tersedia, tes perulangan di-skip.
Tidak ada klaim akurasi.
"""

import cv2
import numpy as np
import pytest

from src.video import process_video, select_frame, summarize_scores

# ---------- select_frame ----------

def test_select_frame_tiap_1():
    assert [i for i in range(5) if select_frame(i, 1)] == [0, 1, 2, 3, 4]


def test_select_frame_tiap_3():
    assert [i for i in range(10) if select_frame(i, 3)] == [0, 3, 6, 9]


def test_select_frame_every_n_0_error():
    with pytest.raises(ValueError, match="every_n"):
        select_frame(0, 0)


# ---------- summarize_scores ----------

def test_ringkasan_ganjil():
    r = summarize_scores([0.2, 0.9, 0.4])
    assert r["median"] == pytest.approx(0.4)
    assert r["mean"] == pytest.approx(0.5)
    assert r["n_frames"] == 3
    assert r["scores"] == [0.2, 0.9, 0.4]  # urutan asli tetap


def test_ringkasan_genap_median_rata_rata_dua_tengah():
    r = summarize_scores([0.2, 0.4, 0.6, 1.0])
    assert r["median"] == pytest.approx(0.5)
    assert r["mean"] == pytest.approx(0.55)


def test_ringkasan_median_kebal_lonjakan():
    r = summarize_scores([0.3, 0.3, 0.3, 5.0])
    assert r["median"] == pytest.approx(0.3)
    assert r["mean"] == pytest.approx(1.475)  # rata-rata ikut terseret lonjakan


def test_ringkasan_satu_skor():
    r = summarize_scores([0.7])
    assert r["median"] == pytest.approx(0.7)
    assert r["mean"] == pytest.approx(0.7)


def test_ringkasan_kosong_error():
    with pytest.raises(ValueError, match="kosong"):
        summarize_scores([])


# ---------- process_video: video buatan + detektor palsu ----------

WIDTH, HEIGHT, N_FRAMES = 64, 48, 10

# Dua ROI: setengah kiri dan setengah kanan frame
ROIS_N = {
    "kiri": [(0.0, 0.0), (0.5, 0.0), (0.5, 1.0), (0.0, 1.0)],
    "kanan": [(0.5, 0.0), (1.0, 0.0), (1.0, 1.0), (0.5, 1.0)],
}


@pytest.fixture
def video_path(tmp_path):
    path = tmp_path / "klip.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (WIDTH, HEIGHT))
    if not writer.isOpened():
        pytest.skip("Codec MJPG tidak tersedia untuk menulis video buatan")
    for i in range(N_FRAMES):
        writer.write(np.full((HEIGHT, WIDTH, 3), i * 20, dtype=np.uint8))
    writer.release()

    # Pastikan video buatan benar-benar bisa dibaca kembali dengan jumlah frame yang benar
    cap = cv2.VideoCapture(str(path))
    count = 0
    while cap.read()[0]:
        count += 1
    cap.release()
    if count != N_FRAMES:
        pytest.skip(f"Video buatan terbaca {count} frame, bukan {N_FRAMES}")
    return path


class FakeDetector:
    """Pengganti detect(): panggilan ke-k mengembalikan k mobil di sisi kiri frame."""

    def __init__(self):
        self.calls = 0
        self.shapes = []

    def __call__(self, frame, conf=0.35, imgsz=960):
        self.calls += 1
        self.shapes.append(frame.shape)
        # titik bawah (10, 30): di dalam ROI kiri, di luar ROI kanan
        box = {"class_name": "car", "confidence": 0.9, "x1": 5, "y1": 20, "x2": 15, "y2": 30}
        return [dict(box) for _ in range(self.calls)]


def test_process_video_tiap_3_frame(video_path):
    fake = FakeDetector()
    hasil = process_video(video_path, ROIS_N, every_n=3, detect_fn=fake)

    assert set(hasil) == {"kiri", "kanan"}
    assert fake.calls == 4  # frame 0, 3, 6, 9 (detect SEKALI per frame, bukan per ROI)
    assert all(shape == (HEIGHT, WIDTH, 3) for shape in fake.shapes)

    kiri = hasil["kiri"]
    assert kiri["frame_indices"] == [0, 3, 6, 9]
    assert kiri["n_frames"] == 4
    # panggilan ke-k = k mobil -> skor k/10 (bobot mobil 1, kapasitas 10, sementara)
    assert kiri["scores"] == pytest.approx([0.1, 0.2, 0.3, 0.4])
    assert kiri["median"] == pytest.approx(0.25)
    assert kiri["mean"] == pytest.approx(0.25)

    kanan = hasil["kanan"]
    assert kanan["frame_indices"] == [0, 3, 6, 9]
    assert kanan["scores"] == [0.0, 0.0, 0.0, 0.0]


def test_process_video_max_frames(video_path):
    fake = FakeDetector()
    hasil = process_video(video_path, ROIS_N, every_n=3, max_frames=2, detect_fn=fake)
    assert fake.calls == 2
    assert hasil["kiri"]["frame_indices"] == [0, 3]
    assert hasil["kiri"]["n_frames"] == 2


def test_process_video_every_n_lebih_besar_dari_video(video_path):
    fake = FakeDetector()
    hasil = process_video(video_path, ROIS_N, every_n=100, detect_fn=fake)
    assert hasil["kiri"]["frame_indices"] == [0]  # frame 0 selalu diproses


# ---------- process_video: video gagal / parameter salah ----------

def test_berkas_tidak_ada_error(tmp_path):
    path = tmp_path / "tidak_ada.mp4"
    with pytest.raises(FileNotFoundError, match="tidak_ada.mp4"):
        process_video(path, ROIS_N, detect_fn=FakeDetector())


def test_berkas_bukan_video_error(tmp_path):
    path = tmp_path / "palsu.mp4"
    path.write_text("ini bukan video")
    with pytest.raises(ValueError, match="palsu.mp4"):
        process_video(path, ROIS_N, detect_fn=FakeDetector())


def test_rois_kosong_error(tmp_path):
    with pytest.raises(ValueError, match="rois_n"):
        process_video(tmp_path / "x.mp4", {}, detect_fn=FakeDetector())


def test_max_frames_0_error(tmp_path):
    with pytest.raises(ValueError, match="max_frames"):
        process_video(tmp_path / "x.mp4", ROIS_N, max_frames=0, detect_fn=FakeDetector())


def test_every_n_0_error(tmp_path):
    with pytest.raises(ValueError, match="every_n"):
        process_video(tmp_path / "x.mp4", ROIS_N, every_n=0, detect_fn=FakeDetector())
