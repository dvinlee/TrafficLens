"""Analisis EKSPLORASI setelah pengujian. Pasca-uji, bukan klaim akurasi.

    python -m eksperimen.eksplorasi_uji

Menulis hasil/evaluasi/eksplorasi.md. Hasil pengujian yang resmi tetap
hasil/evaluasi/laporan.md. Skrip ini hanya membaca data: C, ambang, anotasi,
uji.json, dan laporan.md tidak diubah, dan YOLO tidak dijalankan.

Tabel dihitung dari data. Kalimat "Bacaan" ditulis orang untuk data 17 Desember
2026, jadi perlu dibaca ulang kalau datanya berubah.
"""

from pathlib import Path
from statistics import median

from evaluasi import (ANNOTATIONS, BLIND_COUNTS, CALIBRATION, CAPACITIES, OUTPUT_DIR, number,
                      percent, read_json, table)
from src.calibration import TEST_CLIPS, calibrate_thresholds, load_capacities, predict_levels, row_scores
from src.density import ROUND_DIGITS, density_score
from src.evaluation import (LEVELS, level_metrics, majority_level, read_annotations,
                            read_blind_counts, with_blind_counts)

OUTPUT = OUTPUT_DIR / "eksplorasi.md"
SOURCES = {"yolo": "YOLO", "manual": "Hitungan buta"}


# ---------------------------------------------------------------------------
# Perhitungan
# ---------------------------------------------------------------------------
def merge_car_truck(rows):
    """Selisih mobil dan truk kalau dihitung terpisah dan kalau digabung.

    separate : total |selisih mobil| + |selisih truk| semua frame
    merged   : total |selisih (mobil + truk)|
    truck_as_car / car_as_truck : selisih berlawanan arah dalam satu frame, yaitu
        jumlah PALING BANYAK kendaraan yang mungkin hanya tertukar kelasnya
    """
    result = {"n": len(rows), "reference": 0, "yolo": 0, "separate": 0, "merged": 0,
              "truck_as_car": 0, "car_as_truck": 0}
    for r in rows:
        car = r["yolo"]["car"] - r["manual"]["car"]
        truck = r["yolo"]["truck"] - r["manual"]["truck"]
        result["reference"] += r["manual"]["car"] + r["manual"]["truck"]
        result["yolo"] += r["yolo"]["car"] + r["yolo"]["truck"]
        result["separate"] += abs(car) + abs(truck)
        result["merged"] += abs(car + truck)
        result["truck_as_car"] += max(0, min(car, -truck))
        result["car_as_truck"] += max(0, min(-car, truck))
    return result


def best_capacity(rows, source, low, high):
    """Nilai C yang membuat tingkat paling cocok dengan label, ambang tetap.

    Kriteria sama dengan kalibrasi ambang: macro-F1 tertinggi, lalu akurasi.
    Tingkat hanya berubah saat C melewati beban/low atau beban/high, jadi cukup
    satu C diperiksa di tiap selang. Mengembalikan daftar selang terbaik
    (intervals; batas atas None = tidak terbatas) dan metriknya.
    """
    truth = [r["label"] for r in rows]
    loads = [density_score(r[source], capacity=1) for r in rows]
    edges = sorted({round(x / t, ROUND_DIGITS) for x in loads if x > 0 for t in (low, high)})
    if not edges:
        raise ValueError("Semua frame kosong, C tidak bisa dicari")
    spans = [(0.0, edges[0]), *zip(edges, edges[1:]), (edges[-1], None)]
    tried = []
    for start, end in spans:
        capacity = (start + end) / 2 if end else start * 2
        m = level_metrics(truth, predict_levels([x / capacity for x in loads], low, high))
        tried.append(((round(m["macro_f1"], 9), round(m["accuracy"], 9)), start, end, m))
    top = max(t[0] for t in tried)
    intervals = []
    for key, start, end, m in tried:
        if key != top:
            continue
        if intervals and intervals[-1][1] == start:
            intervals[-1][1] = end
        else:
            intervals.append([start, end])
    return {"intervals": intervals, "metrics": next(t[3] for t in tried if t[0] == top)}


