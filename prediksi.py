"""Evaluasi prediksi kepadatan besok pada DATA SINTETIS (W5).

    python buat_sintetis.py       sekali saja; datanya sudah dikunci di git
    python prediksi.py jalankan   evaluasi, lalu hasil/prediksi/
    python prediksi.py laporan    susun ulang laporan dari hasil.json tanpa evaluasi

Polanya dibuat sendiri, jadi hasilnya menunjukkan bahwa metode berjalan, BUKAN
akurasi di dunia nyata. "jalankan" menolak data, resep, atau pengaturan yang
berbeda dari hasil yang sudah ada.
"""

import argparse
from datetime import datetime, timedelta
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from buat_sintetis import HISTORY, RECIPE
from evaluasi import (BLUE, GRID, INK, MUTED, matrix_table, number, percent, read_json, style, table,
                      write_json)
from src.density import density_level
from src.evaluation import level_metrics, majority_level
from src.forecast import (FIRST_DAY, KINDS, bootstrap_difference, busiest_window, daily_mae, forecast_test,
                          read_scores)
from src.synthetic import fingerprint, generate, to_csv

CONFIG = Path("config") / "prediksi.json"
OUTPUT = Path("hasil") / "prediksi"
NAIVE = ("kemarin", "minggu_lalu")
NAMES = {"kemarin": "Sama seperti kemarin", "minggu_lalu": "Sama seperti minggu lalu",
         "M1": "M1: rata-rata 4 minggu", "M2": "**M2: regresi ridge (utama)**",
         "pola_asli": "Acuan: pola asli diketahui"}
DAY_NAMES = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
DAY_GROUPS = {"Senin": [0], "Selasa-Jumat": [1, 2, 3, 4], "Sabtu": [5], "Minggu": [6]}


# ---------------------------------------------------------------------------
# Perhitungan
# ---------------------------------------------------------------------------
def levels_of(scores, config):
    low, high = config["ambang"]["rendah_sedang"], config["ambang"]["sedang_tinggi"]
    return [density_level(float(s), low, high) for s in np.ravel(scores)]


def peak_errors(truth, predicted, days, rule):
    """Selisih menit jam mulai jendela tersibuk, untuk tiap hari kerja yang dinilai."""
    result = {}
    for part in ("pagi", "sore"):
        real, guess = ([busiest_window(x[i], *rule[part], rule["lama_jam"]) for i in days]
                       for x in (truth, predicted))
        minutes = [abs(a - b) * 60 for a, b in zip(real, guess)]
        result[part] = {"real": real, "predicted": guess, "mean_minutes": float(np.mean(minutes)),
                        "exact": sum(m == 0 for m in minutes), "n": len(minutes)}
    return result


def evaluate(scores, data, recipe, config):
    """Satu evaluasi lengkap. scores = masukan model; data = dari generate() untuk pemeriksaan."""
    test_start = len(scores) - 7 * recipe["minggu_uji"]
    predictions, model = forecast_test(scores, test_start, 7 * config["minggu_validasi"], config["alpha"])
    predictions["pola_asli"] = data["pattern"][test_start:]
    truth, holiday = scores[test_start:], data["holiday"][test_start:]
    weekday = [d % 7 for d in range(test_start, len(scores))]
    errors = {name: daily_mae(truth, p) for name, p in predictions.items()}
    draws = config["bootstrap"]
    comparison = {name: bootstrap_difference(errors["M2"], errors[name], draws["putaran"], draws["seed"])
                  for name in (*NAIVE, "M1")}
    real_levels = levels_of(truth, config)
    usual = majority_level(levels_of(scores[:test_start], config))
    peak_days = [i for i, w in enumerate(weekday) if w < 5 and not holiday[i]]
    return {
        "mae": {n: float(e.mean()) for n, e in errors.items()},
        "daily_mae": {n: e.tolist() for n, e in errors.items()},
        "group_mae": {n: {g: float(np.mean([e[i] for i, w in enumerate(weekday) if w in days]))
                          for g, days in DAY_GROUPS.items()} for n, e in errors.items()},
        "comparison": comparison,
        "better": all(comparison[n]["high"] < 0 for n in NAIVE),
        "levels": {n: level_metrics(real_levels, levels_of(p, config)) for n, p in predictions.items()},
        "majority": {"level": usual, **level_metrics(real_levels, [usual] * len(real_levels))},
        "peaks": {n: peak_errors(truth, p, peak_days, config["jam_padat"]) for n, p in predictions.items()},
        "peak_days": peak_days, "holiday": np.flatnonzero(holiday).tolist(),
        "incident_slots": int(data["incident"][test_start:].sum()),
        "model": {"alpha": model["alpha"], "weights": model["weights"][-3:].tolist(),
                  "validation_mae": {str(a): e for a, e in model["validation_mae"].items()}},
        "truth": truth.tolist(), "predictions": {n: p.tolist() for n, p in predictions.items()},
    }


