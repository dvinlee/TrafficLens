"""Evaluasi dan kalibrasi terhadap anotasi manual (W1-W3 di docs/spesifikasi.md).

Urutan pemakaian:
    python evaluasi.py deteksi     galat hitungan YOLO terhadap hitungan buta
    python evaluasi.py kalibrasi   usulan ambang dari k01 + k04
    (ambang disetujui: ubah "status" di data/klip/kalibrasi.json)
    python evaluasi.py uji         tingkat kepadatan di k02 + k03
    python evaluasi.py konsistensi label ulang (label_rater2) terhadap label_rater1

Tiap perintah menulis hasil/evaluasi/<perintah>.json dan gambar, lalu menyusun
ulang hasil/evaluasi/laporan.md dari hasil yang sudah ada.

Pengaman supaya klip uji tetap sah:
- kalibrasi hanya membaca klip kalibrasi; label klip uji tidak disentuh.
- uji menolak berjalan sebelum ambang disetujui dan hitung_buta.csv lengkap,
  dan menolak parameter yang berbeda dari pengujian sebelumnya.

Kalibrasi memakai skor dari hitungan YOLO, karena hitungan manual k01 dan k04
dibuat dengan mengoreksi angka YOLO (tidak independen).

Skrip ini TIDAK mengubah parameter di src/. YOLO tidak dijalankan: hitungannya
diambil dari kolom yolo_* di hitung_manual.csv.
"""

import argparse
import json
from datetime import date
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # simpan gambar tanpa membuka jendela
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap

from src.calibration import (CALIBRATION_CLIPS, TEST_CLIPS, bootstrap_thresholds,
                             calibrate_thresholds, load_capacities, predict_levels, row_scores)
from src.density import DEFAULT_CAPACITY, DEFAULT_HIGH, DEFAULT_LOW, DEFAULT_WEIGHTS
from src.evaluation import (LEVELS, detection_table, identical_frames, level_metrics,
                            majority_level, read_annotations, read_blind_counts,
                            self_consistency, with_blind_counts)
from src.pipeline import VEHICLE_NAMES

DATA_DIR = Path("data") / "klip"
ANNOTATIONS = DATA_DIR / "hitung_manual.csv"
BLIND_COUNTS = DATA_DIR / "hitung_buta.csv"
CAPACITIES = DATA_DIR / "kapasitas_roi.json"
CALIBRATION = DATA_DIR / "kalibrasi.json"
OUTPUT_DIR = Path("hasil") / "evaluasi"

PROPOSED, APPROVED = "usulan", "disetujui"
# Di atas bagian ini, hitungan manual dianggap tidak terpisah dari YOLO
COPIED_SHARE = 0.9
SOURCE_NAMES = {"yolo": "Hitungan YOLO (sistem utuh)", "manual": "Hitungan buta"}

# Warna gambar: satu warna data, teks dan garis bantu abu-abu
BLUE, INK, MUTED, GRID, AXIS = "#257de0", "#191919", "#666666", "#e7e7e7", "#c2c2c2"
BLUES = LinearSegmentedColormap.from_list("biru", ["#ffffff", BLUE])


# ---------------------------------------------------------------------------
# Berkas
# ---------------------------------------------------------------------------
def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8")) if Path(path).exists() else None


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Perhitungan tiap perintah
# ---------------------------------------------------------------------------
def old_levels(rows, source):
    """Tingkat menurut parameter lama di src/density.py (C sama untuk semua ROI)."""
    same_capacity = {r["clip"]: DEFAULT_CAPACITY for r in rows}
    return predict_levels(row_scores(rows, same_capacity, source), DEFAULT_LOW, DEFAULT_HIGH)


def evaluate_levels(rows, capacities, low, high, source):
    """Metrik gabungan dan per klip untuk satu sumber hitungan."""
    truth = [r["label"] for r in rows]
    predicted = predict_levels(row_scores(rows, capacities, source), low, high)
    result = {"gabungan": level_metrics(truth, predicted)}
    for clip in sorted({r["clip"] for r in rows}):
        pick = [i for i, r in enumerate(rows) if r["clip"] == clip]
        result[clip] = level_metrics([truth[i] for i in pick], [predicted[i] for i in pick])
    return result


