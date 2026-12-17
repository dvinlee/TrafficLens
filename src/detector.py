from collections import Counter
from pathlib import Path

import torch
from ultralytics import YOLO

# Kelas COCO: 2 car, 3 motorcycle, 5 bus, 7 truck
VEHICLE_CLASSES = [2, 3, 5, 7]

# Path model dihitung dari lokasi berkas ini, jadi tidak tergantung folder
# tempat program dijalankan
DEFAULT_MODEL_PATH = Path(__file__).resolve().parent.parent / "yolo11n.pt"

_model = None  # disimpan di sini setelah dimuat pertama kali


def get_device():
    """GPU (indeks 0) kalau CUDA tersedia, kalau tidak CPU."""
    return 0 if torch.cuda.is_available() else "cpu"


def load_model(model_path=DEFAULT_MODEL_PATH):
    """Muat model YOLO sekali saja; pemanggilan berikutnya memakai model yang sama."""
    global _model
    if _model is None:
        _model = YOLO(str(model_path))
    return _model


def detect(image, conf=0.35, imgsz=960):
    """Deteksi kendaraan pada gambar OpenCV (BGR, numpy array).

    Mengembalikan list of dict dengan kunci:
    class_name, confidence, x1, y1, x2, y2.
    """
    model = load_model()
    results = model.predict(
        source=image,
        conf=conf,
        imgsz=imgsz,
        classes=VEHICLE_CLASSES,
        device=get_device(),
        verbose=False,
    )

    boxes = []
    for box in results[0].boxes:
        class_id = int(box.cls[0])
        x1, y1, x2, y2 = box.xyxy[0].tolist()
        boxes.append({
            "class_name": model.names[class_id],
            "confidence": float(box.conf[0]),
            "x1": int(round(x1)),
            "y1": int(round(y1)),
            "x2": int(round(x2)),
            "y2": int(round(y2)),
        })
    return boxes


if __name__ == "__main__":
    # Fitur lama: hitung kendaraan per kelas untuk ketiga gambar.
    # Hanya jalan kalau berkas ini dijalankan langsung, tidak saat di-import.
    import cv2
    import numpy as np
    from PIL import Image

    images = [
        "data/raw/A.jpg",
        "data/raw/B.avif",
        "data/raw/C.jpg",
    ]

    for image_path in images:
        print(f"\nProcessing: {image_path}")

        # Pillow dipakai agar format .avif juga bisa dibuka
        pil_image = Image.open(image_path).convert("RGB")
        image = cv2.cvtColor(np.array(pil_image), cv2.COLOR_RGB2BGR)

        counts = Counter(box["class_name"] for box in detect(image))

        print("========== TRAFFIC DETECTION ==========")
        print(f"Cars        : {counts['car']}")
        print(f"Motorcycles : {counts['motorcycle']}")
        print(f"Buses       : {counts['bus']}")
        print(f"Trucks      : {counts['truck']}")
        print("---------------------------------------")
        print(f"Total       : {sum(counts.values())}")
        print("=======================================")

    print("\nAll images processed!")