def brief(result):
    return {k: result[k] for k in ("mae", "comparison", "better")} | {"alpha": result["model"]["alpha"]}


def run_all(recipe, config, history=HISTORY):
    """Hasil utama dari berkas terkunci, lalu resep yang sama dengan seed lain."""
    data = generate(recipe, recipe["seed"])
    if Path(history).read_text(encoding="utf-8") != to_csv(recipe, data):
        raise ValueError(f"{history} tidak sama dengan hasil resep {RECIPE}. Data terkunci tidak boleh diubah")
    scores, start = read_scores(history)
    seeds = []
    for seed in recipe["seed_kepekaan"]:
        other = generate(recipe, seed)
        seeds.append({"seed": seed, **brief(evaluate(other["score"], other, recipe, config))})
    return {"recipe": recipe, "config": config, "fingerprint": fingerprint(history), "start": start,
            "days": len(scores), "main": evaluate(scores, data, recipe, config), "seeds": seeds}


# ---------------------------------------------------------------------------
# Gambar
# ---------------------------------------------------------------------------
def save(fig, name):
    OUTPUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUTPUT / name, dpi=150, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def test_dates(r):
    first = datetime.fromisoformat(r["start"]) + timedelta(days=r["days"] - 7 * r["recipe"]["minggu_uji"])
    return [first + timedelta(days=i) for i in range(7 * r["recipe"]["minggu_uji"])]


def plot_test(r):
    """Skor sebenarnya dan prediksi M2, satu panel per minggu uji."""
    truth, guess = np.array(r["main"]["truth"]), np.array(r["main"]["predictions"]["M2"])
    dates, limits = test_dates(r), r["config"]["ambang"]
    weeks, top = len(truth) // 7, max(truth.max(), guess.max()) * 1.05
    fig, axes = plt.subplots(weeks, 1, figsize=(12, 2.9 * weeks), sharey=True, squeeze=False)
    for w, ax in enumerate(axes[:, 0]):
        style(ax)
        x = np.arange(7 * truth.shape[1]) / truth.shape[1]
        for value in limits.values():
            ax.axhline(value, color=GRID, linewidth=1.2)
        ax.plot(x, truth[7 * w:7 * w + 7].ravel(), color=INK, linewidth=1.3, label="Sebenarnya (data sintetis)")
        ax.plot(x, guess[7 * w:7 * w + 7].ravel(), color=BLUE, linewidth=1.8, label="Prediksi M2")
        ax.set(xlim=(0, 7), ylim=(0, top), xticks=np.arange(7) + 0.5)
        ax.set_xticklabels([f"{DAY_NAMES[d.weekday()]} {d.day}/{d.month}"
                            + ("\n(libur contoh)" if 7 * w + i in r["main"]["holiday"] else "")
                            for i, d in enumerate(dates[7 * w:7 * w + 7])])
        ax.set_ylabel("Skor S", color=MUTED)
    axes[0, 0].legend(loc="upper right", bbox_to_anchor=(1, 1.22), ncols=2, frameon=False, fontsize=9)
    fig.suptitle("DATA SINTETIS: skor dan prediksi untuk hari berikutnya", color=INK, fontsize=11, x=0.06,
                 ha="left", y=0.99 if weeks > 1 else 1.05)
    fig.subplots_adjust(hspace=0.35)
    save(fig, "prediksi_uji.png")


