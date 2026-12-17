"""web/js/deteksi_inti.js harus sama dengan jalur deteksi Python (butuh Node, tanpa YOLO)."""

import json
import shutil
import subprocess

import cv2
import numpy as np
import pytest
import torch
from ultralytics.data.augment import LetterBox
from ultralytics.utils.nms import non_max_suppression
from ultralytics.utils.ops import scale_boxes

from src.detector import VEHICLE_CLASSES
from src.pipeline import VEHICLE_NAMES, count_in_roi
from src.roi import scale_roi

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node tidak terpasang")

NAMES = dict(zip([2, 3, 5, 7], ["car", "motorcycle", "bus", "truck"]))


def node(code, *arrays, parse=True):
    """Jalankan kode JS. arrays dikirim biner berurutan lewat stdin sebagai `masuk(n, Tipe)`."""
    script = """
      const inti = require("./web/js/deteksi_inti.js");
      const semua = require("fs").readFileSync(0); let letak = 0;
      const masuk = (n, Tipe) => { const b = n * Tipe.BYTES_PER_ELEMENT; const a = new Tipe(new Uint8Array(semua.subarray(letak, letak + b)).buffer); letak += b; return a; };
      const tulis = b => require("fs").writeSync(1, b);
    """ + code
    done = subprocess.run(["node", "-e", script], input=b"".join(a.tobytes() for a in arrays), capture_output=True)
    assert done.returncode == 0, done.stderr.decode()
    return json.loads(done.stdout) if parse else done.stdout