def middle(interval):
    start, end = interval
    return start if end is None else (start + end) / 2


def split_by_time(rows):
    """Separuh pertama dan kedua menurut nomor frame. Ganjil: lebihnya ke yang pertama."""
    ordered = sorted(rows, key=lambda r: r["frame"])
    cut = (len(ordered) + 1) // 2
    return ordered[:cut], ordered[cut:]


def per_camera(rows, capacities, source, low, high):
    """Kalibrasi pada separuh pertama satu klip, nilai pada separuh kedua.

    methods: {nama: {low, high, first, second}}. "ambang" = dua ambang dicari
    bebas, atau None kalau ada tingkat yang tidak muncul di separuh pertama.
    "skala" = ambang tetap dikali satu faktor, jadi rasionya tidak berubah.
    """
    first, second = split_by_time(rows)
    scores = [row_scores(half, capacities, source) for half in (first, second)]
    truths = [[r["label"] for r in half] for half in (first, second)]

    def judge(a, b):
        return {"low": a, "high": b, "first": level_metrics(truths[0], predict_levels(scores[0], a, b)),
                "second": level_metrics(truths[1], predict_levels(scores[1], a, b))}

    result = {"n": [len(first), len(second)],
              "labels": [{level: t.count(level) for level in LEVELS} for t in truths],
              "methods": {"tetap": judge(low, high), "ambang": None}, "reason": None}
    try:
        found = calibrate_thresholds(scores[0], truths[0])
        result["methods"]["ambang"] = judge(found["low"], found["high"])
    except ValueError as e:
        result["reason"] = str(e)
    fitted = best_capacity(first, source, low, high)
    factor = middle(fitted["intervals"][0]) / capacities[rows[0]["clip"]]
    result["methods"]["skala"] = judge(low * factor, high * factor)
    guess = majority_level(truths[0])
    result["majority"] = {"level": guess, "first": level_metrics(truths[0], [guess] * len(first)),
                          "second": level_metrics(truths[1], [guess] * len(second))}
    return result


def score_order(rows, capacities, source):
    """Median S per label dan seberapa sering label lebih tinggi punya S lebih tinggi.

    pairs   : pasangan frame dengan label berbeda
    ordered : pasangan yang urutan S-nya sesuai label (S sama dihitung setengah)
    """
    scores = [round(s, ROUND_DIGITS) for s in row_scores(rows, capacities, source)]
    groups = [[s for s, r in zip(scores, rows) if r["label"] == level] for level in LEVELS]
    pairs = ordered = 0
    for i in range(3):
        for j in range(i + 1, 3):
            for a in groups[i]:
                for b in groups[j]:
                    pairs += 1
                    ordered += 1 if b > a else 0.5 if b == a else 0
    medians = [median(g) if g else None for g in groups]
    known = [m for m in medians if m is not None]
    return {"n": [len(g) for g in groups], "median": medians,
            "range": [(min(g), max(g)) if g else None for g in groups],
            "rising": all(a < b for a, b in zip(known, known[1:])),
            "pairs": pairs, "ordered": ordered}


# ---------------------------------------------------------------------------
# Laporan
# ---------------------------------------------------------------------------
def stem(clip):
    return Path(clip).stem


def interval_text(interval):
    start, end = interval
    return f"di atas {number(start, 1)}" if end is None else f"{number(start, 1)} sampai {number(end, 1)}"


def agreement(m):
    correct = sum(m["matrix"][i][i] for i in range(3))
    return f"{correct}/{m['n']} ({percent(m['accuracy'])})"


def merge_section(by_clip):
    body = []
    for name, d in by_clip.items():
        gone = d["separate"] - d["merged"]
        body.append([name, d["separate"], d["merged"], f"**{gone}** ({percent(gone / d['separate'])})",
                     number(d["separate"] / d["n"]), number(d["merged"] / d["n"]),
                     d["reference"], d["yolo"]])
    swaps = [[name, d["truck_as_car"], d["car_as_truck"]] for name, d in by_clip.items()]
    return (table(["Klip", "Selisih terpisah", "Selisih digabung", "Hilang", "Per frame, terpisah",
                   "Per frame, digabung", "Acuan mobil+truk", "YOLO mobil+truk"], body),
            table(["Klip", "Truk terhitung mobil (paling banyak)",
                   "Mobil terhitung truk (paling banyak)"], swaps))


