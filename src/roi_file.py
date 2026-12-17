"""Baca ROI per klip dari data/klip/roi.json.

Format roi.json (kunci = nama berkas klip, isi = poligon pecahan bernama):

    {
      "k01.mp4": {},
      "k04.mp4": {
        "utama": [[0.0, 0.833], [0.082, 0.662], ...],
        "kanan": [[0.625, 0.876], ...]
      }
    }

- Koordinat pecahan (x/(lebar-1), y/(tinggi-1)), 0..1, sama dengan scale_roi().
- Tiap poligon minimal 3 titik.
- Klip dengan isi {} berarti ROI belum diisi (isi dengan pilih_roi.py).

Klip pilot lama (data/pilot/klip.mp4) tetap memakai ROI_PILOT_MAIN_N dan
ROI_PILOT_RIGHT_N dari src/roi.py kalau namanya tidak ada di roi.json.
"""

import json
from pathlib import Path

from src.roi import ROI_PILOT_MAIN_N, ROI_PILOT_RIGHT_N

PROJECT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_ROI_FILE = PROJECT_DIR / "data" / "klip" / "roi.json"
PILOT_VIDEO = PROJECT_DIR / "data" / "pilot" / "klip.mp4"

# Dua ROI pada jalur yang SEARAH (bukan dua lengan persimpangan)
PILOT_ROIS_N = {"utama": ROI_PILOT_MAIN_N, "kanan": ROI_PILOT_RIGHT_N}


def _no_duplicate_keys(pairs):
    """object_pairs_hook untuk json: tolak kunci ganda (json biasa diam-diam
    memakai yang terakhir, misalnya kalau ROI ditempel dua kali)."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Kunci ganda di roi.json: '{key}'")
        result[key] = value
    return result


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _parse_polygon(clip, name, points):
    where = f"ROI '{name}' pada klip '{clip}'"
    if not isinstance(points, list):
        raise ValueError(f"{where} harus berupa daftar titik, didapat {type(points).__name__}")
    if len(points) < 3:
        raise ValueError(f"{where} minimal 3 titik, didapat {len(points)}")
    polygon = []
    for i, p in enumerate(points):
        if not (isinstance(p, list) and len(p) == 2 and all(_is_number(v) for v in p)):
            raise ValueError(f"{where}, titik ke-{i} harus [x, y] berupa angka, didapat {p!r}")
        x, y = p
        if not (0 <= x <= 1 and 0 <= y <= 1):
            raise ValueError(f"{where}, titik ke-{i} di luar 0..1 (harus pecahan): {p!r}")
        polygon.append((float(x), float(y)))
    return polygon


def load_roi_file(path=DEFAULT_ROI_FILE):
    """Baca dan periksa roi.json.

    Mengembalikan {nama_klip: {nama_roi: [(x, y), ...]}}. Klip yang belum
    diisi berisi {}.

    Error:
        FileNotFoundError kalau berkas tidak ada.
        ValueError kalau JSON rusak atau isinya tidak sesuai format.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Berkas ROI tidak ditemukan: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"),
                          object_pairs_hook=_no_duplicate_keys)
    except json.JSONDecodeError as e:
        raise ValueError(f"{path} bukan JSON yang sah: {e}") from e

    if not isinstance(data, dict):
        raise ValueError(f"Isi {path} harus objek {{nama_klip: {{...}}}}")

    result = {}
    for clip, rois in data.items():
        if not isinstance(rois, dict):
            raise ValueError(f"ROI klip '{clip}' harus objek {{nama_roi: titik}}, "
                             f"didapat {type(rois).__name__}")
        result[clip] = {}
        for name, points in rois.items():
            if not name.strip():
                raise ValueError(f"Nama ROI kosong pada klip '{clip}'")
            result[clip][name] = _parse_polygon(clip, name, points)
    return result


def rois_for_clip(clip_name, path=DEFAULT_ROI_FILE):
    """ROI satu klip dari roi.json: {nama_roi: [(x, y), ...]}.

    Error ValueError kalau klip tidak ada di roi.json atau ROI-nya belum diisi.
    """
    data = load_roi_file(path)
    if clip_name not in data:
        raise ValueError(f"Klip '{clip_name}' tidak ada di {path}. "
                         f"Klip yang ada: {sorted(data)}")
    if not data[clip_name]:
        raise ValueError(f"ROI untuk klip '{clip_name}' belum diisi di {path}. "
                         f"Buat dengan: python pilih_roi.py <path klip>")
    return data[clip_name]


def rois_for_video(video_path, roi_file=DEFAULT_ROI_FILE):
    """ROI untuk sebuah berkas video.

    1. Kalau nama berkasnya ada di roi.json: pakai itu (belum diisi -> error).
    2. Kalau tidak ada dan videonya klip pilot lama (data/pilot/klip.mp4):
       pakai PILOT_ROIS_N.
    3. Selain itu: ValueError.
    """
    video_path = Path(video_path)
    name = video_path.name
    roi_file = Path(roi_file)

    if roi_file.exists() and name in load_roi_file(roi_file):
        return rois_for_clip(name, roi_file)
    if video_path.resolve() == PILOT_VIDEO.resolve():
        return dict(PILOT_ROIS_N)
    raise ValueError(f"Tidak ada ROI untuk '{video_path}'. Tambahkan kunci "
                     f"\"{name}\" di {roi_file} (lihat pilih_roi.py).")
