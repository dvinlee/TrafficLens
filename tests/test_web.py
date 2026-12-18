"""Tes ekspor dan halaman statis web/ (tanpa YOLO dan tanpa browser)."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

import ekspor_web
from src.density import density_level
from src.simulation import fixed_light

WEB = Path("web")
SOURCE = "https://github.com/dvinlee/TrafficLens"  # tautan kode sumber, kewajiban AGPL-3.0
HTML = (WEB / "index.html").read_text(encoding="utf-8")
CSS = (WEB / "style.css").read_text(encoding="utf-8")
LOGIN = (WEB / "login.html").read_text(encoding="utf-8")
SCRIPTS = {p.name: p.read_text(encoding="utf-8") for p in (WEB / "js").glob("*.js")}
OPERATOR = re.search(r"const ISI_OPERATOR = `(.*?)`;", SCRIPTS["operator.js"], re.S)[1]


def data(name):
    return json.loads((WEB / "data" / f"{name}.json").read_text(encoding="utf-8"))


# --- data sama dengan hasil yang sudah ada --------------------------------
needs_results = pytest.mark.skipif(not Path("hasil/simulasi/hasil.json").exists(),
                                   reason="hasil/ tidak ikut di repo publik")


@needs_results
def test_simulation_matches_w4():
    saved = json.loads(Path("hasil/simulasi/hasil.json").read_text(encoding="utf-8"))
    results = {0.2: saved["main"], **{x["f"]: x for x in saved["f"] if x["f"] != 0.2}}
    sim = data("simulasi")
    assert [b["f"] for b in sim["beban"]] == sorted(results)
    for load in sim["beban"]:
        for name, light in load["lampu"].items():
            assert light["tunggu"] == round(results[load["f"]][name]["wait"], 2)
        assert load["tetap_terbaik"] == results[load["f"]]["best_green"]


@pytest.mark.parametrize("name", ["jejak_015", "jejak_020", "jejak_025"])
def test_trace_is_complete(name):
    sim = data("simulasi")
    for light in data(name)["lampu"].values():
        assert len(light["antrean"]) == len(light["beban"]) == sim["detik"]
        end = 0
        for phase in light["fase"]:
            assert phase["mulai"] == end
            end += phase["hijau"] + sim["kuning"] + sim["semua_merah"]
        assert end >= sim["detik"] > light["fase"][-1]["mulai"]


@needs_results
def test_evaluation_and_forecast_are_copies():
    test = json.loads(Path("hasil/evaluasi/uji.json").read_text(encoding="utf-8"))
    repeat = json.loads(Path("hasil/evaluasi/konsistensi.json").read_text(encoding="utf-8"))
    forecast = json.loads(Path("hasil/prediksi/hasil.json").read_text(encoding="utf-8"))["main"]
    summary = json.loads(Path("hasil/evaluasi/ringkasan.json").read_text(encoding="utf-8"))
    assert summary["uji"]["levels"] == test["levels"]
    assert summary["konsistensi"] == repeat
    assert data("prediksi")["mae"] == forecast["mae"]
    assert data("prediksi")["data"] == forecast["truth"]


def test_video_counts_use_approved_thresholds():
    clips = {c["klip"]: c for c in data("klip")["klip"]}
    low, high = data("klip")["ambang"]
    assert (low, high) == (0.2, 0.4)
    detection = data("deteksi")
    weights = [data("klip")["bobot"][k] for k in detection["kelas"]]
    assert set(detection["klip"]) == set(clips) == {"k01", "k02", "k03", "k04"}
    for name, d in detection["klip"].items():
        assert len(d["hitungan"]) == len(d["S"]) == 225
        scores = np.array(d["hitungan"]) @ weights / clips[name]["C"]
        assert np.allclose(scores, d["S"], atol=5e-4)
        assert [density_level(s, low, high) for s in scores] == d["tingkat"]
        # replay kotak memakai kotak yang sama dengan hitungannya
        assert len(d["kotak"]) == 225 and len(d["roi"]) >= 3
        for boxes, counts in zip(d["kotak"], d["hitungan"]):
            assert [sum(b[6] for b in boxes if b[0] == k) for k in range(4)] == counts


def test_data_copies_for_file_pages_are_identical():
    """file:// tidak boleh membaca JSON, jadi tiap data punya salinan .js dengan isi yang sama."""
    names = {p.stem for p in (WEB / "data").glob("*.json")}
    assert names == {p.stem for p in (WEB / "data").glob("*.js")}
    for name in names:
        text = (WEB / "data" / f"{name}.js").read_text(encoding="utf-8")
        head = f'dataLuring["{name}"]='
        assert text.startswith(head) and json.loads(text[len(head):].rstrip().rstrip(";")) == data(name)