def capacity_section(rows_by_clip, capacities, low, high):
    body = []
    for clip, rows in rows_by_clip.items():
        truth = [r["label"] for r in rows]
        for source, name in SOURCES.items():
            now = level_metrics(truth, predict_levels(row_scores(rows, capacities, source), low, high))
            fit = best_capacity(rows, source, low, high)
            spans = fit["intervals"]
            body.append([stem(clip), name, capacities[clip], " atau ".join(map(interval_text, spans)),
                         " atau ".join(number(middle(s) / capacities[clip], 1) + "x" for s in spans),
                         f"{agreement(now)}; {number(now['macro_f1'])}",
                         f"{agreement(fit['metrics'])}; {number(fit['metrics']['macro_f1'])}"])
    return table(["Klip", "Hitungan", "C opsi B", "C paling cocok", "Dibanding opsi B",
                  "Opsi B: cocok; macro-F1", "C paling cocok: cocok; macro-F1"], body)


def camera_section(results):
    labels, body, notes = [], [], []
    names = {"tetap": "Ambang final", "ambang": "Dua ambang dikalibrasi",
             "skala": "Ambang final, digeser satu skala"}
    for (clip, source), r in results.items():
        if source == "yolo":  # label per separuh sama untuk kedua hitungan
            for half, n, counts in zip(("pertama", "kedua"), r["n"], r["labels"]):
                labels.append([stem(clip), half, n, *counts.values()])
        for key, name in names.items():
            m = r["methods"][key]
            if m is None:
                body.append([stem(clip), SOURCES[source], name, "tidak bisa", "-", "-", "-"])
                notes.append(f"- {stem(clip)}, {SOURCES[source]}: {r['reason']}.")
                continue
            body.append([stem(clip), SOURCES[source], name, f"{number(m['low'], 3)} / {number(m['high'], 3)}",
                         agreement(m["first"]), agreement(m["second"]),
                         number(m["second"]["macro_f1"])])
        if source == "manual":
            g = r["majority"]
            body.append([stem(clip), "-", f"Selalu menebak \"{g['level']}\"", "-", agreement(g["first"]),
                         agreement(g["second"]), number(g["second"]["macro_f1"])])
    return (table(["Klip", "Separuh", "Frame", *LEVELS], labels),
            table(["Klip", "Hitungan", "Cara", "Ambang", "Separuh pertama (dipakai kalibrasi)",
                   "Separuh kedua (dinilai)", "Macro-F1 separuh kedua"], body), "\n".join(notes))


def order_section(results):
    body, spans = [], []
    for (clip, source), r in results.items():
        cells = [f"{number(m)} (n={n})" if n else "-" for m, n in zip(r["median"], r["n"])]
        body.append([stem(clip), SOURCES[source], *cells, "ya" if r["rising"] else "**tidak**",
                     f"{number(r['ordered'], 1)} dari {r['pairs']} ({percent(r['ordered'] / r['pairs'])})"])
        spans.append([stem(clip), SOURCES[source],
                      *(f"{number(x[0])} sampai {number(x[1])}" if x else "-" for x in r["range"])])
    return (table(["Klip", "Hitungan", *(f"Median {x}" for x in LEVELS), "Median naik",
                   "Pasangan frame berurutan benar"], body),
            table(["Klip", "Hitungan", *LEVELS], spans))


