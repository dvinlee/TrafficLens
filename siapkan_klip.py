"""Jalankan YOLO sekali pada klip simpang virtual dan simpan kotaknya (W4).

    python siapkan_klip.py

Klip dan jarak frame diambil dari config/simpang_virtual.json. Hasilnya ditulis ke
data/olahan/<nama klip>.json. Klip yang datanya sudah ada dilewati; pakai --ulang
untuk menggantinya.
"""

import argparse
import json
from pathlib import Path

from src.clip_data import extract_clip, save_clip
from src.detector import detect

CONFIG = Path("config") / "simpang_virtual.json"
CLIP_DIR = Path("data") / "klip"
OUTPUT_DIR = Path("data") / "olahan"


def output_path(clip, folder=OUTPUT_DIR):
    return Path(folder) / f"{Path(clip).stem}.json"


def prepare(clips, every_n, clip_dir=CLIP_DIR, output=OUTPUT_DIR, again=False, detect_fn=detect):
    """Kembalikan daftar klip yang benar-benar diproses."""
    done = []
    for clip in clips:
        target = output_path(clip, output)
        if target.exists() and not again:
            print(f"{clip}: {target} sudah ada, dilewati")
            continue
        data = extract_clip(Path(clip_dir) / clip, every_n, detect_fn=detect_fn)
        save_clip(data, target)
        print(f"{clip}: {len(data['kotak'])} frame -> {target}")
        done.append(clip)
    return done


def main():
    parser = argparse.ArgumentParser(description="Simpan deteksi YOLO untuk simulasi simpang virtual.")
    parser.add_argument("--ulang", action="store_true", help="ganti data yang sudah ada")
    args = parser.parse_args()
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    try:
        prepare([a["klip"] for a in config["lengan"]], config["every_n"], again=args.ulang)
    except (FileNotFoundError, ValueError) as e:
        parser.error(str(e))


if __name__ == "__main__":
    main()
