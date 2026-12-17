"""Coba process_video() pada satu klip dan simpan gambar beranotasi.

Contoh:
    python jalankan_klip.py data/klip/k04.mp4 --every-n 30 --max-frames 20
    python jalankan_klip.py data/pilot/klip.mp4 --every-n 30 --max-frames 20

ROI dibaca dari data/klip/roi.json (kunci = nama berkas klip). Klip pilot
lama (data/pilot/klip.mp4) tetap memakai ROI pilot kalau tidak ada di roi.json.

Angka yang dicetak adalah keluaran program, BUKAN ukuran akurasi.
"""

import argparse
import time
from pathlib import Path

import cv2

from src.arrivals import read_crossing_times
from src.controller import discharge_rate, next_phase
from src.density import DEFAULT_CAPACITY, density_level
from src.detector import detect, load_model
from src.roi import scale_roi
from src.roi_file import DEFAULT_ROI_FILE, PILOT_VIDEO, rois_for_video
from src.video import process_video
from src.visualize import ROI_COLORS, draw_results

HASIL_DIR = Path("hasil")
CROSSING_TIMES = Path("data") / "klip" / "waktu_lintas.csv"  # sumber jumlah lajur
PILOT_SAME_AS = "k04.mp4"  # klip pilot identik dengan k04


def output_dirs(video_path):
    """Folder gambar beranotasi dan gambar mentah untuk satu klip.

    Klip pilot lama tetap di hasil/pilot/ dan hasil/pilot_mentah/; klip lain
    di hasil/<nama>/ dan hasil/<nama>_mentah/.
    """
    video_path = Path(video_path)
    stem = "pilot" if video_path.resolve() == PILOT_VIDEO.resolve() else video_path.stem
    return HASIL_DIR / stem, HASIL_DIR / f"{stem}_mentah"


def controller_rois(names):
    """ROI yang ditunjukkan ke controller (demonstrasi satu lengan per ROI).

    ROI "utama" + "kanan" (klip pilot/k04) ada di jalur yang SEARAH, jadi hanya
    "utama" yang ditunjukkan. Klip lain: semua ROI, masing-masing terpisah.
    """
    names = list(names)
    if set(names) == {"utama", "kanan"}:
        return ["utama"]
    return names


def lanes_for_video(video_path, roi, path=CROSSING_TIMES):
    """Jumlah lajur ROI dari waktu_lintas.csv, atau None kalau belum dicatat."""
    if not Path(path).exists():
        return None
    video_path = Path(video_path)
    name = PILOT_SAME_AS if video_path.resolve() == PILOT_VIDEO.resolve() else video_path.name
    return read_crossing_times(path, roi).get(name, {}).get("lanes")


def demo_decisions(arm, score, lanes, capacity=DEFAULT_CAPACITY):
    """Keputusan controller untuk SATU lengan dengan tunggu 0 (demonstrasi).

    Mengembalikan {"B": keputusan utama, "A": pembanding}. "B" = None kalau
    jumlah lajur belum diketahui. Gambar atau klip tidak punya antrean, jadi
    semua kendaraan di dalam ROI (skor x C) dianggap sebagai antrean.
    """
    scores, waits = {arm: score}, {arm: 0}
    main = None
    if lanes:
        main = next_phase(scores, waits, loads={arm: score * capacity},
                          discharge_rates={arm: discharge_rate(lanes)})
    return {"B": main, "A": next_phase(scores, waits)}


