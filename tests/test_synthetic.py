"""Tes src/synthetic.py dan buat_sintetis.py."""

import copy
import csv

import numpy as np
import pytest

from buat_sintetis import HISTORY, RECIPE, create
from evaluasi import read_json
from src.synthetic import COLUMNS, day_pattern, day_type, fingerprint, generate, to_csv


@pytest.fixture
def recipe():
    return read_json(RECIPE)


def quiet(recipe):
    """Resep yang sama tanpa derau, kejadian, dan libur."""
    r = copy.deepcopy(recipe)
    r["derau_hari"] = r["derau_slot"]["simpangan"] = r["kejadian"]["per_minggu"] = 0
    r["libur"].update(latih=0, uji=0)
    return r


def test_pattern_matches_approved_numbers(recipe):
    work, sat, sun = (day_pattern(recipe, k) for k in ("kerja", "sabtu", "minggu"))
    at = lambda hour: int(hour * 2)
    assert [round(work[at(h)], 2) for h in (2, 7.5, 13, 17.5)] == [0.06, 0.56, 0.28, 0.60]
    assert [round(sat[at(h)], 2) for h in (2, 13, 17.5)] == [0.06, 0.33, 0.40]
    assert [round(sun[at(h)], 2) for h in (2, 13, 17.5)] == [0.06, 0.26, 0.34]


def test_same_seed_same_data_other_seed_differs(recipe):
    a, b = to_csv(recipe, generate(recipe, 1)), to_csv(recipe, generate(recipe, 1))
    assert a == b
    assert a != to_csv(recipe, generate(recipe, 2))


def test_without_noise_score_equals_pattern(recipe):
    data = generate(quiet(recipe), 1)
    assert data["score"].shape == (56, 48)
    assert np.array_equal(data["score"], data["pattern"])
    assert data["start"].weekday() == 0


def test_one_workday_holiday_in_each_part(recipe):
    for seed in range(20):
        data = generate(recipe, seed)
        days = np.flatnonzero(data["holiday"])
        assert len(days) == 2 and days[0] < 42 <= days[1]
        assert all(d % 7 < 5 for d in days)
        assert np.allclose(data["pattern"][days[0]], day_pattern(recipe, "minggu"), atol=1e-4)


def test_noise_size_and_incidents_follow_recipe(recipe):
    ratios, incidents = [], []
    for seed in range(40):
        data = generate(recipe, seed)
        normal = ~data["incident"]
        ratios.append(np.log(data["score"] / data["pattern"])[normal])
        starts = np.diff(data["incident"].ravel().astype(int), prepend=0) == 1
        incidents.append(starts.sum())
        hours = np.flatnonzero(data["incident"].any(axis=0)) / 2
        assert hours.size == 0 or (hours.min() >= 6 and hours.max() < 23)
    assert np.concatenate(ratios).std() == pytest.approx(np.hypot(0.08, 0.10), abs=0.01)
    assert np.mean(incidents) == pytest.approx(8, abs=1.5)


def test_day_type():
    assert [day_type(d) for d in range(7)] == ["kerja"] * 5 + ["sabtu", "minggu"]


def test_create_refuses_to_overwrite(recipe, tmp_path):
    path = create(recipe, tmp_path / "x" / "riwayat.csv")
    first = fingerprint(path)
    with pytest.raises(FileExistsError):
        create(recipe, path)
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    assert fingerprint(path) == first  # akhir baris tidak mengubah sidik jari


def test_locked_file_comes_from_recipe(recipe):
    text = HISTORY.read_text(encoding="utf-8")
    assert text == to_csv(recipe, generate(recipe, recipe["seed"]))
    rows = list(csv.DictReader(text.splitlines()))
    assert list(rows[0]) == COLUMNS and len(rows) == 2688
    assert {r["sumber"] for r in rows} == {"SINTETIS"}
    assert (rows[0]["waktu"], rows[-1]["waktu"]) == ("2026-10-19 00:00", "2026-12-13 23:30")