def test_trace_stops_when_wait_differs():
    arms = [{"name": "a", "lanes": 1, "capacity": 10}]
    config = {"kuning": 1, "semua_merah": 1, "mu_per_lajur": 0.5}
    arrivals = np.zeros((10, 1, 4))
    arrivals[0, 0, 0] = 2  # 2 mobil; keluar 0,5 per detik: antrean 1,5 + 1 + 0,5 = 3
    result = ekspor_web.trace(arrivals, arms, fixed_light(arms, 5), config, expected=1.5)
    assert result["antrean"][:4] == [[15], [10], [5], [0]]
    assert [p["mulai"] for p in result["fase"]] == [0, 7]
    with pytest.raises(ValueError, match="berbeda dari hasil W4"):
        ekspor_web.trace(arrivals, arms, fixed_light(arms, 5), config, expected=1.6)


def test_unknown_source_stays_empty():
    sources = json.loads(Path("data/klip/sumber.json").read_text(encoding="utf-8"))["klip"]
    assert {f"{c['klip']}.mp4": c["sumber"] for c in data("klip")["klip"]} == sources


def test_every_clip_has_its_own_source_link():
    """Tautan k01 dan k04 pernah tertukar, jadi channel dan tautannya dijaga di sini."""
    sources = json.loads(Path("data/klip/sumber.json").read_text(encoding="utf-8"))["klip"]
    assert {clip: (s["channel"], s["tautan"]) for clip, s in sources.items()} == {
        "k01.mp4": ("NV4RE", "https://youtu.be/zxKFAsQzmTY"), "k02.mp4": ("NV4RE", "https://youtu.be/HbCRYokpqvs"),
        "k03.mp4": ("NV4RE", "https://youtu.be/NMiODkKuMM4"), "k04.mp4": ("Karol Majek", "https://youtu.be/MNn9qKG2UFI")}
    for s in sources.values():
        assert s["bukti"] is None or (Path("docs/sumber_data") / s["bukti"]).is_file()
    # bukti dirujuk dari kredit, dan yang belum ada dikatakan belum ada
    assert "/blob/main/docs/sumber_data/" in SCRIPTS["halaman.js"] and "belum ada" in SCRIPTS["halaman.js"]


# --- halaman --------------------------------------------------------------
def page(name):
    if name == "operator":  # dipasang operator.js, hanya untuk akun operator
        return OPERATOR
    return re.search(rf'<section class="page" id="{name}">(.*?)</section>', HTML, re.S)[1]


@pytest.mark.parametrize("name, labels", [
    ("dashboard", ["SIMULASI"]), ("deteksi", ["Bukan ukuran akurasi"]),
    ("kendali", ["SIMULASI", "ASUMSI"]), ("simulasi", ["SIMULASI", "ASUMSI"]),
    ("prediksi", ["DATA SINTETIS", "DATA CONTOH"]),
    ("operator", ["SIMULASI", "PERCOBAAN"]),
    ("sendiri", ["PERCOBAAN", "Bukan ukuran akurasi"]),
    ("kamera", ["PERCOBAAN", "Bukan ukuran akurasi"]),
])
def test_labels(name, labels):
    found = re.findall(r'<span class="label [^"]*">([^<]+)</span>', page(name).split("</header>")[0])
    assert found == labels


def test_evaluation_lives_in_the_report():
    """Evaluasi tidak tampil di web; halamannya menunjuk ke laporan."""
    assert not (WEB / "data" / "evaluasi.json").exists()
    assert 'id="evaluasi"' not in HTML and "#evaluasi" not in HTML + "".join(SCRIPTS.values())
    assert "Hasil evaluasi lengkap ada di laporan proyek." in page("deteksi")
    assert "Tingkat kepadatan ini belum andal; lihat laporan proyek." in page("deteksi")


