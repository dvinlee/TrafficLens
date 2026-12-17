"""TrafficLens: alat deteksi langsung (cadangan) pada klip di data/klip/.

Jalankan:  streamlit run app.py

Tampilan utama proyek ada di web/. Halaman ini hanya untuk menjalankan YOLO
langsung pada klip.

SIMULASI, bukan pengendali lampu sungguhan. Angka yang tampil adalah keluaran
program, bukan ukuran akurasi.
"""

import time
from pathlib import Path

import pandas as pd
import streamlit as st

from jalankan_klip import controller_rois, demo_decisions, lanes_for_video
from src.controller import DISCHARGE_PER_LANE
from src.density import (DEFAULT_CAPACITY, DEFAULT_HIGH, DEFAULT_LOW,
                         DEFAULT_WEIGHTS, density_level)
from src.detector import detect, load_model
from src.pipeline import count_in_roi
from src.roi import scale_roi
from src.roi_file import DEFAULT_ROI_FILE, rois_for_video
from src.video import process_video
from src.visualize import draw_results

VIDEO_DIR = Path("data") / "klip"  # ROI dari data/klip/roi.json
MAX_FRAMES_LIMIT = 60


# ---------------------------------------------------------------------------
# Model: dimuat sekali untuk seluruh aplikasi
# ---------------------------------------------------------------------------
@st.cache_resource
def get_model():
    return load_model()


# ---------------------------------------------------------------------------
# Tampilan bersama
# ---------------------------------------------------------------------------
def show_roi_panel(name, counts_result, score):
    """Hitungan per kelas, skor, dan tingkat untuk satu ROI."""
    st.markdown(f"**ROI: {name}**")
    counts = counts_result["counts"]
    st.dataframe(
        pd.DataFrame([{**counts, "inside": counts_result["inside"],
                       "outside": counts_result["outside"]}]),
        hide_index=True,
    )
    level = density_level(score)
    c1, c2 = st.columns(2)
    c1.metric("Skor S", f"{score:.3f}")
    c2.metric("Tingkat", level)


def show_decision(arm, score, lanes):
    """Hijau varian B (utama) dan varian A (pembanding) untuk satu lengan."""
    decisions = demo_decisions(arm, score, lanes)
    d = decisions["B"] or decisions["A"]
    name = f"varian B, {lanes} lajur" if decisions["B"] else "varian A, rumus lama"
    st.caption(
        f"Rekomendasi (demonstrasi mekanisme, {name}): hijau **{d['green']:.1f} s**, "
        f"kuning {d['yellow']} s, semua merah {d['all_red']} s, reason `{d['reason']}`"
    )
    if decisions["B"]:
        st.caption(f"Pembanding, varian A (rumus lama): hijau {decisions['A']['green']:.1f} s")
    else:
        st.caption("Varian B (rumus utama) belum bisa dihitung karena jumlah lajur belum diketahui.")


# ---------------------------------------------------------------------------
# Video
# ---------------------------------------------------------------------------
class StreamlitDetector:
    """Pembungkus detect() untuk process_video(): menyimpan gambar beranotasi
    dan hitungan per ROI tiap frame, serta memperbarui progress bar.

    Nomor frame dihitung dari urutan panggilan (panggilan ke-k = frame k*N),
    lalu dicocokkan dengan frame_indices setelah process_video selesai.
    """

    def __init__(self, every_n, rois_n, total, progress, preview):
        self.every_n = every_n
        self.rois_n = rois_n
        self.total = total
        self.progress = progress
        self.preview = preview
        self.polygons = None
        self.frames = []  # list of dict: index, image, counts per ROI

    def __call__(self, frame, conf=0.35, imgsz=960):
        boxes = detect(frame, conf=conf, imgsz=imgsz)
        if self.polygons is None:
            self.polygons = {name: scale_roi(p, frame) for name, p in self.rois_n.items()}

        index = len(self.frames) * self.every_n
        annotated, _, _ = draw_results(frame, boxes, list(self.polygons.values()))
        counts = {name: count_in_roi(boxes, poly) for name, poly in self.polygons.items()}
        self.frames.append({"index": index, "image": annotated, "counts": counts})

        done = len(self.frames)
        self.progress.progress(min(done / self.total, 1.0),
                               text=f"Frame {index} diproses ({done}/{self.total})")
        self.preview.image(annotated, channels="BGR", width="stretch",
                           caption=f"Frame terbaru: {index}")
        return boxes


