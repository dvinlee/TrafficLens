"""Pemilihan lengan hijau berikutnya dan durasi hijaunya (simulasi).

Ini BUKAN pengendali lampu sungguhan. Model disederhanakan: tiap lengan
dianggap satu fase, dan pada satu waktu hanya SATU lengan yang hijau, sehingga
tidak ada dua gerakan berkonflik yang hijau bersamaan.

Durasi hijau punya dua rumus. Pemilihan lengannya sama.
    Varian B (UTAMA) : antrean / laju keluar, lihat queue_green()
    Varian A (lama)  : dari skor S, lihat green_duration(); untuk perbandingan
Varian B dipakai kalau loads dan discharge_rates diisi.

Alur pemakaian dalam simulasi:
    decision = next_phase(scores, waits, loads=loads, discharge_rates=rates)
    elapsed  = decision["green"] + decision["yellow"] + decision["all_red"]
    waits    = update_waits(waits, decision["arm"], elapsed)
"""

import math

# ---------------------------------------------------------------------------
# PARAMETER SEMENTARA, BELUM DIKALIBRASI (dalam detik).
# Titik awal saja, bukan hasil eksperimen.
# ---------------------------------------------------------------------------
G_MIN = 15      # hijau minimum
G_MAX = 60      # hijau maksimum
YELLOW = 3      # kuning
ALL_RED = 2     # semua merah, di antara dua fase hijau
MAX_WAIT = 90   # batas tunggu: wait >= MAX_WAIT memicu prioritas
DISCHARGE_PER_LANE = 0.5  # ASUMSI: kendaraan berbobot per detik per lajur saat hijau


def whole_seconds(value):
    """Pembulatan ke detik terdekat (0,5 ke atas)."""
    return math.floor(value + 0.5)


def discharge_rate(lanes, per_lane=DISCHARGE_PER_LANE):
    """Laju keluar satu lengan saat hijau, kendaraan berbobot per detik."""
    if lanes <= 0 or per_lane <= 0:
        raise ValueError(f"Jumlah lajur dan laju per lajur harus > 0, didapat {lanes} dan {per_lane}")
    return per_lane * lanes


def queue_green(load, rate, g_min=G_MIN, g_max=G_MAX):
    """Varian B (utama): waktu untuk menghabiskan antrean.

    g = load / rate, dibulatkan ke detik, lalu dibatasi g_min sampai g_max.
    load : antrean berbobot (jumlah bobot x kendaraan)
    rate : laju keluar lengan itu, dari discharge_rate()
    Kedatangan selama hijau tidak diperhitungkan.
    """
    if load < 0:
        raise ValueError(f"Antrean tidak boleh negatif, didapat {load}")
    if rate <= 0:
        raise ValueError(f"Laju keluar harus > 0, didapat {rate}")
    if g_min > g_max:
        raise ValueError(f"g_min ({g_min}) tidak boleh lebih besar dari g_max ({g_max})")
    return min(max(whole_seconds(load / rate), g_min), g_max)


def green_duration(score, g_min=G_MIN, g_max=G_MAX):
    """Varian A (lama): g = g_min + min(S, 1) * (g_max - g_min). S > 1 dipotong menjadi 1."""
    if score < 0:
        raise ValueError(f"Skor tidak boleh negatif, didapat {score}")
    if g_min > g_max:
        raise ValueError(f"g_min ({g_min}) tidak boleh lebih besar dari g_max ({g_max})")
    return g_min + min(score, 1) * (g_max - g_min)


def _validate(scores, waits):
    if not scores:
        raise ValueError("scores kosong: minimal harus ada satu lengan")
    if set(scores) != set(waits):
        missing_wait = sorted(set(scores) - set(waits))
        missing_score = sorted(set(waits) - set(scores))
        raise ValueError(
            "Lengan di scores dan waits tidak sama. "
            f"Tidak ada di waits: {missing_wait}. Tidak ada di scores: {missing_score}"
        )
    for arm, s in scores.items():
        if s < 0:
            raise ValueError(f"Skor lengan '{arm}' negatif: {s}")
    for arm, t in waits.items():
        if t < 0:
            raise ValueError(f"Waktu tunggu lengan '{arm}' negatif: {t}")


