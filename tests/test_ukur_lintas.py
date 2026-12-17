import cv2
import numpy as np
import pytest

from ukur_lintas import (CSV_COLUMNS, TYPE_KEYS, FrameReader, Session, append_row,
                         draw_screen, make_row, next_number, read_rows, undo_append)


def baris(clip="k01.mp4", number=1, kind="car", roi="utama", masuk=30, keluar=90, fps=30):
    return make_row(clip, number, kind, 3, roi, masuk, keluar, fps)


def sesi(path, clip="k01.mp4", roi="utama"):
    return Session(path, clip, roi, lanes=3, fps=30)


def ukur(s, masuk, keluar, kind="car"):
    s.mark_in(masuk)
    s.mark_out(keluar)
    return s.save(kind)


# --- isi baris -------------------------------------------------------------
def test_kolom_dan_perhitungan_detik():
    row = make_row("k01.mp4", 4, "truck", 3, "utama", 100, 175, 29.97002997)
    assert list(row) == CSV_COLUMNS
    assert row["masuk_detik"] == "3.34"
    assert row["keluar_detik"] == "5.84"
    assert row["waktu_lintas_detik"] == "2.50"


@pytest.mark.parametrize("ubah, pesan", [
    ({"kind": "becak"}, "becak"),
    ({"keluar": 30}, "harus setelah MASUK"),
    ({"keluar": 10}, "harus setelah MASUK"),
    ({"masuk": -1}, "negatif"),
    ({"fps": 0}, "fps"),
])
def test_baris_salah_ditolak(ubah, pesan):
    with pytest.raises(ValueError, match=pesan):
        baris(**ubah)


def test_lajur_minimal_satu():
    with pytest.raises(ValueError, match="lajur minimal 1"):
        make_row("k01.mp4", 1, "car", 0, "utama", 1, 2, 30)


def test_tombol_jenis():
    assert TYPE_KEYS == {"1": "car", "2": "motorcycle", "3": "bus", "4": "truck"}


# --- menambah baris --------------------------------------------------------
def test_berkas_baru_dapat_header(tmp_path):
    path = tmp_path / "sub" / "w.csv"
    append_row(path, baris())
    rows = read_rows(path)
    assert len(rows) == 1
    assert rows[0]["waktu_lintas_detik"] == "2.00"
    assert path.read_text(encoding="utf-8").splitlines()[0] == ",".join(CSV_COLUMNS)


def test_baris_lama_tidak_berubah_satu_byte_pun(tmp_path):
    path = tmp_path / "w.csv"
    append_row(path, baris())
    lama = path.read_bytes()
    append_row(path, baris(number=2))
    assert path.read_bytes().startswith(lama)
    assert len(read_rows(path)) == 2


def test_baris_terakhir_tanpa_newline_tidak_tergabung(tmp_path):
    path = tmp_path / "w.csv"
    append_row(path, baris())
    path.write_bytes(path.read_bytes().rstrip(b"\r\n"))
    append_row(path, baris(number=2))
    assert [r["kendaraan"] for r in read_rows(path)] == ["1", "2"]


def test_csv_dengan_bom_tetap_terbaca(tmp_path):
    path = tmp_path / "w.csv"
    append_row(path, baris())
    path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
    append_row(path, baris(number=2))
    assert len(read_rows(path)) == 2


def test_kolom_asing_ditolak_dan_berkas_tidak_disentuh(tmp_path):
    path = tmp_path / "w.csv"
    path.write_text(";".join(CSV_COLUMNS) + "\n", encoding="utf-8")
    lama = path.read_bytes()
    with pytest.raises(ValueError, match="tidak sesuai"):
        append_row(path, baris())
    assert path.read_bytes() == lama


# --- nomor kendaraan -------------------------------------------------------
def test_nomor_melanjutkan_per_klip(tmp_path):
    path = tmp_path / "w.csv"
    assert next_number(read_rows(path), "k01.mp4") == 1
    append_row(path, baris(number=7))
    append_row(path, baris(clip="k02.mp4", number=2))
    rows = read_rows(path)
    assert next_number(rows, "k01.mp4") == 8
    assert next_number(rows, "k02.mp4") == 3
    assert next_number(rows, "k03.mp4") == 1


def test_nomor_rusak_ditolak():
    with pytest.raises(ValueError, match="'x'"):
        next_number([{"klip": "k01.mp4", "kendaraan": "x"}], "k01.mp4")


# --- pembatalan ------------------------------------------------------------
def test_undo_mengembalikan_isi_semula(tmp_path):
    path = tmp_path / "w.csv"
    append_row(path, baris())
    lama = path.read_bytes()
    mark = append_row(path, baris(number=2))
    undo_append(path, mark)
    assert path.read_bytes() == lama