def plot_seeds(r):
    """MAE tiap metode pada seed lain."""
    labels = {n: NAMES[n].replace("*", "") for n in NAMES}
    fig, ax = plt.subplots(figsize=(8, 3.2))
    style(ax)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    for row, name in enumerate(NAMES):
        values = [s["mae"][name] for s in r["seeds"]]
        ax.scatter(values, [row] * len(values), s=36, color=BLUE, alpha=0.5, edgecolor="white")
        ax.plot([np.median(values)] * 2, [row - 0.3, row + 0.3], color=INK, linewidth=2)
    ax.set(yticks=range(len(NAMES)), ylim=(len(NAMES) - 0.5, -0.5))
    ax.set_yticklabels(labels.values(), color=INK)
    ax.set_xlim(left=0)
    ax.set_xlabel("MAE skor S. Garis hitam = median", color=MUTED)
    fig.suptitle(f"DATA SINTETIS: {len(r['seeds'])} seed lain dengan resep yang sama", color=INK, fontsize=11,
                 x=0.06, ha="left", y=1.0)
    save(fig, "seed_lain.png")


# ---------------------------------------------------------------------------
# Laporan
# ---------------------------------------------------------------------------
def signed(value, digits=4):
    return ("+" if value > 0 else "") + number(value, digits)


def clock(hour):
    return f"{int(hour):02d}.{round(hour % 1 * 60):02d}"


def comparison_table(comparison):
    rows = []
    for name, c in comparison.items():
        verdict = "M2 lebih baik" if c["high"] < 0 else "M2 lebih buruk" if c["low"] > 0 else "belum jelas"
        rows.append([NAMES[name], signed(c["difference"]), f"{signed(c['low'])} sampai {signed(c['high'])}", verdict])
    return table(["Dibandingkan dengan", "Selisih MAE (M2 - pembanding)", "Selang 95%", "Arti"], rows)


def seed_table(seeds):
    rows = []
    for name in NAMES:
        values = [s["mae"][name] for s in seeds]
        wins = "-" if name in ("M2", "pola_asli") else f"{sum(s['mae']['M2'] < s['mae'][name] for s in seeds)} dari {len(seeds)}"
        rows.append([NAMES[name], number(np.median(values), 4), f"{number(min(values), 4)} sampai {number(max(values), 4)}", wins])
    return table(["Metode", "Median MAE", "Rentang", "M2 lebih baik"], rows)


def peak_table(m):
    rows = []
    for name in NAMES:
        p = m["peaks"][name]
        rows.append([NAMES[name], *(f"{number(p[k]['mean_minutes'], 0)} menit; tepat {p[k]['exact']} dari {p[k]['n']}"
                                    for k in ("pagi", "sore"))])
    return table(["Metode", "Puncak pagi", "Puncak sore"], rows)


def peak_day_table(r):
    m, dates = r["main"], test_dates(r)
    rows = []
    for j, i in enumerate(m["peak_days"]):
        cells = []
        for part in ("pagi", "sore"):
            p = m["peaks"]["M2"][part]
            cells += [clock(p["real"][j]), clock(p["predicted"][j])]
        rows.append([f"{DAY_NAMES[dates[i].weekday()]} {dates[i].day}/{dates[i].month}", *cells])
    return table(["Hari", "Pagi, sebenarnya", "Pagi, M2", "Sore, sebenarnya", "Sore, M2"], rows)


def daily_table(r):
    m, rows = r["main"], []
    for i, date in enumerate(test_dates(r)):
        note = " (libur contoh)" if i in m["holiday"] else ""
        rows.append([f"{DAY_NAMES[date.weekday()]} {date.day}/{date.month}{note}",
                     *(number(m["daily_mae"][n][i], 3) for n in NAMES)])
    return table(["Hari", *NAMES.values()], rows)


