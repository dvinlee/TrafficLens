import csv

import pytest

from src.evaluation import (cohen_kappa, confusion_matrix, count_errors, detection_table, identical_frames,
                            level_metrics, majority_level, read_annotations, read_blind_counts,
                            self_consistency, wilson_interval, with_blind_counts)

KOLOM = ["klip", "frame", "roi", "yolo_car", "yolo_motorcycle", "yolo_bus", "yolo_truck",
         "car", "motorcycle", "bus", "truck", "label_rater1", "label_rater2", "label_rater3"]


def tulis(path, baris):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(KOLOM)
        w.writerows(baris)
    return path


BARIS = [
    ["k01.mp4", 0, "utama", 3, 1, 0, 0, 4, 1, 0, 0, "rendah", "", ""],
    ["k01.mp4", 450, "utama", 5, 0, 0, 1, 5, 2, 0, 0, "sedang", "tinggi", ""],
    ["k02.mp4", 0, "utama", 9, 0, 1, 2, 8, 0, 1, 3, "tinggi", "tinggi", ""],
    ["k04.mp4", 0, "kanan", 0, 0, 0, 0, "", "", "", "", "", "", ""],
]


# --- membaca data ----------------------------------------------------------
def test_baca_mengabaikan_roi_kanan(tmp_path):
    rows = read_annotations(tulis(tmp_path / "a.csv", BARIS))
    assert [(r["clip"], r["frame"]) for r in rows] == [
        ("k01.mp4", 0), ("k01.mp4", 450), ("k02.mp4", 0)]
    assert rows[0]["manual"] == {"car": 4, "motorcycle": 1, "bus": 0, "truck": 0}
    assert rows[0]["yolo"]["car"] == 3
    assert rows[0]["repeat"] is None and rows[1]["repeat"] == "tinggi"


def test_klip_di_luar_pilihan_tidak_dibaca(tmp_path):
    rusak = ["k02.mp4", 9, "utama", 1, 0, 0, 0, "x", 0, 0, 0, "rendah", "", ""]
    path = tulis(tmp_path / "a.csv", [BARIS[0], rusak])
    assert len(read_annotations(path, clips=["k01.mp4"])) == 1
    with pytest.raises(ValueError, match="'x'"):
        read_annotations(path)


@pytest.mark.parametrize("kolom, nilai, pesan", [
    (7, "", "car"), (7, "-1", "car"), (7, "2.5", "car"),
    (11, "", "label_rater1"), (11, "Sedang", "Sedang"), (12, "agak", "label_rater2"),
])
def test_isi_salah_ditolak(tmp_path, kolom, nilai, pesan):
    baris = list(BARIS[0])
    baris[kolom] = nilai
    with pytest.raises(ValueError, match=pesan):
        read_annotations(tulis(tmp_path / "a.csv", [baris]))


def test_berkas_tanpa_baris_yang_cocok(tmp_path):
    with pytest.raises(ValueError, match="Tidak ada baris"):
        read_annotations(tulis(tmp_path / "a.csv", BARIS), clips=["k09.mp4"])


# --- hitungan buta ---------------------------------------------------------
KOLOM_BUTA = "klip,frame,roi,car,motorcycle,bus,truck"


def tulis_buta(path, *baris, kolom=KOLOM_BUTA):
    path.write_text("\n".join([kolom, *baris]) + "\n", encoding="utf-8")
    return path


def test_hitungan_buta_menggantikan_manual(tmp_path):
    rows = read_annotations(tulis(tmp_path / "a.csv", BARIS), clips=["k02.mp4"])
    buta = read_blind_counts(tulis_buta(tmp_path / "b.csv", "k02.mp4,0,utama,12,1,0,2"))
    baru = with_blind_counts(rows, buta)
    assert baru[0]["manual"] == {"car": 12, "motorcycle": 1, "bus": 0, "truck": 2}
    assert baru[0]["yolo"] == rows[0]["yolo"] and baru[0]["label"] == "tinggi"
    assert rows[0]["manual"]["car"] == 8  # data asal tidak berubah


def test_hitungan_buta_belum_lengkap(tmp_path):
    path = tulis_buta(tmp_path / "b.csv", "k02.mp4,0,utama,3,0,0,0", "k02.mp4,899,utama,3,,0,0",
                      "k02.mp4,1798,utama,,,,")
    with pytest.raises(ValueError, match="2 dari 3 baris masih kosong"):
        read_blind_counts(path)


@pytest.mark.parametrize("baris, pesan", [
    (["k02.mp4,0,utama,x,0,0,0"], "'x'"),
    (["k02.mp4,0,utama,1,0,0,0", "k02.mp4,0,utama,2,0,0,0"], "ganda"),
])
def test_hitungan_buta_salah(tmp_path, baris, pesan):
    with pytest.raises(ValueError, match=pesan):
        read_blind_counts(tulis_buta(tmp_path / "b.csv", *baris))


def test_hitungan_buta_tidak_boleh_memuat_kolom_yolo(tmp_path):
    path = tulis_buta(tmp_path / "b.csv", "k02.mp4,0,utama,1,0,0,0,1", kolom=KOLOM_BUTA + ",yolo_car")
    with pytest.raises(ValueError, match="tidak sesuai"):
        read_blind_counts(path)