def next_phase(scores, waits, g_min=G_MIN, g_max=G_MAX,
               yellow=YELLOW, all_red=ALL_RED, max_wait=MAX_WAIT,
               loads=None, discharge_rates=None):
    """Pilih SATU lengan untuk hijau berikutnya dan hitung durasinya.

    scores : dict {nama_lengan: skor S dari density_score()}
    waits  : dict {nama_lengan: detik sejak lengan itu terakhir hijau}
    loads           : dict {nama_lengan: antrean berbobot}
    discharge_rates : dict {nama_lengan: laju keluar dari discharge_rate()}

    loads dan discharge_rates diisi   -> hijau varian B, queue_green()
    keduanya tidak diisi              -> hijau varian A, green_duration()
    Skor S tetap dipakai untuk MEMILIH lengan di kedua varian.

    Urutan aturan:
    1. Batas tunggu: lengan dengan wait >= max_wait didahulukan. Kalau lebih
       dari satu, yang paling lama menunggu; kalau sama, skor lebih tinggi;
       kalau masih sama, urutan masukan.  reason = "batas_tunggu"
    2. Semua skor 0: pilih yang paling lama menunggu (lalu urutan masukan),
       hijau = g_min.  reason = "semua_nol"
    3. Selain itu: skor tertinggi; kalau sama, yang paling lama menunggu;
       kalau masih sama, urutan masukan.  reason = "skor_tertinggi"

    Lengan yang sama boleh terpilih berturut-turut kalau skornya tertinggi.

    PENTING: batas tunggu hanya MEMICU prioritas. Ini TIDAK menjamin waktu
    tunggu maksimum 90 detik. Contoh: lengan yang baru menunggu 89 detik belum
    diprioritaskan, sehingga bisa menunggu satu fase lagi (hingga
    g_max + yellow + all_red = 65 detik), total sekitar 154 detik.

    Mengembalikan dict: arm, green, yellow, all_red, reason.
    """
    _validate(scores, waits)
    if (loads is None) != (discharge_rates is None):
        raise ValueError("loads dan discharge_rates harus diisi dua-duanya atau tidak sama sekali")
    if loads is not None and not set(scores) == set(loads) == set(discharge_rates):
        raise ValueError(f"Lengan di loads dan discharge_rates harus sama dengan scores: {sorted(scores)}")
    arms = list(scores)  # urutan masukan; max() memilih yang pertama kalau seri

    overdue = [arm for arm in arms if waits[arm] >= max_wait]
    if overdue:
        chosen = max(overdue, key=lambda arm: (waits[arm], scores[arm]))
        reason = "batas_tunggu"
    elif all(scores[arm] == 0 for arm in arms):
        chosen = max(arms, key=lambda arm: waits[arm])
        reason = "semua_nol"
    else:
        chosen = max(arms, key=lambda arm: (scores[arm], waits[arm]))
        reason = "skor_tertinggi"

    if loads is None:
        green = green_duration(scores[chosen], g_min, g_max)
    else:
        green = queue_green(loads[chosen], discharge_rates[chosen], g_min, g_max)

    return {
        "arm": chosen,
        "green": green,
        "yellow": yellow,
        "all_red": all_red,
        "reason": reason,
    }


def update_waits(waits, chosen, elapsed):
    """Kembalikan dict waktu tunggu baru (dict lama tidak diubah).

    Lengan terpilih di-reset ke 0; lengan lain ditambah elapsed
    (biasanya hijau + kuning + semua merah).
    """
    if chosen not in waits:
        raise ValueError(f"Lengan '{chosen}' tidak ada di waits. Lengan yang ada: {list(waits)}")
    if elapsed < 0:
        raise ValueError(f"elapsed tidak boleh negatif, didapat {elapsed}")
    return {arm: 0 if arm == chosen else t + elapsed for arm, t in waits.items()}
