import cv2

from src.roi import is_inside_roi

# Warna dalam format BGR (urutan OpenCV)
GREEN = (0, 200, 0)     # kotak yang titik bawahnya masuk ROI
RED = (0, 0, 255)       # kotak yang tidak masuk ROI mana pun
# Warna polygon ROI: sengaja bukan hijau supaya tidak tertukar dengan kotak
ROI_COLORS = [(0, 255, 255), (255, 200, 0)]  # kuning, biru muda


def draw_results(image, boxes, polygons):
    """Gambar ROI, kotak deteksi, label, dan titik bottom-center.

    image    : gambar OpenCV (BGR); tidak diubah, hasil digambar di salinan
    boxes    : list of dict dari detect()
    polygons : list polygon ROI dalam piksel (np.int32)

    Mengembalikan (gambar_beranotasi, jumlah_hijau, jumlah_merah).
    """
    output = image.copy()
    h, w = output.shape[:2]

    # Tebal garis dan ukuran huruf mengikuti lebar gambar
    thickness = max(2, round(w / 400))
    font_scale = thickness * 0.35
    radius = thickness * 2

    # 1. Polygon ROI: isian transparan, lalu garis tepi
    overlay = output.copy()
    for i, polygon in enumerate(polygons):
        cv2.fillPoly(overlay, [polygon], ROI_COLORS[i % len(ROI_COLORS)])
    output = cv2.addWeighted(overlay, 0.2, output, 0.8, 0)
    for i, polygon in enumerate(polygons):
        cv2.polylines(output, [polygon], True, ROI_COLORS[i % len(ROI_COLORS)], thickness)

    # 2. Kotak, label, dan titik bottom-center
    n_green = 0
    n_red = 0
    for box in boxes:
        x1, y1, x2, y2 = box["x1"], box["y1"], box["x2"], box["y2"]
        point = ((x1 + x2) // 2, y2)  # sama dengan rumus di pipeline.count_in_roi

        inside = any(is_inside_roi(point, polygon) for polygon in polygons)
        color = GREEN if inside else RED
        if inside:
            n_green += 1
        else:
            n_red += 1

        cv2.rectangle(output, (x1, y1), (x2, y2), color, thickness)
        cv2.circle(output, point, radius, color, -1)

        # Label dengan latar berwarna supaya teks terbaca
        label = f"{box['class_name']} {box['confidence']:.2f}"
        (tw, th), baseline = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, font_scale, thickness)
        top = y1 - th - baseline
        if top < 0:  # tidak muat di atas kotak, taruh di dalam kotak
            top = y1
        cv2.rectangle(output, (x1, top), (x1 + tw, top + th + baseline), color, -1)
        cv2.putText(output, label, (x1, top + th), cv2.FONT_HERSHEY_SIMPLEX,
                    font_scale, (255, 255, 255), thickness)

    return output, n_green, n_red
