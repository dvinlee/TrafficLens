"""Skor dan tingkat kepadatan dari hasil hitungan kendaraan di dalam ROI.

Rumus: S = sum(w_k * n_k) / C
    n_k = jumlah kendaraan kelas k di dalam ROI
    w_k = bobot kelas k
    C   = kapasitas ROI
"""

# ---------------------------------------------------------------------------
# PARAMETER SEMENTARA, BELUM DIKALIBRASI.
# Nilai di bawah ini titik awal saja, bukan hasil eksperimen. Akan diganti
# setelah dikalibrasi dari klip video sendiri.
# ---------------------------------------------------------------------------
DEFAULT_WEIGHTS = {"car": 1.0, "motorcycle": 0.25, "bus": 2.0, "truck": 2.0}
DEFAULT_CAPACITY = 10
DEFAULT_LOW = 0.4   # S < 0.4          -> "rendah"
DEFAULT_HIGH = 0.7  # 0.4 <= S < 0.7   -> "sedang";  S >= 0.7 -> "tinggi"

# Jumlah desimal pembulatan sebelum S dibandingkan dengan ambang,
# supaya galat kecil angka desimal (mis. 0.6999999999999999) tidak salah kategori
ROUND_DIGITS = 6


def density_score(counts, weights=DEFAULT_WEIGHTS, capacity=DEFAULT_CAPACITY):
    """Hitung S = sum(w_k * n_k) / C.

    counts   : dict jumlah per kelas, mis. result["counts"] dari count_in_roi()
    weights  : dict bobot per kelas
    capacity : kapasitas ROI, harus > 0

    S tidak dipotong di 1; S > 1 berarti melebihi kapasitas.
    """
    if capacity <= 0:
        raise ValueError(f"capacity harus lebih dari 0, didapat {capacity}")

    total = 0.0
    for class_name, n in counts.items():
        if class_name not in weights:
            known = ", ".join(weights)
            raise ValueError(
                f"Kelas '{class_name}' tidak ada di tabel bobot. "
                f"Kelas yang dikenal: {known}"
            )
        total += weights[class_name] * n

    return total / capacity


def density_level(score, low=DEFAULT_LOW, high=DEFAULT_HIGH):
    """Ubah skor S menjadi "rendah", "sedang", atau "tinggi".

    S < low         -> "rendah"
    low <= S < high -> "sedang"
    S >= high       -> "tinggi"
    """
    if low >= high:
        raise ValueError(f"Ambang low ({low}) harus lebih kecil dari high ({high})")

    s = round(score, ROUND_DIGITS)
    if s < low:
        return "rendah"
    if s < high:
        return "sedang"
    return "tinggi"
