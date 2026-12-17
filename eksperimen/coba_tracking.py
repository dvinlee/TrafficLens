import time
from ultralytics import YOLO

model = YOLO("yolo11n.pt")

hasil = model.track(
    source="data/pilot/klip.mp4",
    tracker="bytetrack.yaml",
    classes=[2, 3, 5, 7],
    conf=0.35,
    imgsz=960,
    device=0,
    save=True,
    stream=True,
    verbose=False,
)

mulai = time.perf_counter()
for i, _ in enumerate(hasil, start=1):
    if i % 100 == 0:
        detik = time.perf_counter() - mulai
        print(f"frame {i} / 9187  ({i / detik:.1f} frame per detik)", flush=True)

print("Selesai. Lihat folder runs/track/")