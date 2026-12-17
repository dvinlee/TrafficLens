"""Ukur waktu lintas ROI (T) secara manual dari klip. Tanpa YOLO.

Contoh:
    python ukur_lintas.py data/klip/k01.mp4 --lajur 3
    python ukur_lintas.py data/klip/k04.mp4 --lajur 2 --roi utama

Tombol di jendela:
    spasi  jeda / lanjut
    d / a  maju / mundur 1 frame (video otomatis dijeda)
    m      tandai MASUK di frame ini
    k      tandai KELUAR di frame ini (video otomatis dijeda)
    1-4    pilih jenis lalu simpan: 1=car 2=motorcycle 3=bus 4=truck
    u      batalkan baris terakhir yang disimpan pada sesi ini
    q      selesai

Tanda m dan k bisa diulang sebelum jenis dipilih; m menghapus tanda KELUAR.

MASUK  = frame pertama saat titik tengah sisi bawah kendaraan ada di dalam ROI.
KELUAR = frame pertama saat titik itu sudah di luar ROI.
Titik yang sama dipakai count_in_roi(), jadi T cocok dengan N pada lambda = N / T.

Hasil ditambahkan ke data/klip/waktu_lintas.csv. Nomor frame mulai dari 0 dan
detik = frame / fps. Baris lama tidak pernah ditulis ulang: baris baru hanya
ditambahkan di akhir berkas, dan u hanya memotong baris dari sesi ini.
"""

import argparse
import csv
import io
import time
from pathlib import Path

import cv2
import numpy as np

from ambil_frame import draw_roi_lines
from src.pipeline import VEHICLE_NAMES
from src.roi import scale_roi
from src.roi_file import DEFAULT_ROI_FILE, rois_for_video

WINDOW = "Ukur waktu lintas ROI"
DEFAULT_CSV = Path("data") / "klip" / "waktu_lintas.csv"
CSV_COLUMNS = ["klip", "kendaraan", "jenis", "lajur_total", "roi", "frame_masuk",
               "frame_keluar", "masuk_detik", "keluar_detik", "waktu_lintas_detik"]
TYPE_KEYS = {str(i): name for i, name in enumerate(VEHICLE_NAMES, start=1)}


# ---------------------------------------------------------------------------
# CSV
# ---------------------------------------------------------------------------
def read_rows(csv_path):
    """Semua baris CSV sebagai list of dict; [] kalau berkas belum ada/kosong.

    Error ValueError kalau kolomnya tidak sesuai, mis. karena disimpan ulang
    oleh Excel dengan pemisah titik koma.
    """
    csv_path = Path(csv_path)
    if not csv_path.exists() or csv_path.stat().st_size == 0:
        return []
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != CSV_COLUMNS:
            raise ValueError(f"Kolom {csv_path} tidak sesuai. Harus: {CSV_COLUMNS}, "
                             f"didapat: {reader.fieldnames}")
        return list(reader)


def next_number(rows, clip):
    """Nomor kendaraan berikutnya untuk klip ini (nomor terbesar + 1)."""
    numbers = []
    for r in rows:
        if r["klip"] == clip:
            try:
                numbers.append(int(r["kendaraan"]))
            except (TypeError, ValueError):
                raise ValueError(f"Nomor kendaraan '{r['kendaraan']}' pada klip "
                                 f"'{clip}' bukan bilangan bulat") from None
    return max(numbers, default=0) + 1


def count_measured(rows, clip, roi):
    """Jumlah kendaraan yang sudah diukur pada klip dan ROI ini."""
    return sum(r["klip"] == clip and r["roi"] == roi for r in rows)


def make_row(clip, number, kind, lanes, roi, frame_in, frame_out, fps):
    """Satu baris CSV. Detik dihitung dari nomor frame, dibulatkan 2 desimal."""
    if kind not in VEHICLE_NAMES:
        raise ValueError(f"Jenis '{kind}' tidak dikenal. Pilihan: {VEHICLE_NAMES}")
    if lanes < 1:
        raise ValueError(f"Jumlah lajur minimal 1, didapat {lanes}")
    if fps <= 0:
        raise ValueError(f"fps harus lebih dari 0, didapat {fps}")
    if frame_in < 0:
        raise ValueError(f"Frame MASUK tidak boleh negatif, didapat {frame_in}")
    if frame_out <= frame_in:
        raise ValueError(f"Frame KELUAR ({frame_out}) harus setelah MASUK ({frame_in})")
    return {
        "klip": clip, "kendaraan": number, "jenis": kind, "lajur_total": lanes,
        "roi": roi, "frame_masuk": frame_in, "frame_keluar": frame_out,
        "masuk_detik": f"{frame_in / fps:.2f}",
        "keluar_detik": f"{frame_out / fps:.2f}",
        "waktu_lintas_detik": f"{(frame_out - frame_in) / fps:.2f}",
    }


