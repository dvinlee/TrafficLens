from src.detector import detect
from src.roi import is_inside_roi

# Urutan kelas yang selalu muncul di hasil hitungan (nilai 0 kalau tidak ada)
VEHICLE_NAMES = ["car", "motorcycle", "bus", "truck"]


def count_in_roi(boxes, polygon):
    """Hitung kotak di dalam dan di luar satu ROI. Tidak menjalankan YOLO.

    boxes   : list of dict dari detect() (class_name, confidence, x1, y1, x2, y2)
    polygon : ROI dalam piksel (np.int32), misalnya hasil scale_roi()

    Titik uji = bottom-center kotak: ((x1 + x2) // 2, y2).
    Titik tepat di tepi polygon dihitung masuk (is_inside_roi memakai >= 0).
    """
    counts = {name: 0 for name in VEHICLE_NAMES}
    inside = 0
    outside = 0

    for box in boxes:
        point = ((box["x1"] + box["x2"]) // 2, box["y2"])
        if is_inside_roi(point, polygon):
            counts[box["class_name"]] += 1
            inside += 1
        else:
            outside += 1

    return {"counts": counts, "inside": inside, "outside": outside}


def count_vehicles(image, polygon, conf=0.35, imgsz=960):
    """Jalankan detect() pada gambar, lalu hitung kendaraan di dalam satu ROI.

    Untuk gambar dengan dua ROI (B, C): panggil detect() sekali, lalu
    count_in_roi() untuk tiap polygon, supaya YOLO tidak jalan dua kali.
    """
    boxes = detect(image, conf=conf, imgsz=imgsz)
    return count_in_roi(boxes, polygon)
