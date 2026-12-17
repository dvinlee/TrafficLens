"""Simulasi simpang virtual (W4): lampu adaptif A dan B terhadap lampu tetap.

    python siapkan_klip.py        sekali saja, menjalankan YOLO
    python simulasi.py jalankan   simulasi, lalu hasil/simulasi/
    python simulasi.py laporan    susun ulang laporan dari hasil.json tanpa simulasi

Semua nilai berasal dari config/simpang_virtual.json, yang dikunci sebelum
simulasi pertama. "jalankan" menolak konfigurasi yang berbeda dari hasil yang
sudah ada, supaya parameter tidak disesuaikan setelah hasil terlihat.

Ini SIMULASI, bukan pengendali lampu sungguhan.
"""

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from evaluasi import BLUE, GRID, INK, MUTED, number, percent, read_json, style, table, write_json
from siapkan_klip import CONFIG, OUTPUT_DIR as CLIP_DATA, output_path
from src.arrivals import arrivals_per_second, read_crossing_times
from src.calibration import load_capacities
from src.clip_data import load_clip, roi_counts
from src.roi_file import rois_for_clip
from src.simulation import WEIGHTS, arm_loads, compare_lights, fixed_share

DATA_DIR = Path("data") / "klip"
OUTPUT = Path("hasil") / "simulasi"
LIGHTS = ("A", "B", "best", "reference")


# ---------------------------------------------------------------------------
# Data dan perhitungan
# ---------------------------------------------------------------------------
def load_arms(config):
    """Lengan dengan lajur, T, dan C, serta hitungan per sampel dari data YOLO."""
    times = read_crossing_times(DATA_DIR / "waktu_lintas.csv")
    capacities = load_capacities(DATA_DIR / "kapasitas_roi.json")
    arms, samples = [], []
    for a in config["lengan"]:
        clip = a["klip"]
        data = load_clip(output_path(clip, CLIP_DATA))
        if data["every_n"] != config["every_n"]:
            raise ValueError(f"{clip}: data dibuat dengan every_n {data['every_n']}, "
                             f"konfigurasi {config['every_n']}")
        arms.append({"name": a["nama"], "lanes": times[clip]["lanes"], "T": times[clip]["T"],
                     "capacity": capacities[clip]})
        samples.append({"counts": roi_counts(data, rois_for_clip(clip)[a["roi"]]),
                        "fps": data["fps"], "frames": data["jumlah_frame"]})
    return arms, samples


def build_arrivals(config, arms, samples, f, starts=None):
    starts = starts or [0] * len(arms)
    return np.stack([arrivals_per_second(s["counts"], s["fps"], s["frames"], config["every_n"],
                                         a["T"], f, config["lama_detik"], start)
                     for a, s, start in zip(arms, samples, starts)], axis=1)


def run_case(config, arms, samples, mu, f, starts=None):
    """Satu skenario. Lampu tetap terbaik dicari ulang di setiap skenario."""
    arrivals = build_arrivals(config, arms, samples, f, starts)
    adaptive, fixed = config["adaptif"], config["tetap"]
    result, history = compare_lights(
        arrivals, arms, mu, config["kuning"], config["semua_merah"],
        {"g_min": adaptive["hijau_min"], "g_max": adaptive["hijau_maks"],
         "max_wait": adaptive["batas_tunggu"]},
        list(range(fixed["dari"], fixed["sampai"] + 1, fixed["kelipatan"])), fixed["acuan"])
    result.update(mu=mu, f=f, loads=arm_loads(arrivals, arms, mu))
    return result, history


def brief(result):
    """Bagian hasil yang dipakai di tabel kepekaan."""
    return {"mu": result["mu"], "f": result["f"], "best_green": result["best_green"],
            "max_load": max(result["loads"].values()),
            **{k: {"wait": result[k]["wait"], "remaining": sum(result[k]["remaining"].values())}
               for k in LIGHTS}}


