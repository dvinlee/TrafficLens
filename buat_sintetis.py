"""Buat DATA SINTETIS untuk prediksi kepadatan (W5). Bukan data sungguhan.

    python buat_sintetis.py

Resepnya config/data_sintetis.json, hasilnya data/sintetis/riwayat.csv. Berkas
yang sudah ada tidak ditimpa, karena datanya dikunci sebelum model dijalankan.
"""

from pathlib import Path

from evaluasi import read_json
from src.synthetic import fingerprint, generate, to_csv

RECIPE = Path("config") / "data_sintetis.json"
HISTORY = Path("data") / "sintetis" / "riwayat.csv"


def create(recipe, path):
    path = Path(path)
    if path.exists():
        raise FileExistsError(f"{path} sudah ada dan tidak ditimpa")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(to_csv(recipe, generate(recipe, recipe["seed"])), encoding="utf-8", newline="\n")
    return path


if __name__ == "__main__":
    try:
        print(f"DATA SINTETIS: {create(read_json(RECIPE), HISTORY)}")
    except FileExistsError as e:
        raise SystemExit(str(e))
    print(f"SHA-256: {fingerprint(HISTORY)}")
