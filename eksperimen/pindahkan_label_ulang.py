"""Pindahkan label ulang ke kolom label_rater2 di hitung_manual.csv.

    python -m eksperimen.pindahkan_label_ulang

Hanya sel label_rater2 pada frame di label_ulang.csv yang diisi. Semua sel lain,
termasuk label_rater1, dibiarkan. Skrip menolak berjalan kalau:
- label_ulang.csv tidak cocok dengan label_ulang_pemetaan.csv (klip, frame, roi,
  dan urutan barisnya harus sama);
- ada label yang kosong atau tidak dikenal, atau frame yang tidak ditemukan;
- label_rater2 sudah berisi label yang berbeda.
"""

import csv
from pathlib import Path

from ambil_frame import DEFAULT_CSV, KEY_COLUMNS
from eksperimen.siapkan_label_ulang import MAPPING, SHEET
from src.evaluation import LEVELS, REPEAT


def read_rows(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        return list(reader), reader.fieldnames


def key(row):
    return tuple(row[c] for c in KEY_COLUMNS)


def transfer(target=DEFAULT_CSV, sheet=SHEET, mapping=MAPPING):
    """Isi label_rater2. Mengembalikan jumlah label yang dipindahkan."""
    labels, _ = read_rows(sheet)
    pictures, _ = read_rows(mapping)
    if [key(r) for r in labels] != [key(r) for r in pictures]:
        raise ValueError(f"Baris di {sheet} tidak cocok dengan {mapping}")
    new = {}
    for r in labels:
        label = r["label"].strip()
        if label not in LEVELS:
            raise ValueError(f"Label {r['klip']} frame {r['frame']} harus salah satu dari {LEVELS}, "
                             f"didapat '{label}'")
        if key(r) in new:
            raise ValueError(f"Baris ganda di {sheet}: {r['klip']} frame {r['frame']}")
        new[key(r)] = label

    rows, columns = read_rows(target)
    missing = set(new) - {key(r) for r in rows}
    if missing:
        raise ValueError(f"Frame tidak ada di {target}: {sorted(missing)}")
    for r in rows:
        if key(r) not in new:
            continue
        if r[REPEAT].strip() not in ("", new[key(r)]):
            raise ValueError(f"{REPEAT} pada {r['klip']} frame {r['frame']} sudah berisi "
                             f"'{r[REPEAT]}' dan tidak ditimpa")
        r[REPEAT] = new[key(r)]
    with open(target, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, columns)
        writer.writeheader()
        writer.writerows(rows)
    return len(new)


if __name__ == "__main__":
    try:
        print(f"{transfer()} label dipindahkan ke kolom {REPEAT} di {Path(DEFAULT_CSV)}")
    except (FileNotFoundError, ValueError) as e:
        raise SystemExit(str(e))
