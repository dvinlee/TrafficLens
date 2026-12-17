"""Pembuat DATA SINTETIS skor kepadatan per 30 menit untuk W5.

Ini BUKAN data lalu lintas sungguhan. Pola harian dan jam puncak adalah ASUMSI di
config/data_sintetis.json. Resep dan seed yang sama menghasilkan data yang sama.

Skor = pola hari itu x faktor hari x derau slot x kejadian
    pola hari   : hari kerja, Sabtu, atau Minggu; hari libur memakai pola Minggu
    faktor hari : exp(normal), satu nilai per hari
    derau slot  : exp(AR(1)), berkaitan dengan slot sebelumnya dan menyambung antar-hari
    kejadian    : jumlahnya acak (Poisson), menaikkan skor selama beberapa slot

Kolom pola, libur, dan kejadian di CSV hanya untuk pemeriksaan. Model prediksi
tidak boleh membacanya (lihat src/forecast.py).
"""

import csv
import hashlib
import io
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

COLUMNS = ["waktu", "titik", "sumber", "skor", "pola", "libur", "kejadian"]
DIGITS = 4


def day_type(weekday):
    """Jenis hari dari nomor hari (0 = Senin)."""
    return "kerja" if weekday < 5 else "sabtu" if weekday == 5 else "minggu"


def day_pattern(recipe, kind):
    """Skor harapan tiap slot dalam satu hari, sebelum derau dan kejadian."""
    pattern, shape = recipe["pola"], recipe["pola"]["siang_hari"]
    hours = np.arange(0, 24, recipe["menit_per_slot"] / 60)
    daytime = (1 / (1 + np.exp(-(hours - shape["naik_jam"]) / shape["naik_lebar"]))
               / (1 + np.exp((hours - shape["turun_jam"]) / shape["turun_lebar"])))
    score = pattern["malam"] + pattern[kind]["siang"] * daytime
    for p in pattern[kind]["puncak"]:
        score = score + p["tinggi"] * np.exp(-0.5 * ((hours - p["jam"]) / p["lebar"]) ** 2)
    return score


def generate(recipe, seed):
    """Buat satu deret. Mengembalikan dict:

    start : datetime slot pertama
    score, pattern, incident : array [hari, slot]; holiday : array [hari]
    """
    start = datetime.fromisoformat(recipe["mulai"])
    days, slots = 7 * recipe["minggu"], 24 * 60 // recipe["menit_per_slot"]
    test_start = days - 7 * recipe["minggu_uji"]
    weekday = [(start + timedelta(days=d)).weekday() for d in range(days)]
    rng = np.random.default_rng(seed)

    holiday = np.zeros(days, bool)
    for part, (first, last) in (("latih", (0, test_start)), ("uji", (test_start, days))):
        workdays = [d for d in range(first, last) if weekday[d] < 5]
        holiday[rng.choice(workdays, recipe["libur"][part], replace=False)] = True
    pattern = np.array([day_pattern(recipe, recipe["libur"]["pola"] if holiday[d] else day_type(weekday[d]))
                        for d in range(days)])

    daily = rng.normal(0, recipe["derau_hari"], days)
    size, link = recipe["derau_slot"]["simpangan"], recipe["derau_slot"]["korelasi"]
    shocks = rng.normal(0, size * np.sqrt(1 - link ** 2), days * slots)
    noise = np.zeros(days * slots)
    value = rng.normal(0, size)
    for i, shock in enumerate(shocks):
        value = link * value + shock
        noise[i] = value

    rule = recipe["kejadian"]
    per_hour = 60 / recipe["menit_per_slot"]
    incident = np.zeros(days * slots, bool)
    for _ in range(rng.poisson(rule["per_minggu"] * recipe["minggu"])):
        slot = rng.integers(int(rule["dari_jam"] * per_hour), int(rule["sampai_jam"] * per_hour))
        begin = rng.integers(days) * slots + slot
        incident[begin:begin + rng.integers(rule["slot_min"], rule["slot_maks"] + 1)] = True
    incident = incident.reshape(days, slots)

    score = pattern * np.exp(daily[:, None] + noise.reshape(days, slots))
    score = np.where(incident, score * rule["faktor"], score)
    return {"start": start, "score": score.round(DIGITS), "pattern": pattern.round(DIGITS),
            "holiday": holiday, "incident": incident}


def to_csv(recipe, data):
    """Isi CSV sebagai teks (baris diakhiri LF)."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(COLUMNS)
    for d, row in enumerate(data["score"]):
        for s, score in enumerate(row):
            time = data["start"] + timedelta(days=d, minutes=s * recipe["menit_per_slot"])
            writer.writerow([time.isoformat(sep=" ", timespec="minutes"), recipe["titik"], recipe["sumber"],
                             f"{score:.{DIGITS}f}", f"{data['pattern'][d, s]:.{DIGITS}f}",
                             int(data["holiday"][d]), int(data["incident"][d, s])])
    return out.getvalue()


def fingerprint(path):
    """SHA-256 isi berkas. Akhir baris disamakan, karena git bisa mengubahnya di Windows."""
    return hashlib.sha256(Path(path).read_text(encoding="utf-8").encode("utf-8")).hexdigest()
