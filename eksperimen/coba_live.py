from ultralytics import YOLO

model = YOLO("yolo11n.pt")

hasil = model.track(
    source="data/pilot/klip.mp4",   # ganti ke 0 untuk webcam laptop
    tracker="bytetrack.yaml",
    classes=[2, 3, 5, 7],
    conf=0.35,
    imgsz=960,
    device=0,
    show=True,
    save=False,
    stream=True,
    verbose=False,
)

for _ in hasil:
    pass