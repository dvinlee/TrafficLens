"""Simulasi antrean satu persimpangan VIRTUAL, langkah 1 detik.

Ini SIMULASI, bukan pengendali lampu sungguhan. Antrean berupa bilangan pecahan
(model fluida). Pada satu waktu hanya satu lengan yang hijau.

Tiap detik: antrean = antrean + kedatangan - keluar. Keluar hanya saat hijau,
paling banyak mu_per_lajur * lajur kendaraan BERBOBOT per detik, dan dibagi ke
semua kelas sebanding dengan isi antrean.

Controller adaptif membaca antrean simulasi ini, bukan kepadatan di video.
"""

import numpy as np

from src.controller import discharge_rate, next_phase, update_waits, whole_seconds
from src.density import DEFAULT_WEIGHTS, density_score
from src.pipeline import VEHICLE_NAMES

WEIGHTS = np.array([DEFAULT_WEIGHTS[name] for name in VEHICLE_NAMES])


# ---------------------------------------------------------------------------
# Lampu. Tiap lampu: fungsi (nomor_fase, antrean, waits) -> (nama lengan, hijau, alasan)
# ---------------------------------------------------------------------------
def fixed_light(arms, green):
    """Lampu tetap: semua lengan bergilir dengan hijau yang sama."""
    names = [a["name"] for a in arms]
    return lambda phase, queue, waits: (names[phase % len(names)], green, "tetap")


def adaptive_light(arms, variant, mu_per_lane, g_min, g_max, max_wait):
    """Lampu adaptif. Pemilihan lengan sama untuk kedua varian: next_phase().

    "A": rumus lama, dari S = antrean berbobot / C.
    "B": rumus utama, antrean berbobot / (mu * lajur).
    """
    if variant not in ("A", "B"):
        raise ValueError(f"Varian harus 'A' atau 'B', didapat '{variant}'")
    rates = {a["name"]: discharge_rate(a["lanes"], mu_per_lane) for a in arms}

    def decide(phase, queue, waits):
        counts = {a["name"]: dict(zip(VEHICLE_NAMES, queue[i])) for i, a in enumerate(arms)}
        scores = {a["name"]: density_score(counts[a["name"]], capacity=a["capacity"]) for a in arms}
        queue_data = {}
        if variant == "B":
            queue_data = {"loads": {n: density_score(c, capacity=1) for n, c in counts.items()},
                          "discharge_rates": rates}
        decision = next_phase(scores, waits, g_min=g_min, g_max=g_max, max_wait=max_wait, **queue_data)
        return decision["arm"], whole_seconds(decision["green"]), decision["reason"]

    return decide


# ---------------------------------------------------------------------------
# Simulasi
# ---------------------------------------------------------------------------
def run_queue(arrivals, arms, light, mu_per_lane, yellow, all_red):
    """Jalankan satu lampu detik demi detik.

    arrivals : array [detik, lengan, kelas], kendaraan (tidak berbobot) per detik
    arms     : list {"name", "lanes", "capacity"}, urutannya sama dengan arrivals
    Mengembalikan (riwayat antrean [detik, lengan, kelas] di akhir tiap detik,
    daftar fase (nama lengan, hijau, alasan), bagian hijau yang tidak terpakai).
    """
    arrivals = np.asarray(arrivals, float)
    if arrivals.ndim != 3 or arrivals.shape[1:] != (len(arms), len(VEHICLE_NAMES)):
        raise ValueError(f"Bentuk arrivals harus [detik, {len(arms)}, {len(VEHICLE_NAMES)}], "
                         f"didapat {arrivals.shape}")
    names = [a["name"] for a in arms]
    capacity = [mu_per_lane * a["lanes"] for a in arms]
    queue = np.zeros(arrivals.shape[1:])
    history = np.zeros((*arrivals.shape[:2], len(VEHICLE_NAMES)))
    waits = {name: 0 for name in names}
    phases, used, offered = [], 0.0, 0.0
    left = 0  # sisa detik fase ini, termasuk kuning dan semua merah
    for t in range(len(arrivals)):
        if left == 0:
            if phases:
                waits = update_waits(waits, phases[-1][0], phases[-1][1] + yellow + all_red)
            name, green, reason = light(len(phases), queue, waits)
            if green < 1:
                raise ValueError(f"Hijau minimal 1 detik, didapat {green}")
            phases.append((name, green, reason))
            active, left = names.index(name), green + yellow + all_red
        queue = queue + arrivals[t]
        if left > yellow + all_red:  # masih hijau
            load = float(queue[active] @ WEIGHTS)
            out = min(load, capacity[active])
            if load > 0:
                queue[active] *= 1 - out / load
            used += out
            offered += capacity[active]
        history[t] = queue
        left -= 1
    return history, phases, 1 - used / offered