def run_all(config, arms, samples):
    mu, f, extra = config["mu_per_lajur"], config["f"], config["kepekaan"]
    main_result, history = run_case(config, arms, samples, mu, f)

    def sweep(cases):
        return [brief(run_case(config, arms, samples, m, g, s)[0]) for m, g, s in cases]

    rng = np.random.default_rng(extra["seed"])
    starts = [[int(rng.integers(int(s["frames"] / s["fps"]))) for s in samples]
              for _ in range(extra["titik_mulai_acak"])]
    return {
        "config": config,
        "arms": [{**a, "mean_load": float((s["counts"] @ WEIGHTS).mean()),
                  "clip_seconds": s["frames"] / s["fps"]} for a, s in zip(arms, samples)],
        "main": main_result,
        "mu_fixed_f": sweep([(m, f, None) for m in extra["mu_per_lajur"]]),
        "mu_same_load": sweep([(m, round(f * m / mu, 6), None) for m in extra["mu_per_lajur"]]),
        "f": sweep([(mu, g, None) for g in extra["f"]]),
        "starts": [{"start": s, **r} for s, r in zip(starts, sweep([(mu, f, s) for s in starts]))],
    }, history


# ---------------------------------------------------------------------------
# Gambar
# ---------------------------------------------------------------------------
def save(fig, name):
    OUTPUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUTPUT / name, dpi=150, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def plot_search(r):
    """Rata-rata tunggu tiap durasi lampu tetap, dengan garis untuk varian adaptif."""
    m = r["main"]
    greens = [int(g) for g in m["fixed"]]
    waits = [s["wait"] for s in m["fixed"].values()]
    fig, ax = plt.subplots(figsize=(8, 4.2))
    style(ax)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.plot(greens, waits, color=BLUE, linewidth=2, marker="o", markersize=5, markeredgecolor="white")
    top = max(*waits, m["A"]["wait"], m["B"]["wait"]) * 1.1
    levels = sorted((m[v]["wait"], v) for v in "AB")
    gap = levels[1][0] - levels[0][0]
    for i, (wait, v) in enumerate(levels):
        ax.axhline(wait, color=INK, linewidth=1.4, linestyle="-" if v == "A" else (0, (5, 3)))
        shift = max(0, 0.06 * top - gap) / 2 * (1 if i else -1)  # supaya label tidak bertumpuk
        ax.text(123, wait + shift, f"Adaptif {v}: {number(wait, 1)}", color=INK, fontsize=9, va="center")
    best = m["best_green"]
    ax.annotate(f"Tetap terbaik\n{best} detik: {number(m['best']['wait'], 1)}",
                (best, m["best"]["wait"]), xytext=(0, -12), textcoords="offset points",
                color=INK, fontsize=9, ha="center", va="top")
    ax.set(xlim=(5, 122), ylim=(0, top), xticks=range(10, 121, 10))
    ax.set_xlabel("Durasi hijau lampu tetap (detik)", color=MUTED)
    ax.set_ylabel("Rata-rata tunggu (detik/kendaraan)", color=MUTED)
    fig.suptitle("SIMULASI: waktu tunggu lampu tetap (biru) dan adaptif (hitam)", color=INK,
                 fontsize=11, x=0.06, ha="left")
    save(fig, "tunggu_per_durasi.png")


def plot_queues(r, history):
    """Antrean tiap lengan sepanjang simulasi, satu kolom per lampu."""
    m, names = r["main"], [a["name"] for a in r["arms"]]
    titles = {"A": "Adaptif A", "B": "Adaptif B", "best": f"Tetap terbaik ({m['best_green']} detik)",
              "reference": f"Tetap {m['reference_green']} detik"}
    top = max(h.max() for h in history.values()) * 1.05
    fig, axes = plt.subplots(len(names), len(LIGHTS), figsize=(12, 1.7 * len(names)),
                             sharex=True, sharey=True, squeeze=False)
    for j, light in enumerate(LIGHTS):
        minutes = np.arange(len(history[light])) / 60
        for i, name in enumerate(names):
            ax = axes[i][j]
            style(ax)
            ax.grid(axis="y", color=GRID, linewidth=0.8)
            ax.plot(minutes, history[light][:, i], color=BLUE, linewidth=0.9)
            ax.set(ylim=(0, top), xlim=(0, minutes[-1]))
            if i == 0:
                ax.set_title(titles[light], color=INK, fontsize=10, loc="left")
            if j == 0:
                ax.set_ylabel(name, color=INK, rotation=0, labelpad=16, va="center")
    for ax in axes[-1]:
        ax.set_xlabel("Menit", color=MUTED)
    fig.suptitle("SIMULASI: antrean per lengan (kendaraan)", color=INK, fontsize=11, x=0.06, ha="left")
    fig.tight_layout()
    save(fig, "antrean.png")