def test_own_video_page_states_its_limits():
    text = page("sendiri")
    for sentence in ("Deteksi nyata; lampu simulasi; tingkat kepadatan perkiraan, belum andal.",
                     "Kedatangan dari deteksi nyata; antrean dan lampu simulasi.",
                     "Tingkat kepadatan ini belum andal; lihat laporan proyek.",
                     "Video dan frame tidak dikirim atau disimpan di server mana pun",
                     "CCTV publik tidak didukung", "bukan antrean yang berhenti"):
        assert sentence in text, sentence
    script = SCRIPTS["sendiri.js"]
    assert "const MUAT_PER_LAJUR = 5; // SEMENTARA" in script and ">SEMENTARA</span>" in script
    assert "Berapa mobil yang muat di ROI saat penuh?" in script
    assert "T: berapa detik satu kendaraan melintasi ROI?" in script
    assert "const LENGAN_MIN = 2, LENGAN_MAKS = 4;" in script and "LAMA_MAKS = 60;" in script
    # tidak ada satu pun bagian yang bisa mengirim data keluar
    for name in ("sendiri.js", "kamera.js", "langsung.js", "langsung_inti.js", "mesin.js", "deteksi_inti.js", "deteksi_kerja.js"):
        assert not re.search(r"fetch\(|XMLHttpRequest|sendBeacon|WebSocket|RTCPeer|MediaRecorder", SCRIPTS[name]), name


def test_camera_page_states_its_limits():
    text = page("kamera")
    for sentence in ("Deteksi nyata; lampu simulasi; tingkat kepadatan perkiraan, belum andal.",
                     "Kedatangan dari deteksi nyata; antrean dan lampu simulasi.",
                     "Tingkat kepadatan ini belum andal; lihat laporan proyek.",
                     "Gambarnya tidak direkam, disimpan, atau dikirim ke server mana pun",
                     "Mengapa CCTV publik tidak didukung?", "dilarang membaca siaran dari situs lain", "server perantara",
                     "Izin memakai siarannya juga belum pasti", "HTTPS atau localhost",
                     "Satu kamera menjadi satu lengan", "frame yang tidak sempat dideteksi dilewati"):
        assert sentence in text, sentence
    script = SCRIPTS["kamera.js"]
    assert "audio: false" in script and "j.stop()" in script
    assert "Satu kamera hanya untuk satu lengan" in script
    # kamera dimatikan saat pindah halaman
    assert "dimatikan saat Anda meninggalkan halaman ini" in SCRIPTS["sendiri.js"]


def test_both_live_pages_have_every_part():
    """Kedua halaman disusun fungsi yang sama, jadi bagian halamannya harus sama lengkap."""
    used = set(re.findall(r'bagian\("([A-Za-z]+)"\)', SCRIPTS["sendiri.js"])) | {"Lengan", "Sisi", "Lama"}
    for name, prefix in (("sendiri", "sen"), ("kamera", "kam")):
        assert f'halamanLengan("{name}", "{prefix}"' in SCRIPTS["sendiri.js"]
        assert set(re.findall(rf'id="{prefix}([A-Z][a-z]+)"', page(name))) == used


def test_live_intersection_controls():
    """Kecepatan 1x/2x/4x, dan pindah ke "proses dulu" dengan pesan kalau perangkat terlalu lambat."""
    script = SCRIPTS["langsung.js"]
    assert "const CEPAT = [1, 2, 4];" in script
    assert "terlalu lambat untuk ${apa}" in script and "mendeteksi sambil memutar ${this.sumber}" in script and "lalu diputar tersinkron" in script
    assert 'id="senLangsung"' in page("sendiri") and "aturanLampu(sim)" in SCRIPTS["sendiri.js"]
    # dipakai dua halaman: tidak boleh bergantung pada salah satunya
    assert '("sen' not in script and '("kam' not in script and "LENGAN_MAKS" not in script


def test_browser_detection_files_are_local():
    worker = SCRIPTS["deteksi_kerja.js"]
    for path in ("pustaka/ort.wasm.min.js", "pustaka/ort-wasm-simd-threaded.mjs", "pustaka/ort-wasm-simd-threaded.wasm",
                 "pustaka/LICENSE", "model/yolo11n.onnx", "sw.js"):
        assert (WEB / path).is_file(), path
    assert '"../pustaka/ort.wasm.min.js"' in worker and '"../model/yolo11n.onnx"' in worker
    assert 'executionProviders: ["wasm"]' in worker