class SavingDetector:
    """Pembungkus detect(): deteksi, lalu simpan gambar beranotasi tiap frame.

    process_video() tidak mengembalikan kotak, jadi gambar disimpan di sini.
    Nomor frame dihitung dari urutan panggilan: panggilan ke-k (mulai 0) =
    frame k * every_n. Nomor ini dicocokkan dengan frame_indices di akhir.

    Kalau raw_dir diisi, frame yang sama juga disimpan "mentah": hanya garis
    tepi ROI, tanpa kotak, label, titik, atau isian transparan.
    """

    def __init__(self, every_n, rois_n, output_dir, raw_dir=None):
        self.every_n = every_n
        self.rois_n = rois_n
        self.output_dir = output_dir
        self.raw_dir = raw_dir
        self.indices = []
        self.polygons = None

    def __call__(self, frame, conf=0.35, imgsz=960):
        boxes = detect(frame, conf=conf, imgsz=imgsz)

        if self.polygons is None:
            self.polygons = [scale_roi(poly_n, frame) for poly_n in self.rois_n.values()]

        index = len(self.indices) * self.every_n
        self.indices.append(index)

        annotated, _, _ = draw_results(frame, boxes, self.polygons)
        out_path = self.output_dir / f"frame_{index:06d}.jpg"
        if not cv2.imwrite(str(out_path), annotated):
            raise IOError(f"Gagal menyimpan {out_path}")

        if self.raw_dir is not None:
            raw = frame.copy()
            # Rumus tebal garis sama dengan di visualize.draw_results
            thickness = max(2, round(raw.shape[1] / 400))
            for i, polygon in enumerate(self.polygons):
                cv2.polylines(raw, [polygon], True, ROI_COLORS[i % len(ROI_COLORS)], thickness)
            raw_path = self.raw_dir / f"frame_{index:06d}_mentah.jpg"
            if not cv2.imwrite(str(raw_path), raw):
                raise IOError(f"Gagal menyimpan {raw_path}")

        return boxes


def print_table(header, rows):
    widths = [max(len(str(x)) for x in col) for col in zip(header, *rows)]

    def line(values):
        cells = [str(values[0]).ljust(widths[0])]
        cells += [str(v).rjust(w) for v, w in zip(values[1:], widths[1:])]
        return "| " + " | ".join(cells) + " |"

    print(line(header))
    print("|-" + "-|-".join("-" * w for w in widths) + "-|")
    for r in rows:
        print(line(r))