def plot_starts(r):
    """Rata-rata tunggu untuk titik mulai klip yang berbeda-beda."""
    names = {"A": "Adaptif A", "B": "Adaptif B", "best": "Tetap terbaik",
             "reference": f"Tetap {r['main']['reference_green']} detik"}
    fig, ax = plt.subplots(figsize=(8, 2.8))
    style(ax)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    for row, light in enumerate(LIGHTS):
        values = [s[light]["wait"] for s in r["starts"]]
        ax.scatter(values, [row] * len(values), s=36, color=BLUE, alpha=0.55, edgecolor="white")
        ax.plot([np.median(values)] * 2, [row - 0.3, row + 0.3], color=INK, linewidth=2)
    ax.set(yticks=range(len(LIGHTS)), ylim=(len(LIGHTS) - 0.5, -0.5))
    ax.set_yticklabels([names[x] for x in LIGHTS], color=INK)
    ax.set_xlim(left=0)
    ax.set_xlabel("Rata-rata tunggu (detik/kendaraan). Garis hitam = median", color=MUTED)
    fig.suptitle(f"SIMULASI: {len(r['starts'])} titik mulai klip acak", color=INK, fontsize=11,
                 x=0.06, ha="left", y=1.0)
    save(fig, "titik_mulai.png")


# ---------------------------------------------------------------------------
# Laporan
# ---------------------------------------------------------------------------
def versus(wait, other):
    """Contoh: "12,3% lebih lama" atau "12,3% lebih singkat" dibanding other."""
    change = wait / other - 1
    if abs(change) < 0.0005:
        return "sama"
    return f"{percent(abs(change))} lebih {'lama' if change > 0 else 'singkat'}"


def light_names(m):
    return {"A": "**Adaptif A** (rumus lama, dari skor S)", "B": "**Adaptif B** (antrean / laju keluar)",
            "best": f"**Tetap terbaik** ({m['best_green']} detik)",
            "reference": f"Tetap {m['reference_green']} detik"}


def main_table(m):
    rows = [[name, number(m[k]["wait"], 1),
             versus(m[k]["wait"], m["best"]["wait"]) if k != "best" else "-",
             versus(m[k]["wait"], m["reference"]["wait"]) if k != "reference" else "-",
             number(m[k]["wait_weighted"], 1), number(sum(m[k]["remaining"].values()), 1)]
            for k, name in light_names(m).items()]
    return table(["Lampu", "Rata-rata tunggu (detik/kendaraan)", "Terhadap tetap terbaik",
                  f"Terhadap tetap {m['reference_green']} detik", "Tunggu, berbobot (detik)",
                  "Sisa antrean di akhir"], rows)


def arm_table(m, key):
    arms = list(m["loads"])
    return table(["Lampu", *arms], [[name, *(number(m[k][key][a], 1) for a in arms)]
                                    for k, name in light_names(m).items()])


def phase_table(m):
    return table(["Lampu", "Jumlah fase", "Rata-rata hijau (detik)", "Kapasitas hijau tidak terpakai",
                  "Fase karena batas tunggu"],
                 [[name, m[k]["phases"], number(m[k]["mean_green"], 1), percent(m[k]["unused_green"]),
                   m[k]["reasons"].get("batas_tunggu", 0) if k in "AB" else "-"]
                  for k, name in light_names(m).items()])


