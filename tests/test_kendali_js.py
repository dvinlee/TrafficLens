"""web/js/kendali.js harus sama dengan controller dan simulasi Python (butuh Node)."""

import json
import random
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from ekspor_web import CONFIG_LIMITS, light_for
from simulasi import CONFIG, build_arrivals, load_arms
from src.controller import next_phase
from src.simulation import run_queue

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node tidak terpasang")

RUN = """
const { pilihFase, Percobaan } = require("./web/js/kendali.js");
const baca = n => JSON.parse(require("fs").readFileSync(`web/data/${n}.json`, "utf8"));
const masuk = JSON.parse(require("fs").readFileSync(0, "utf8"));
const jalan = ({ f, min, maks, rencana }) => {
  const p = new Percobaan(baca("simulasi"), baca("kedatangan"), f);
  Object.assign(p, { min, maks });
  while (!p.selesai) {
    const s = rencana ? rencana[p.fase.length] : p.saran();
    p.jalankan(s.lengan, s.hijau, s.alasan);
  }
  return { fase: p.fase, antrean: p.riwayat.map(r => r.antrean), rata: p.rataTunggu };
};
console.log(JSON.stringify(masuk.map(m => m.f ? jalan(m) : pilihFase(m))));
"""


def node(cases):
    done = subprocess.run(["node", "-e", RUN], input=json.dumps(cases), capture_output=True,
                          text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@pytest.fixture(scope="module")
def setup():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    return config, *load_arms(config)


def compare(result, arrivals, arms, light, config):
    history, phases, _ = run_queue(arrivals, arms, light, config["mu_per_lajur"],
                                   config["kuning"], config["semua_merah"])
    names = [a["name"] for a in arms]
    assert [(names[p["lengan"]], p["hijau"], p["alasan"]) for p in result["fase"]] == phases
    assert np.allclose(result["antrean"], history.sum(axis=2), rtol=0, atol=1e-9)
    assert result["rata"] == pytest.approx(history.sum() / arrivals.sum(), abs=1e-9)


@pytest.mark.parametrize("f", [0.15, 0.2, 0.25])
def test_automatic_equals_variant_b(setup, f):
    config, arms, samples = setup
    limits = config["adaptif"]
    result, = node([{"f": f, "min": limits["hijau_min"], "maks": limits["hijau_maks"]}])
    compare(result, build_arrivals(config, arms, samples, f), arms, light_for("B", arms, config, None), config)


def test_other_limits(setup):
    config, arms, samples = setup
    low, high = CONFIG_LIMITS
    changed = {**config, "adaptif": {**config["adaptif"], "hijau_min": low, "hijau_maks": high}}
    result, = node([{"f": 0.25, "min": low, "maks": high}])
    compare(result, build_arrivals(config, arms, samples, 0.25), arms,
            light_for("B", arms, changed, None), config)


def test_manual_phases(setup):
    config, arms, samples = setup
    rng = random.Random(42)
    plan = [(rng.randrange(4), rng.randint(15, 60)) for _ in range(250)]
    result, = node([{"f": 0.2, "min": 15, "maks": 60,
                     "rencana": [{"lengan": a, "hijau": g, "alasan": "manual"} for a, g in plan]}])
    compare(result, build_arrivals(config, arms, samples, 0.2), arms,
            lambda phase, queue, waits: (arms[plan[phase][0]]["name"], plan[phase][1], "manual"), config)


def test_choice_rules_with_ties():
    """Skor kembar, semua nol, dan tunggu tepat di batas."""
    rng = random.Random(7)
    cases, expected = [], []
    for _ in range(500):
        scores = [rng.choice([0, 0, 0.2, 0.4, 0.4, 1.3]) for _ in range(4)]
        if rng.random() < 0.2:
            scores = [0] * 4
        waits = [rng.choice([0, 20, 20, 89, 90, 90, 154]) for _ in range(4)]
        loads = [rng.choice([0, 5, 22.5, 23.25, 36.75, 200]) for _ in range(4)]
        rates = [2.0, 2.0, 2.5, 1.5]
        cases.append({"skor": scores, "tunggu": waits, "beban": loads, "laju": rates,
                      "min": 15, "maks": 60, "batasTunggu": 90})
        d = next_phase(dict(enumerate(scores)), dict(enumerate(waits)), max_wait=90,
                       loads=dict(enumerate(loads)), discharge_rates=dict(enumerate(rates)))
        expected.append({"lengan": d["arm"], "hijau": d["green"], "alasan": d["reason"]})
    assert node(cases) == expected


def test_rejects_invalid_phase():
    """Batas hijau juga berlaku untuk perintah manual."""
    script = RUN.split("const masuk")[0] + """
      const p = new Percobaan(baca("simulasi"), baca("kedatangan"), 0.2);
      for (const [l, h] of [[0, 14], [0, 61], [0, 15.5], [4, 20], [0, NaN]]) {
        try { p.jalankan(l, h, "manual"); console.log("lolos"); } catch { }
      }
      console.log(p.t, p.fase.length);"""
    done = subprocess.run(["node", "-e", script], capture_output=True, text=True, encoding="utf-8")
    assert done.stdout.split() == ["0", "0"], done.stdout + done.stderr


def test_page_uses_the_same_limits():
    page = Path("web/js/operator.js").read_text(encoding="utf-8")
    assert f"const RENTANG = [{CONFIG_LIMITS[0]}, {CONFIG_LIMITS[1]}];" in page
