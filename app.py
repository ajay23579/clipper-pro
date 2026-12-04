import hashlib
import json
import os
import time
import zipfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
from io import BytesIO

os.environ["PYTHONIOENCODING"] = "utf-8"

import streamlit as st
from streamlit_cropper import st_cropper

from ai_analyzer import ViralSegmentAnalyzer
from hardware import WORK_DIR, EncoderInfo, HardwareDetector
from media_utils import MediaManager
from video_engine import crop_and_reframe_pro


class ClipperStudioApp:
    """Streamlit studio UI and batch rendering pipeline for Clipper Pro."""

    STYLES = """
        <style>
        .stApp {
            background: radial-gradient(circle at top, #111322 0%, #050507 52%);
            color: #ededef;
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
        }
        #MainMenu, footer, header { visibility: hidden; }

        .studio-nav {
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding: 0.95rem 1.75rem;
            border: 1px solid rgba(255, 255, 255, 0.08);
            border-radius: 16px;
            margin-bottom: 2rem;
            background: rgba(13, 13, 20, 0.75);
            backdrop-filter: blur(14px);
        }
        .studio-brand {
            font-weight: 800;
            font-size: 1.2rem;
            color: #ffffff;
            letter-spacing: -0.03em;
            display: flex;
            align-items: center;
            gap: 8px;
        }
        .studio-pill {
            background: rgba(99, 102, 241, 0.14);
            border: 1px solid rgba(129, 140, 248, 0.3);
            color: #c7d2fe;
            padding: 5px 12px;
            border-radius: 999px;
            font-size: 0.78rem;
            font-weight: 600;
        }

        .hero-box {
            text-align: center;
            max-width: 860px;
            margin: 1rem auto 2.25rem auto;
        }
        .hero-kicker {
            background: rgba(255, 255, 255, 0.06);
            border: 1px solid rgba(255, 255, 255, 0.12);
            color: #a1a1aa;
            padding: 4px 12px;
            border-radius: 999px;
            font-size: 0.72rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            display: inline-block;
            margin-bottom: 0.85rem;
        }
        h1.hero-heading {
            font-weight: 800;
            letter-spacing: -0.04em;
            font-size: 3.25rem !important;
            line-height: 1.08;
            color: #ffffff !important;
            margin-bottom: 0.85rem !important;
        }
        p.hero-copy {
            color: #94a3b8;
            font-size: 1.12rem;
            line-height: 1.55;
            margin: 0 auto;
            max-width: 680px;
        }

        .stTextInput input {
            background-color: #101118 !important;
            border: 1px solid #262838 !important;
            color: #f8fafc !important;
            border-radius: 12px !important;
            padding: 14px 16px !important;
            font-size: 0.98rem !important;
        }
        .stTextInput input:focus {
            border-color: #6366f1 !important;
            box-shadow: 0 0 0 3px rgba(99, 102, 241, 0.18) !important;
        }

        .stButton button {
            background: linear-gradient(135deg, #ffffff 0%, #e2e8f0 100%) !important;
            color: #09090b !important;
            font-weight: 700 !important;
            border-radius: 12px !important;
            padding: 0.75rem 1.5rem !important;
            border: none !important;
            transition: transform 0.15s ease, box-shadow 0.15s ease;
        }
        .stButton button:hover {
            transform: translateY(-1px);
            box-shadow: 0 8px 24px rgba(99, 102, 241, 0.22);
        }

        .clip-card {
            background: #0d0e16;
            border: 1px solid #1e2033;
            border-radius: 16px;
            padding: 1.15rem 1.35rem;
            margin-bottom: 0.75rem;
        }
        .clip-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 12px;
        }
        .clip-title {
            font-size: 1.02rem;
            font-weight: 700;
            color: #ffffff;
        }
        .clip-meta {
            background: rgba(99, 102, 241, 0.15);
            border: 1px solid rgba(129, 140, 248, 0.28);
            color: #a5b4fc;
            padding: 3px 10px;
            border-radius: 999px;
            font-size: 0.78rem;
            font-weight: 600;
            white-space: nowrap;
        }

        video {
            border-radius: 12px;
            border: 1px solid #262838;
        }
        </style>
    """

    def __init__(self):
        st.set_page_config(
            page_title="Clipper Pro — AI Video Clipping Studio",
            page_icon="⚡",
            layout="wide",
        )
        st.markdown(self.STYLES, unsafe_allow_html=True)
        self.encoder: EncoderInfo = HardwareDetector.detect_h264_encoder()

    def _render_header(self) -> None:
        st.markdown(
            f"""
            <div class="studio-nav">
                <div class="studio-brand">⚡ Clipper Pro <span style="font-weight: 500; color: #64748b; font-size: 0.85rem;">v4.0 OOP Studio</span></div>
                <div class="studio-pill">Encoder: {self.encoder.label}</div>
            </div>
            <div class="hero-box">
                <div class="hero-kicker">✦ Modular Hook & Local Clip Studio</div>
                <h1 class="hero-heading">1 long video, viral clips.<br>Create 10x faster.</h1>
                <p class="hero-copy">Extract high-retention moments with Gemini AI, reframe for vertical or split-screen shorts, and export studio clips locally.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    def _render_settings(self) -> dict:
        with st.expander("⚙️ Advanced Studio Engine Settings", expanded=False):
            c1, c2 = st.columns(2)
            with c1:
                api_key = st.text_input(
                    "Gemini API Key", type="password", placeholder="AIzaSy..."
                )
                output_format = st.selectbox(
                    "Aspect Ratio",
                    ["Vertical (9:16 - TikTok/Shorts)", "Horizontal (16:9 - YouTube)"],
                )
                file_prefix = st.text_input("File Prefix", value="viral_clip")
            with c2:
                min_sec = st.slider("Min Duration (s)", 15, 45, 25)
                max_sec = st.slider("Max Duration (s)", 30, 90, 50)

            if max_sec < min_sec:
                st.warning(
                    "Max Duration is less than Min Duration; adjusting target range automatically."
                )
                max_sec = min_sec

            color_grade_mode = st.selectbox(
                "Color Grade",
                ["None", "Adaptive Smart Grade", "Cinematic High-Contrast"],
            )
            hook_style = st.selectbox(
                "Hook & Content Style",
                [
                    "Viral & Engaging (Default)",
                    "Funny & Entertaining Moments",
                    "Informational & Educational Takeaways",
                    "Controversial & Debate-heavy Hooks",
                    "Emotional & Inspirational Quotes",
                ],
            )

            c3, c4 = st.columns(2)
            with c3:
                hardware_pref = st.selectbox(
                    "Hardware Acceleration",
                    [
                        f"Auto-Detect ({self.encoder.label})",
                        "AMD AMF (h264_amf)",
                        "Intel QuickSync (h264_qsv)",
                        "NVIDIA NVENC (h264_nvenc)",
                        "CPU Only (libx264)",
                    ],
                )
            with c4:
                export_profile = st.selectbox(
                    "Platform Export Profile",
                    [
                        "TikTok (Balanced Retention - CRF 18)",
                        "YouTube Shorts (Max Quality - CRF 16)",
                        "Instagram Reels (Pre-compressed - CRF 20)",
                    ],
                )

        return {
            "api_key": (api_key or "").strip() or os.environ.get("GEMINI_API_KEY", ""),
            "output_format": output_format,
            "file_prefix": (file_prefix or "").strip() or "viral_clip",
            "min_sec": min_sec,
            "max_sec": max_sec,
            "color_grade_mode": color_grade_mode,
            "hook_style": hook_style,
            "hardware_pref": hardware_pref,
            "export_profile": export_profile,
        }

    def _render_facecam_picker(
        self, clean_source: str, output_format: str
    ) -> tuple[bool, dict, str]:
        use_split = st.checkbox(
            "Optional: Split-Screen Shorts (Facecam Top / Content Bottom)",
            value=False,
        )
        facecam_box = st.session_state.get(
            "facecam_box",
            {"left": 0.65, "top": 0.05, "width": 0.25, "height": 0.25},
        )
        bottom_mode = "Blurred BG + Fit"

        if not use_split:
            return False, facecam_box, bottom_mode

        if "Vertical" not in output_format:
            st.warning(
                "Split-Screen Shorts works best with **Vertical (9:16 - TikTok/Shorts)** selected."
            )

        col_f1, col_f2 = st.columns([2, 1])
        with col_f1:
            bottom_mode = st.selectbox(
                "Bottom Content Framing",
                ["Blurred BG + Fit", "Fill / Crop"],
            )
        with col_f2:
            frame_ratio = st.slider("Preview Position (%)", 0, 100, 50) / 100.0

        resolved_vid = None
        preview_status = st.empty()
        if clean_source:
            try:
                resolved_vid = MediaManager.ensure_local_video(
                    clean_source, status_slot=preview_status
                )
                preview_status.empty()
            except Exception as exc:
                preview_status.error(f"⚠️ Failed to prepare source video: {exc}")

        frame = MediaManager.get_frame_at_ratio(resolved_vid, frame_ratio)
        if frame is not None:
            img_w, img_h = frame.size
            src_hash = hashlib.md5(clean_source.encode("utf-8")).hexdigest()[:8]
            box_px = st_cropper(
                frame,
                realtime_update=False,
                box_color="#6366F1",
                aspect_ratio=(1, 1),
                return_type="box",
                key=f"facecam_square_{src_hash}",
            )
            if box_px and img_w > 0 and img_h > 0:
                facecam_box = {
                    "left": round(box_px["left"] / img_w, 4),
                    "top": round(box_px["top"] / img_h, 4),
                    "width": round(box_px["width"] / img_w, 4),
                    "height": round(box_px["height"] / img_h, 4),
                }
                st.session_state["facecam_box"] = facecam_box
        else:
            st.info(
                "Enter a valid local video file path or YouTube URL above to preview and crop your facecam."
            )

        return True, facecam_box, bottom_mode

    @staticmethod
    def _clear_stale_flags(render_dir: str) -> None:
        for fname in os.listdir(render_dir):
            if fname.startswith("done_") and fname.endswith(".flag"):
                try:
                    os.remove(os.path.join(render_dir, fname))
                except OSError:
                    pass

    def _run_pipeline(
        self,
        clean_source: str,
        settings: dict,
        use_split: bool,
        facecam_box: dict,
        bottom_mode: str,
    ) -> None:
        if not clean_source:
            st.error(
                "⚠️ Please provide a YouTube URL or paste a local computer file path."
            )
            return

        prefix = settings["file_prefix"]
        layout_mode = (
            "Split: Facecam Top / Content Bottom"
            if use_split
            else "Standard (Blurred BG)"
        )
        box_sig = json.dumps(facecam_box, sort_keys=True) if use_split else "none"

        source_id = hashlib.md5(clean_source.encode("utf-8")).hexdigest()[:10]
        config_hash = hashlib.md5(
            f"{clean_source}_{settings['min_sec']}_{settings['max_sec']}_"
            f"{settings['output_format']}_{settings['color_grade_mode']}_"
            f"{settings['hardware_pref']}_{settings['export_profile']}_"
            f"{settings['hook_style']}_{layout_mode}_{bottom_mode}_{box_sig}".encode()
        ).hexdigest()

        aud_file = os.path.join(WORK_DIR, f"source_audio_{source_id}.mp3")
        cache_file = os.path.join(
            WORK_DIR, f"cached_segments_{source_id}_{config_hash[:8]}.json"
        )
        render_dir = os.path.join(WORK_DIR, f"render_{source_id}_{config_hash[:8]}")
        os.makedirs(render_dir, exist_ok=True)
        self._clear_stale_flags(render_dir)

        status_container = st.empty()
        status_container.caption("⚡ Resolving video source & streams...")

        try:
            vid_file = MediaManager.ensure_local_video(
                clean_source, status_slot=status_container
            )
        except Exception as exc:
            status_container.empty()
            st.error(f"⚠️ Video download/load failed: {exc}")
            return

        if not vid_file or not os.path.isfile(vid_file):
            status_container.empty()
            st.error("⚠️ Could not resolve local video file.")
            return

        video_has_audio = MediaManager.has_audio_stream(vid_file)

        if os.path.exists(cache_file):
            with open(cache_file, "r", encoding="utf-8") as f:
                segments = json.load(f)
        elif not video_has_audio:
            status_container.caption(
                "🔇 No audio stream found — generating evenly timed video clips..."
            )
            segments = MediaManager.build_fallback_segments(
                vid_file, settings["min_sec"], settings["max_sec"]
            )
            with open(cache_file, "w", encoding="utf-8") as f:
                json.dump(segments, f, indent=4)
        else:
            if not settings["api_key"]:
                status_container.empty()
                st.error(
                    "⚠️ Please provide your Gemini API key inside Studio Settings or set GEMINI_API_KEY."
                )
                return

            if not os.path.exists(aud_file):
                status_container.caption(
                    "🎵 Extracting mono MP3 for AI hook analysis..."
                )
                try:
                    MediaManager.extract_mono_mp3(vid_file, aud_file)
                except Exception as exc:
                    status_container.empty()
                    st.error(f"⚠️ {exc}")
                    return

            status_container.caption(
                f"🧠 Analyzing {settings['hook_style'].lower()} with Gemini AI..."
            )
            segments = ViralSegmentAnalyzer(settings["api_key"]).analyze(
                aud_file,
                settings["min_sec"],
                settings["max_sec"],
                settings["hook_style"],
            )
            with open(cache_file, "w", encoding="utf-8") as f:
                json.dump(segments, f, indent=4)

        if not segments:
            status_container.empty()
            st.warning(
                "No valid clip segments were returned. Try adjusting duration bounds or hook style."
            )
            return

        total_clips = len(segments)
        status_container.caption(f"🚀 Rendering {total_clips} clips in parallel...")

        progress_bar = st.progress(0)
        telemetry_text = st.empty()
        export_log: list[dict] = []
        max_workers = min(total_clips, os.cpu_count() or 2)

        with ProcessPoolExecutor(max_workers=max_workers) as executor:
            future_to_clip = {}
            for i, seg in enumerate(segments):
                out_path = os.path.join(render_dir, f"{prefix}_{i + 1}.mp4")
                future = executor.submit(
                    crop_and_reframe_pro,
                    vid_file,
                    seg["start"],
                    seg["end"],
                    seg.get("position", "center"),
                    settings["output_format"],
                    settings["color_grade_mode"],
                    settings["hardware_pref"],
                    self.encoder.codec,
                    settings["export_profile"],
                    out_path,
                    render_dir,
                    layout_mode,
                    facecam_box if use_split else None,
                    bottom_mode,
                )
                future_to_clip[future] = (i, seg, out_path)

            while True:
                done_flags = [
                    fn
                    for fn in os.listdir(render_dir)
                    if fn.startswith("done_") and fn.endswith(".flag")
                ]
                done_count = min(total_clips, len(done_flags))
                pct = int((done_count / total_clips) * 100)
                progress_bar.progress(pct)
                telemetry_text.caption(
                    f"⚡ Rendering clips... {done_count}/{total_clips} complete ({pct}%)"
                )
                if all(f.done() for f in future_to_clip):
                    break
                time.sleep(0.25)

            for future in as_completed(future_to_clip):
                i, seg, out_path = future_to_clip[future]
                try:
                    future.result()
                    export_log.append(
                        {
                            "clip_index": i + 1,
                            "title": seg["title"],
                            "filename": os.path.basename(out_path),
                            "start_sec": seg["start"],
                            "end_sec": seg["end"],
                            "duration_sec": round(seg["end"] - seg["start"], 2),
                            "has_audio": video_has_audio,
                            "platform_profile": settings["export_profile"],
                            "hook_style": settings["hook_style"],
                            "layout_mode": layout_mode,
                            "facecam_box": facecam_box if use_split else None,
                            "generated_at": datetime.now().isoformat(),
                        }
                    )
                except Exception as exc:
                    st.error(f"Error on clip {i + 1}: {exc}")

        export_log.sort(key=lambda item: item["clip_index"])
        progress_bar.progress(100)
        status_container.empty()
        telemetry_text.empty()

        existing_clips = [
            os.path.join(render_dir, f"{prefix}_{i + 1}.mp4")
            for i in range(len(segments))
            if os.path.exists(os.path.join(render_dir, f"{prefix}_{i + 1}.mp4"))
        ]

        if not existing_clips:
            st.error(
                "⚠️ No clips were rendered successfully. Check the error details above."
            )
            return

        st.success("✨ Studio rendering complete!")
        st.markdown("### 🎬 Generated Clips")

        for i, seg in enumerate(segments):
            out_path = os.path.join(render_dir, f"{prefix}_{i + 1}.mp4")
            if os.path.exists(out_path):
                dur_str = f"{seg['end'] - seg['start']:.1f}s"
                audio_tag = " • Audio" if video_has_audio else " • Video-only"
                st.markdown(
                    f"""
                    <div class="clip-card">
                        <div class="clip-header">
                            <span class="clip-title">#{i + 1}. {seg.get("title", "Highlight")}</span>
                            <span class="clip-meta">{dur_str}{audio_tag}</span>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                st.video(out_path)
                st.write("")

        zip_buffer = BytesIO()
        with zipfile.ZipFile(zip_buffer, "w", compression=zipfile.ZIP_DEFLATED) as zipf:
            for clip_path in existing_clips:
                zipf.write(clip_path, arcname=os.path.basename(clip_path))
        zip_buffer.seek(0)

        col_dl1, col_dl2 = st.columns(2)
        with col_dl1:
            st.download_button(
                label="📦 Download All Clips (.zip bundle)",
                data=zip_buffer.getvalue(),
                file_name=f"{prefix}_bundle.zip",
                mime="application/zip",
                use_container_width=True,
            )
        with col_dl2:
            st.download_button(
                label="📄 Download Metadata Log (JSON)",
                data=json.dumps(export_log, indent=4).encode("utf-8"),
                file_name=f"{prefix}_export_log.json",
                mime="application/json",
                use_container_width=True,
            )

    def run(self) -> None:
        self._render_header()
        _, col_main, _ = st.columns([1, 8, 1])

        with col_main:
            settings = self._render_settings()
            source_input = st.text_input(
                "YouTube URL or local video file path",
                placeholder="🔗 Paste YouTube URL or local file path (e.g. /home/user/Videos/clip.mp4)...",
                label_visibility="collapsed",
            )
            st.write("")
            clean_source = (source_input or "").strip().strip('"').strip("'")

            use_split, facecam_box, bottom_mode = self._render_facecam_picker(
                clean_source, settings["output_format"]
            )
            st.write("")

            if st.button("Generate Viral Clips ✨", use_container_width=True):
                self._run_pipeline(
                    clean_source, settings, use_split, facecam_box, bottom_mode
                )


if __name__ == "__main__":
    ClipperStudioApp().run()