def sweep_table(rows, share, reference):
    body = []
    for r in rows:
        flag = " (kelebihan beban)" if r["max_load"] >= share else ""
        body.append([number(r["mu"]), number(r["f"]), f"{number(r['max_load'] / share)}{flag}",
                     *(number(r[k]["wait"], 1) for k in ("A", "B")),
                     f"{number(r['best']['wait'], 1)} ({r['best_green']} detik)",
                     number(r["reference"]["wait"], 1), versus(r["A"]["wait"], r["best"]["wait"]),
                     versus(r["B"]["wait"], r["best"]["wait"])])
    return table(["μ per lajur", "f", f"Beban lengan terpadat / jatah lampu {reference} detik", "A", "B",
                  "Tetap terbaik", f"Tetap {reference} detik", "A terhadap terbaik",
                  "B terhadap terbaik"], body)


def starts_table(rows, reference):
    names = {"A": "Adaptif A", "B": "Adaptif B", "best": "Tetap terbaik (dicari ulang tiap kali)",
             "reference": f"Tetap {reference} detik"}
    body = []
    for k, name in names.items():
        waits = [r[k]["wait"] for r in rows]
        wins = [sum(r[k]["wait"] < r[o]["wait"] for r in rows) for o in ("best", "reference")]
        body.append([name, number(np.median(waits), 1),
                     f"{number(min(waits), 1)} sampai {number(max(waits), 1)}",
                     *(f"{w} dari {len(rows)}" if k in "AB" else "-" for w in wins)])
    return table(["Lampu", "Median tunggu", "Rentang", "Lebih singkat dari tetap terbaik",
                  f"Lebih singkat dari tetap {reference} detik"], body)


# Ditulis setelah hasil 17 Desember 2026 terlihat. Baca ulang kalau hasil.json berubah.
READING = """## Kesimpulan

Perbandingan varian B dengan lampu tetap terbaik bergantung pada beban simpang:

| Beban | Skenario | Adaptif B | Tetap terbaik | Kesimpulan |
|---|---|---|---|---|
| Normal | f = 0,20, μ = 0,5 | 34,0 detik | 34,7 detik | **Setara** (selisih 1,8%) |
| Tinggi | f = 0,25, μ = 0,5 | 42,9 detik | 88,8 detik | **B lebih baik** (51,7% lebih singkat) |
| Rendah | f = 0,15, μ = 0,5 | 30,1 detik | 23,6 detik | **B lebih buruk** (28,0% lebih lama, sekitar 7 detik) |

- **Lampu tetap terbaik dioptimalkan dengan mengetahui kedatangan.** Durasinya dicari ulang di setiap
  baris, pada kedatangan yang sama dengan yang dinilai. Lampu sungguhan tidak bisa mengetahui ini
  lebih dulu. Varian B hanya membaca antrean saat itu.
- **Varian A (rumus lama) tidak disarankan.** Pada ketiga beban di atas, A selalu lebih lama daripada
  lampu tetap terbaik dan varian B.
- **Keputusan:** varian B menjadi rumus hijau utama di aplikasi. Varian B ditetapkan sebelum simulasi
  dijalankan. Varian A tetap tersedia sebagai pembanding.
- Hasil ini **tidak mendukung klaim umum** bahwa lampu adaptif selalu lebih baik. "Normal", "tinggi",
  dan "rendah" hanya berlaku untuk nilai ASUMSI di simulasi ini.

## Bacaan

Bagian ini ditulis setelah hasil terlihat. Angkanya berasal dari tabel di laporan ini.

- **Varian A kalah jelas.** Rumusnya hampir selalu memberi hijau 60 detik (rata-rata 58,0), sehingga
  antrean habis jauh sebelum hijau selesai dan 48,6% kapasitas hijau tidak terpakai. Siklusnya lalu
  lebih dari 90 detik, jadi 55 dari 58 fase dipilih oleh batas tunggu. Akibatnya A bekerja hampir
  seperti lampu tetap 60 detik (86,5 dibanding 87,0 detik).
- **Varian B praktis setara dengan lampu tetap terbaik.** Selisihnya 1,8%, kurang dari 1 detik. Hijau
  rata-ratanya 15,4 detik, jadi B hampir selalu memakai batas bawah 15 detik, sama dengan durasi
  tetap terbaik. Durasi tetap hanya dicari per 5 detik, sehingga pencarian yang lebih halus bisa
  menghapus selisih sekecil ini.
- **Keunggulan B bergantung pada beban.** Saat beban lebih tinggi (f = 0,25 atau μ = 0,40), tunggu B
  51,7% lebih singkat. Pada beban itu k04 sudah tidak muat di jatah hijau lampu 30 detik, karena lampu
  tetap membagi hijau sama rata. Saat beban lebih rendah (f = 0,15 atau μ = 0,60 ke atas), B
  28% sampai 30% lebih lama, karena lampu tetap boleh memakai 10 detik sedangkan B minimal 15 detik.
- **Titik mulai klip hampir tidak berpengaruh.** Urutannya sama di hampir semua percobaan, tetapi
  datanya tetap empat klip yang sama.
"""