@pytest.mark.parametrize("width, height, size", [
    (854, 480, 960), (1280, 720, 960), (1920, 1080, 960), (720, 1280, 960), (333, 517, 960),
    (854, 480, 640), (1280, 720, 640), (1919, 1079, 640), (960, 540, 960),
])
def test_model_input_equals_python(width, height, size):
    """Ukuran, letak, dan piksel masukan model sama dengan LetterBox ultralytics."""
    rng = np.random.default_rng(width + size)
    small = rng.integers(0, 256, (height // 8 + 1, width // 8 + 1, 3), np.uint8)
    image = cv2.resize(small, (width, height), interpolation=cv2.INTER_CUBIC)
    image[::7, ::5] = rng.integers(0, 256, image[::7, ::5].shape, np.uint8)  # tepi tajam
    expected = LetterBox((size, size), auto=True, stride=32)(image=image)
    expected = expected[..., ::-1].transpose(2, 0, 1)
    rgba = cv2.cvtColor(image, cv2.COLOR_BGR2RGBA)
    shape = node(f"""const p = inti.siapkan(masuk({rgba.size}, Uint8Array), {width}, {height}, {size});
                     console.log(JSON.stringify([p.T, p.L]))""", rgba)
    assert shape == list(expected.shape[1:])
    raw = node(f"""const p = inti.siapkan(masuk({rgba.size}, Uint8Array), {width}, {height}, {size});
                   const b = Buffer.from(Uint8Array.from(p.x, v => Math.round(v * 255))); let i = 0;
                   while (i < b.length) i += require("fs").writeSync(1, b, i);""", rgba, parse=False)
    difference = np.abs(np.frombuffer(raw, np.uint8).reshape(expected.shape).astype(int) - expected)
    assert difference.max() == 0, (difference.max(), (difference > 0).mean())


def predictions(rng, n=400):
    """Keluaran model tiruan: kotak bertumpuk di sekitar beberapa pusat."""
    centers = rng.uniform([50, 50], [900, 500], (25, 2))
    out = np.zeros((84, n), np.float32)
    pick = rng.integers(0, 25, n)
    out[:2] = (centers[pick] + rng.normal(0, 6, (n, 2))).T
    out[2:4] = (rng.uniform(40, 60, (n, 2))).T
    classes = np.where(rng.random(n) < .8, np.array(VEHICLE_CLASSES)[pick % 4], rng.integers(0, 80, n))
    out[4 + classes, np.arange(n)] = rng.uniform(.05, .95, n)
    other = rng.integers(0, 80, n)  # kelas lain yang kadang lebih yakin
    out[4 + other, np.arange(n)] = np.maximum(out[4 + other, np.arange(n)], rng.uniform(0, .5, n))
    return out


def test_boxes_equal_ultralytics():
    rng = np.random.default_rng(1)
    for _ in range(8):
        raw = predictions(rng)
        kept = non_max_suppression(torch.from_numpy(raw[None].copy()), 0.35, 0.5, classes=VEHICLE_CLASSES)[0]
        kept[:, :4] = scale_boxes((544, 960), kept[:, :4], (480, 854))
        expected = [[NAMES[int(b[5])], *(int(round(v)) for v in b[:4].tolist())] for b in kept]
        found = node(f"""const p = inti.ukuranMasukan(854, 480, 960);
            console.log(JSON.stringify(inti.bacaKeluaran(masuk({raw.size}, Float32Array), {raw.shape[1]},
              {{ ...p, lebar: 854, tinggi: 480 }}).map(k => [k.kelas, k.x1, k.y1, k.x2, k.y2])))""", raw)
        assert len(expected) > 15 and found == expected


def test_nms_settings_follow_ultralytics():
    """Nilai bawaan predict() yang dipakai detect() tanpa disebut."""
    from ultralytics.cfg import get_cfg
    assert node("console.log(JSON.stringify([inti.YAKIN_MIN, inti.TUMPANG_MAKS]))") == [0.35, predict_iou()]
    assert get_cfg().agnostic_nms is False


def predict_iou():
    from ultralytics import YOLO
    from src.detector import DEFAULT_MODEL_PATH
    if not DEFAULT_MODEL_PATH.is_file():
        pytest.skip("yolo11n.pt tidak ada")
    model = YOLO(str(DEFAULT_MODEL_PATH))
    model.predict(np.zeros((64, 64, 3), np.uint8), imgsz=64, device="cpu", verbose=False)
    return model.predictor.args.iou


def test_roi_counts_equal_python():
    rng = np.random.default_rng(3)
    cases, expected = [], []
    for _ in range(60):
        w, h = int(rng.integers(40, 200)), int(rng.integers(40, 200))
        angle = np.sort(rng.uniform(0, 2 * np.pi, rng.integers(3, 9)))
        roi = np.clip(.5 + .5 * rng.uniform(.3, 1.1) * np.c_[np.cos(angle), np.sin(angle)], 0, 1).round(3)
        polygon = scale_roi(roi, np.zeros((h, w, 3), np.uint8))
        boxes = []
        for i in range(150):
            # sebagian titik sengaja tepat di sudut ROI
            x, y = polygon[i % len(polygon)] if i < 20 else (rng.integers(0, w), rng.integers(0, h))
            half = int(rng.integers(0, 9))
            boxes.append({"class_name": VEHICLE_NAMES[i % 4], "x1": int(x) - half, "y1": int(y) - 5,
                          "x2": int(x) + half + int(rng.integers(0, 2)), "y2": int(y)})
        cases.append({"roi": roi.tolist(), "w": w, "h": h,
                      "kotak": [{"kelas": b["class_name"], **{k: b[k] for k in ("x1", "y1", "x2", "y2")}} for b in boxes]})
        expected.append([polygon.tolist(), count_in_roi(boxes, polygon)["counts"]])
    text = np.frombuffer(json.dumps(cases).encode(), np.uint8)
    found = node("""console.log(JSON.stringify(JSON.parse(semua).map(k => {
        const p = inti.roiPiksel(k.roi, k.w, k.h); return [p, inti.hitungRoi(k.kotak, p).jumlah]; })))""", text)
    assert found == expected


@pytest.mark.parametrize("roi, message", [
    ([[0, 0], [1, 0]], "minimal 3 titik"), ([[0, 0], [1, 1], [1, 0], [0, 1]], "bersilangan"),
    ([[.5, .5], [.51, .5], [.5, .51]], "terlalu kecil"), ([[0, 0], [1, 0], [1, 1], [.5, .2], [0, 1]], None),
])
def test_roi_check(roi, message):
    found = node(f"console.log(JSON.stringify(inti.salahRoi({json.dumps(roi)})))")
    assert found is None if message is None else message in found
