"""Simpan frame tiap N detik dari klip, untuk dihitung manual.

Contoh:
    python ambil_frame.py data/klip/k04.mp4
    python ambil_frame.py data/klip/k01.mp4 data/klip/k02.mp4 --setiap 30

Untuk tiap klip, ke hasil/anotasi/<nama>/:
    <nama>_f<frame>_t<detik>s_mentah.jpg   frame apa adanya
    <nama>_f<frame>_t<detik>s_roi.jpg      frame + garis tepi dan nama ROI
                                           (tanpa kotak deteksi)
    <nama>_f<frame>_t<detik>s_deteksi.jpg  frame + ROI + kotak deteksi YOLO dengan
                                           nama kelas (visualize.draw_results:
                                           hijau = di dalam ROI, merah = di luar)

YOLO dipanggil SEKALI per frame yang diambil.

Lalu data/klip/hitung_manual.csv diperbarui, satu baris per (klip, frame, roi):
- yolo_car .. yolo_truck : jumlah deteksi YOLO yang titik bottom-center-nya di
  dalam ROI itu (count_in_roi), diisi program.
- car .. truck, label_rater1..3 : diisi MANUAL oleh pengguna/rater; program
  tidak pernah menulis ke kolom ini.
Aturan aman:
- Baris yang belum ada ditambahkan (kolom manual kosong).
- Baris yang kolom manualnya masih kosong: yolo_* ditulis ulang dari deteksi terbaru.
- Baris yang SUDAH DIISI (ada kolom manual terisi) dikunci: yolo_* hanya diisi
  kalau masih kosong; nilai lama tidak diganti (selisihnya dilaporkan).
- Baris tidak pernah dihapus. CSV berkolom lama (tanpa yolo_*) dimigrasi:
  kolom yolo_* ditambahkan, semua isi lama tetap.

Kalau ROI klip belum diisi di roi.json: hanya versi mentah yang disimpan (YOLO
tidak dijalankan), versi ROI/deteksi dan baris CSV dilewati. Isi ROI dengan
pilih_roi.py lalu jalankan ulang.

Frame ke-k diambil di nomor frame round(k * N * fps), mis. 29,97 fps dan
N = 30 -> frame 0, 899, 1798, ...
"""

import argparse
import csv
from pathlib import Path

import cv2

from src.detector import detect
from src.pipeline import VEHICLE_NAMES, count_in_roi
from src.roi import scale_roi
from src.roi_file import DEFAULT_ROI_FILE, rois_for_video
from src.visualize import ROI_COLORS, draw_results

ANOTASI_DIR = Path("hasil") / "anotasi"
DEFAULT_CSV = Path("data") / "klip" / "hitung_manual.csv"
DEFAULT_EVERY_S = 30

KEY_COLUMNS = ["klip", "frame", "roi"]
YOLO_COLUMNS = [f"yolo_{name}" for name in VEHICLE_NAMES]     # diisi program
MANUAL_COLUMNS = list(VEHICLE_NAMES) + ["label_rater1", "label_rater2", "label_rater3"]
CSV_COLUMNS = KEY_COLUMNS + YOLO_COLUMNS + MANUAL_COLUMNS
OLD_CSV_COLUMNS = KEY_COLUMNS + MANUAL_COLUMNS  # sebelum ada yolo_*


def target_frame(k, every_s, fps):
    """Nomor frame untuk pengambilan ke-k (detik k * every_s)."""
    if every_s <= 0:
        raise ValueError(f"every_s harus lebih dari 0, didapat {every_s}")
    if fps <= 0:
        raise ValueError(f"fps harus lebih dari 0, didapat {fps}")
    return round(k * every_s * fps)


def frame_name(stem, index, seconds, kind):
    """Nama berkas, mis. k01_f000899_t0030s_roi.jpg."""
    return f"{stem}_f{index:06d}_t{seconds:04d}s_{kind}.jpg"


