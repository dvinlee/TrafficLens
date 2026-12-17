"""Tes prediksi.py dengan resep mainan. Data sintetis yang terkunci tidak dievaluasi di sini."""

import copy
import json

import numpy as np
import pytest

import prediksi
from buat_sintetis import create
from evaluasi import read_json


@pytest.fixture
def toy(tmp_path, monkeypatch):
    """Resep dengan pola, derau, dan seed yang berbeda dari resep terkunci."""
    recipe = read_json(prediksi.RECIPE)
    recipe.update(seed=900, seed_kepekaan=[901, 902, 903], derau_hari=0.02)
    recipe["pola"]["malam"] = 0.3
    recipe["pola"]["kerja"]["puncak"][0]["jam"] = 9.0
    config = read_json(prediksi.CONFIG)
    config["bootstrap"]["putaran"] = 500
    paths = {"RECIPE": tmp_path / "resep.json", "CONFIG": tmp_path / "prediksi.json",
             "HISTORY": tmp_path / "riwayat.csv", "OUTPUT": tmp_path / "hasil"}
    paths["RECIPE"].write_text(json.dumps(recipe), encoding="utf-8")
    paths["CONFIG"].write_text(json.dumps(config), encoding="utf-8")
    create(recipe, paths["HISTORY"])
    for name, path in paths.items():
        monkeypatch.setattr(prediksi, name, path)
    return paths


def test_full_run_and_report(toy):
    result = prediksi.command_run()
    text = prediksi.write_report(result).read_text(encoding="utf-8")
    top = " ".join(text[:900].replace(">", "").split())
    assert "DATA SINTETIS" in top and "BUKAN akurasi di dunia nyata" in top and "ASUMSI" in top
    assert "41,9%" in text
    assert len(result["seeds"]) == 3
    assert len(result["main"]["truth"]) == 14 and len(result["main"]["peak_days"]) == 9
    assert set(result["main"]["mae"]) == set(prediksi.NAMES)
    for name in ("prediksi_uji.png", "seed_lain.png", "hasil.json"):
        assert (toy["OUTPUT"] / name).exists()
    assert prediksi.render(prediksi.command_report()) == prediksi.render(result)


def test_refuses_edited_history(toy):
    toy["HISTORY"].write_text(toy["HISTORY"].read_text().replace("SINTETIS,0.3", "SINTETIS,0.4", 1))
    with pytest.raises(ValueError, match="Data terkunci"):
        prediksi.command_run()


def test_refuses_changed_settings(toy):
    recipe, config = read_json(toy["RECIPE"]), read_json(toy["CONFIG"])
    previous = {"recipe": recipe, "config": config, "fingerprint": "abc"}
    prediksi.check_locked(recipe, config, "abc", previous)
    other = copy.deepcopy(config)
    other["alpha"] = [5]
    for args in ((recipe, other, "abc"), (recipe, config, "lain")):
        with pytest.raises(ValueError, match="berbeda"):
            prediksi.check_locked(*args, previous)
    with pytest.raises(ValueError, match="final"):
        prediksi.check_locked(recipe, {**config, "status": "usulan"}, "abc", None)


def test_peak_errors_in_minutes():
    truth, guess = np.zeros((1, 48)), np.zeros((1, 48))
    truth[0, 15:19] = guess[0, 16:20] = 1
    truth[0, 35:39] = guess[0, 35:39] = 1
    rule = {"pagi": [5, 12], "sore": [14, 21], "lama_jam": 2}
    p = prediksi.peak_errors(truth, guess, [0], rule)
    assert (p["pagi"]["mean_minutes"], p["sore"]["mean_minutes"]) == (30, 0)
    assert (p["pagi"]["exact"], p["sore"]["exact"]) == (0, 1)


def test_locked_settings():
    config = read_json(prediksi.CONFIG)
    assert config["status"] == "final" and config["model_utama"] == "M2"
    assert config["ambang"] == {"rendah_sedang": 0.2, "sedang_tinggi": 0.4}