def run_video(path):
    try:
        rois_n = rois_for_video(path, DEFAULT_ROI_FILE)
    except (FileNotFoundError, ValueError) as e:
        st.warning(f"{e}")
        return
    names = list(rois_n)
    st.caption(f"ROI: {', '.join(names)} (dari {Path(DEFAULT_ROI_FILE).name})")

    c1, c2 = st.columns(2)
    every_n = c1.slider("every_n (ambil tiap N frame)", 1, 120, 30)
    max_frames = c2.slider("max_frames (frame yang diproses)", 1, MAX_FRAMES_LIMIT, 20)
    st.caption("N dihitung dalam frame: N = 30 berarti 1 detik pada video 30 fps.")

    if st.button("Jalankan", type="primary"):
        progress = st.progress(0.0, text="Mulai...")
        preview = st.empty()
        saver = StreamlitDetector(every_n, rois_n, max_frames, progress, preview)
        try:
            t0 = time.perf_counter()
            hasil = process_video(path, rois_n, every_n=every_n,
                                  max_frames=max_frames, detect_fn=saver)
            elapsed = time.perf_counter() - t0
        except (FileNotFoundError, ValueError) as e:
            st.error(str(e))
            return

        frame_indices = hasil[names[0]]["frame_indices"]
        indices = [f["index"] for f in saver.frames]
        if indices != frame_indices:
            st.error(f"Nomor frame tidak cocok: {indices} vs {frame_indices}. Hasil tidak disimpan.")
            return

        progress.empty()
        preview.empty()
        st.session_state["video"] = {
            "path": path, "every_n": every_n, "max_frames": max_frames,
            "names": names, "hasil": hasil, "frames": saver.frames, "elapsed": elapsed,
        }

    result = st.session_state.get("video")
    if result is None or result["path"] != path:
        st.info("Atur slider lalu tekan **Jalankan**.")
        return
    if result["names"] != names:
        st.warning("ROI di roi.json berubah sejak hasil ini dibuat. "
                   "Tekan Jalankan untuk memproses ulang.")
        return

    if (result["every_n"], result["max_frames"]) != (every_n, max_frames):
        st.warning(f"Hasil di bawah dari pengaturan sebelumnya "
                   f"(every_n={result['every_n']}, max_frames={result['max_frames']}). "
                   f"Tekan Jalankan untuk memproses ulang.")

    hasil = result["hasil"]
    frames = result["frames"]
    n = len(frames)
    st.caption(f"{n} frame diproses dalam {result['elapsed']:.1f} detik "
               f"(rata-rata {result['elapsed'] / n:.2f} s/frame, termasuk membaca, "
               f"menggambar, dan pembaruan halaman).")

    left, right = st.columns([3, 2])
    with left:
        options = [f["index"] for f in frames]
        chosen = st.select_slider("Pilih frame", options=options) if n > 1 else options[0]
        pos = options.index(chosen)
        st.image(frames[pos]["image"], channels="BGR", width="stretch",
                 caption=f"Frame {chosen}")
    with right:
        st.markdown(f"**Frame {chosen}**")
        for name in names:
            show_roi_panel(name, frames[pos]["counts"][name], hasil[name]["scores"][pos])
        arms = controller_rois(names)
        for arm in arms:
            st.divider()
            st.markdown(f"**Median seluruh frame, lengan `{arm}`**")
            median = hasil[arm]["median"]
            c1, c2 = st.columns(2)
            c1.metric("Median S", f"{median:.3f}")
            c2.metric("Tingkat", density_level(median))
            show_decision(arm, median, lanes_for_video(path, arm))
        if arms != names:
            st.caption("ROI `kanan` searah dengan `utama`, jadi tidak dijadikan lengan terpisah.")

    st.subheader("Skor per frame")
    table = pd.DataFrame({"frame": hasil[names[0]]["frame_indices"],
                          **{name: hasil[name]["scores"] for name in names}})
    st.dataframe(table.style.format({name: "{:.3f}" for name in names}), hide_index=True)

    summary = pd.DataFrame([{"ROI": name, "n_frames": hasil[name]["n_frames"],
                             "median": hasil[name]["median"], "mean": hasil[name]["mean"],
                             "tingkat": density_level(hasil[name]["median"])}
                            for name in names])
    st.dataframe(summary.style.format({"median": "{:.3f}", "mean": "{:.3f}"}), hide_index=True)


# ---------------------------------------------------------------------------
# Halaman
# ---------------------------------------------------------------------------
st.set_page_config(page_title="TrafficLens", layout="wide")
st.title("TrafficLens")
st.info(
    "**Simulasi**, bukan pengendali lampu lalu lintas sungguhan. Angka di halaman ini "
    "adalah keluaran program pada data uji, **bukan ukuran akurasi**. Rekomendasi hijau "
    "hanya demonstrasi mekanisme controller (satu lengan per ROI, waktu tunggu 0). "
    "Semua kendaraan di dalam ROI dianggap sebagai antrean."
)
weights_text = ", ".join(f"{k} {v:g}" for k, v in DEFAULT_WEIGHTS.items())
st.warning(
    f"Parameter **SEMENTARA**, belum dikalibrasi: bobot ({weights_text}), "
    f"kapasitas C = {DEFAULT_CAPACITY}, ambang rendah < {DEFAULT_LOW} ≤ sedang < "
    f"{DEFAULT_HIGH} ≤ tinggi. **ASUMSI**: laju keluar {DISCHARGE_PER_LANE:g} kendaraan "
    f"berbobot per detik per lajur."
)

with st.spinner("Memuat model..."):
    get_model()

clips = {p.name: str(p) for p in sorted(VIDEO_DIR.glob("*.mp4"))}
if clips:
    run_video(clips[st.selectbox("Klip", list(clips))])
else:
    st.warning(f"Tidak ada klip di {VIDEO_DIR}.")