def test_youtube_embed_follows_the_rules():
    """Pemutar tidak ditutupi, hanya satu, mengirim Referer, dan hanya 15 detik pertama."""
    script, text = SCRIPTS["klip.js"], page("deteksi")
    assert "start: 0, end: lama" in script and "lama: det.detik" in SCRIPTS["halaman.js"]
    assert data("deteksi")["detik"] == ekspor_web.VIDEO_SECONDS == 15
    assert "getCurrentTime()" in script and "mute()" in script
    everything = HTML + CSS + "".join(SCRIPTS.values())
    assert not re.search(r"no-?referrer(?!-when)", everything, re.I)
    assert '<meta name="referrer" content="strict-origin-when-cross-origin">' in HTML
    assert 'referrerPolicy: "strict-origin-when-cross-origin"' in script
    # satu tempat pemutar yang isinya selalu diganti, tidak pernah ditambah; tanpa autoplay di alamatnya
    assert everything.count('createElement("iframe")') == 1 and "<iframe" not in HTML
    assert "wadah.replaceChildren(iframe)" in script and "autoplay: 1" not in script
    # tempat pemutarnya kosong di HTML, dan replaynya kanvas terpisah di kolom lain
    assert '<div class="tempat-pemutar" id="detPemutar"></div></div>' in text
    assert text.index('id="detPemutar"') < text.index('id="detReplay"')
    rules = re.findall(r"\.tempat-pemutar[^{]*\{([^}]*)\}", CSS)
    assert "min-height: 200px" in rules[0] and not any(re.search("radius|overflow|opacity|filter|transform", r) for r in rules)


def test_clips_fall_back_to_replay():
    """file://, tanpa internet, dan embed yang ditolak: replay kotak saja, dengan alasannya."""
    script, pages = SCRIPTS["klip.js"], SCRIPTS["halaman.js"]
    for text in ('location.protocol === "file:"', "navigator.onLine", "101:", "150:", "153:", "Pemutar YouTube tidak bisa dimuat",
                 "Pemutar YouTube tidak merespons"):
        assert text in script, text
    assert "Yang diputar di sini replay kotaknya saja, tanpa gambar videonya." in pages
    assert "Diputar dari YouTube pemiliknya; tidak disimpan di situs ini." in pages
    # YouTube tidak bisa tampil di halaman terisolasi, kecuali iframe-nya credentialless
    assert "iframe.credentialless = true" in script and 'searchParams.has("youtube")' in (WEB / "sw.js").read_text(encoding="utf-8")


def test_about_dialog():
    about = re.search(r'<dialog id="tentang".*?</dialog>', HTML, re.S)[0]
    for text in ("rototipe", "bukan pengendali lampu sungguhan", "bukan rekaman Indonesia", "simulasi",
                 "data sintetis", "AGPL-3.0", SOURCE, "milik pembuatnya", "Hasil evaluasi lengkap ada di laporan proyek."):
        assert text in about, text
    # kredit (channel, tautan, izin) tampil di jendela ini dan di halaman Deteksi
    assert SCRIPTS["halaman.js"].count("kredit(") == 3  # fungsinya dan dua pemakaiannya
    assert 'id="detKredit"' in page("deteksi") and 'id="tentangKredit"' in about


MODES = {"simulasi": ["dashboard", "kendali", "simulasi", "prediksi"],
         "langsung": ["deteksi", "sendiri", "kamera"]}


def test_menu_has_two_separate_modes():
    """Hasil penelitian dan deteksi nyata terpisah di menu, dan tiap bagian punya pitanya."""
    groups = re.findall(r'<div class="nav-grup [a-z]+" data-mode="([a-z]+)".*?</div>', HTML, re.S)
    assert groups == list(MODES)
    for mode, pages in MODES.items():
        group = re.search(rf'data-mode="{mode}" role="group".*?</div>', HTML, re.S)[0]
        assert re.findall(r'href="#([a-z]+)"', group) == pages
        assert f'body[data-mode="{mode}"] .pita-mode' in CSS
    assert "Mode Simulasi" in HTML and "Mode Langsung" in HTML
    bands = dict(re.findall(r'<p class="pita-mode ([a-z]+)">(.*?)</p>', HTML))
    assert "<strong>SIMULASI</strong>" in bands["simulasi"]
    assert "Tidak ada lampu sungguhan yang dikendalikan" in bands["simulasi"]
    assert "<strong>DETEKSI NYATA</strong>" in bands["langsung"]
    assert "Yang nyata hanya deteksi dan hitungan" in bands["langsung"]
    assert "Lampu dan rekomendasinya tetap simulasi" in bands["langsung"]
    # klip tidak dideteksi saat itu juga, dan halamannya mengatakannya
    assert "sudah diproses sebelumnya" in page("deteksi")
    assert 'if (!HALAMAN[nama]) nama = ganti ? ganti[1] : "dashboard";' in SCRIPTS["utama.js"]