def render(r):
    config, m = r["config"], r["main"]
    reference = m["reference_green"]
    share = fixed_share(reference, len(r["arms"]), config["kuning"], config["semua_merah"])
    adaptive, extra = config["adaptif"], config["kepekaan"]
    arms = [[a["name"], a["lanes"], a["capacity"], number(a["T"]), number(a["mean_load"]),
             number(m["loads"][a["name"]], 3), percent(m["loads"][a["name"]] / share)]
            for a in r["arms"]]
    search = [[g, number(s["wait"], 1), number(s["wait_weighted"], 1),
               number(sum(s["remaining"].values()), 1)] for g, s in m["fixed"].items()]
    result = "\n".join(
        f"- **Adaptif {v}:** {number(m[v]['wait'], 1)} detik per kendaraan. Terhadap lampu tetap "
        f"terbaik: {versus(m[v]['wait'], m['best']['wait'])}.\n  Terhadap lampu tetap {reference} "
        f"detik: {versus(m[v]['wait'], m['reference']['wait'])}." for v in "AB")
    lengths = ", ".join(f"{a['name']} {number(a['clip_seconds'] / 60, 1)} menit" for a in r["arms"])
    return f"""# Laporan Simulasi Simpang Virtual (W4)

> **SIMULASI.** Persimpangan ini virtual dan tidak ada lampu sungguhan yang dikendalikan. Keempat
> klip adalah ruas jalan dari rekaman terpisah dan bukan rekaman Indonesia. Hasilnya bergantung pada
> nilai ASUMSI di bawah, **bukan ukuran akurasi**, dan bukan bukti manfaat di jalan.

Dibuat oleh `python simulasi.py`. Semua nilai, termasuk f dan kedua varian adaptif, dikunci di
[simpang_virtual.json](../../config/simpang_virtual.json) pada {config["ditetapkan"]}, sebelum simulasi
pertama dijalankan. Setelah hasilnya diterima, rumus hijau utama di `src/controller.py` diganti dari
varian A ke varian B. Parameter lain di `src/` tidak diubah.

## Hasil utama

{result}
- **Pembanding utama:** lampu tetap terbaik memakai hijau {m["best_green"]} detik, dengan rata-rata
  tunggu {number(m["best"]["wait"], 1)} detik per kendaraan.

{main_table(m)}

![Waktu tunggu per durasi](tunggu_per_durasi.png)

{READING}
## Cara membaca pembandingnya

- **Adaptif membaca antrean simulasi, bukan kepadatan video.** Klip hanya menentukan kedatangan.
  Video tidak bisa bereaksi terhadap lampu virtual, jadi antrean dihitung oleh simulasi, dan skor S
  untuk controller dihitung dari antrean itu. Controller dianggap mengetahui antrean dengan tepat.
  Kesalahan deteksi YOLO hanya memengaruhi kedatangan, bukan keputusan lampu.
- **Lampu tetap terbaik adalah pembanding yang kuat.** Durasinya dioptimalkan pada kedatangan yang
  sama dengan yang dipakai untuk menilai, jadi seolah sudah tahu lalu lintas jam itu. Lampu tetap di
  lapangan tidak punya keuntungan ini.
- Semua lampu menerima kedatangan yang sama persis.
- Lampu tetap memberi hijau yang sama untuk semua lengan. Lampu tetap dengan durasi berbeda per
  lengan tidak diuji, dan mungkin lebih baik daripada yang ada di sini.

## Asumsi

| Hal | Nilai | Status |
|---|---|---|
| Laju keluar μ | {number(config["mu_per_lajur"])} kendaraan berbobot/detik/lajur | ASUMSI |
| Faktor permintaan f | {number(config["f"])} untuk semua lengan | ASUMSI; {config["aturan_f"]} |
| Kuning / semua merah | {config["kuning"]} / {config["semua_merah"]} detik | SEMENTARA |
| Hijau adaptif | {adaptive["hijau_min"]} sampai {adaptive["hijau_maks"]} detik | SEMENTARA |
| Batas tunggu | {adaptive["batas_tunggu"]} detik | SEMENTARA |
| Lama simulasi | {config["lama_detik"] // 60} menit, klip diulang kalau habis, antrean awal kosong | Kebijakan prototipe |
| Kedatangan | λ(t) = N(t) / T x f, N dari YOLO tiap {config["every_n"]} frame | Perkiraan |

- **Varian A:** {adaptive["varian"]["A"]}.
- **Varian B:** {adaptive["varian"]["B"]}.
- Kedua varian memilih lengan dengan cara yang sama: batas tunggu dulu, lalu S tertinggi. Keputusan
  dibuat sekali di awal fase, dan hijau dibulatkan ke detik terdekat.

{table(["Lengan", "Lajur", "C", "T (detik)", "Rata-rata N berbobot", "Beban λ/μ", f"Terhadap jatah lampu {reference} detik"], arms)}

Beban λ/μ dihitung dari kedatangan selama simulasi. Jumlahnya {number(sum(m["loads"].values()))}.
Jatah tiap lengan pada lampu tetap {reference} detik adalah {number(share, 3)}. Lengan yang bebannya di
atas jatah akan terus menumpuk antrean.

## Antrean

Antrean maksimum per lengan (kendaraan):

{arm_table(m, "max_queue")}

Antrean maksimum per lengan, berbobot (satuannya sama dengan C):

{arm_table(m, "max_queue_weighted")}

Kendaraan tersisa di akhir simulasi:

{arm_table(m, "remaining")}

Rata-rata tunggu per lengan (detik/kendaraan):

{arm_table(m, "arm_wait")}

![Antrean per lengan](antrean.png)

## Cara kerja lampu

{phase_table(m)}

"Kapasitas hijau tidak terpakai" adalah bagian kapasitas selama hijau yang lewat tanpa cukup
kendaraan untuk keluar, biasanya karena antreannya sudah habis.

## Semua lampu tetap yang dicoba

{table(["Hijau (detik)", "Rata-rata tunggu (detik/kendaraan)", "Tunggu, berbobot (detik)", "Sisa antrean di akhir"], search)}

## Uji kepekaan (S6)

Angka A, B, dan lampu tetap adalah rata-rata tunggu dalam detik per kendaraan. Lampu tetap terbaik
dicari ulang di setiap baris. Pada baris "kelebihan beban", antrean lengan terpadat terus bertambah
di lampu {reference} detik, sehingga angka lampu itu ikut ditentukan oleh lama simulasi.

### μ berubah, f tetap

{sweep_table(r["mu_fixed_f"], share, reference)}

### μ berubah, f disesuaikan supaya bebannya sama

{sweep_table(r["mu_same_load"], share, reference)}

Pada lampu tetap, waktu tunggu di tabel ini tidak berubah karena kedatangan dan laju keluar naik
dengan perbandingan yang sama. Hal yang sama berlaku untuk varian B. Varian A bisa berubah, karena
rumus hijaunya bergantung pada besar antrean terhadap C.

### f berubah, μ tetap

{sweep_table(r["f"], share, reference)}

### Titik mulai klip acak

Tiap klip dimulai dari detik acak yang berbeda ({len(r["starts"])} kali, seed {extra["seed"]}).

{starts_table(r["starts"], reference)}

![Titik mulai acak](titik_mulai.png)

Ini hanya menunjukkan pengaruh keselarasan antar-klip. Datanya tetap klip yang sama, jadi rentangnya
bukan selang kepercayaan.

## Keterbatasan

- **Klip pendek dan diulang** ({lengths}). Satu jam simulasi bukan satu jam data.
- **Hukum Little dipakai per detik**, padahal berlaku untuk rata-rata. T dianggap tetap, dan hanya
  diukur pada 10 atau 11 kendaraan per klip.
- **YOLO bisa salah menghitung.** Pada klip uji, truk terhitung 23 dari 49
  ([laporan evaluasi](../evaluasi/laporan.md)). Kesalahan ini terbawa ke kedatangan.
- **Model disederhanakan:** antrean berupa bilangan pecahan, tidak ada waktu reaksi saat hijau mulai,
  tidak ada belokan, dan satu lengan adalah satu fase.
- **Antrean simulasi bisa lebih panjang daripada ROI.** Kamera sungguhan tidak akan melihat semuanya.
- **Waktu tunggu kendaraan yang tersisa** hanya terhitung sampai akhir simulasi.
- **Varian B memakai μ yang sama dengan simulasi**, jadi ia tahu laju keluar dengan tepat. Di lapangan
  laju itu harus ditaksir, dan pengaruh taksiran yang meleset belum diuji.
- **Hijau minimum adaptif {adaptive["hijau_min"]} detik**, sedangkan lampu tetap dicoba mulai {config["tetap"]["dari"]} detik. Pada beban
  rendah, batas ini membuat varian B tidak bisa memakai siklus sependek lampu tetap terbaik.

## Saran

- Hijau minimum tetap {adaptive["hijau_min"]} detik dan **tidak diubah berdasarkan hasil ini**, supaya parameter tidak
  disesuaikan dengan data yang sama. Nilai yang lebih pendek layak diuji sebagai eksperimen baru, dengan
  nilai yang ditetapkan lebih dulu dan kedatangan yang berbeda.
- Hijau minimum juga menyangkut keselamatan, misalnya waktu menyeberang pejalan kaki. Simulasi ini tidak
  memodelkannya, jadi pilihan nilainya tidak bisa hanya berdasarkan waktu tunggu.
- Uji varian B dengan μ yang sengaja dibuat meleset dari laju keluar simulasi.
"""