def test_frame_hitungan_buta_harus_cocok(tmp_path):
    rows = read_annotations(tulis(tmp_path / "a.csv", BARIS), clips=["k02.mp4"])
    with pytest.raises(ValueError, match="tidak cocok"):
        with_blind_counts(rows, {("k02.mp4", 5): {}})


# --- W1 --------------------------------------------------------------------
def test_galat_hitungan():
    e = count_errors([4, 10, 0], [3, 12, 2])
    assert e["mae"] == pytest.approx(5 / 3)
    assert e["bias"] == pytest.approx(1)
    assert e["mape"] == pytest.approx(100 * (0.25 + 0.2) / 2)  # frame manual 0 dilewati
    assert (e["n"], e["n_mape"], e["n_zero"]) == (3, 2, 1)
    assert e["wape"] == pytest.approx(100 * 5 / 14)


def test_semua_hitungan_nol():
    e = count_errors([0, 0], [0, 1])
    assert e["mape"] is None and e["wape"] is None
    assert e["mae"] == 0.5


def test_galat_masukan_salah():
    with pytest.raises(ValueError, match="kosong"):
        count_errors([], [])
    with pytest.raises(ValueError, match="berbeda"):
        count_errors([1], [1, 2])


def test_tabel_deteksi(tmp_path):
    t = detection_table(read_annotations(tulis(tmp_path / "a.csv", BARIS)))
    assert list(t) == ["k01.mp4", "k02.mp4", "gabungan"]
    assert t["k01.mp4"]["total"]["mae"] == pytest.approx((1 + 1) / 2)
    assert t["gabungan"]["total"]["n"] == 3
    # salah kelas (truk <-> mobil) tampak per kelas, tidak tampak di total
    assert t["k02.mp4"]["truck"]["mae"] == 1
    assert t["k02.mp4"]["total"]["mae"] == 0


def test_frame_identik_harus_sama_di_semua_kelas(tmp_path):
    sama = ["k01.mp4", 900, "utama", 2, 0, 0, 0, 2, 0, 0, 0, "rendah", "", ""]
    tertukar = ["k01.mp4", 1350, "utama", 1, 0, 0, 1, 2, 0, 0, 0, "rendah", "", ""]  # total sama
    rows = read_annotations(tulis(tmp_path / "a.csv", [sama, tertukar]))
    assert identical_frames(rows) == 1


# --- W2 --------------------------------------------------------------------
def test_confusion_matrix_baris_acuan_kolom_prediksi():
    m = confusion_matrix(["rendah", "rendah", "tinggi"], ["rendah", "sedang", "tinggi"])
    assert m == [[1, 1, 0], [0, 0, 0], [0, 0, 1]]


def test_tingkat_asing_ditolak():
    with pytest.raises(ValueError, match="padat"):
        confusion_matrix(["padat"], ["rendah"])


def test_metrik_tingkat():
    r = level_metrics(["rendah", "rendah", "sedang", "tinggi"],
                      ["rendah", "sedang", "sedang", "tinggi"])
    assert r["accuracy"] == 0.75
    assert r["f1"] == pytest.approx({"rendah": 2 / 3, "sedang": 2 / 3, "tinggi": 1})
    assert r["macro_f1"] == pytest.approx(7 / 9)
    assert r["interval"][0] < 0.75 < r["interval"][1]


def test_tingkat_yang_tidak_muncul_tidak_masuk_macro_f1():
    r = level_metrics(["rendah", "sedang"], ["rendah", "sedang"])
    assert r["f1"]["tinggi"] is None
    assert r["macro_f1"] == 1


def test_tebakan_satu_kelas_punya_macro_f1_rendah():
    acuan = ["rendah"] * 8 + ["sedang"] + ["tinggi"]
    r = level_metrics(acuan, ["rendah"] * 10)
    assert r["accuracy"] == 0.8
    assert r["macro_f1"] == pytest.approx((16 / 18) / 3)


def test_wilson():
    low, high = wilson_interval(8, 10)
    assert (round(low, 3), round(high, 3)) == (0.490, 0.943)
    assert wilson_interval(10, 10)[1] == 1


def test_kelas_terbanyak():
    assert majority_level(["tinggi", "sedang", "tinggi"]) == "tinggi"
    assert majority_level(["tinggi", "rendah"]) == "rendah"


def test_konsistensi_diri(tmp_path):
    rows = read_annotations(tulis(tmp_path / "a.csv", BARIS))
    c = self_consistency(rows)
    assert (c["n"], c["same"], c["percent"]) == (2, 1, 50)
    assert (c["lower"], c["higher"]) == (0, 1)
    assert self_consistency([r for r in rows if r["repeat"] is None]) is None


def test_kappa():
    # contoh hitungan tangan: po = 0,7; pe = (25*30 + 25*20) / 2500 = 0,5
    kappa, (low, high) = cohen_kappa([[20, 5, 0], [10, 15, 0], [0, 0, 0]])
    assert kappa == pytest.approx(0.4)
    assert (low, high) == pytest.approx((0.146, 0.654), abs=1e-3)
    assert cohen_kappa([[2, 0, 0], [0, 3, 0], [0, 0, 1]])[0] == 1
    assert cohen_kappa([[1, 1, 0], [1, 1, 0], [0, 0, 0]])[0] == 0  # setara kebetulan
    assert cohen_kappa([[4, 0, 0], [0, 0, 0], [0, 0, 0]]) == (None, None)
    with pytest.raises(ValueError, match="kosong"):
        cohen_kappa([[0] * 3] * 3)