def pattern_table(recipe):
    pattern, rows = recipe["pola"], []
    for kind, name in zip(KINDS, ("Senin sampai Jumat", "Sabtu", "Minggu")):
        peaks = "; ".join(f"{clock(p['jam'])} (+{number(p['tinggi'])})" for p in pattern[kind]["puncak"])
        rows.append([name, number(pattern["malam"]), f"+{number(pattern[kind]['siang'])}", peaks])
    return table(["Hari", "Malam", "Tambahan siang hari", "Tambahan puncak"], rows)


def render(r, reading=None):
    recipe, config, m = r["recipe"], r["config"], r["main"]
    train, limits = r["days"] - 7 * recipe["minggu_uji"], config["ambang"]
    passed = sum(s["better"] for s in r["seeds"])
    groups = [[NAMES[n], number(m["mae"][n], 4), *(number(v, 3) for v in m["group_mae"][n].values())] for n in NAMES]
    level_rows = [[NAMES[n], percent(v["accuracy"]), number(v["macro_f1"])] for n, v in m["levels"].items()]
    level_rows.append([f"Selalu menebak \"{m['majority']['level']}\"", percent(m["majority"]["accuracy"]),
                       number(m["majority"]["macro_f1"])])
    verdict = ("**Kriteria terpenuhi.** MAE M2 lebih rendah dari kedua pembanding naif, dan kedua selangnya tidak memuat 0."
               if m["better"] else
               "**Kriteria tidak terpenuhi.** M2 tidak terbukti lebih baik dari kedua pembanding naif.")
    noise, incident, window = recipe["derau_slot"], recipe["kejadian"], config["jam_padat"]
    return f"""# Laporan Prediksi Kepadatan (W5)

> **DATA SINTETIS.** Semua skor di laporan ini dibuat oleh program. "{recipe["titik"]}" bukan simpang
> sungguhan.
>
> **Batas klaim.** Pola harian dan jam puncaknya adalah ASUMSI yang kita buat sendiri, jadi model yang
> memakai pola itu memang diuntungkan. Hasil ini menunjukkan bahwa metodenya berjalan, **BUKAN akurasi
> di dunia nyata**.

Dibuat oleh `python prediksi.py`. Data dan resepnya dikunci di git sebelum ada kode model, dan masa uji
dievaluasi satu kali. SHA-256 `riwayat.csv`: `{r["fingerprint"]}`.

## Hasil utama

{verdict}

{table(["Metode", "MAE skor S", *DAY_GROUPS], groups)}

{comparison_table(m["comparison"])}

- **MAE**: rata-rata selisih mutlak skor S untuk 48 slot hari berikutnya, pada {len(m["truth"])} hari uji.
- **Selang 95%** berasal dari bootstrap per hari. Dengan hanya {len(m["truth"])} hari, selangnya cenderung
  terlalu sempit.
- **Acuan** adalah galat kalau pola asli, termasuk hari liburnya, diketahui persis. Sisa galatnya berasal
  dari derau dan kejadian acak, jadi kira-kira inilah galat terendah yang bisa diharapkan.
- Perbandingan dengan M1 bukan bagian dari kriteria.
{"" if reading is None else chr(10) + reading}
![Skor dan prediksi di masa uji](prediksi_uji.png)

## Tingkat kepadatan besok

Ambang {number(limits["rendah_sedang"], 1)} / {number(limits["sedang_tinggi"], 1)}, dari kalibrasi klip.
**Ambang ini hanya cocok 41,9% dengan label rater pada klip uji nyata**
([laporan evaluasi](../evaluasi/laporan.md)). Di sini tingkat "sebenarnya" juga dihitung dari skor
sintetis dengan ambang yang sama, jadi angkanya tidak menunjukkan ketepatan tingkat di jalan.

{table(["Metode", "Akurasi", "Macro-F1"], level_rows)}

Confusion matrix M2:

{matrix_table(m["levels"]["M2"]["matrix"]).replace("Label rater", "Sebenarnya").replace("sistem", "prediksi")}

## Jam padat

Jam padat adalah jendela {window["lama_jam"]} jam dengan rata-rata skor tertinggi, dicari antara
{clock(window["pagi"][0])} dan {clock(window["pagi"][1])} untuk pagi serta {clock(window["sore"][0])} dan {clock(window["sore"][1])} untuk sore.
Yang dinilai: {window["hari"]}.

Rata-rata selisih jam mulai:

{peak_table(m)}

Jam mulai menurut data dan M2:

{peak_day_table(r)}

## Galat tiap hari uji

{daily_table(r)}

Pada masa uji ada {len(m["holiday"])} hari libur contoh dan {m["incident_slots"]} slot kejadian tak terduga. Model tidak
diberi tahu tentang keduanya.

## Seed lain

Resep yang sama dijalankan dengan {len(r["seeds"])} seed lain. Seed {recipe["seed"]} tetap hasil utama. Kriteria terpenuhi pada
**{passed} dari {len(r["seeds"])}** seed.

{seed_table(r["seeds"])}

![MAE pada seed lain](seed_lain.png)

Ini menunjukkan apakah hasil utama kebetulan. Semua seed memakai pola ASUMSI yang sama, jadi ini tidak
menguji apakah pola itu benar.

## Data dan metode

**Pola (ASUMSI).** Hanya skalanya yang kira-kira mengikuti skor S klip k01 sampai k04 (rata-rata 0,28 sampai
0,45). Klip hanya 5 sampai 10 menit, jadi tidak memberi informasi tentang pola harian.

{pattern_table(recipe)}

- **Derau harian:** {percent(recipe["derau_hari"])}. **Derau per slot:** {percent(noise["simpangan"])}, korelasi antar-slot {number(noise["korelasi"], 1)}.
- **Kejadian tak terduga:** rata-rata {incident["per_minggu"]} per minggu, skor dikali {number(incident["faktor"], 1)} selama {incident["slot_min"]} sampai {incident["slot_maks"]} slot.
- **Hari libur contoh:** {recipe["libur"]["latih"]} di masa latih dan {recipe["libur"]["uji"]} di masa uji, memakai pola Minggu.
- **Pembagian waktu:** {train // 7} minggu latih dan {recipe["minggu_uji"]} minggu uji, urut waktu.

**Cara memprediksi.** Pada akhir setiap hari, semua metode memprediksi {len(m["truth"][0])} slot hari berikutnya hanya dari
data sampai hari itu.

- **M1:** rata-rata hari dan jam yang sama dari 4 minggu terakhir. Tidak dilatih.
- **M2:** regresi ridge dengan jam x jenis hari, skor kemarin dan minggu lalu pada jam yang sama, dan
  seberapa ramai hari terakhir. Dilatih sekali pada masa latih (mulai hari ke-{FIRST_DAY + 1}), lalu koefisiennya
  tetap selama masa uji. Alpha = {number(m["model"]["alpha"], 2)}, dipilih dari minggu terakhir masa latih.

Koefisien M2 untuk fitur angka, setelah dibakukan: skor kemarin {signed(m["model"]["weights"][0])}, skor minggu lalu
{signed(m["model"]["weights"][1])}, keramaian hari terakhir {signed(m["model"]["weights"][2])}.

## Keterbatasan

- **Pola sama setiap minggu.** Data sungguhan punya tren, musim, cuaca, dan perubahan jalan yang tidak ada di sini.
- **Model tahu jenis hari yang sama dengan pembuat data** (hari kerja, Sabtu, Minggu). Ini keuntungan yang
  belum tentu ada di data sungguhan.
- **"Sama seperti kemarin" lemah karena polanya:** hari kerja dan akhir pekan sengaja dibuat berbeda.
- **Masa uji hanya {len(m["truth"])} hari** dan hanya satu titik.
- **Hari libur tidak dikenali.** Aplikasi sungguhan perlu kalender libur.
"""