def test_menu_matches_pages():
    pages = re.findall(r'<section class="page" id="([a-z]+)">', HTML)
    assert pages == MODES["simulasi"] + MODES["langsung"]
    assert re.findall(r'<a class="nav-item[^"]*" href="#([a-z]+)"[^>]*>', HTML) == pages
    assert all(f"{p}: [" in SCRIPTS["utama.js"] for p in pages)


def test_operator_page_is_only_in_its_own_file():
    """Server menolak operator.js untuk akun pengguna, jadi isinya tidak boleh ada di berkas lain."""
    others = HTML + "".join(text for name, text in SCRIPTS.items() if name != "operator.js")
    assert "opBeban" not in others and 'href="#operator"' not in others and "js/operator.js" not in HTML
    assert re.search(r'if \(sesi\.peran === "admin"\) \{\n.*SKRIP_OPERATOR.*\n.*\n.*\n    pasangOperator\(\);', SCRIPTS["utama.js"])
    assert "Pilih peran (simulasi)" not in HTML and "Autentikasi prototipe: dua akun dummy." in SCRIPTS["utama.js"]
    assert "PERCOBAAN, bukan hasil W4" in SCRIPTS["operator.js"]
    assert "bukan standar" in SCRIPTS["operator.js"]


def test_live_detection_is_loaded_only_for_operator():
    """Server menolak berkas Video Sendiri dan Kamera Langsung untuk akun pengguna (test_login.py), jadi
    halaman baru memuatnya setelah tahu yang masuk adalah operator, dan Deteksi Klip tidak memakainya."""
    main, core = SCRIPTS["utama.js"], (WEB / "api" / "_inti.js").read_text(encoding="utf-8")
    admin = json.loads(re.search(r"const SKRIP_OPERATOR = (\[.*?\]);", main)[1])
    assert admin == ["deteksi_inti", "mesin", "langsung_inti", "langsung", "kamera", "sendiri", "operator"]
    loaded = re.findall(r'<script src="js/([a-z_]+)\.js"></script>', HTML)
    # tiap skrip dimuat satu cara saja: index.html, khusus operator, halaman login, atau pekerja deteksi
    assert sorted(loaded + admin + ["login", "deteksi_kerja"]) == sorted(p.stem for p in (WEB / "js").glob("*.js"))
    guarded = re.search(r"const KHUSUS_ADMIN = new Set\(\[(.*?)\]\);", core, re.S)[1]
    assert set(re.findall(r'"([^"]+)"', guarded)) == {f"/js/{n}.js" for n in admin + ["deteksi_kerja"]} | {"/sw.js"}
    assert 'const FOLDER_ADMIN = ["/model", "/pustaka"];' in core
    for name in ("halamanSendiri", "halamanKamera", "new Mesin", "SimpangLangsung", "bukaKamera", "pasangIsolasi"):
        assert not any(name in SCRIPTS[f"{n}.js"] for n in loaded if n != "utama"), name
    assert 'sendiri: ["Video Sendiri", () => halamanSendiri()], kamera: ["Kamera Langsung", () => halamanKamera()]' in main
    # menu dan tautannya tersembunyi sampai sesinya diketahui, lalu dihapus untuk akun pengguna
    for name in ("sendiri", "kamera"):
        assert f'<a class="nav-item" href="#{name}" data-khusus-operator hidden>' in HTML
    assert '<span data-khusus-operator hidden> Untuk deteksi yang berjalan saat itu juga, buka <a href="#sendiri">' in HTML
    assert HTML.count('href="#sendiri"') == 2 and HTML.count('href="#kamera"') == 1
    assert 'querySelectorAll("[data-khusus-operator], #sendiri, #kamera").forEach(e => e.remove())' in main
    assert "Hanya untuk akun operator. ${ganti[0]} tidak tersedia untuk akun pengguna." in main
    assert 'sendiri: ["Video Sendiri", "deteksi"], kamera: ["Kamera Langsung", "deteksi"]' in main


