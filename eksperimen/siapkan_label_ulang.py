"""Siapkan 20 frame acak untuk dilabeli ulang oleh rater yang sama (konsistensi diri).

    python -m eksperimen.siapkan_label_ulang

Membuat:
    data/klip/label_ulang.csv            klip, frame, roi, label (kosong)
    data/klip/label_ulang_pemetaan.csv   gambar, klip, frame, roi
    hasil/label_ulang/01.jpg ... 20.jpg  salinan gambar _roi.jpg

Urutannya diacak. Baris ke-n di label_ulang.csv adalah gambar nomor n.

Label lama dan angka YOLO TIDAK dibaca: dari hitung_manual.csv hanya kolom klip,
frame, dan roi yang dipakai. Skrip menolak berjalan kalau label_ulang.csv sudah
ada, supaya label yang sudah diisi tidak tertimpa.
"""

import csv
import random
import shutil
from pathlib import Path

from ambil_frame import ANOTASI_DIR, DEFAULT_CSV, KEY_COLUMNS
from src.evaluation import EVAL_ROI

SHEET = Path("data") / "klip" / "label_ulang.csv"
MAPPING = Path("data") / "klip" / "label_ulang_pemetaan.csv"
IMAGE_DIR = Path("hasil") / "label_ulang"
PER_CLIP = 5
SEED = 42


def read_keys(path=DEFAULT_CSV, roi=EVAL_ROI):
    """Daftar (klip, frame, roi) tanpa menyimpan kolom lain."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        return [tuple(r[c] for c in KEY_COLUMNS) for r in csv.DictReader(f) if r["roi"] == roi]


def pick_frames(keys, per_clip=PER_CLIP, seed=SEED):
    """Ambil per_clip frame acak dari tiap klip, lalu acak urutan semuanya."""
    rng = random.Random(seed)
    chosen = []
    for clip in sorted({k[0] for k in keys}):
        members = sorted((k for k in keys if k[0] == clip), key=lambda k: int(k[1]))
        if len(members) < per_clip:
            raise ValueError(f"{clip} hanya punya {len(members)} frame, perlu {per_clip}")
        chosen += rng.sample(members, per_clip)
    rng.shuffle(chosen)
    return chosen


def roi_image(clip, frame, folder=ANOTASI_DIR):
    """Gambar _roi.jpg untuk satu frame. Error kalau tidak ada atau lebih dari satu."""
    stem = Path(clip).stem
    found = list((Path(folder) / stem).glob(f"{stem}_f{int(frame):06d}_t*_roi.jpg"))
    if len(found) != 1:
        raise FileNotFoundError(f"Gambar _roi.jpg untuk {clip} frame {frame}: ditemukan {len(found)}")
    return found[0]


def write_csv(path, header, rows):
    with open(path, "x", newline="", encoding="utf-8") as f:  # "x": gagal kalau sudah ada
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)


def prepare(source=DEFAULT_CSV, images=ANOTASI_DIR, sheet=SHEET, mapping=MAPPING, output=IMAGE_DIR):
    for path in (sheet, mapping):
        if Path(path).exists():
            raise FileExistsError(f"{path} sudah ada dan tidak ditimpa")
    chosen = pick_frames(read_keys(source))
    pictures = [roi_image(clip, frame, images) for clip, frame, _ in chosen]
    Path(output).mkdir(parents=True, exist_ok=True)
    names = [f"{i:02d}.jpg" for i in range(1, len(chosen) + 1)]
    for name, picture in zip(names, pictures):
        shutil.copyfile(picture, Path(output) / name)
    write_csv(mapping, ["gambar", *KEY_COLUMNS], [(n, *k) for n, k in zip(names, chosen)])
    write_csv(sheet, [*KEY_COLUMNS, "label"], [(*k, "") for k in chosen])
    return len(chosen)


if __name__ == "__main__":
    try:
        print(f"{prepare()} frame siap dilabeli: {SHEET} dan {IMAGE_DIR}")
    except (FileExistsError, FileNotFoundError, ValueError) as e:
        raise SystemExit(str(e))