def analyse():
    """Semua hasil dalam satu dict, hanya dari berkas yang sudah ada."""
    decision, capacities = read_json(CALIBRATION), load_capacities(CAPACITIES)
    everything = read_annotations(ANNOTATIONS)
    test = with_blind_counts([r for r in everything if r["clip"] in TEST_CLIPS],
                             read_blind_counts(BLIND_COUNTS))
    by_clip = {c: [r for r in test if r["clip"] == c] for c in TEST_CLIPS}
    low, high = decision["low"], decision["high"]
    order = {}
    for clip in sorted({r["clip"] for r in everything}):
        order[clip, "yolo"] = score_order([r for r in everything if r["clip"] == clip], capacities, "yolo")
        if clip in by_clip:
            order[clip, "manual"] = score_order(by_clip[clip], capacities, "manual")
    return {"low": low, "high": high, "capacities": capacities, "by_clip": by_clip,
            "merge": {**{stem(c): merge_car_truck(r) for c, r in by_clip.items()},
                      "**gabungan**": merge_car_truck(test)},
            "camera": {(c, s): per_camera(r, capacities, s, low, high)
                       for c, r in by_clip.items() for s in SOURCES},
            "order": order}


def render(a):
    merge, swaps = merge_section(a["merge"])
    labels, camera, notes = camera_section(a["camera"])
    order, spans = order_section(a["order"])
    low, high = number(a["low"]), number(a["high"])
    total = a["merge"]["**gabungan**"]
    gone = total["separate"] - total["merged"]
    return f"""# Eksplorasi Pasca-uji TrafficLens

> **PASCA-UJI, BUKAN KLAIM AKURASI.** Semua analisis di sini dibuat setelah hasil uji k02 dan k03
> terlihat, dan memakai frame yang sama. Angkanya hanya untuk mencari dugaan penyebab. Hasil yang
> dilaporkan tetap yang ada di [laporan.md](laporan.md). C, ambang, parameter di `src/`, dan data
> tidak diubah.

Berkas ini dibuat oleh `python -m eksperimen.eksplorasi_uji`. "Cocok" berarti tingkat dari sistem
sama dengan label rater. "Hitungan buta" adalah `hitung_buta.csv`. Ambang final: {low} / {high}.

## Ringkasan

1. Menggabungkan mobil dan truk menghilangkan {gone} dari {total["separate"]} selisih ({percent(gone / total["separate"])}). Sisanya tetap ada.
2. C yang paling cocok dengan label lebih besar daripada C opsi B di kedua klip uji.
3. Kalibrasi per kamera tampak membantu di k02. Di k03 belum terlihat manfaat yang jelas.
4. Median S naik seiring label di semua klip, tetapi label tinggi hanya punya 1 sampai 2 frame di
   k01, k02, dan k03.

**Yang perlu diwaspadai:** skor dari YOLO mengurutkan label lebih rapi daripada skor dari hitungan
buta, di k02 maupun k03. Salah satu kemungkinannya, label ikut terpengaruh angka YOLO yang terlihat
saat label diisi. Kemungkinan lain, hitungan buta sendiri mengandung kesalahan. Data ini tidak bisa
membedakan keduanya, jadi hasil bagus pada baris YOLO di bawah mungkin terlalu optimistis.

## 1. Mobil dan truk digabung

Selisih = jumlah |YOLO - hitungan buta| dari semua frame. "Terpisah" menjumlahkan selisih mobil dan
selisih truk. "Digabung" memakai total mobil+truk ("kendaraan roda empat") per frame. Bus dan motor
tidak ikut.

{merge}

Selisih yang hilang berasal dari frame yang mobil dan truknya meleset ke arah berlawanan. Satu
kendaraan yang tertukar kelas menghasilkan dua selisih, yaitu satu di mobil dan satu di truk.

{swaps}

**Bacaan.** Pertukaran kelas bisa menjelaskan kurang dari separuh selisih mobil dan truk. Arahnya
lebih sering truk yang terhitung sebagai mobil, sesuai dengan dugaan soal pickup dan mobil boks.
Selisih yang tersisa tidak bisa dijelaskan oleh mobil dan truk yang tertukar: di k02 YOLO kurang
menghitung, sedangkan di k03 berlebih.
Total gabungan kedua klip terlihat dekat karena keduanya saling menutupi.

Angka ini batas atas. Data hanya berisi jumlah per frame, jadi satu mobil berlebih dan satu truk
kurang belum tentu kendaraan yang sama.

## 2. C yang paling cocok dengan label

Ambang tetap {low} / {high}, hanya C yang dicari. Kriterianya sama dengan kalibrasi: macro-F1
tertinggi, lalu akurasi. Semua C di dalam rentang memberi hasil yang sama. Perbandingan dengan opsi
B memakai tengah rentang.

{capacity_section(a["by_clip"], a["capacities"], a["low"], a["high"])}

**Bacaan.** Dengan C opsi B, skor k02 dan k03 terlalu besar untuk ambang yang dipakai. Ini cocok
dengan arah kesalahan di laporan, yaitu tingkat yang terlalu tinggi.

Ini tidak berarti C opsi B salah sebagai taksiran kapasitas. Tingkat hanya bergantung pada hasil
kali C dan ambang, jadi C yang 2 kali lebih besar sama artinya dengan ambang yang 2 kali lebih
tinggi. Data tidak bisa menunjukkan mana yang keliru. C ini juga dipilih dan dinilai pada frame
yang sama, sehingga kolom terakhir pasti terlihat bagus. **Nilai ini bukan usulan pengganti C.**

## 3. Simulasi kalibrasi per kamera

> **Jumlah frame sangat kecil:** 10 sampai 11 frame per separuh. Satu frame mengubah hasil sekitar 9
> sampai 10 poin persen. Jangan menarik kesimpulan dari angka ini.

Frame tiap klip diurutkan menurut waktu. Separuh pertama dipakai untuk kalibrasi, separuh kedua
untuk penilaian. C tetap opsi B.

{labels}

Dua cara dicoba:

- **Dua ambang dikalibrasi:** kedua ambang dicari bebas, seperti kalibrasi di laporan.
- **Digeser satu skala:** ambang final dikali satu faktor, dengan rasio tetap. Cara ini ditetapkan
  sebagai cadangan kalau ada tingkat yang tidak muncul di separuh pertama.

{camera}

Keterangan "tidak bisa":

{notes}

**Bacaan.**

- **k02:** ambang dari separuh pertama jauh lebih cocok daripada ambang final. Separuh keduanya tidak
  punya label tinggi, jadi ambang sedang/tinggi hanya teruji dari satu sisi. Ambang tinggi itu juga
  ditentukan oleh satu frame saja.
- **k03:** separuh pertama tidak punya label tinggi, sehingga kalibrasi dua ambang gagal. Dengan satu
  skala, hasilnya hanya berbeda 1 frame dari ambang final pada hitungan YOLO dan sama pada hitungan
  buta. Selalu menebak "sedang" masih cocok pada lebih banyak frame.
- Kedua separuh berasal dari video yang sama dan waktunya berdekatan. Hasilnya tidak menunjukkan
  apakah ambang itu bertahan di waktu, cuaca, atau arus yang berbeda.
- Versi hitungan buta ditambahkan setelah tabel YOLO terlihat, untuk memeriksa kemungkinan pengaruh
  YOLO pada label.

## 4. Apakah S naik seiring label

S memakai C opsi B. Di dalam satu klip, besar C tidak mengubah urutan. k01 dan k04 hanya memakai
hitungan YOLO karena tidak punya hitungan buta.

{order}

Kolom terakhir membandingkan semua pasangan frame yang labelnya berbeda di klip itu: seberapa sering
frame dengan label lebih tinggi juga punya S lebih tinggi. Urutan acak memberi sekitar 50%.

Rentang S per label (terkecil sampai terbesar):

{spans}

**Bacaan.** Urutan rendah < sedang < tinggi pada median terjaga di semua klip, tetapi rentang
antar-label masih tumpang tindih di sebagian besar klip. Letaknya juga berbeda: median "sedang"
untuk skor YOLO berkisar dari 0,25 di k04 sampai 0,70 di k02. Median "rendah" di k03 (0,26) bahkan
setara dengan median "sedang" di k04 (0,25).

Jadi, S tampak berguna untuk membandingkan kepadatan di dalam satu kamera. Masalah utamanya
kemungkinan skala antarkamera. Dugaan ini perlu diuji pada klip baru yang belum pernah dipakai.
"""


if __name__ == "__main__":
    OUTPUT.write_text(render(analyse()), encoding="utf-8")
    print(f"Tersimpan: {OUTPUT} (pasca-uji, bukan klaim akurasi)")