def test_every_used_id_exists():
    ids = set(re.findall(r'\bid="([^"]+)"', HTML + OPERATOR))
    used = set(re.findall(r'(?:ambil|isi|isiKartu|pilihan)\("([A-Za-z]+)"', "".join(SCRIPTS.values())))
    assert used and used <= ids
    login = set(re.findall(r'\be\("([A-Za-z]+)"', SCRIPTS["login.js"]))
    assert login and login <= set(re.findall(r'\bid="([^"]+)"', LOGIN))


def test_no_external_or_absolute_paths():
    """Semua berkas lokal, kecuali pemutar YouTube; jalan di alamat mana pun (Vercel)."""
    youtube = {"klip.js": ["https://www.youtube.com/iframe_api", "https://www.youtube-nocookie.com/embed/${id}?${isian}"]}
    for name, text in {"index.html": HTML, "login.html": LOGIN, "style.css": CSS, **SCRIPTS}.items():
        links = [u for u in re.findall(r"https?://[^\s\"'`)]+", text) if "127.0.0.1" not in u and not u.startswith(SOURCE)]
        assert links == youtube.get(name, []), name
    for target in re.findall(r'(?:src|href)="([^"#]+)"', HTML + LOGIN) + re.findall(r'url\("([^"]+)"\)', CSS):
        if target == SOURCE:
            continue
        assert not target.startswith("/") and (WEB / target).is_file(), target


def test_prototype_values_are_gone():
    text = HTML + "".join(SCRIPTS.values())
    for old in ("mAP@", "Live Detection", "18 / 35 / 55", "120 detik", "Anti-starvation", "illustrative", "NORTH"):
        assert old not in text