def append_row(csv_path, row):
    """Tambahkan satu baris di akhir CSV tanpa menulis ulang isi lama.

    Mengembalikan tanda (posisi, byte) untuk undo_append().
    """
    csv_path = Path(csv_path)
    read_rows(csv_path)  # periksa kolom dulu, sebelum menulis apa pun
    csv_path.parent.mkdir(parents=True, exist_ok=True)

    if not csv_path.exists() or csv_path.stat().st_size == 0:
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=CSV_COLUMNS).writeheader()

    text = io.StringIO(newline="")
    csv.DictWriter(text, fieldnames=CSV_COLUMNS).writerow(row)
    data = text.getvalue().encode("utf-8")
    with open(csv_path, "rb+") as f:
        f.seek(-1, 2)
        if f.read(1) != b"\n":  # baris terakhir belum ditutup (diedit manual)
            data = b"\r\n" + data
        f.seek(0, 2)
        position = f.tell()
        f.write(data)
    return position, data


def undo_append(csv_path, mark):
    """Hapus baris yang ditambahkan append_row(), kalau masih di akhir berkas.

    Error ValueError kalau berkas sudah berubah sejak baris itu ditulis;
    berkasnya tidak disentuh.
    """
    position, data = mark
    with open(csv_path, "rb+") as f:
        f.seek(position)
        if f.read() != data:
            raise ValueError(f"{csv_path} berubah sejak baris terakhir ditulis. "
                             f"Hapus barisnya secara manual")
        f.truncate(position)


# ---------------------------------------------------------------------------
# Satu sesi pengukuran (tanpa jendela, supaya bisa dites)
# ---------------------------------------------------------------------------
class Session:
    """Tanda MASUK/KELUAR yang sedang dibuat dan baris yang sudah disimpan."""

    def __init__(self, csv_path, clip, roi, lanes, fps):
        self.csv_path = Path(csv_path)
        self.clip, self.roi, self.lanes, self.fps = clip, roi, lanes, fps
        self.frame_in = None
        self.frame_out = None
        self.marks = []  # tanda undo untuk baris sesi ini
        self.measured = 0
        self.refresh()

    def refresh(self):
        self.measured = count_measured(read_rows(self.csv_path), self.clip, self.roi)

    def mark_in(self, frame):
        self.frame_in, self.frame_out = frame, None
        return f"MASUK di frame {frame}"

    def mark_out(self, frame):
        if self.frame_in is None:
            raise ValueError("Tandai MASUK (m) dulu")
        if frame <= self.frame_in:
            raise ValueError(f"Frame KELUAR ({frame}) harus setelah MASUK ({self.frame_in})")
        self.frame_out = frame
        return f"KELUAR di frame {frame}. Pilih jenis 1-4"

    def save(self, kind):
        """Simpan pasangan tanda sebagai satu baris. Kalau gagal, tanda tetap ada."""
        if self.frame_in is None or self.frame_out is None:
            raise ValueError("Tandai MASUK (m) dan KELUAR (k) dulu")
        number = next_number(read_rows(self.csv_path), self.clip)
        row = make_row(self.clip, number, kind, self.lanes, self.roi,
                       self.frame_in, self.frame_out, self.fps)
        self.marks.append(append_row(self.csv_path, row))
        self.frame_in = self.frame_out = None
        self.refresh()
        return f"Tersimpan: no. {number} {kind} {row['waktu_lintas_detik']} s"

    def undo(self):
        if not self.marks:
            raise ValueError("Tidak ada baris dari sesi ini yang bisa dibatalkan")
        undo_append(self.csv_path, self.marks[-1])
        self.marks.pop()
        self.refresh()
        return "Baris terakhir dibatalkan"


# ---------------------------------------------------------------------------
# Video dan tampilan
# ---------------------------------------------------------------------------
class FrameReader:
    """Baca frame menurut nomornya. index dan frame = frame yang sedang tampil."""

    def __init__(self, path):
        self.cap = cv2.VideoCapture(str(path))
        if not self.cap.isOpened():
            raise ValueError(f"Video tidak bisa dibuka: {path}")
        self.fps = self.cap.get(cv2.CAP_PROP_FPS)
        if self.fps <= 0:
            raise ValueError(f"fps video tidak terbaca: {path}")
        self.index = -1
        self.frame = None
        self._next = 0  # frame yang akan diberikan cap.read()
        if not self.go(0):
            raise ValueError(f"Frame pertama tidak bisa dibaca: {path}")

    def go(self, index):
        """Pindah ke frame index. False (tetap di frame sekarang) kalau tidak ada."""
        if index < 0:
            return False
        if index != self._next:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, index)
        ok, frame = self.cap.read()
        if not ok:
            self._next = None  # posisi tidak pasti: lompat lagi lain kali
            return False
        self.index, self.frame, self._next = index, frame, index + 1
        return True

    def close(self):
        self.cap.release()