def write_report(result):
    path = OUTPUT / "laporan.md"
    path.write_text(render(result), encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Perintah
# ---------------------------------------------------------------------------
def check_config(config, previous):
    """Tolak konfigurasi yang belum final atau berbeda dari hasil yang sudah ada."""
    if config["status"] != "final":
        raise ValueError(f"Konfigurasi belum final (status '{config['status']}')")
    if previous and previous["config"] != config:
        raise ValueError("Konfigurasi berbeda dari hasil simulasi yang sudah ada. "
                         "Parameter tidak boleh disesuaikan setelah hasil terlihat")


def command_run():
    config = read_json(CONFIG)
    check_config(config, read_json(OUTPUT / "hasil.json"))
    result, history = run_all(config, *load_arms(config))
    write_json(OUTPUT / "hasil.json", result)
    plot_search(result)
    plot_queues(result, history)
    plot_starts(result)
    for k, name in light_names(result["main"]).items():
        print(f"{name.replace('*', '')}: {number(result['main'][k]['wait'], 1)} detik/kendaraan (SIMULASI)")
    return result


def command_report():
    result = read_json(OUTPUT / "hasil.json")
    if result is None:
        raise FileNotFoundError("Belum ada hasil. Jalankan: python simulasi.py jalankan")
    return result


def main():
    parser = argparse.ArgumentParser(description="Simulasi simpang virtual (bukan lampu sungguhan).")
    parser.add_argument("perintah", choices=["jalankan", "laporan"])
    args = parser.parse_args()
    try:
        result = command_run() if args.perintah == "jalankan" else command_report()
    except (FileNotFoundError, ValueError) as e:
        parser.error(str(e))
    print(f"Laporan: {write_report(result)}")


if __name__ == "__main__":
    main()