def luminance(color):
    channels = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    light, dark = sorted((luminance(a), luminance(b)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def test_text_size_and_contrast():
    sizes = [float(s) for s in re.findall(r"font(?:-size)?:[^;}]*?(\d+(?:\.\d+)?)px", CSS)]
    assert len(sizes) > 20 and min(sizes) >= 14
    c = dict(re.findall(r"--([a-z-]+): (#[0-9a-f]{6})", CSS))
    c["kanvas"] = re.search(r'c\.fillStyle = "(#[0-9a-f]{6})"', SCRIPTS["simpang.js"])[1]
    pairs = [("ink", "bg"), ("muted", "panel"), ("muted", "bg"), ("blue", "panel"), ("blue", "blue-soft"), ("ink", "blue-soft"),
             ("ink", "naik"), ("muted", "naik"), ("ink", "ungu-soft"), ("gelap", "hijau"), ("bg", "ink"),
             ("ink", "kanvas"), ("muted", "kanvas"), ("hijau", "kanvas"), ("kuning", "kanvas"),
             ("nav-teks", "nav"), ("sedang", "nav"), ("blue", "nav"), ("ink", "sedang-soft"), ("ungu", "ungu-soft"), ("blue", "bg"),
             *((t, f"{t}-soft") for t in ("rendah", "sedang", "tinggi"))]
    for text, background in pairs:
        assert contrast(c[text], c[background]) >= 4.5, (text, background)


# --- animasi simpang ------------------------------------------------------
RUN_FLOW = """
const { susunArus } = require("./web/js/simpang.js");
const baca = n => JSON.parse(require("fs").readFileSync(`web/data/${n}.json`, "utf8"));
const sim = baca("simulasi"), datang = baca("kedatangan"), hasil = [];
for (const f of ["015", "020", "025"]) {
  const jejak = baca(`jejak_${f}`);
  for (const [nama, j] of Object.entries(jejak.lampu)) {
    const arus = susunArus(sim, datang, f / 100, (t, i) => j.antrean[t][i] / 10, j.fase, sim.detik);
    hasil.push({ f: f / 100, nama, antrean: j.antrean, fase: j.fase, ...arus });
  }
}
console.log(JSON.stringify(hasil));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="Node tidak terpasang")
def test_animated_vehicles_follow_the_simulation():
    """Kendaraan di gambar = antrean simulasi, lepas hanya saat hijau, dan tunggunya sama dengan W4."""
    out = subprocess.run(["node", "-e", RUN_FLOW], capture_output=True, text=True, check=True).stdout
    waits = {b["f"]: b["lampu"] for b in data("simulasi")["beban"]}
    runs = json.loads(out)
    assert len(runs) == 12
    for run in runs:
        assert run["rata"][-1] == pytest.approx(waits[run["f"]][run["nama"]]["tunggu"], abs=0.06)
        queue = np.array(run["antrean"]) / 10
        for i, arm in enumerate(run["lengan"]):
            arrive, leave = np.array(arm["tiba"]), np.array(arm["lepas"])
            assert (np.diff(arrive) >= 0).all() and (np.diff(leave) >= 0).all()
            assert (leave >= arrive[:len(leave)]).all()
            ends = np.arange(1, len(queue) + 1)
            drawn = np.searchsorted(arrive, ends, "right") - np.searchsorted(leave, ends, "right")
            assert np.abs(drawn - queue[:, i]).max() <= 1.11
            green = [(p["mulai"], p["mulai"] + p["hijau"]) for p in run["fase"] if p["lengan"] == i]
            starts = np.array([a for a, _ in green])
            phase = np.searchsorted(starts, leave, "right") - 1
            assert (phase >= 0).all() and (leave <= np.array([b for _, b in green])[phase]).all()


# --- media ----------------------------------------------------------------
def test_only_hosted_videos_can_enter_git():
    files = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], capture_output=True,
                           text=True, check=True).stdout.splitlines()
    videos = {f for f in files if Path(f).suffix.lower() in (".mp4", ".webm", ".mov", ".avi", ".mkv")}
    sources = json.loads(Path("data/klip/sumber.json").read_text(encoding="utf-8"))["klip"]
    # klip yang diputar dari YouTube atau disembunyikan tidak boleh ada di git
    assert videos <= {f"web/media/{clip}" for clip, s in sources.items() if s["tampil"] and s["putar"] == "situs"}
    assert {s["putar"] for s in sources.values()} <= {"youtube", "situs"}
    for clip, d in data("deteksi")["klip"].items():
        assert (d["berkas"] == f"media/{clip}.mp4") == (sources[f"{clip}.mp4"]["putar"] == "situs")
    for f in videos:
        assert Path(f).stat().st_size <= ekspor_web.MAX_BYTES
    pictures = [f for f in files if f.startswith("web/") and Path(f).suffix.lower() in (".jpg", ".jpeg", ".png")]
    assert pictures == []


def test_only_hosted_clips_are_encoded(monkeypatch, tmp_path):
    clips = {c: {"tampil": c != "k04.mp4", "putar": "youtube" if c == "k01.mp4" else "situs"} for c in ekspor_web.CLIPS}
    made, written = [], {}
    monkeypatch.setattr(ekspor_web, "MEDIA", tmp_path)
    monkeypatch.setattr(ekspor_web, "need", lambda path: {"klip": clips} if path.name == "sumber.json"
                        else json.loads(path.read_text(encoding="utf-8")))
    monkeypatch.setattr(ekspor_web, "process_clip", lambda *a: ([], 15, {"hitungan": [[1, 0, 0, 0]]}))
    monkeypatch.setattr(ekspor_web, "check_against_saved", lambda *a: 1)
    monkeypatch.setattr(ekspor_web, "encode", lambda frames, fps, path: (made.append(path.name), path.touch()))
    monkeypatch.setattr(ekspor_web, "write_data", lambda name, data: written.update(data))
    ekspor_web.export_video()
    assert made == ["k02.mp4", "k03.mp4"]
    assert [c for c, d in written["klip"].items() if d["berkas"] is None] == ["k01", "k04"]
    assert set(written["klip"]) == {"k01", "k02", "k03", "k04"}
    assert "if (!sumber.tampil)" in SCRIPTS["halaman.js"]


# --- lisensi --------------------------------------------------------------
def test_license_and_exceptions():
    assert Path("LICENSE").read_text(encoding="utf-8").split("\n")[0].strip() == "GNU AFFERO GENERAL PUBLIC LICENSE"
    notes = Path("LISENSI_PIHAK_KETIGA.md").read_text(encoding="utf-8")
    for text in ("web/media/", "web/fonts/", "web/pustaka/", "web/model/yolo11n.onnx"):
        assert text in notes, text
