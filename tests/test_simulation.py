"""Tes src/simulation.py dengan kedatangan buatan."""

import numpy as np
import pytest

from src.simulation import (adaptive_light, arm_loads, compare_lights, fixed_light, fixed_share,
                            simulate, whole_seconds)

ARMS = [{"name": "u", "lanes": 2, "capacity": 10}, {"name": "s", "lanes": 4, "capacity": 20}]
LIMITS = {"g_min": 15, "g_max": 60, "max_wait": 90}


def cars(seconds, u, s):
    """Kedatangan mobil tetap per detik untuk dua lengan."""
    out = np.zeros((seconds, 2, 4))
    out[:, 0, 0], out[:, 1, 0] = u, s
    return out


def queue_of(u=0.0, s=0.0):
    out = np.zeros((2, 4))
    out[0, 0], out[1, 0] = u, s
    return out


def test_hand_computed_example():
    # u menerima 1 mobil/detik, mu 1 x 2 lajur = 2 per detik; hijau 2, kuning 1, merah 0
    summary, history = simulate(cars(6, 1, 0), ARMS, fixed_light(ARMS, 2), 1, 1, 0)
    # detik 0-1 u hijau, 2 kuning, 3-4 s hijau, 5 kuning
    assert history[:, 0].tolist() == [0, 0, 1, 2, 3, 4]
    assert summary["wait"] == pytest.approx(10 / 6)
    assert summary["max_queue"] == {"u": 4, "s": 0}
    assert summary["remaining"]["u"] == 4
    assert summary["phases"] == 2
    assert summary["unused_green"] == pytest.approx(1 - 2 / (4 + 8))


def test_queue_never_negative_and_outflow_within_capacity():
    arrivals = np.random.default_rng(1).random((400, 2, 4)) * 0.3
    summary, history = simulate(arrivals, ARMS, fixed_light(ARMS, 20), 0.5, 3, 2)
    assert history.min() >= 0
    came = float((arrivals @ np.array([1, 0.25, 2, 2])).sum())
    left = sum(summary["remaining_weighted"].values())
    # 16 fase x 20 detik hijau: 8 untuk u (1 per detik) dan 8 untuk s (2 per detik)
    assert 0 < came - left <= 8 * 20 * 1 + 8 * 20 * 2


def test_weighted_discharge_keeps_class_mix():
    arrivals = np.zeros((1, 2, 4))
    arrivals[0, 0] = [4, 8, 0, 2]  # berbobot 4 + 2 + 4 = 10
    summary, history = simulate(arrivals, ARMS, fixed_light(ARMS, 10), 2.5, 3, 2)
    # keluar 2,5 x 2 lajur = 5, jadi separuh dari setiap kelas
    assert history[0, 0] == pytest.approx(7)
    assert summary["remaining_weighted"]["u"] == pytest.approx(5)


def test_fixed_light_takes_turns():
    light = fixed_light(ARMS, 30)
    assert [light(i, None, None)[0] for i in range(3)] == ["u", "s", "u"]


def test_variant_a_uses_existing_formula():
    light = adaptive_light(ARMS, "A", 0.5, **LIMITS)
    # 15 + 0,5 x 45 = 37,5 dibulatkan ke 38
    assert light(0, queue_of(u=5, s=4), {"u": 0, "s": 0}) == ("u", 38, "skor_tertinggi")


@pytest.mark.parametrize("load, green", [(5, 15), (20, 20), (20.6, 21), (500, 60)])
def test_variant_b_clears_queue_within_limits(load, green):
    light = adaptive_light(ARMS, "B", 0.5, **LIMITS)  # u: 0,5 x 2 lajur = 1 per detik
    assert light(0, queue_of(u=load), {"u": 0, "s": 0}) == ("u", green, "skor_tertinggi")


@pytest.mark.parametrize("variant", ["A", "B"])
def test_both_variants_choose_arm_the_same_way(variant):
    light = adaptive_light(ARMS, variant, 0.5, **LIMITS)
    queue = queue_of(u=9, s=10)  # S u = 0,9; S s = 0,5
    assert light(0, queue, {"u": 0, "s": 0})[0] == "u"
    assert light(0, queue, {"u": 0, "s": 90})[0::2] == ("s", "batas_tunggu")
    assert light(0, queue_of(), {"u": 0, "s": 5}) == ("s", 15, "semua_nol")


def test_waits_grow_by_whole_phase():
    seen = []

    def spy(phase, queue, waits):
        seen.append(dict(waits))
        return "u", 10, "tes"

    simulate(cars(31, 0, 0), ARMS, spy, 0.5, 3, 2)
    assert seen == [{"u": 0, "s": 0}, {"u": 0, "s": 15}, {"u": 0, "s": 30}]


def test_controller_reads_simulated_queue():
    seen = []

    def spy(phase, queue, waits):
        seen.append(queue[1, 0])
        return "u", 10, "tes"

    simulate(cars(16, 0, 0.5), ARMS, spy, 0.5, 3, 2)
    assert seen == [0, pytest.approx(7.5)]


def test_fixed_light_depends_only_on_load_ratio():
    a = simulate(cars(600, 0.2, 0.3), ARMS, fixed_light(ARMS, 30), 0.5, 3, 2)[0]
    b = simulate(cars(600, 0.4, 0.6), ARMS, fixed_light(ARMS, 30), 1.0, 3, 2)[0]
    assert a["wait"] == pytest.approx(b["wait"])


def test_compare_picks_lowest_wait():
    result, history = compare_lights(cars(1200, 0.2, 0.4), ARMS, 0.5, 3, 2, LIMITS,
                                     [10, 30, 60, 120], 30)
    waits = {int(g): s["wait"] for g, s in result["fixed"].items()}
    assert result["best"]["wait"] == min(waits.values()) == waits[result["best_green"]]
    assert result["reference"]["wait"] == waits[30]
    assert set(history) == {"A", "B", "best", "reference"}
    assert len({result[k]["arrived"]["u"] for k in history}) == 1  # kedatangan sama persis


def test_loads_and_share():
    assert arm_loads(cars(10, 0.2, 0.5), ARMS, 0.5) == {"u": pytest.approx(0.2),
                                                        "s": pytest.approx(0.25)}
    assert fixed_share(30, 4, 3, 2) == pytest.approx(30 / 140)


def test_rounding_and_bad_input():
    assert [whole_seconds(x) for x in (15, 22.5, 23.49)] == [15, 23, 23]
    with pytest.raises(ValueError, match="Varian"):
        adaptive_light(ARMS, "C", 0.5, **LIMITS)
    with pytest.raises(ValueError, match="Bentuk"):
        simulate(np.zeros((5, 3, 4)), ARMS, fixed_light(ARMS, 30), 0.5, 3, 2)
    with pytest.raises(ValueError, match="acuan"):
        compare_lights(cars(10, 0, 0), ARMS, 0.5, 3, 2, LIMITS, [10], 30)
