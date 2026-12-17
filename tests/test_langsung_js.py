"""Mode Simpang Langsung: antrean, lampu, dan laju frame (butuh Node)."""

import json
import random
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from src.controller import ALL_RED, DISCHARGE_PER_LANE, G_MAX, G_MIN, MAX_WAIT, YELLOW
from src.simulation import adaptive_light, arm_loads, fixed_share, run_queue

JS = Path("web/js")
SIM = json.loads(Path("web/data/simulasi.json").read_text(encoding="utf-8"))
CLASSES = ["car", "motorcycle", "bus", "truck"]
ARMS = [{"name": "a", "lanes": 4, "capacity": 28}, {"name": "b", "lanes": 2, "capacity": 10},
        {"name": "c", "lanes": 3, "capacity": 15}]
CROSSING, SECONDS = [7, 9.4, 6], 1800
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node tidak terpasang")

# Ketiga berkas digabung dalam satu lingkup, seperti di halaman.
SCRIPTS = "\n".join((JS / name).read_text(encoding="utf-8") for name in ("kendali.js", "simpang.js", "langsung_inti.js"))
RUN = SCRIPTS + """
const { sim, isian, f } = JSON.parse(require("fs").readFileSync(0, "utf8"));
const s = new SimulasiLangsung(sim, isian[0].length), antrean = [], lampu = [];
isian.forEach((x, t) => { s.detik(x, f); antrean.push(s.antrean.map(a => [...a])); lampu.push(s.lampu(t)); });
console.log(JSON.stringify({ antrean, lampu, catatan: s.catatan, lengan: s.lengan }));
"""