def main():
    parser = argparse.ArgumentParser(description="Coba process_video() pada satu klip.")
    parser.add_argument("path", help="path berkas video")
    parser.add_argument("--roi-file", default=DEFAULT_ROI_FILE,
                        help=f"berkas ROI per klip (bawaan {DEFAULT_ROI_FILE})")
    parser.add_argument("--every-n", type=int, default=30, help="proses tiap N frame (bawaan 30)")
    parser.add_argument("--max-frames", type=int, default=None,
                        help="batas jumlah frame yang DIPROSES (bawaan: sampai video habis)")
    parser.add_argument("--simpan-mentah", action="store_true",
                        help="simpan juga frame tanpa kotak, hanya garis tepi ROI, ke hasil/<nama>_mentah/")
    args = parser.parse_args()

    # ROI dulu, supaya klip tanpa ROI gagal sebelum ada berkas yang dihapus
    try:
        rois_n = rois_for_video(args.path, args.roi_file)
    except (FileNotFoundError, ValueError) as e:
        parser.error(str(e))
    print(f"ROI: {', '.join(rois_n)}")

    output_dir, mentah_dir = output_dirs(args.path)

    # Hapus gambar lama hasil skrip ini saja (pola frame_*.jpg)
    output_dir.mkdir(parents=True, exist_ok=True)
    old = list(output_dir.glob("frame_*.jpg"))
    for f in old:
        f.unlink()
    print(f"Menghapus {len(old)} gambar lama di {output_dir}")

    # Folder mentah hanya disentuh kalau --simpan-mentah dipakai
    raw_dir = None
    if args.simpan_mentah:
        raw_dir = mentah_dir
        raw_dir.mkdir(parents=True, exist_ok=True)
        old_raw = list(raw_dir.glob("frame_*_mentah.jpg"))
        for f in old_raw:
            f.unlink()
        print(f"Menghapus {len(old_raw)} gambar mentah lama di {raw_dir}")

    # Muat model di luar pengukuran waktu, supaya frame pertama tidak terlihat lambat
    t0 = time.perf_counter()
    load_model()
    load_time = time.perf_counter() - t0

    saver = SavingDetector(args.every_n, rois_n, output_dir, raw_dir=raw_dir)
    t0 = time.perf_counter()
    hasil = process_video(args.path, rois_n, every_n=args.every_n,
                          max_frames=args.max_frames, detect_fn=saver)
    total_time = time.perf_counter() - t0

    names = list(rois_n)

    # Pemeriksaan: nomor frame di nama berkas harus sama dengan frame_indices
    frame_indices = hasil[names[0]]["frame_indices"]
    if saver.indices != frame_indices:
        raise RuntimeError(
            f"Nomor frame tidak cocok. Dari pembungkus: {saver.indices}, "
            f"dari process_video: {frame_indices}. Nama berkas gambar mungkin salah."
        )

    print(f"\nVideo: {args.path}  every_n={args.every_n}  max_frames={args.max_frames}")

    print("\nSkor per frame:")
    rows = [[idx] + [f"{hasil[n]['scores'][i]:.3f}" for n in names]
            for i, idx in enumerate(frame_indices)]
    print_table(["frame"] + names, rows)

    print("\nRingkasan per ROI:")
    rows = [[n, hasil[n]["n_frames"], f"{hasil[n]['median']:.3f}",
             f"{hasil[n]['mean']:.3f}", density_level(hasil[n]["median"])]
            for n in names]
    print_table(["ROI", "n_frames", "median", "mean", "tingkat"], rows)

    print("\nKeputusan controller (DEMONSTRASI MEKANISME SAJA):")
    for arm in controller_rois(names):
        # Satu lengan per keputusan, tunggu 0: lengan itu selalu terpilih
        lanes = lanes_for_video(args.path, arm)
        decisions = demo_decisions(arm, hasil[arm]["median"], lanes)
        decision = decisions["B"] or decisions["A"]
        print(f"  lengan  : {decision['arm']}")
        if decisions["B"]:
            print(f"  hijau   : {decision['green']:.1f} detik (varian B: antrean / laju keluar, {lanes} lajur)")
            print(f"            {decisions['A']['green']:.1f} detik (varian A, rumus lama, pembanding)")
        else:
            print(f"  hijau   : {decision['green']:.1f} detik (varian A, rumus lama)")
            print(f"            varian B tidak bisa dihitung: jumlah lajur belum ada di {CROSSING_TIMES}")
        print(f"  kuning  : {decision['yellow']} detik")
        print(f"  semua merah: {decision['all_red']} detik")
        print(f"  reason  : {decision['reason']}")
    if controller_rois(names) != names:
        print("  Catatan: 'utama' dan 'kanan' searah (ruas jalan, bukan persimpangan),")
        print("  jadi hanya 'utama' yang ditunjukkan.")
    print("  Tiap ROI dihitung sebagai satu lengan sendiri dengan tunggu 0; yang")
    print("  ditunjukkan hanya cara durasi hijau dihitung, bukan simulasi persimpangan.")
    print("  Semua kendaraan di dalam ROI dianggap sebagai antrean. Laju keluar adalah ASUMSI.")

    n = len(frame_indices)
    print("\nWaktu:")
    print(f"  memuat model             : {load_time:.2f} detik (di luar waktu total)")
    print(f"  total process_video      : {total_time:.2f} detik untuk {n} frame diproses")
    print(f"  rata-rata per frame      : {total_time / n:.3f} detik")
    print("  (termasuk membaca frame yang dilewati, menggambar, dan menyimpan gambar)")

    print(f"\n{n} gambar disimpan di {output_dir}")
    if raw_dir is not None:
        print(f"{n} gambar mentah disimpan di {raw_dir}")
    print("Angka di atas adalah keluaran program, bukan ukuran akurasi.")


if __name__ == "__main__":
    main()