def simulate(arrivals, arms, light, mu_per_lane, yellow, all_red):
    """run_queue() yang diringkas.

    Mengembalikan (ringkasan, riwayat antrean [detik, lengan] dalam kendaraan).
    """
    history, phases, unused = run_queue(arrivals, arms, light, mu_per_lane, yellow, all_red)
    names = [a["name"] for a in arms]
    return summarize(np.asarray(arrivals, float), history, names, phases, unused), history.sum(axis=2)


def summarize(arrivals, history, names, phases, unused_green):
    """Ringkasan dalam kendaraan nyata dan (akhiran _weighted) kendaraan berbobot.

    wait : jumlah antrean tiap detik / jumlah kedatangan. Waktu tunggu kendaraan
           yang masih antre saat simulasi berakhir hanya terhitung sampai saat itu.
    unused_green : bagian kapasitas hijau yang tidak terpakai karena antrean habis.
    """
    result = {}
    for suffix, weights in (("", np.ones(len(VEHICLE_NAMES))), ("_weighted", WEIGHTS)):
        queue, came = history @ weights, (arrivals @ weights).sum(axis=0)
        result["wait" + suffix] = float(queue.sum() / came.sum()) if came.sum() else 0.0
        result["arm_wait" + suffix] = {n: float(queue[:, i].sum() / came[i]) if came[i] else 0.0
                                       for i, n in enumerate(names)}
        result["max_queue" + suffix] = dict(zip(names, queue.max(axis=0).tolist()))
        result["remaining" + suffix] = dict(zip(names, queue[-1].tolist()))
        result["arrived" + suffix] = dict(zip(names, came.tolist()))
    reasons = [p[2] for p in phases]
    result.update(phases=len(phases), mean_green=sum(p[1] for p in phases) / len(phases),
                  unused_green=unused_green, reasons={r: reasons.count(r) for r in sorted(set(reasons))})
    return result


def compare_lights(arrivals, arms, mu_per_lane, yellow, all_red, adaptive, greens, reference):
    """Semua lampu pada kedatangan yang sama persis.

    adaptive : {"g_min", "g_max", "max_wait"}; greens : durasi lampu tetap yang dicoba.
    best = durasi tetap dengan rata-rata tunggu per kendaraan terendah (seri: terpendek).
    Mengembalikan (hasil, riwayat antrean A, B, tetap terbaik, dan tetap acuan).
    """
    if reference not in greens:
        raise ValueError(f"Durasi acuan {reference} harus termasuk yang dicoba: {greens}")

    def run(light):
        return simulate(arrivals, arms, light, mu_per_lane, yellow, all_red)

    tried = {g: run(fixed_light(arms, g)) for g in greens}
    best = min(greens, key=lambda g: (tried[g][0]["wait"], g))
    a, b = (run(adaptive_light(arms, v, mu_per_lane, **adaptive)) for v in "AB")
    result = {"A": a[0], "B": b[0], "best_green": best, "best": tried[best][0],
              "reference_green": reference, "reference": tried[reference][0],
              "fixed": {str(g): s for g, (s, _) in tried.items()}}
    return result, {"A": a[1], "B": b[1], "best": tried[best][1], "reference": tried[reference][1]}


def arm_loads(arrivals, arms, mu_per_lane):
    """Beban tiap lengan: rata-rata kedatangan berbobot / laju keluar saat hijau."""
    rate = (np.asarray(arrivals, float) @ WEIGHTS).mean(axis=0)
    return {a["name"]: float(r / (mu_per_lane * a["lanes"])) for a, r in zip(arms, rate)}


def fixed_share(green, n_arms, yellow, all_red):
    """Bagian waktu hijau tiap lengan pada lampu tetap. Beban lengan harus di bawah ini."""
    return green / (n_arms * (green + yellow + all_red))
