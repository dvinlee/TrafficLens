"""Tes eksperimen/eksplorasi_uji.py dengan data palsu."""

import pytest

from eksperimen.eksplorasi_uji import (best_capacity, merge_car_truck, per_camera, score_order,
                                       split_by_time)


def counts(car=0, truck=0):
    return {"car": car, "motorcycle": 0, "bus": 0, "truck": truck}


def row(frame, label, yolo, manual=None, clip="a.mp4"):
    return {"clip": clip, "frame": frame, "label": label, "repeat": None,
            "yolo": counts(*yolo), "manual": counts(*(manual or yolo))}


def test_merge_removes_swapped_class_only():
    rows = [row(0, "rendah", yolo=(5, 1), manual=(3, 3)),   # 2 truk terhitung mobil
            row(1, "rendah", yolo=(2, 2), manual=(3, 1)),   # 1 mobil terhitung truk
            row(2, "rendah", yolo=(6, 2), manual=(4, 1))]   # dua-duanya berlebih
    d = merge_car_truck(rows)
    assert (d["separate"], d["merged"]) == (4 + 2 + 3, 3)
    assert (d["truck_as_car"], d["car_as_truck"]) == (2, 1)
    assert (d["reference"], d["yolo"]) == (15, 18)


def test_merge_keeps_partial_difference():
    d = merge_car_truck([row(0, "rendah", yolo=(5, 0), manual=(2, 1))])
    assert (d["separate"], d["merged"], d["truck_as_car"]) == (4, 2, 1)


def test_best_capacity_finds_perfect_interval():
    rows = [row(0, "rendah", (2, 0)), row(1, "sedang", (6, 0)), row(2, "tinggi", (12, 0))]
    fit = best_capacity(rows, "yolo", 0.2, 0.4)
    # rendah: C > 10; sedang: 15 < C <= 30; tinggi: C <= 30
    assert fit["intervals"] == [[15, 30]]
    assert fit["metrics"]["accuracy"] == 1


def test_best_capacity_unbounded_when_all_low():
    fit = best_capacity([row(0, "rendah", (4, 0))], "yolo", 0.2, 0.4)
    assert fit["intervals"] == [[20, None]]


def test_best_capacity_rejects_empty_frames():
    with pytest.raises(ValueError, match="kosong"):
        best_capacity([row(0, "rendah", (0, 0))], "yolo", 0.2, 0.4)


def test_split_orders_by_frame_and_gives_extra_to_first():
    rows = [row(f, "rendah", (1, 0)) for f in (30, 0, 20, 10, 40)]
    first, second = split_by_time(rows)
    assert [r["frame"] for r in first] == [0, 10, 20]
    assert [r["frame"] for r in second] == [30, 40]


def test_per_camera_learns_only_from_first_half():
    loads = [("rendah", 2), ("sedang", 6), ("tinggi", 12)]
    first = [row(i, label, (n, 0)) for i, (label, n) in enumerate(loads)]
    second = [row(10 + i, label, (n, 0)) for i, (label, n) in enumerate(loads)]
    flipped = [row(10 + i, "rendah", (n, 0)) for i, (_, n) in enumerate(loads)]
    a = per_camera(first + second, {"a.mp4": 10}, "yolo", 0.2, 0.4)["methods"]
    b = per_camera(first + flipped, {"a.mp4": 10}, "yolo", 0.2, 0.4)["methods"]
    for name in ("ambang", "skala"):
        assert (a[name]["low"], a[name]["high"]) == (b[name]["low"], b[name]["high"])
        assert a[name]["second"]["accuracy"] == 1
    assert a["skala"]["high"] == pytest.approx(2 * a["skala"]["low"])
    assert a["tetap"]["second"]["accuracy"] < 1


def test_per_camera_reports_missing_level():
    rows = [row(0, "rendah", (1, 0)), row(1, "sedang", (4, 0)), row(2, "sedang", (5, 0)),
            row(3, "tinggi", (9, 0))]
    result = per_camera(rows, {"a.mp4": 10}, "yolo", 0.2, 0.4)
    assert result["methods"]["ambang"] is None
    assert "tinggi" in result["reason"]
    assert result["methods"]["skala"] is not None


def test_score_order():
    rows = [row(0, "rendah", (1, 0)), row(1, "rendah", (4, 0)), row(2, "sedang", (4, 0)),
            row(3, "sedang", (2, 0))]
    r = score_order(rows, {"a.mp4": 10}, "yolo")
    assert r["median"] == [pytest.approx(0.25), pytest.approx(0.3), None]
    assert r["rising"]
    # (1,4) (1,2) benar, (4,4) setengah, (4,2) salah
    assert (r["ordered"], r["pairs"]) == (2.5, 4)