def draw_roi_lines(frame, polygons):
    """Salinan frame dengan garis tepi dan nama tiap ROI saja.

    polygons: {nama: polygon piksel}. Tebal garis sama dengan visualize.draw_results.
    """
    output = frame.copy()
    thickness = max(2, round(output.shape[1] / 400))
    font_scale = thickness * 0.35
    for i, (name, polygon) in enumerate(polygons.items()):
        color = ROI_COLORS[i % len(ROI_COLORS)]
        cv2.polylines(output, [polygon], True, color, thickness)
        # Nama di titik tengah poligon, dengan latar hitam supaya terbaca
        cx, cy = polygon.mean(axis=0).astype(int)
        (tw, th), base = cv2.getTextSize(name, cv2.FONT_HERSHEY_SIMPLEX, font_scale, thickness)
        cv2.rectangle(output, (cx - 2, cy - th - 2), (cx + tw + 2, cy + base), (0, 0, 0), -1)
        cv2.putText(output, name, (cx, cy), cv2.FONT_HERSHEY_SIMPLEX, font_scale, color, thickness)
    return output


def extract_frames(video_path, every_s, rois_n, out_dir, detect_fn=detect):
    """Simpan frame tiap every_s detik.

    rois_n None -> hanya versi mentah, YOLO tidak dijalankan.
    detect_fn   -> fungsi deteksi (bawaan detect()); dipanggil SEKALI per frame
                   yang diambil. Bisa diganti fungsi palsu untuk tes.

    Mengembalikan {nomor_frame: {nama_roi: counts}} untuk frame yang disimpan,
    berurutan; counts = {car, motorcycle, bus, truck} di dalam ROI itu.
    Tanpa ROI: {nomor_frame: None}.
    """
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise ValueError(f"Video tidak bisa dibuka: {video_path}")
    fps = cap.get(cv2.CAP_PROP_FPS)
    stem = Path(video_path).stem
    saved = {}
    polygons = None
    k = 0
    target = target_frame(k, every_s, fps)
    index = 0
    try:
        while cap.grab():  # grab() saja untuk frame yang dilewati (lebih cepat)
            if index == target:
                ok, frame = cap.retrieve()
                if not ok:
                    break
                seconds = k * every_s
                files = {"mentah": frame}
                counts = None
                if rois_n is not None:
                    if polygons is None:
                        polygons = {n: scale_roi(p, frame) for n, p in rois_n.items()}
                    files["roi"] = draw_roi_lines(frame, polygons)
                    boxes = detect_fn(frame)  # SEKALI per frame
                    files["deteksi"], _, _ = draw_results(frame, boxes, list(polygons.values()))
                    counts = {n: count_in_roi(boxes, poly)["counts"] for n, poly in polygons.items()}
                for kind, image in files.items():
                    path = out_dir / frame_name(stem, index, seconds, kind)
                    if not cv2.imwrite(str(path), image):
                        raise IOError(f"Gagal menyimpan {path}")
                saved[index] = counts
                k += 1
                target = target_frame(k, every_s, fps)
            index += 1
    finally:
        cap.release()
    return saved


def is_filled(row):
    """True kalau ada kolom manual (car..truck, label_rater*) yang terisi."""
    return any(row.get(c, "").strip() for c in MANUAL_COLUMNS)


