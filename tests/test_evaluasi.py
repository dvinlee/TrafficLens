import csv
import json

import pytest

import evaluasi
from src.calibration import CALIBRATION_CLIPS, TEST_CLIPS
from tests.test_evaluation import KOLOM, KOLOM_BUTA


def isi_buta(tmp_path, lengkap=True):
    """Hitungan buta palsu: satu mobil lebih banyak daripada YOLO."""
    baris = [KOLOM_BUTA]
    for clip in TEST_CLIPS:
        for i, n in enumerate([1, 5, 9] * 4):
            baris.append(f"{clip},{i * 450},utama,{n + i % 2 + 1 if lengkap else ''},0,0,0")
    (tmp_path / "buta.csv").write_text("\n".join(baris) + "\n", encoding="utf-8")


def buat_proyek(tmp_path, monkeypatch, label_uji="sedang"):
    """Data palsu lengkap di tmp_path; evaluasi.py diarahkan ke sana."""
    with open(tmp_path / "hitung.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(KOLOM)
        for clip in (*CALIBRATION_CLIPS, *TEST_CLIPS):
            for i, label in enumerate(["rendah", "sedang", "tinggi"] * 4):
                n = {"rendah": 1, "sedang": 5, "tinggi": 9}[label] + i % 2
                if clip in TEST_CLIPS and label == "sedang":
                    label = label_uji
                w.writerow([clip, i * 450, "utama", n, 0, 0, 0, n, 0, 0, 0, label, "", ""])
    (tmp_path / "c.json").write_text(json.dumps({"kapasitas": {
        c: {"utama": 10} for c in (*CALIBRATION_CLIPS, *TEST_CLIPS)}}), encoding="utf-8")
    monkeypatch.setattr(evaluasi, "ANNOTATIONS", tmp_path / "hitung.csv")
    isi_buta(tmp_path, lengkap=False)
    monkeypatch.setattr(evaluasi, "BLIND_COUNTS", tmp_path / "buta.csv")
    monkeypatch.setattr(evaluasi, "CAPACITIES", tmp_path / "c.json")
    monkeypatch.setattr(evaluasi, "CALIBRATION", tmp_path / "kalibrasi.json")
    monkeypatch.setattr(evaluasi, "OUTPUT_DIR", tmp_path / "hasil")


def setujui(**ubah):
    data = {**evaluasi.read_json(evaluasi.CALIBRATION), "status": evaluasi.APPROVED, **ubah}
    evaluasi.write_json(evaluasi.CALIBRATION, data)


def test_urutan_lengkap(tmp_path, monkeypatch):
    buat_proyek(tmp_path, monkeypatch)
    evaluasi.command_detection()
    evaluasi.command_calibration()
    teks = evaluasi.write_report().read_text(encoding="utf-8")
    assert "Belum dijalankan" in teks and "Status ambang: usulan" in teks
    assert "Belum tersedia" in teks and "24 dari 24 baris masih kosong" in teks
    setujui()
    isi_buta(tmp_path)
    evaluasi.command_detection()
    evaluasi.command_test()
    teks = evaluasi.write_report().read_text(encoding="utf-8")
    assert "Belum tersedia" not in teks
    buta = evaluasi.read_json(evaluasi.OUTPUT_DIR / "deteksi.json")["blind"]
    assert buta["table"]["gabungan"]["total"]["bias"] == -1
    assert "Belum dijalankan" not in teks and "Status ambang: disetujui" in teks
    hasil = evaluasi.read_json(evaluasi.OUTPUT_DIR / "uji.json")
    assert hasil["levels"]["yolo"]["gabungan"]["accuracy"] == 1
    for nama in ("selisih_hitungan", "skor_kalibrasi", "confusion_kalibrasi",
                 "skor_uji", "confusion_uji"):
        assert f"({nama}.png)" in teks
        assert (evaluasi.OUTPUT_DIR / f"{nama}.png").stat().st_size > 1000


def test_konsistensi_tidak_mengubah_hasil_uji(tmp_path, monkeypatch):
    buat_proyek(tmp_path, monkeypatch)
    isi_buta(tmp_path)
    evaluasi.command_calibration()
    setujui()
    evaluasi.command_test()
    with pytest.raises(ValueError, match="masih kosong"):
        evaluasi.command_consistency()
    assert "konsistensi rater belum diukur" in evaluasi.write_report().read_text(encoding="utf-8")

    path = tmp_path / "hitung.csv"
    teks = path.read_text(encoding="utf-8")
    teks = teks.replace("rendah,,", "rendah,rendah,", 3).replace("sedang,,", "sedang,rendah,", 1)
    path.write_text(teks, encoding="utf-8")
    sebelum = (evaluasi.OUTPUT_DIR / "uji.json").read_bytes()
    evaluasi.command_consistency()
    assert (evaluasi.OUTPUT_DIR / "uji.json").read_bytes() == sebelum
    laporan = evaluasi.write_report().read_text(encoding="utf-8")
    assert "3 dari 4 (75,0%)" in laporan and "Cohen's kappa" in laporan
    assert "tidak dilakukan dalam kondisi yang sama" in laporan
    assert "lebih rendah 1 kali dan lebih tinggi 0 kali" in laporan


def test_kalibrasi_tidak_membaca_label_klip_uji(tmp_path, monkeypatch):
    # label klip uji sengaja tidak sah: kalibrasi tetap harus berjalan
    buat_proyek(tmp_path, monkeypatch, label_uji="TIDAK SAH")
    evaluasi.command_calibration()
    hasil = evaluasi.read_json(evaluasi.OUTPUT_DIR / "kalibrasi.json")
    assert {p["clip"] for p in hasil["points"]} == set(CALIBRATION_CLIPS)


def test_uji_ditolak_sebelum_disetujui(tmp_path, monkeypatch):
    buat_proyek(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="Belum ada kalibrasi"):
        evaluasi.command_test()
    evaluasi.command_calibration()
    with pytest.raises(ValueError, match="belum disetujui"):
        evaluasi.command_test()
    assert not (evaluasi.OUTPUT_DIR / "uji.json").exists()


def test_uji_ditolak_sebelum_hitungan_buta_lengkap(tmp_path, monkeypatch):
    buat_proyek(tmp_path, monkeypatch)
    evaluasi.command_calibration()
    setujui()
    with pytest.raises(ValueError, match="belum lengkap"):
        evaluasi.command_test()
    assert not (evaluasi.OUTPUT_DIR / "uji.json").exists()


def test_kalibrasi_memakai_hitungan_yolo(tmp_path, monkeypatch):
    buat_proyek(tmp_path, monkeypatch)
    rows = evaluasi.read_annotations(evaluasi.ANNOTATIONS, clips=CALIBRATION_CLIPS)
    diubah = [{**r, "manual": {**r["manual"], "car": 0}} for r in rows]
    c = evaluasi.load_capacities(evaluasi.CAPACITIES)
    assert evaluasi.run_calibration(diubah, c) == evaluasi.run_calibration(rows, c)


def test_ambang_yang_disetujui_tidak_ditimpa(tmp_path, monkeypatch):
    buat_proyek(tmp_path, monkeypatch)
    evaluasi.command_calibration()
    setujui()
    with pytest.raises(ValueError, match="sudah disetujui"):
        evaluasi.command_calibration()


def test_uji_ulang_dengan_ambang_lain_ditolak(tmp_path, monkeypatch):
    buat_proyek(tmp_path, monkeypatch)
    isi_buta(tmp_path)
    evaluasi.command_calibration()
    setujui()
    evaluasi.command_test()
    evaluasi.command_test()  # parameter sama: boleh diulang
    setujui(low=0.123)
    with pytest.raises(ValueError, match="sudah pernah dipakai"):
        evaluasi.command_test()


def test_laporan_memperingatkan_kalau_manual_hanya_salinan():
    salinan = evaluasi.copied_note({"identical": 95, "n": 97})
    assert "tidak bisa dipakai sebagai ukuran akurasi" in salinan and "95 dari 97" in salinan
    terpisah = evaluasi.copied_note({"identical": 40, "n": 97})
    assert "tidak bisa dipakai" not in terpisah and "40 dari 97" in terpisah


def test_format_angka():
    assert evaluasi.number(1.5) == "1,50"
    assert evaluasi.number(None) == "-"
    assert evaluasi.percent(0.8571) == "85,7%"