def label_counts(rows):
    return {clip: {level: sum(r["clip"] == clip and r["label"] == level for r in rows)
                   for level in LEVELS} for clip in sorted({r["clip"] for r in rows})}


def points(rows, capacities, source):
    """Titik untuk gambar sebaran skor."""
    return [{"clip": r["clip"], "label": r["label"], "score": s}
            for r, s in zip(rows, row_scores(rows, capacities, source))]


def run_calibration(rows, capacities):
    truth = [r["label"] for r in rows]
    scores = row_scores(rows, capacities, "yolo")
    found = calibrate_thresholds(scores, truth)
    low, high = found["low"], found["high"]

    per_clip = {}
    for clip in sorted({r["clip"] for r in rows}):
        pick = [i for i, r in enumerate(rows) if r["clip"] == clip]
        try:
            own = calibrate_thresholds([scores[i] for i in pick], [truth[i] for i in pick])
            per_clip[clip] = {"low": own["low"], "high": own["high"],
                              "macro_f1": own["metrics"]["macro_f1"]}
        except ValueError as e:
            per_clip[clip] = {"error": str(e)}

    majority = majority_level(truth)
    return {
        "clips": CALIBRATION_CLIPS, "capacities": {c: capacities[c] for c in CALIBRATION_CLIPS},
        "low": low, "high": high, "ties": found["ties"],
        "low_range": found["low_range"], "high_range": found["high_range"],
        "labels": label_counts(rows),
        "levels": {"yolo": evaluate_levels(rows, capacities, low, high, "yolo")},
        "bootstrap": bootstrap_thresholds(scores, truth, [r["clip"] for r in rows]),
        "per_clip_thresholds": per_clip,
        "majority": {"level": majority, **level_metrics(truth, [majority] * len(truth))},
        "old": {"yolo": level_metrics(truth, old_levels(rows, "yolo"))},
        "points": points(rows, capacities, "yolo"),
    }


def run_test(rows, calibration_rows, capacities, low, high):
    """rows: klip uji dengan "manual" = hitungan buta."""
    truth = [r["label"] for r in rows]
    guesses = {"kalibrasi": majority_level([r["label"] for r in calibration_rows]),
               "uji": majority_level(truth)}
    return {
        "clips": TEST_CLIPS, "capacities": {c: capacities[c] for c in TEST_CLIPS},
        "low": low, "high": high, "labels": label_counts(rows),
        "levels": {s: evaluate_levels(rows, capacities, low, high, s) for s in ("yolo", "manual")},
        "majority": {k: {"level": v, **level_metrics(truth, [v] * len(truth))}
                     for k, v in guesses.items()},
        "old": {s: level_metrics(truth, old_levels(rows, s)) for s in ("yolo", "manual")},
        "points": points(rows, capacities, "yolo"),
    }


def check_approved(calibration, previous):
    """Ambang yang disetujui, atau ValueError kalau pengujian belum boleh dijalankan."""
    if calibration is None:
        raise ValueError("Belum ada kalibrasi. Jalankan: python evaluasi.py kalibrasi")
    if calibration["status"] != APPROVED:
        raise ValueError(f"Ambang belum disetujui (status '{calibration['status']}' di {CALIBRATION}). "
                         f"Klip uji tidak dibuka")
    low, high = calibration["low"], calibration["high"]
    if previous and (previous["low"], previous["high"]) != (low, high):
        raise ValueError(f"Klip uji sudah pernah dipakai dengan ambang {previous['low']} / "
                         f"{previous['high']}, sekarang {low} / {high}. Hasilnya bukan lagi "
                         f"pengujian yang sah")
    return low, high


# ---------------------------------------------------------------------------
# Gambar
# ---------------------------------------------------------------------------
def style(ax):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(AXIS)
    ax.tick_params(colors=MUTED, length=0)
    ax.set_axisbelow(True)