def test_undo_ditolak_kalau_berkas_berubah(tmp_path):
    path = tmp_path / "w.csv"
    mark = append_row(path, baris())
    append_row(path, baris(number=2))
    sekarang = path.read_bytes()
    with pytest.raises(ValueError, match="berubah"):
        undo_append(path, mark)
    assert path.read_bytes() == sekarang


# --- sesi ------------------------------------------------------------------
def test_sesi_simpan_dan_hitung(tmp_path):
    path = tmp_path / "w.csv"
    s = sesi(path)
    ukur(s, 10, 70)
    ukur(s, 100, 130, "motorcycle")
    assert s.measured == 2
    assert s.frame_in is None and s.frame_out is None
    assert [(r["kendaraan"], r["jenis"]) for r in read_rows(path)] == [
        ("1", "car"), ("2", "motorcycle")]


def test_sesi_baru_melanjutkan_dan_tidak_menghapus_baris_lama(tmp_path):
    path = tmp_path / "w.csv"
    ukur(sesi(path), 10, 70)
    lama = path.read_bytes()

    s = sesi(path)
    assert s.measured == 1
    with pytest.raises(ValueError, match="Tidak ada baris dari sesi ini"):
        s.undo()
    ukur(s, 200, 260)
    assert read_rows(path)[-1]["kendaraan"] == "2"
    s.undo()
    assert path.read_bytes() == lama
    assert s.measured == 1


def test_undo_beberapa_kali_lalu_nomor_dipakai_lagi(tmp_path):
    path = tmp_path / "w.csv"
    s = sesi(path)
    for i in range(3):
        ukur(s, i * 100, i * 100 + 50)
    s.undo()
    s.undo()
    ukur(s, 900, 950)
    assert [r["kendaraan"] for r in read_rows(path)] == ["1", "2"]


def test_jumlah_terukur_dipisah_per_roi_tapi_nomor_per_klip(tmp_path):
    path = tmp_path / "w.csv"
    ukur(sesi(path, "k04.mp4", "utama"), 10, 70)
    s = sesi(path, "k04.mp4", "kanan")
    assert s.measured == 0
    ukur(s, 10, 70)
    assert s.measured == 1
    assert read_rows(path)[-1]["kendaraan"] == "2"


def test_urutan_tanda(tmp_path):
    s = sesi(tmp_path / "w.csv")
    with pytest.raises(ValueError, match="MASUK"):
        s.mark_out(10)
    with pytest.raises(ValueError, match="dulu"):
        s.save("car")
    s.mark_in(50)
    with pytest.raises(ValueError, match="harus setelah"):
        s.mark_out(50)
    s.mark_out(80)
    s.mark_in(60)  # m menghapus KELUAR yang lama
    assert (s.frame_in, s.frame_out) == (60, None)
    assert not (tmp_path / "w.csv").exists()


def test_gagal_menulis_tanda_tetap_ada(tmp_path, monkeypatch):
    s = sesi(tmp_path / "w.csv")
    s.mark_in(10)
    s.mark_out(70)

    def terkunci(*args):
        raise PermissionError("dipakai Excel")

    with monkeypatch.context() as m:
        m.setattr("ukur_lintas.append_row", terkunci)
        with pytest.raises(PermissionError):
            s.save("car")
    assert (s.frame_in, s.frame_out, s.marks) == (10, 70, [])
    s.save("car")
    assert s.measured == 1


# --- video dan layar (tanpa jendela) ---------------------------------------
def test_pembaca_frame_maju_mundur_dan_batas(tmp_path):
    path = tmp_path / "v.mp4"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 30, (160, 120))
    for i in range(10):
        writer.write(np.full((120, 160, 3), i * 25, np.uint8))
    writer.release()

    r = FrameReader(path)
    try:
        assert r.index == 0
        assert not r.go(-1)
        for i in (1, 2, 1, 0, 9, 8):
            assert r.go(i)
            assert r.index == i
            assert abs(r.frame.mean() - i * 25) < 8
        assert r.go(9)
        assert not r.go(10)  # akhir video: tetap di frame 9
        assert r.index == 9
        assert r.go(8)
        assert abs(r.frame.mean() - 200) < 8
    finally:
        r.close()


def test_panel_tidak_menutupi_gambar(tmp_path):
    frame = np.full((120, 160, 3), 90, np.uint8)
    polygon = np.array([[40, 40], [100, 40], [100, 80]], np.int32)
    screen = draw_screen(frame, polygon, sesi(tmp_path / "w.csv"), 5, True, "pesan")
    assert screen.shape[0] > 120 and screen.shape[1] == 160
    assert (screen[119, :] == 90).all()
    assert (frame == 90).all()  # frame asli tidak diubah