def update_csv(csv_path, clip, yolo_counts):
    """Tambah/perbarui baris (clip, frame, roi) di CSV hitung manual.

    yolo_counts : {nomor_frame: {nama_roi: counts}} dari extract_frames().

    Kolom manual tidak pernah ditulis. Lihat aturan aman di docstring modul.
    Mengembalikan dict:
        added     : baris baru
        updated   : baris lama (belum diisi) yang yolo_*-nya ditulis ulang
        locked    : baris lama yang sudah diisi (dikunci)
        conflicts : [(klip, frame, roi)] baris terkunci yang yolo_* lamanya
                    berbeda dari deteksi sekarang (nilai lama dipertahankan)
        stale     : [(klip, frame, roi)] baris lama klip ini yang tidak ada di
                    frame/ROI sekarang (tidak dihapus)
        migrated  : True kalau CSV berkolom lama diubah ke kolom baru
    """
    csv_path = Path(csv_path)
    rows = []
    migrated = False
    if csv_path.exists():
        with open(csv_path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames == OLD_CSV_COLUMNS:
                migrated = True
            elif reader.fieldnames != CSV_COLUMNS:
                raise ValueError(f"Kolom {csv_path} tidak sesuai. Harus: {CSV_COLUMNS}, "
                                 f"didapat: {reader.fieldnames}")
            rows = list(reader)
    if migrated:
        rows = [{**{c: "" for c in YOLO_COLUMNS}, **r} for r in rows]

    by_key = {(r["klip"], r["frame"], r["roi"]): r for r in rows}
    wanted = {(clip, str(f), roi): counts
              for f, per_roi in yolo_counts.items() for roi, counts in per_roi.items()}
    result = {"added": 0, "updated": 0, "locked": 0, "conflicts": [],
              "stale": sorted(k for k in by_key if k[0] == clip and k not in wanted),
              "migrated": migrated}

    for key, counts in wanted.items():
        new_values = {f"yolo_{name}": str(counts[name]) for name in VEHICLE_NAMES}
        row = by_key.get(key)
        if row is None:
            row = {**{c: "" for c in CSV_COLUMNS}, **dict(zip(KEY_COLUMNS, key)), **new_values}
            rows.append(row)
            result["added"] += 1
        elif not is_filled(row):
            row.update(new_values)
            result["updated"] += 1
        else:
            result["locked"] += 1
            for col, value in new_values.items():
                if not row[col].strip():
                    row[col] = value
                elif row[col].strip() != value:
                    result["conflicts"].append(key)
                    break

    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return result


def main():
    parser = argparse.ArgumentParser(description="Simpan frame tiap N detik untuk hitung manual.")
    parser.add_argument("paths", nargs="+", help="satu atau beberapa berkas klip")
    parser.add_argument("--setiap", type=int, default=DEFAULT_EVERY_S,
                        help=f"jarak antar frame dalam DETIK (bawaan {DEFAULT_EVERY_S})")
    parser.add_argument("--roi-file", default=DEFAULT_ROI_FILE, help="berkas ROI per klip")
    parser.add_argument("--csv", default=DEFAULT_CSV, help=f"berkas hitung manual (bawaan {DEFAULT_CSV})")
    args = parser.parse_args()
    if args.setiap < 1:
        parser.error(f"--setiap minimal 1 detik, didapat {args.setiap}")

    for video_path in args.paths:
        video_path = Path(video_path)
        if not video_path.exists():
            parser.error(f"Berkas video tidak ditemukan: {video_path}")
        print(f"\n== {video_path.name}")

        try:
            rois_n = rois_for_video(video_path, args.roi_file)
            print(f"ROI: {', '.join(rois_n)}")
        except ValueError as e:
            rois_n = None
            print(f"PERINGATAN: {e}")
            print("Hanya versi mentah yang disimpan; versi ROI dan baris CSV dilewati.")

        out_dir = ANOTASI_DIR / video_path.stem
        out_dir.mkdir(parents=True, exist_ok=True)
        old = list(out_dir.glob(f"{video_path.stem}_f*_*.jpg"))
        for f in old:
            f.unlink()
        print(f"Menghapus {len(old)} gambar lama di {out_dir}")

        yolo_counts = extract_frames(video_path, args.setiap, rois_n, out_dir)
        frames = list(yolo_counts)
        n_files = len(frames) * (1 if rois_n is None else 3)
        print(f"{len(frames)} frame (tiap {args.setiap} detik), {n_files} gambar di {out_dir}")
        print(f"Nomor frame: {frames}")

        if rois_n is not None:
            r = update_csv(args.csv, video_path.name, yolo_counts)
            if r["migrated"]:
                print(f"{args.csv}: kolom yolo_* ditambahkan (isi lama tetap)")
            print(f"{args.csv}: {r['added']} baris baru, {r['updated']} baris belum diisi "
                  f"diperbarui yolo_*-nya, {r['locked']} baris sudah diisi (kolom manual "
                  f"tidak disentuh)")
            if r["conflicts"]:
                print(f"PERINGATAN: {len(r['conflicts'])} baris yang sudah diisi punya yolo_* "
                      f"lama yang berbeda dari deteksi sekarang; nilai lama DIPERTAHANKAN, "
                      f"mis. {r['conflicts'][0]}")
            if r["stale"]:
                print(f"PERINGATAN: {len(r['stale'])} baris lama {video_path.name} tidak cocok "
                      f"dengan frame/ROI sekarang (tidak dihapus), mis. {r['stale'][0]}")


if __name__ == "__main__":
    main()