# Ditulis setelah hasil masa uji 17 Desember 2026 terlihat. Baca ulang kalau hasil.json berubah.
READING = """### Bacaan

Bagian ini ditulis setelah hasil terlihat.

- **M2 lebih baik dari kedua tebakan naif, seperti yang diharapkan dari data ini.** Polanya berulang
  tiap minggu, sehingga merata-ratakan banyak hari memang mengurangi derau.
- **M2 tidak terbukti lebih baik dari M1.** Selisihnya hanya 0,0013 dan selangnya memuat 0. Rata-rata 4
  minggu yang jauh lebih sederhana hampir sama baiknya, dan akurasi tingkatnya juga sama (90,6%).
- **Keunggulan kecil M2 kemungkinan berasal dari pengelompokan harinya.** M2 menggabungkan Senin sampai
  Jumat, persis seperti pembuat datanya. Pada data sungguhan, hari kerja belum tentu seragam.
- **Masa uji ini lebih mudah dari biasanya.** Kebetulan tidak ada kejadian tak terduga di dalamnya. MAE
  M2 di sini (0,0284) lebih rendah daripada di semua 20 seed lain (median 0,0347), jadi median itu lebih
  mewakili resepnya.
- **Kriteria tidak selalu terpenuhi.** Pada 4 dari 20 seed lain, selang terhadap \"minggu lalu\" memuat 0.
  Pada salah satunya, selang terhadap \"kemarin\" juga memuat 0.
- **Hari libur adalah kegagalan terbesar.** Pada Rabu 9/12, MAE M2 0,096, sekitar 4 kali rata-rata hari
  lain (0,023). Model memprediksi jam sibuk yang tidak terjadi.
- **Alpha terpilih (0,01) berada di ujung bawah pilihan.** Nilai yang lebih kecil mungkin sedikit lebih
  baik, tetapi tidak dicoba karena pilihannya sudah dikunci.
"""