def draw_screen(frame, polygon, session, index, paused, message):
    """Frame + garis ROI, dengan panel teks di BAWAH gambar supaya tepi ROI
    tidak tertutup."""
    image = draw_roi_lines(frame, {session.roi: polygon})
    marks = (f"masuk {'-' if session.frame_in is None else session.frame_in}   "
             f"keluar {'-' if session.frame_out is None else session.frame_out}")
    lines = [
        f"frame {index}   {index / session.fps:.2f} s   {'JEDA' if paused else 'PUTAR'}   {marks}",
        f"terukur {session.measured} (sesi ini {len(session.marks)})   "
        f"{session.clip} / {session.roi} / {session.lanes} lajur",
        message,
        "spasi jeda | a/d -1/+1 | m masuk | k keluar | 1 car 2 motor 3 bus 4 truk | u batal | q selesai",
    ]
    panel = np.zeros((24 * len(lines) + 10, image.shape[1], 3), np.uint8)
    for i, line in enumerate(lines):
        color = (0, 255, 255) if i == 2 else (255, 255, 255)
        cv2.putText(panel, line, (8, 22 + 24 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                    color, 1, cv2.LINE_AA)
    return np.vstack([image, panel])


def run(reader, session, polygon):
    """Putar video dan tangani tombol sampai q ditekan atau jendela ditutup."""
    cv2.namedWindow(WINDOW, cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
    paused = True
    message = "Tekan spasi untuk mulai"
    first = True
    shown = time.perf_counter()  # saat frame sebelumnya tampil
    while True:
        screen = draw_screen(reader.frame, polygon, session, reader.index, paused, message)
        if first:
            cv2.resizeWindow(WINDOW, screen.shape[1], screen.shape[0])
            first = False
        cv2.imshow(WINDOW, screen)

        wait = 30
        if not paused:
            # Kurangi waktu membaca dan menggambar frame supaya mendekati waktu nyata
            wait = max(1, round((shown + 1 / reader.fps - time.perf_counter()) * 1000))
        code = cv2.waitKey(wait)
        shown = time.perf_counter()
        if cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
            break
        key = chr(code & 0xFF).lower() if code != -1 else ""

        try:
            if key == "q":
                break
            elif key == " ":
                paused = not paused
            elif key in ("a", "d"):
                paused = True
                if not reader.go(reader.index + (1 if key == "d" else -1)):
                    message = "Tidak ada frame lagi ke arah itu"
            elif key == "m":
                message = session.mark_in(reader.index)
            elif key == "k":
                paused = True
                message = session.mark_out(reader.index)
            elif key in TYPE_KEYS:
                message = session.save(TYPE_KEYS[key])
                print(message)
            elif key == "u":
                message = session.undo()
                print(message)
        except ValueError as e:
            message = str(e)
            print(message)
        except OSError as e:  # mis. CSV sedang dibuka di Excel
            message = "CSV tidak bisa dibuka. Tutup Excel lalu ulangi"
            print(f"{message}: {e}")

        # Tombol yang tidak menjeda tidak boleh membuat video melompat frame
        if not paused and key == "" and not reader.go(reader.index + 1):
            paused = True
            message = "Akhir video"
    cv2.destroyAllWindows()


def main():
    parser = argparse.ArgumentParser(description="Ukur waktu lintas ROI secara manual (tanpa YOLO).")
    parser.add_argument("path", help="path klip video")
    parser.add_argument("--lajur", type=int, required=True, help="jumlah lajur di dalam ROI")
    parser.add_argument("--roi", default="utama", help="nama ROI di roi.json (bawaan utama)")
    args = parser.parse_args()
    if args.lajur < 1:
        parser.error(f"--lajur minimal 1, didapat {args.lajur}")

    path = Path(args.path)
    if not path.exists():
        parser.error(f"Berkas video tidak ditemukan: {path}")
    try:
        rois_n = rois_for_video(path, DEFAULT_ROI_FILE)
        if args.roi not in rois_n:
            raise ValueError(f"ROI '{args.roi}' tidak ada untuk {path.name}. "
                             f"ROI yang ada: {', '.join(rois_n)}")
        reader = FrameReader(path)
        session = Session(DEFAULT_CSV, path.name, args.roi, args.lajur, reader.fps)
    except (FileNotFoundError, ValueError) as e:
        parser.error(str(e))

    print(f"{path.name}: ROI {args.roi}, {args.lajur} lajur, {reader.fps:.2f} fps. "
          f"Sudah diukur: {session.measured}")
    try:
        run(reader, session, scale_roi(rois_n[args.roi], reader.frame))
    finally:
        reader.close()

    if session.frame_in is not None:
        print("PERINGATAN: tanda terakhir belum disimpan (jenis belum dipilih).")
    print(f"Selesai. {len(session.marks)} baris baru di {DEFAULT_CSV}, "
          f"total {session.measured} kendaraan untuk {path.name} / {args.roi}.")


if __name__ == "__main__":
    main()
