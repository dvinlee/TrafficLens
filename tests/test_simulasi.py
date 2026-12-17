"""Tes simulasi.py dengan lengan dan kedatangan palsu. Data klip tidak dipakai."""

import copy
import json

import numpy as np
import pytest

import simulasi
from src import controller


@pytest.fixture
def config():
    data = json.loads(simulasi.CONFIG.read_text(encoding="utf-8"))
    data["lama_detik"] = 400
    data["kepekaan"]["titik_mulai_acak"] = 3
    return data


@pytest.fixture
def fake_result(config, tmp_path, monkeypatch):
    rng = np.random.default_rng(0)
    arms = [{"name": f"p{i}", "lanes": 3, "T": 5.0, "capacity": 20} for i in range(4)]
    samples = [{"counts": rng.integers(0, 6, (50, 4)).astype(float), "fps": 30.0, "frames": 1500}
               for _ in arms]
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    monkeypatch.setattr(simulasi, "CONFIG", config_path)
    monkeypatch.setattr(simulasi, "OUTPUT", tmp_path)
    monkeypatch.setattr(simulasi, "load_arms", lambda c: (arms, samples))
    return simulasi.command_run()


def test_locked_config_matches_controller():
    data = json.loads(simulasi.CONFIG.read_text(encoding="utf-8"))
    adaptive = data["adaptif"]
    assert data["status"] == "final"
    assert (adaptive["hijau_min"], adaptive["hijau_maks"], adaptive["batas_tunggu"]) == (
        controller.G_MIN, controller.G_MAX, controller.MAX_WAIT)
    assert (data["kuning"], data["semua_merah"]) == (controller.YELLOW, controller.ALL_RED)
    assert data["mu_per_lajur"] == controller.DISCHARGE_PER_LANE


def test_report_has_required_statements(fake_result, tmp_path):
    text = simulasi.write_report(fake_result).read_text(encoding="utf-8")
    flat = " ".join(text.split())
    for phrase in ("SIMULASI", "bukan ukuran akurasi", "ASUMSI", "bukan rekaman Indonesia",
                   "Adaptif membaca antrean simulasi, bukan kepadatan video",
                   "Lampu tetap terbaik adalah pembanding yang kuat",
                   "dioptimalkan pada kedatangan yang sama", "Adaptif A", "Adaptif B"):
        assert phrase in flat
    for name in ("tunggu_per_durasi.png", "antrean.png", "titik_mulai.png", "hasil.json"):
        assert (tmp_path / name).exists()


def test_report_can_be_rebuilt_without_simulation(fake_result):
    assert simulasi.render(simulasi.command_report()) == simulasi.render(fake_result)


def test_sensitivity_uses_same_load(fake_result):
    loads = [r["max_load"] for r in fake_result["mu_same_load"]]
    assert loads == pytest.approx([loads[0]] * 5)
    base = next(r for r in fake_result["mu_same_load"] if r["mu"] == 0.5)
    assert base["A"]["wait"] == fake_result["main"]["A"]["wait"]
    assert len(fake_result["starts"]) == 3
    assert len(fake_result["main"]["fixed"]) == 23


def test_refuses_changed_config(config):
    previous = {"config": copy.deepcopy(config)}
    simulasi.check_config(config, previous)
    config["f"] = 0.3
    with pytest.raises(ValueError, match="berbeda"):
        simulasi.check_config(config, previous)
    with pytest.raises(ValueError, match="final"):
        simulasi.check_config({"status": "usulan"}, None)


@pytest.mark.parametrize("a, b, text", [(12, 10, "20,0% lebih lama"),
                                        (8, 10, "20,0% lebih singkat"), (5, 5, "sama")])
def test_versus(a, b, text):
    assert simulasi.versus(a, b) == text