def save(fig, name):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUTPUT_DIR / name, dpi=150, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def plot_counts(rows):
    """Total kendaraan per frame: hitungan buta vs YOLO, satu panel per klip."""
    clips = sorted({r["clip"] for r in rows})
    top = max(5, max(max(sum(r["manual"].values()), sum(r["yolo"].values())) for r in rows)) + 1
    fig, axes = plt.subplots(1, len(clips), figsize=(3 * len(clips), 3.4), sharex=True, sharey=True)
    for ax, clip in zip(axes, clips):
        style(ax)
        ax.grid(color=GRID, linewidth=0.8)
        ax.plot([0, top], [0, top], color=AXIS, linewidth=1.2)
        seen = {}
        for r in rows:
            if r["clip"] == clip:
                key = (sum(r["manual"].values()), sum(r["yolo"].values()))
                seen[key] = seen.get(key, 0) + 1
        ax.scatter([k[0] for k in seen], [k[1] for k in seen], s=[40 * n for n in seen.values()],
                   color=BLUE, edgecolor="white", linewidth=1)
        ax.set(xlim=(0, top), ylim=(0, top), aspect="equal", xticks=range(0, top, 5),
               yticks=range(0, top, 5))
        ax.set_title(Path(clip).stem, color=INK, fontsize=11, loc="left")
        ax.set_xlabel("Hitungan buta", color=MUTED)
    axes[0].set_ylabel("Hitungan YOLO", color=MUTED)
    fig.suptitle("Total kendaraan per frame. Di bawah garis = YOLO kurang menghitung",
                 color=INK, fontsize=11, x=0.06, ha="left", y=1.03)
    save(fig, "selisih_hitungan.png")


