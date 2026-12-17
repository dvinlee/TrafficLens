
import cv2
import numpy as np

# ROI untuk foto A.jpg (1024 x 683)
ROI_A = np.array([
    [286, 0],
    [680, 0],
    [1023, 300],
    [1023, 683],
    [0, 683],
    [0, 470],
    [100, 410],
    [185, 330],
    [245, 240],
    [285, 130]
], dtype=np.int32)


def is_inside_roi(point, polygon=ROI_A):
    result = cv2.pointPolygonTest(
        polygon,
        (float(point[0]), float(point[1])),
        False
    )

    return result >= 0


def draw_roi(image, polygon=ROI_A):
    output = image.copy()

    cv2.polylines(
        output,
        [polygon],
        True,
        (0, 255, 0),
        3
    )

    overlay = output.copy()

    cv2.fillPoly(
        overlay,
        [polygon],
        (0, 255, 0)
    )

    output = cv2.addWeighted(
        overlay, 0.2,
        output, 0.8, 0
    )

    return output


# ROI untuk foto B, disimpan sebagai pecahan (x/lebar, y/tinggi).
# 0.0 = tepi kiri/atas, 1.0 = tepi kanan/bawah.
# Ubah ke piksel dengan scale_roi() sebelum dipakai di OpenCV.

ROI_B_LEFT_N = np.array([
    [0.187, 0.340], [0.525, 0.340], [0.517, 0.500], [0.487, 0.750],
    [0.457, 1.000], [0.000, 1.000], [0.000, 0.500]
], dtype=np.float32)

ROI_B_RIGHT_N = np.array([
    [0.592, 0.320], [0.750, 0.320], [0.750, 0.350], [1.000, 0.565],
    [1.000, 1.000], [0.637, 1.000], [0.600, 0.750], [0.562, 0.450],
    [0.558, 0.350]
], dtype=np.float32)

# ROI C (C.jpg, 640 x 427), pecahan (x/lebar, y/tinggi)
# Dua arah jalan, dipisahkan separator di tengah
ROI_C_LEFT_N = [(0.002, 0.621), (0.002, 0.988), (0.430, 0.995),
                (0.506, 0.253), (0.416, 0.255)]
ROI_C_RIGHT_N = [(0.553, 0.993), (0.525, 0.269), (0.644, 0.258),
                 (0.994, 0.607), (0.997, 0.986), (0.555, 0.998)]

# ROI klip pilot (data/pilot/klip.mp4), pecahan (x/lebar, y/tinggi)
# Jalan kiri + lajur tengah (titik 0-18 dari daftar asli)
ROI_PILOT_MAIN_N = [
    (0.0, 0.833), (0.082, 0.662), (0.153, 0.517), (0.213, 0.369),
    (0.252, 0.26), (0.266, 0.121), (0.273, 0.047), (0.277, 0.004),
    (0.357, 0.003), (0.425, 0.149), (0.484, 0.268), (0.509, 0.351),
    (0.526, 0.417), (0.536, 0.493), (0.546, 0.586), (0.562, 0.683),
    (0.573, 0.75), (0.57, 0.833), (0.579, 0.963),
]

# Jalan melengkung di kanan bawah (titik 19-32 dari daftar asli)
ROI_PILOT_RIGHT_N = [
    (0.625, 0.876), (0.698, 0.676), (0.793, 0.536), (0.848, 0.474),
    (0.902, 0.432), (0.955, 0.393), (0.998, 0.515), (0.948, 0.601),
    (0.913, 0.694), (0.878, 0.771), (0.87, 0.861), (0.858, 0.919),
    (0.855, 0.985), (0.856, 0.999),
]

def scale_roi(poly_n, image):
    """Ubah poligon pecahan (0..1) menjadi koordinat piksel sesuai ukuran gambar."""
    h, w = image.shape[:2]
    pts = np.asarray(poly_n, dtype=np.float32) * np.array([w - 1, h - 1], dtype=np.float32)
    return np.round(pts).astype(np.int32)