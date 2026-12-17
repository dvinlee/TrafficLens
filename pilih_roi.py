"""Klik sudut ROI pada frame pertama sebuah klip (atau gambar), lalu cetak
teks yang langsung bisa ditempel ke data/klip/roi.json.

Contoh:
    python pilih_roi.py data/klip/k01.mp4 --nama utara selatan
    python pilih_roi.py data/raw/C.jpg

Tombol di jendela:
    klik kiri  tambah titik
    u          hapus titik terakhir
    n          selesai satu ROI, lanjut ROI berikutnya
    q          selesai (ROI yang sedang dibuat ikut disimpan kalau >= 3 titik)
    Esc        batal, tidak mencetak apa pun

Koordinat dicetak sebagai pecahan x/(lebar-1), y/(tinggi-1), 3 desimal,
sama dengan cara scale_roi() mengubahnya kembali ke piksel.
"""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

from src.visualize import ROI_COLORS

WINDOW = "Klik sudut ROI (u=hapus, n=ROI berikutnya, q=selesai, Esc=batal)"
DIGITS = 3


def read_first_frame(path):
    """Frame pertama video, atau gambar itu sendiri (BGR).

    Error FileNotFoundError kalau berkas tidak ada, ValueError kalau tidak
    bisa dibuka sebagai gambar maupun video.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Berkas tidak ditemukan: {path}")

    image = cv2.imread(str(path))
    if image is not None:
        return image

    cap = cv2.VideoCapture(str(path))
    try:
        ok, frame = cap.read() if cap.isOpened() else (False, None)
    finally:
        cap.release()
    if ok:
        return frame

    try:  # mis. .avif: OpenCV tidak bisa, Pillow bisa
        from PIL import Image
        pil_image = Image.open(path).convert("RGB")
        return cv2.cvtColor(np.array(pil_image), cv2.COLOR_RGB2BGR)
    except Exception:
        raise ValueError(f"Tidak bisa dibuka sebagai gambar atau video: {path}") from None


def to_fraction(x, y, width, height):
    """Piksel -> pecahan (x/(w-1), y/(h-1)), dibatasi 0..1, 3 desimal."""
    fx = min(max(x / (width - 1), 0.0), 1.0)
    fy = min(max(y / (height - 1), 0.0), 1.0)
    return [round(fx, DIGITS), round(fy, DIGITS)]


def format_entry(clip_name, rois):
    """Teks satu entri roi.json: "nama_klip": {"roi": [[x, y], ...], ...}

    Satu ROI per baris, menjorok sama dengan data/klip/roi.json.
    """
    if not rois:
        return f"  {json.dumps(clip_name)}: {{}}"
    lines = [f"    {json.dumps(name)}: {json.dumps(points)}" for name, points in rois.items()]
    return f"  {json.dumps(clip_name)}: {{\n" + ",\n".join(lines) + "\n  }"


def roi_name(names, index):
    """Nama ROI ke-index: dari --nama kalau ada, kalau tidak roi1, roi2, ..."""
    return names[index] if index < len(names) else f"roi{index + 1}"


def redraw(base, finished, current):
    """Gambar ulang: ROI yang sudah selesai (tertutup) dan yang sedang dibuat."""
    image = base.copy()
    for i, points in enumerate(finished):
        color = ROI_COLORS[i % len(ROI_COLORS)]
        cv2.polylines(image, [np.array(points, np.int32)], True, color, 2)
    color = ROI_COLORS[len(finished) % len(ROI_COLORS)]
    if len(current) > 1:
        cv2.polylines(image, [np.array(current, np.int32)], False, color, 2)
    for p in current:
        cv2.circle(image, p, 4, (0, 0, 255), -1)
    cv2.imshow(WINDOW, image)


def main():
    parser = argparse.ArgumentParser(description="Pilih ROI dengan klik, cetak format roi.json.")
    parser.add_argument("path", help="path klip video (frame pertama dipakai) atau gambar")
    parser.add_argument("--nama", nargs="*", default=[],
                        help="nama ROI berurutan, mis. --nama utara selatan (bawaan roi1, roi2, ...)")
    args = parser.parse_args()
    if len(set(args.nama)) != len(args.nama):
        parser.error(f"Nama ROI ganda di --nama: {args.nama}")

    try:
        base = read_first_frame(args.path)
    except (FileNotFoundError, ValueError) as e:
        parser.error(str(e))

    h, w = base.shape[:2]
    print(f"Ukuran frame: {w} x {h}")
    print(f"ROI pertama: {roi_name(args.nama, 0)}")

    finished = []   # list of list titik piksel
    current = []

    def klik(event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN:
            current.append((x, y))
            redraw(base, finished, current)

    redraw(base, finished, current)
    cv2.setMouseCallback(WINDOW, klik)

    while True:
        key = cv2.waitKey(0) & 0xFF
        if key == 27:  # Esc
            cv2.destroyAllWindows()
            print("Dibatalkan, tidak ada yang dicetak.")
            return
        if key == ord("u") and current:
            current.pop()
        elif key in (ord("n"), ord("q")):
            if len(current) >= 3:
                finished.append(list(current))
                current.clear()
                if key == ord("n"):
                    print(f"ROI berikutnya: {roi_name(args.nama, len(finished))}")
            elif current:
                print(f"ROI ini baru {len(current)} titik (minimal 3).", end=" ")
                if key == ord("q"):
                    print("Titik ini dibuang.")
                else:
                    print("Tambah titik dulu.")
                    continue
            if key == ord("q"):
                break
        redraw(base, finished, current)

    cv2.destroyAllWindows()

    rois = {roi_name(args.nama, i): [to_fraction(x, y, w, h) for x, y in points]
            for i, points in enumerate(finished)}

    print(f"\n{len(rois)} ROI. Tempel baris berikut ke data/klip/roi.json, "
          f"menggantikan baris {json.dumps(Path(args.path).name)}: {{}}")
    print("(jaga koma di antara klip):\n")
    print(format_entry(Path(args.path).name, rois))


if __name__ == "__main__":
    main()