def node(tmp_path, code, data=None):
    script = tmp_path / "jalan.js"
    script.write_text(code, encoding="utf-8")
    done = subprocess.run(["node", str(script)], capture_output=True, text=True, encoding="utf-8", input=json.dumps(data))
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@pytest.fixture(scope="module", params=[1, 0.2])
def run(request, tmp_path_factory):
    """30 menit dengan hitungan yang berubah tiap detik, termasuk saat semua ROI kosong."""
    rng = random.Random(42)
    counts = [[{c: 0 if (s // 60) % 7 in (0, 3, 4) else rng.choice([0, 0, 0, 1, 2, 4]) for c in CLASSES}
               for _ in ARMS] for s in range(SECONDS)]
    readings = [[{"jumlah": arm, "T": t, "lajur": a["lanes"], "kapasitas": a["capacity"]}
                 for arm, t, a in zip(second, CROSSING, ARMS)] for second in counts]
    result = node(tmp_path_factory.mktemp("langsung"), RUN, {"sim": SIM, "isian": readings, "f": request.param})
    arrivals = np.array([[[arm[c] for c in CLASSES] for arm in second] for second in counts], float)
    return {**result, "f": request.param, "arrivals": arrivals / np.array(CROSSING)[None, :, None] * request.param}


def test_queue_and_phases_equal_w4_model(run):
    """Antrean tiap detik dan semua keputusan sama dengan run_queue() yang dipakai W4."""
    light = adaptive_light(ARMS, "B", DISCHARGE_PER_LANE, G_MIN, G_MAX, MAX_WAIT)
    history, phases, _ = run_queue(run["arrivals"], ARMS, light, DISCHARGE_PER_LANE, YELLOW, ALL_RED)
    assert np.allclose(run["antrean"], history, rtol=0, atol=1e-9)
    assert [(ARMS[p["lengan"]]["name"], p["hijau"], p["alasan"]) for p in run["catatan"]] == phases
    assert {p[2] for p in phases} >= {"skor_tertinggi", "semua_nol"}
    assert run["f"] < 1 or len({p[1] for p in phases}) > 2  # beban penuh: lama hijaunya beragam


def test_light_never_cuts_a_running_green(run):
    """Tiap fase menghitung mundur penuh: hijau minimal 15, kuning 3, lalu semua merah 2."""
    for phase in run["catatan"][:-1]:
        steps = run["lampu"][phase["mulai"]:phase["mulai"] + phase["hijau"] + YELLOW + ALL_RED]
        assert G_MIN <= phase["hijau"] <= G_MAX
        expected = [("hijau", phase["hijau"]), ("kuning", YELLOW), ("merah", ALL_RED)]
        assert [(s["tahap"], s["sisa"]) for s in steps] == [(n, left) for n, total in expected for left in range(total, 0, -1)]


def test_drawn_vehicles_follow_the_queue(run):
    """Kendaraan di gambar = antrean simulasi, dan hanya lepas saat lengannya hijau."""
    queue, ends = np.array(run["antrean"]).sum(axis=2), np.arange(1, SECONDS + 1)
    for i, arm in enumerate(run["lengan"]):
        arrive, leave = np.array(arm["tiba"]), np.array(arm["lepas"])
        assert len(arm["muncul"]) == len(arm["kelas"]) == len(arrive) > 100
        assert (np.diff(arrive) >= 0).all() and (np.diff(leave) >= 0).all() and (leave >= arrive[:len(leave)]).all()
        drawn = np.searchsorted(arrive, ends, "right") - np.searchsorted(leave, ends, "right")
        assert np.abs(drawn - queue[:, i]).max() <= 1.11
        green = [(p["mulai"], p["mulai"] + p["hijau"]) for p in run["catatan"] if p["lengan"] == i]
        phase = np.searchsorted([a for a, _ in green], leave, "right") - 1
        assert (phase >= 0).all() and (leave <= np.array([b for _, b in green])[phase]).all()


def test_frame_rate_follows_the_device(tmp_path):
    """Naik ke 2 atau 3 frame per detik kalau sempat, dan tetap 1 kalau tidak."""
    cases = [(50, 1, 3, 4), (100, 1, 3, 2), (160, 1, 3, 2), (180, 1, 3, 4), (400, 1, 3, 4), (50, 4, 3, 4), (50, 1, 2, 4), (50, 1, 1, 4)]
    code = SCRIPTS + f"console.log(JSON.stringify({json.dumps(cases)}.map(([ms, v, maks, n]) => lajuFrame(r => n * r, ms, v, maks))));"
    assert node(tmp_path, code) == [3, 3, 2, 1, 1, 1, 2, 1]


def test_rules_shown_on_the_page_come_from_the_controller():
    assert (SIM["hijau_min"], SIM["hijau_maks"], SIM["kuning"], SIM["semua_merah"], SIM["batas_tunggu"], SIM["mu"]) == (
        G_MIN, G_MAX, YELLOW, ALL_RED, MAX_WAIT, DISCHARGE_PER_LANE)
    page = (JS / "langsung.js").read_text(encoding="utf-8")
    rules = page.split("const aturanLampu", 1)[1].split("</p>`;", 1)[0]
    for text in ("sim.kuning", "sim.semua_merah", "sim.batas_tunggu", "sim.hijau_min", "sim.hijau_maks", "ASUMSI",
                 "Hijau yang sedang berjalan tidak pernah dipotong", "dibagi T", "Video tidak bereaksi pada lampu"):
        assert text in rules, text
    # nilai awal T = rata-rata waktu lintas k01 sampai k04, dibulatkan
    own = (JS / "sendiri.js").read_text(encoding="utf-8")
    start = int(re.search(r"const T_AWAL = (\d+),.*// SEMENTARA", own)[1])
    assert start == round(sum(a["T"] for a in SIM["lengan"]) / len(SIM["lengan"]))


def automatic_factor(tmp_path, cases):
    """bagianOtomatis() untuk tiap kasus [beban, T, lajur]."""
    call = f"{json.dumps(cases)}.map(([b, T, l]) => bagianOtomatis({json.dumps(SIM)}, b, T, l))"
    return node(tmp_path, SCRIPTS + f"console.log(JSON.stringify({call}));")


def test_automatic_factor_gives_the_w4_value_for_the_four_clips(tmp_path):
    """Dengan data yang dipakai W4 (satu jam, T terukur), aturannya menghasilkan f = 0,20."""
    saved = json.loads(Path("web/data/kedatangan.json").read_text(encoding="utf-8"))
    counts, crossing = np.array(saved["N"], float), np.array(saved["T"])
    lanes = [a["lajur"] for a in SIM["lengan"]]
    load = (counts @ [SIM["bobot"][c] for c in CLASSES]).mean(axis=0)
    result = automatic_factor(tmp_path, [[load.tolist(), crossing.tolist(), lanes]])[0]
    assert round(result["f"], 2) == SIM["f"] == 0.2
    assert SIM["lengan"][result["padat"]]["nama"] == "k04"
    # bagian-bagiannya sama dengan rumus W4 di Python
    arms = [{"name": a["nama"], "lanes": a["lajur"]} for a in SIM["lengan"]]
    need = max(arm_loads(counts / crossing[None, :, None], arms, DISCHARGE_PER_LANE).values())
    share = fixed_share(SIM["acuan"], len(arms), YELLOW, ALL_RED)
    assert result["perlu"] == pytest.approx(need) and result["jatah"] == pytest.approx(share)
    assert result["f"] == pytest.approx(0.9 * share / need)


def test_automatic_factor_never_raises_arrivals(tmp_path):
    """Jalan sepi atau kosong: f tetap 1. Lengan terpadat dinilai per lajur dan T, bukan hanya isi ROI."""
    quiet, empty, busy = automatic_factor(tmp_path, [
        [[0.5, 0.2], [7, 7], [2, 2]], [[0, 0, 0], [7, 7, 7], [2, 2, 2]], [[8, 6], [7, 7], [4, 1]]])
    assert quiet["f"] == empty["f"] == 1
    assert busy["padat"] == 1 and busy["f"] == pytest.approx(0.9 * (30 / 70) / (6 / 7 / 0.5))


def test_automatic_factor_is_the_default_and_explained():
    page = (JS / "langsung.js").read_text(encoding="utf-8")
    assert re.findall(r'nilai: "(\w+)", teks: "([^"]+)"', page.split("const BAGIAN = ", 1)[1].split("];", 1)[0]) == [
        ("otomatis", "Otomatis (aturan W4)"), ("semua", "100%"), ("manual", "Isi sendiri")]
    assert 'caraF: "otomatis"' in page
    assert "kedatangan diskalakan agar simpang virtual tidak kelebihan beban; lihat laporan" in page
    assert "Masih sementara" in page and "Nilai f adalah ASUMSI" in page
