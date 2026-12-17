"""Tes next_phase(), green_duration(), dan update_waits(). Tidak menjalankan YOLO.

Tes ini hanya memeriksa bahwa kode mengikuti aturan yang ditetapkan, bukan
bahwa aturan ini memperbaiki lalu lintas. Parameter adalah nilai SEMENTARA.
"""

import pytest

from src.controller import (DISCHARGE_PER_LANE, discharge_rate, green_duration, next_phase,
                            queue_green, update_waits)


def zero_waits(*arms):
    return {arm: 0 for arm in arms}


# ---------- pemilihan lengan ----------

def test_skor_tertinggi_dipilih():
    scores = {"utara": 0.3, "selatan": 0.8, "timur": 0.5}
    d = next_phase(scores, zero_waits("utara", "selatan", "timur"))
    assert d["arm"] == "selatan"
    assert d["reason"] == "skor_tertinggi"


def test_batas_tunggu_mengalahkan_skor():
    scores = {"utara": 0.9, "selatan": 0.1}
    waits = {"utara": 0, "selatan": 95}
    d = next_phase(scores, waits)
    assert d["arm"] == "selatan"
    assert d["reason"] == "batas_tunggu"


def test_wait_tepat_90_memicu_prioritas():
    d = next_phase({"utara": 0.9, "selatan": 0.1}, {"utara": 0, "selatan": 90})
    assert d["arm"] == "selatan"
    assert d["reason"] == "batas_tunggu"


def test_wait_89_tidak_memicu_prioritas():
    d = next_phase({"utara": 0.9, "selatan": 0.1}, {"utara": 0, "selatan": 89})
    assert d["arm"] == "utara"
    assert d["reason"] == "skor_tertinggi"


def test_beberapa_melewati_batas_yang_paling_lama_menang():
    scores = {"utara": 0.9, "selatan": 0.1, "timur": 0.5}
    waits = {"utara": 0, "selatan": 100, "timur": 120}
    d = next_phase(scores, waits)
    assert d["arm"] == "timur"
    assert d["reason"] == "batas_tunggu"


def test_skor_sama_menunggu_lebih_lama_menang():
    scores = {"utara": 0.5, "selatan": 0.5}
    d = next_phase(scores, {"utara": 10, "selatan": 40})
    assert d["arm"] == "selatan"
    assert d["reason"] == "skor_tertinggi"


def test_skor_dan_wait_sama_urutan_masukan_menang():
    d = next_phase({"utara": 0.5, "selatan": 0.5}, {"utara": 20, "selatan": 20})
    assert d["arm"] == "utara"
    d = next_phase({"selatan": 0.5, "utara": 0.5}, {"utara": 20, "selatan": 20})
    assert d["arm"] == "selatan"


def test_semua_skor_0():
    scores = {"utara": 0.0, "selatan": 0.0, "timur": 0.0}
    d = next_phase(scores, {"utara": 10, "selatan": 30, "timur": 20})
    assert d["arm"] == "selatan"
    assert d["reason"] == "semua_nol"
    assert d["green"] == 15


def test_semua_skor_0_tapi_ada_yang_melewati_batas():
    d = next_phase({"utara": 0.0, "selatan": 0.0}, {"utara": 0, "selatan": 90})
    assert d["arm"] == "selatan"
    assert d["reason"] == "batas_tunggu"


def test_lengan_sama_boleh_hijau_berturut_turut():
    # utara baru saja hijau (wait 0) tapi skornya tetap tertinggi
    d = next_phase({"utara": 0.9, "selatan": 0.2}, {"utara": 0, "selatan": 65})
    assert d["arm"] == "utara"


def test_kembalian_berisi_kuning_dan_semua_merah():
    d = next_phase({"utara": 0.5}, {"utara": 0})
    assert set(d) == {"arm", "green", "yellow", "all_red", "reason"}
    assert d["yellow"] == 3
    assert d["all_red"] == 2


# ---------- durasi hijau ----------

def test_durasi_di_batas_15_dan_60():
    assert green_duration(0) == 15
    assert green_duration(1) == 60


def test_durasi_tengah():
    assert green_duration(0.5) == pytest.approx(37.5)


def test_skor_di_atas_1_dipotong():
    assert green_duration(1.8) == 60
    d = next_phase({"utara": 1.8, "selatan": 0.2}, zero_waits("utara", "selatan"))
    assert d["green"] == 60


def test_durasi_parameter_bisa_diganti():
    assert green_duration(0.5, g_min=10, g_max=30) == pytest.approx(20)
    d = next_phase({"utara": 0.5}, {"utara": 0}, g_min=10, g_max=30, yellow=4, all_red=1)
    assert d["green"] == pytest.approx(20)
    assert d["yellow"] == 4
    assert d["all_red"] == 1


def test_batas_tunggu_bisa_diganti():
    d = next_phase({"utara": 0.9, "selatan": 0.1}, {"utara": 0, "selatan": 50}, max_wait=50)
    assert d["arm"] == "selatan"