def write_report(result):
    path = OUTPUT / "laporan.md"
    path.write_text(render(result, READING), encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Perintah
# ---------------------------------------------------------------------------
def check_locked(recipe, config, sha, previous):
    """Tolak kalau belum final atau berbeda dari hasil yang sudah ada."""
    for name, data in (("Resep data", recipe), ("Pengaturan prediksi", config)):
        if data["status"] != "final":
            raise ValueError(f"{name} belum final (status '{data['status']}')")
    if previous and (previous["recipe"], previous["config"], previous["fingerprint"]) != (recipe, config, sha):
        raise ValueError("Data, resep, atau pengaturan berbeda dari hasil yang sudah ada. "
                         "Semuanya tidak boleh diubah setelah hasil terlihat")


def command_run():
    recipe, config = read_json(RECIPE), read_json(CONFIG)
    check_locked(recipe, config, fingerprint(HISTORY), read_json(OUTPUT / "hasil.json"))
    result = run_all(recipe, config, HISTORY)
    write_json(OUTPUT / "hasil.json", result)
    plot_test(result)
    plot_seeds(result)
    for name, value in result["main"]["mae"].items():
        print(f"{NAMES[name].replace('*', '')}: MAE {number(value, 4)} (DATA SINTETIS)")
    print(f"Kriteria terpenuhi: {'ya' if result['main']['better'] else 'tidak'}")
    return result


def command_report():
    result = read_json(OUTPUT / "hasil.json")
    if result is None:
        raise FileNotFoundError("Belum ada hasil. Jalankan: python prediksi.py jalankan")
    return result


def main():
    parser = argparse.ArgumentParser(description="Evaluasi prediksi pada DATA SINTETIS (bukan akurasi dunia nyata).")
    parser.add_argument("perintah", choices=["jalankan", "laporan"])
    args = parser.parse_args()
    try:
        result = command_run() if args.perintah == "jalankan" else command_report()
    except (FileNotFoundError, ValueError) as e:
        parser.error(str(e))
    print(f"Laporan: {write_report(result)}")


if __name__ == "__main__":
    main()