def plot_scores(result, title, name):
    """Skor tiap frame menurut label rater, dengan garis ambang."""
    clips = result["clips"]
    top = max(p["score"] for p in result["points"]) * 1.08
    fig, axes = plt.subplots(len(clips), 1, figsize=(8, 2.5 * len(clips)), sharex=True)
    for ax, clip in zip(axes, clips):
        style(ax)
        ax.grid(axis="x", color=GRID, linewidth=0.8)
        for row, level in enumerate(LEVELS):
            values = sorted(p["score"] for p in result["points"]
                            if p["clip"] == clip and p["label"] == level)
            placed = []
            for v in values:  # geser ke atas/bawah supaya titik berdekatan tidak bertumpuk
                near = sum(abs(v - q) < top * 0.014 for q in placed)
                offset = 0.11 * ((near + 1) // 2) * (1 if near % 2 else -1)
                placed.append(v)
                ax.scatter(v, row + offset, s=42, color=BLUE, edgecolor="white", linewidth=1)
        for value, label in ((result["low"], "rendah | sedang"), (result["high"], "sedang | tinggi")):
            ax.axvline(value, color=INK, linewidth=1.2)
            if ax is axes[0]:
                ax.text(value, 2.62, f"{label}\n{number(value, 3)}", color=INK, fontsize=8.5,
                        ha="right" if value == result["low"] else "left", va="bottom")
        ax.set(yticks=range(3), ylim=(-0.5, 2.55), xlim=(0, top))
        ax.set_yticklabels([f"label {level}" for level in LEVELS], color=MUTED)
        ax.set_title(f"{Path(clip).stem} (C = {result['capacities'][clip]})", color=INK,
                     fontsize=10, loc="right", y=0.0, pad=6)
    axes[-1].set_xlabel("Skor S", color=MUTED)
    fig.suptitle(title, color=INK, fontsize=11, x=0.02, ha="left", y=1.02)
    fig.tight_layout()
    save(fig, name)


def plot_confusions(levels, sources, title, name):
    fig, axes = plt.subplots(1, len(sources), figsize=(4 * len(sources), 3.8), squeeze=False)
    axes = axes[0]
    for ax, source in zip(axes, sources):
        m = levels[source]["gabungan"]["matrix"]
        biggest = max(map(max, m))
        ax.imshow(m, cmap=BLUES, vmin=0, vmax=biggest)
        for i in range(3):
            for j in range(3):
                ax.text(j, i, m[i][j], ha="center", va="center", fontsize=13,
                        color="white" if m[i][j] > 0.6 * biggest else INK)
        ax.set(xticks=range(3), yticks=range(3))
        ax.set_xticklabels(LEVELS, color=MUTED)
        ax.set_yticklabels(LEVELS, color=MUTED)
        ax.set_xticks([0.5, 1.5], minor=True)
        ax.set_yticks([0.5, 1.5], minor=True)
        ax.grid(which="minor", color="white", linewidth=2)
        ax.tick_params(which="both", length=0)
        for spine in ax.spines.values():
            spine.set_color(AXIS)
        ax.set_xlabel("Tingkat dari sistem", color=MUTED)
        ax.set_title(SOURCE_NAMES[source], color=INK, fontsize=10, loc="left")
    axes[0].set_ylabel("Label rater", color=MUTED)
    fig.suptitle(title, color=INK, fontsize=11, x=0.02, ha="left", y=1.0)
    fig.tight_layout()
    save(fig, name)


# ---------------------------------------------------------------------------
# Laporan
# ---------------------------------------------------------------------------
def number(value, digits=2):
    """Angka dengan koma desimal; "-" kalau tidak terdefinisi."""
    return "-" if value is None else f"{value:.{digits}f}".replace(".", ",")


def percent(value):
    return f"{number(100 * value, 1)}%"


def table(header, rows):
    return "\n".join(["| " + " | ".join(header) + " |", "|" + "---|" * len(header),
                      *("| " + " | ".join(map(str, r)) + " |" for r in rows)])


def metric_row(name, m):
    low, high = m["interval"]
    return [name, m["n"], percent(m["accuracy"]), f"{percent(low)} sampai {percent(high)}",
            number(m["macro_f1"])]


METRIC_HEADER = ["Metode", "Frame", "Akurasi", "Selang 95%", "Macro-F1"]


def matrix_table(matrix, corner="Label rater \\ sistem"):
    return table([corner, *LEVELS],
                 [[f"**{level}**", *row] for level, row in zip(LEVELS, matrix)])


def label_table(labels):
    return table(["Klip", *LEVELS], [[Path(c).stem, *v.values()] for c, v in labels.items()])


def copied_note(d):
    """Keterangan seberapa terpisah hitungan manual dari YOLO."""
    share = f"Hitungan manual lama sama persis dengan YOLO di semua kelas pada **{d['identical']} dari {d['n']} frame**."
    if d["identical"] < COPIED_SHARE * d["n"]:
        return share
    return (f"> **Angka di bagian ini tidak bisa dipakai sebagai ukuran akurasi YOLO.** {share}\n"
            "> Hitungan itu dibuat dengan mengoreksi angka YOLO yang terlihat, jadi **tidak independen**.\n"
            "> Galat mendekati 0 menunjukkan kemiripan salinan, bukan ketepatan deteksi.")


def detection_rows(per_clip):
    names = {"car": "mobil", "motorcycle": "motor", "bus": "bus", "truck": "truk", "total": "**total**"}
    rows = []
    for clip, per_class in per_clip.items():
        for c in (*VEHICLE_NAMES, "total"):
            e = per_class[c]
            mape = "-" if e["mape"] is None else f"{number(e['mape'], 1)}%"
            wape = "-" if e["wape"] is None else f"{number(e['wape'], 1)}%"
            rows.append([Path(clip).stem, names[c], e["total_manual"], e["total_yolo"],
                         number(e["mae"]), ("+" if e["bias"] > 0 else "") + number(e["bias"]),
                         mape, f"{e['n_mape']} / {e['n']}", wape])
    return rows


def report_detection(d):
    header = ["Klip", "Kelas", "Acuan", "YOLO", "MAE", "Bias", "MAPE", "Frame MAPE", "WAPE"]
    if d["blind"] is None:
        main = f"**Belum tersedia.** {d['blind_status']}\n"
    else:
        main = f"""{table(header, detection_rows(d["blind"]["table"]))}

- **Acuan** dan **YOLO**: jumlah kendaraan dari semua frame.
- **MAE**: rata-rata selisih mutlak per frame. **Bias** negatif berarti YOLO kurang menghitung.
- **MAPE** hanya memakai frame yang hitungan acuannya lebih dari 0 (kolom Frame MAPE).
  Frame lainnya tetap masuk MAE, bias, dan WAPE.
- **WAPE**: total selisih mutlak dibagi total hitungan acuan.

![Total kendaraan per frame](selisih_hitungan.png)
"""
    old = d["old"]
    totals = [r for r in detection_rows(old["table"]) if r[1] == "**total**"]
    return f"""## 1. Hitungan kendaraan (W1)

Acuan: hitungan buta klip uji (`hitung_buta.csv`), yang dihitung dari gambar tanpa melihat angka YOLO.

{main}
### Catatan: hitungan manual lama

{copied_note(old)}

{table(header, totals)}

Tabel ini disimpan sebagai catatan saja dan tidak dipakai di bagian lain.
"""


def report_calibration(c, status):
    b = c["bootstrap"]
    own = [[Path(clip).stem, number(v["low"], 3), number(v["high"], 3), number(v["macro_f1"])]
           if "error" not in v else [Path(clip).stem, "-", "-", v["error"]]
           for clip, v in c["per_clip_thresholds"].items()]
    levels = c["levels"]
    rows = [metric_row(f"**Ambang {status}**", levels["yolo"]["gabungan"])]
    rows += [metric_row(f"Hanya {Path(clip).stem}", levels["yolo"][clip]) for clip in c["clips"]]
    rows += [metric_row("Parameter lama (C = 10; 0,4/0,7)", c["old"]["yolo"]),
             metric_row(f"Selalu menebak \"{c['majority']['level']}\"", c["majority"])]
    return f"""## 2. Kalibrasi ambang (W3)

Klip kalibrasi: {", ".join(Path(x).stem for x in c["clips"])}. **Status ambang: {status}.**

Skor dihitung dari **hitungan YOLO** (sistem utuh). Rencana awalnya memakai hitungan manual, supaya
ambang tidak menyerap kesalahan deteksi. Hitungan manual k01 dan k04 ternyata tidak independen dari
YOLO, sehingga keuntungan itu tidak ada. Akibatnya, ambang ini berlaku untuk sistem dengan YOLO
yang sama, dan kesalahan hitung YOLO di k01 dan k04 ikut terserap ke dalamnya.

| Ambang | Nilai | Rentang bootstrap 95% |
|---|---|---|
| rendah / sedang | **{number(c["low"], 3)}** | {number(b["low"][0], 3)} sampai {number(b["low"][2], 3)} |
| sedang / tinggi | **{number(c["high"], 3)}** | {number(b["high"][0], 3)} sampai {number(b["high"][2], 3)} |

Pasangan ini memberi macro-F1 tertinggi; {c["ties"]} pasangan bernilai sama. Rentang bootstrap
berasal dari {b["used"]} pengambilan ulang (seed {b["seed"]}) dan cenderung terlalu sempit, karena
frame yang berdekatan mirip satu sama lain.

### Jumlah label

{label_table(c["labels"])}

### Hasil pada klip kalibrasi

Angka ini **bukan ukuran akurasi sistem**: ambangnya dipilih dari data yang sama.

{table(METRIC_HEADER, rows)}

Confusion matrix:

{matrix_table(levels["yolo"]["gabungan"]["matrix"])}

### Ambang kalau tiap klip dikalibrasi sendiri

{table(["Klip", "rendah / sedang", "sedang / tinggi", "Macro-F1"], own)}

Tabel ini hanya pemeriksaan. Kalau kedua klip memberi ambang yang jauh berbeda, satu pasang
ambang tidak cocok untuk keduanya.

![Skor dan label di klip kalibrasi](skor_kalibrasi.png)

![Confusion matrix kalibrasi](confusion_kalibrasi.png)
"""


def report_test(t):
    rows = []
    for s in ("yolo", "manual"):
        rows.append(metric_row(f"**{SOURCE_NAMES[s]}**", t["levels"][s]["gabungan"]))
        rows += [metric_row(f"Hanya {Path(clip).stem}", t["levels"][s][clip]) for clip in t["clips"]]
    for key, m in t["majority"].items():
        rows.append(metric_row(f"Selalu menebak \"{m['level']}\" (terbanyak di klip {key})", m))
    rows += [metric_row(f"Parameter lama, {'YOLO' if s == 'yolo' else 'hitungan buta'}", t["old"][s])
             for s in ("yolo", "manual")]
    return f"""## 3. Tingkat kepadatan pada klip uji (W2)

Klip uji: {", ".join(Path(x).stem for x in t["clips"])}. Ambang {number(t["low"], 3)} dan {number(t["high"], 3)}
ditetapkan sebelum label klip uji dibuka.

{table(METRIC_HEADER, rows)}

Versi hitungan buta memakai kendaraan yang dihitung dari gambar tanpa melihat angka YOLO. Selisihnya
dengan versi YOLO menunjukkan pengaruh kesalahan deteksi. Ambangnya dikalibrasi pada hitungan YOLO,
jadi versi hitungan buta bisa lebih rendah walaupun hitungannya lebih tepat.

### Jumlah label

{label_table(t["labels"])}

### Confusion matrix, hitungan YOLO

{matrix_table(t["levels"]["yolo"]["gabungan"]["matrix"])}

### Confusion matrix, hitungan buta

{matrix_table(t["levels"]["manual"]["gabungan"]["matrix"])}

![Confusion matrix uji](confusion_uji.png)

![Skor dan label di klip uji](skor_uji.png)
"""


def report_consistency(c):
    title = "## 4. Uji konsistensi diri rater\n\n"
    if c is None:
        return title + "Label ulang (`label_rater2`) belum diisi, sehingga konsistensi rater belum diukur.\n"
    low, high = c["interval"]
    kappa = "tidak terdefinisi | -"
    if c["kappa"] is not None:
        k_low, k_high = c["kappa_interval"]
        kappa = f"**{number(c['kappa'])}** | {number(k_low)} sampai {number(k_high)}"
    return title + f"""Rater yang sama melabeli ulang {c["n"]} frame acak (5 per klip, urutan diacak, seed 42). Label pertama
ada di `label_rater1`, label ulang di `label_rater2`.

> **Kedua pelabelan tidak dilakukan dalam kondisi yang sama.** Saat label pertama diisi, kolom
> `yolo_*` terlihat di CSV yang sama. Saat label ulang, kolom itu tidak terlihat: rater hanya
> memakai gambar dan lembar kosong.

| Ukuran | Nilai | Selang 95% |
|---|---|---|
| Label sama | **{c["same"]} dari {c["n"]} ({number(c["percent"], 1)}%)** | {percent(low)} sampai {percent(high)} |
| Cohen's kappa | {kappa} |

{matrix_table(c["matrix"], "Label pertama \\ label ulang")}

Pada {c["n"] - c["same"]} frame yang berbeda, label ulangnya lebih rendah {c["lower"]} kali dan lebih tinggi {c["higher"]} kali.

Cara membacanya:

- Kappa 1 berarti semua label sama, dan 0 berarti kesamaannya setara kebetulan. Kappa di sini tanpa
  bobot, jadi selisih satu tingkat dan dua tingkat dihitung sama. Selangnya perkiraan.
- **Ini bukan akurasi sistem**, dan tidak menunjukkan label mana yang benar.
- Perbedaannya bisa berasal dari penilaian rater yang berubah, dari angka YOLO yang terlihat pada
  label pertama, atau keduanya. Data ini tidak bisa memisahkannya.
- Label acuan sendiri punya ketidakpastian, jadi sebagian ketidakcocokan di bagian 2 dan 3 bisa
  berasal dari label. Besarnya tidak bisa dihitung dari {c["n"]} frame ini.
- Label acuan tetap `label_rater1`. Ambang, C, dan hasil uji di bagian 3 tidak berubah.
"""


LIMITS = """## Keterbatasan

- **Hitungan manual lama tidak independen dari YOLO.** Hitungan itu dibuat dengan mengoreksi angka
  YOLO yang terlihat (pre-annotation, risiko bias penjangkaran). Karena itu k02 dan k03 dihitung
  ulang secara buta, sedangkan k01 dan k04 tidak punya acuan hitungan yang independen.
- **Hitungan buta dibuat oleh orang yang sama**, yang sebelumnya sudah pernah melihat angka YOLO
  untuk frame itu. Hitungannya juga belum diperiksa oleh orang kedua.
- **Label acuan mungkin terpengaruh YOLO**, karena angkanya terlihat di CSV yang sama saat label
  pertama diisi.
- **Hanya satu rater.** Hasil tingkat kepadatan menunjukkan kecocokan dengan penilaian satu orang.
  Kestabilan penilaian orang itu sendiri dilaporkan di bagian 4.
- **Data sedikit.** Frame yang berdekatan juga mirip, sehingga selang 95% cenderung terlalu sempit.
- **Definisi kelas berbeda.** Pedoman memasukkan pickup dan mobil boks ke truk, sedangkan YOLO bisa
  menyebutnya mobil. Ini menambah galat per kelas dan mengubah skor, karena bobot truk 2 dan mobil 1.
- **C ditaksir dari gambar** oleh Claude Code dan dipilih oleh pengguna. C k02 (14) lebih kecil
  daripada beban YOLO tertinggi di klip itu (sekitar 19), sehingga S bisa melebihi 1.
- **Klip bukan rekaman Indonesia.** Hasil hanya berlaku untuk keempat klip ini.
- ROI `kanan` di k04 tidak dilabeli dan tidak ikut dievaluasi.
"""


def write_report():
    """Susun laporan.md dari hasil yang sudah ada."""
    detection = read_json(OUTPUT_DIR / "deteksi.json")
    calibration = read_json(OUTPUT_DIR / "kalibrasi.json")
    test = read_json(OUTPUT_DIR / "uji.json")
    decision = read_json(CALIBRATION)
    weights = ", ".join(f"{k} {number(v)}" for k, v in DEFAULT_WEIGHTS.items())
    parts = [f"""# Laporan Evaluasi TrafficLens

Laporan ini dibuat otomatis oleh `evaluasi.py`. Cara dan keputusannya ada di
[spesifikasi](../../docs/spesifikasi.md). Bobot kelas: {weights}. Parameter di `src/` belum diubah.
"""]
    if detection:
        parts.append(report_detection(detection))
    if calibration:
        parts.append(report_calibration(calibration, decision["status"] if decision else PROPOSED))
    parts.append(report_test(test) if test else
                 "## 3. Tingkat kepadatan pada klip uji (W2)\n\n"
                 "Belum dijalankan. Klip uji baru dibuka setelah ambang disetujui.\n")
    parts.append(report_consistency(read_json(OUTPUT_DIR / "konsistensi.json")))
    parts.append(LIMITS)
    path = OUTPUT_DIR / "laporan.md"
    path.write_text("\n".join(parts), encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Perintah
# ---------------------------------------------------------------------------
def print_totals(per_clip):
    for clip, per_class in per_clip.items():
        e = per_class["total"]
        print(f"  {clip:10} total: MAE {number(e['mae'])}, bias {number(e['bias'])}, "
              f"MAPE {number(e['mape'], 1)}% ({e['n_mape']}/{e['n']} frame)")


def command_detection():
    rows = read_annotations(ANNOTATIONS)
    result = {"blind": None, "blind_status": None,
              "old": {"table": detection_table(rows), "identical": identical_frames(rows),
                      "n": len(rows)}}
    try:
        blind_rows = with_blind_counts([r for r in rows if r["clip"] in TEST_CLIPS],
                                       read_blind_counts(BLIND_COUNTS))
    except (FileNotFoundError, ValueError) as e:
        result["blind_status"] = f"{e}."
        print(f"Hitungan buta belum bisa dipakai: {e}")
    else:
        result["blind"] = {"table": detection_table(blind_rows),
                           "identical": identical_frames(blind_rows), "n": len(blind_rows)}
        plot_counts(blind_rows)
        print("Acuan hitungan buta:")
        print_totals(result["blind"]["table"])
    write_json(OUTPUT_DIR / "deteksi.json", result)
    print(f"Catatan, hitungan manual lama (tidak independen, identik dengan YOLO pada "
          f"{result['old']['identical']} dari {len(rows)} frame):")
    print_totals(result["old"]["table"])


def command_calibration():
    current = read_json(CALIBRATION)
    if current and current["status"] == APPROVED:
        raise ValueError(f"Ambang di {CALIBRATION} sudah disetujui dan tidak ditimpa")
    rows = read_annotations(ANNOTATIONS, clips=CALIBRATION_CLIPS)
    result = run_calibration(rows, load_capacities(CAPACITIES))
    write_json(OUTPUT_DIR / "kalibrasi.json", result)
    write_json(CALIBRATION, {
        "status": PROPOSED, "low": result["low"], "high": result["high"],
        "kriteria": "macro-F1 tertinggi, skor dari hitungan YOLO",
        "klip": CALIBRATION_CLIPS, "dibuat": date.today().isoformat(),
        "kapasitas": CAPACITIES.as_posix(),
    })
    plot_scores(result, "Skor dari hitungan YOLO, klip kalibrasi", "skor_kalibrasi.png")
    plot_confusions(result["levels"], ("yolo",), "Klip kalibrasi (k01 + k04)",
                    "confusion_kalibrasi.png")
    m = result["levels"]["yolo"]["gabungan"]
    print(f"USULAN ambang: {result['low']} / {result['high']} "
          f"(macro-F1 {number(m['macro_f1'])}, akurasi {percent(m['accuracy'])} pada data kalibrasi)")
    print("Berhenti di sini. Ambang perlu disetujui sebelum: python evaluasi.py uji")


def command_test():
    low, high = check_approved(read_json(CALIBRATION), read_json(OUTPUT_DIR / "uji.json"))
    rows = with_blind_counts(read_annotations(ANNOTATIONS, clips=TEST_CLIPS),
                             read_blind_counts(BLIND_COUNTS))
    calibration_rows = read_annotations(ANNOTATIONS, clips=CALIBRATION_CLIPS)
    result = run_test(rows, calibration_rows, load_capacities(CAPACITIES), low, high)
    write_json(OUTPUT_DIR / "uji.json", result)
    plot_scores(result, "Skor dari hitungan YOLO, klip uji", "skor_uji.png")
    plot_confusions(result["levels"], ("yolo", "manual"), "Klip uji (k02 + k03)", "confusion_uji.png")
    for source, name in SOURCE_NAMES.items():
        m = result["levels"][source]["gabungan"]
        print(f"{name}: akurasi {percent(m['accuracy'])}, macro-F1 {number(m['macro_f1'])}")


def command_consistency():
    """Hanya membandingkan kedua kolom label; uji.json tidak disentuh."""
    result = self_consistency(read_annotations(ANNOTATIONS))
    if result is None:
        raise ValueError(f"Kolom label_rater2 di {ANNOTATIONS} masih kosong")
    write_json(OUTPUT_DIR / "konsistensi.json", result)
    print(f"Label sama: {result['same']} dari {result['n']} ({number(result['percent'], 1)}%), "
          f"Cohen's kappa {number(result['kappa'])}")


COMMANDS = {"deteksi": command_detection, "kalibrasi": command_calibration, "uji": command_test,
            "konsistensi": command_consistency}


def main():
    parser = argparse.ArgumentParser(description="Evaluasi dan kalibrasi terhadap anotasi manual.")
    parser.add_argument("perintah", choices=COMMANDS, help="deteksi, kalibrasi, uji, atau konsistensi")
    args = parser.parse_args()
    try:
        COMMANDS[args.perintah]()
    except (FileNotFoundError, ValueError) as e:
        parser.error(str(e))
    print(f"Laporan: {write_report()}")


if __name__ == "__main__":
    main()