def test_durasi_skor_negatif_error():
    with pytest.raises(ValueError, match="negatif"):
        green_duration(-0.1)


def test_durasi_g_min_lebih_besar_error():
    with pytest.raises(ValueError, match="g_min"):
        green_duration(0.5, g_min=60, g_max=15)


# ---------- validasi masukan ----------

def test_scores_kosong_error():
    with pytest.raises(ValueError, match="kosong"):
        next_phase({}, {})


def test_kunci_tidak_cocok_error():
    with pytest.raises(ValueError, match="timur"):
        next_phase({"utara": 0.5, "timur": 0.2}, {"utara": 0})


def test_skor_negatif_error():
    with pytest.raises(ValueError, match="utara"):
        next_phase({"utara": -0.5}, {"utara": 0})


def test_wait_negatif_error():
    with pytest.raises(ValueError, match="utara"):
        next_phase({"utara": 0.5}, {"utara": -1})


# ---------- update_waits ----------

def test_update_waits():
    waits = {"utara": 10, "selatan": 30, "timur": 0}
    new = update_waits(waits, "selatan", 40)
    assert new == {"utara": 50, "selatan": 0, "timur": 40}
    assert waits == {"utara": 10, "selatan": 30, "timur": 0}  # dict lama tidak berubah


def test_update_waits_lengan_tidak_ada_error():
    with pytest.raises(ValueError, match="barat"):
        update_waits({"utara": 0}, "barat", 10)


def test_update_waits_elapsed_negatif_error():
    with pytest.raises(ValueError, match="elapsed"):
        update_waits({"utara": 0}, "utara", -5)


def test_simulasi_beberapa_langkah_tidak_ada_yang_kelaparan():
    # Skor tetap: utara selalu tertinggi. selatan tetap harus mendapat hijau
    # karena batas tunggu. Ini memeriksa aturan, bukan dampak ke lalu lintas.
    scores = {"utara": 1.0, "selatan": 0.0}
    waits = {"utara": 0, "selatan": 0}
    chosen = []
    for _ in range(4):
        d = next_phase(scores, waits)
        chosen.append(d["arm"])
        waits = update_waits(waits, d["arm"], d["green"] + d["yellow"] + d["all_red"])
    # Langkah 1: utara (skor), selatan wait 65. Langkah 2: utara, selatan wait 130.
    # Langkah 3: selatan (batas tunggu).
    assert chosen[:3] == ["utara", "utara", "selatan"]


# ---------- varian B: antrean / laju keluar ----------

@pytest.mark.parametrize("load, green", [(0, 15), (29, 15), (40, 20), (41.1, 21), (500, 60)])
def test_queue_green(load, green):
    assert queue_green(load, rate=2) == green


def test_queue_green_parameter_bisa_diganti():
    assert queue_green(10, rate=2, g_min=2, g_max=30) == 5


def test_laju_keluar():
    assert discharge_rate(4) == 4 * DISCHARGE_PER_LANE
    assert discharge_rate(3, per_lane=0.4) == pytest.approx(1.2)


def test_next_phase_varian_b_memakai_antrean_lengan_terpilih():
    d = next_phase({"utara": 0.9, "selatan": 0.1}, {"utara": 0, "selatan": 95},
                   loads={"utara": 100, "selatan": 60}, discharge_rates={"utara": 2, "selatan": 1.5})
    assert (d["arm"], d["reason"], d["green"]) == ("selatan", "batas_tunggu", 40)
    assert set(d) == {"arm", "green", "yellow", "all_red", "reason"}


def test_varian_b_memilih_lengan_sama_dengan_a():
    scores, waits = {"utara": 0.4, "selatan": 0.8, "timur": 0.8}, {"utara": 80, "selatan": 10, "timur": 20}
    same = {arm: 1 for arm in scores}
    a = next_phase(scores, waits)
    b = next_phase(scores, waits, loads=same, discharge_rates=same)
    assert (a["arm"], a["reason"]) == (b["arm"], b["reason"]) == ("timur", "skor_tertinggi")


def test_varian_b_masukan_salah():
    with pytest.raises(ValueError, match="dua-duanya"):
        next_phase({"utara": 0.5}, {"utara": 0}, loads={"utara": 5})
    with pytest.raises(ValueError, match="sama dengan scores"):
        next_phase({"utara": 0.5}, {"utara": 0}, loads={"utara": 5}, discharge_rates={"timur": 1})
    with pytest.raises(ValueError, match="negatif"):
        queue_green(-1, 2)
    with pytest.raises(ValueError, match="Laju keluar"):
        queue_green(1, 0)
    with pytest.raises(ValueError, match="g_min"):
        queue_green(1, 1, g_min=60, g_max=15)
    with pytest.raises(ValueError, match="lajur"):
        discharge_rate(0)
