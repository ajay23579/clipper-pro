from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
import hashlib
from io import BytesIO
import json
import os
import subprocess
import sys
import time
import zipfile

os.environ["PYTHONIOENCODING"] = "utf-8"

import streamlit as st

from ai_analyzer import analyze_viral_segments
from hardware import FFMPEG_EXE, WORK_DIR, detect_gpu_hardware
from video_engine import crop_and_reframe_pro


def run_app():
    st.set_page_config(
        page_title="Clipper Pro — AI Video Clipping Studio",
        page_icon="⚡",
        layout="wide",
    )

    st.markdown(
        """
        <style>
        .stApp {
            background-color: #050507;
            color: #ededef;
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
        }
        #MainMenu {visibility: hidden;}
        footer {visibility: hidden;}
        header {visibility: hidden;}

        .saas-nav {
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding: 1rem 2rem;
            border-bottom: 1px solid #1a1a20;
            margin-bottom: 3rem;
            background-color: rgba(5, 5, 7, 0.8);
            backdrop-filter: blur(12px);
            position: sticky;
            top: 0;
            z-index: 999;
        }
        .saas-logo {
            font-weight: 800;
            font-size: 1.25rem;
            color: #ffffff;
            letter-spacing: -0.03em;
            display: flex;
            align-items: center;
            gap: 8px;
        }
        .saas-badge-top {
            background: rgba(255, 255, 255, 0.08);
            border: 1px solid rgba(255, 255, 255, 0.12);
            color: #a1a1aa;
            padding: 4px 12px;
            border-radius: 100px;
            font-size: 0.75rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            margin-bottom: 1rem;
            display: inline-block;
        }

        .hero-container {
            text-align: center;
            max-width: 900px;
            margin: 2rem auto 3rem auto;
        }
        h1.hero-title {
            font-weight: 800;
            letter-spacing: -0.04em;
            font-size: 3.5rem !important;
            line-height: 1.1;
            color: #ffffff !important;
            margin-bottom: 1rem !important;
        }
        p.hero-subtitle {
            color: #91919e;
            font-size: 1.2rem;
            font-weight: 400;
            line-height: 1.5;
            margin-bottom: 2.5rem;
        }

        .stTextInput input {
            background-color: #121216 !important;
            border: 1px solid #27272a !important;
            color: #fafafa !important;
            border-radius: 12px !important;
            padding: 16px !important;
            font-size: 1rem !important;
        }
        .stTextInput input:focus {
            border-color: #6366f1 !important;
            box-shadow: 0 0 0 3px rgba(99, 102, 241, 0.15) !important;
        }

        .stButton button {
            background: linear-gradient(135deg, #ffffff 0%, #e4e4e7) !important;
            color: #09090b !important;
            font-weight: 700 !important;
            border-radius: 12px !important;
            padding: 0.75rem 1.75rem !important;
            border: none !important;
            width: 100%;
            box-shadow: 0 4px 20px rgba(255, 255, 255, 0.1);
            transition: all 0.2s ease;
        }
        .stButton button:hover {
            transform: translateY(-2px);
            box-shadow: 0 6px 25px rgba(255, 255, 255, 0.2);
        }

        .clip-card {
            background-color: #0d0d12;
            border: 1px solid #1f1f2e;
            border-radius: 16px;
            padding: 1.5rem;
            margin-bottom: 1.5rem;
            transition: border-color 0.2s ease;
        }
        .clip-card:hover {
            border-color: #3f3f5e;
        }

        div.streamlit-expanderHeader {
            background-color: #0d0d12;
            border: 1px solid #1f1f2e;
            border-radius: 12px;
            color: #a1a1aa;
        }

        video {
            border-radius: 12px;
            border: 1px solid #27272a;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    detected_enc, detected_label = detect_gpu_hardware()

    st.markdown(
        f"""
        <div class="saas-nav">
            <div class="saas-logo">⚡ Clipper Pro <span style="font-weight: 400; color: #52525b; font-size: 0.85rem;">v3.0 Studio</span></div>
            <div style="font-size: 0.85rem; color: #71717a;">Custom Hook Targeting • {detected_label}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown(
        """
        <div class="hero-container">
            <div class="saas-badge-top">✦ Custom Hook & Local Clip Studio</div>
            <h1 class="hero-title">1 long video, viral clips.<br>Create 10x faster.</h1>
            <p class="hero-subtitle">Target funny moments, informational highlights, or high-retention hooks with custom AI directives and export studio-ready clips locally.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    _, col_main, _ = st.columns([1, 8, 1])

    with col_main:
        with st.expander("⚙️ Advanced Studio Engine Settings", expanded=False):
            c1, c2 = st.columns(2)
            with c1:
                user_api_key = st.text_input(
                    "Gemini API Key", type="password", placeholder="AIzaSy..."
                )
                output_format = st.selectbox(
                    "Aspect Ratio",
                    ["Vertical (9:16 - TikTok/Shorts)", "Horizontal (16:9 - YouTube)"],
                )
                custom_base_name = st.text_input("File Prefix", value="viral_clip")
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
                        f"Auto-Detect ({detected_label})",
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

        source_input = st.text_input(
            "YouTube URL or local video file path",
            placeholder="🔗 Paste YouTube URL or local file path (e.g. C:/Videos/movie.mp4)...",
            label_visibility="collapsed",
        )
        st.write("")
        generate_btn = st.button("Generate Viral Clips ✨", use_container_width=True)

        if generate_btn:
            api_key_to_use = (user_api_key or "").strip() or os.environ.get(
                "GEMINI_API_KEY"
            )
            prefix = (custom_base_name or "").strip() or "viral_clip"
            clean_source = (source_input or "").strip().strip('"').strip("'")

            if not api_key_to_use:
                st.error(
                    "⚠️ Please provide your Gemini API key inside Studio Settings or set GEMINI_API_KEY."
                )
                return
            if not clean_source:
                st.error(
                    "⚠️ Please provide a YouTube URL or paste a local computer file path."
                )
                return

            source_id = hashlib.md5(clean_source.encode("utf-8")).hexdigest()[:10]
            config_hash = hashlib.md5(
                f"{clean_source}_{min_sec}_{max_sec}_{output_format}_{color_grade_mode}_{hardware_pref}_{export_profile}_{hook_style}".encode(
                    "utf-8"
                )
            ).hexdigest()

            aud_file = os.path.join(WORK_DIR, f"source_audio_{source_id}.mp3")
            cache_file = os.path.join(
                WORK_DIR, f"cached_segments_{source_id}_{config_hash[:8]}.json"
            )
            render_dir = os.path.join(
                WORK_DIR, f"render_{source_id}_{config_hash[:8]}"
            )
            os.makedirs(render_dir, exist_ok=True)

            status_container = st.empty()
            status_container.caption("⚡ Resolving video source & metadata...")

            if os.path.isfile(clean_source):
                vid_file = clean_source
                status_container.caption(
                    f"📁 Loaded local file directly from disk: {os.path.basename(vid_file)}"
                )
            else:
                vid_file = os.path.join(WORK_DIR, f"source_video_{source_id}.mp4")
                if not os.path.exists(vid_file):
                    status_container.caption("📥 Downloading YouTube video stream...")
                    subprocess.run(
                        [
                            sys.executable,
                            "-m",
                            "yt_dlp",
                            "--extractor-args",
                            "youtube:player_client=android",
                            "-f",
                            "bestvideo[height<=720]+bestaudio/best[height<=720]",
                            "--output",
                            vid_file,
                            clean_source,
                        ],
                        check=True,
                    )

            if not os.path.exists(aud_file):
                status_container.caption("🎵 Extracting audio stream for AI analysis...")
                subprocess.run(
                    [
                        FFMPEG_EXE,
                        "-y",
                        "-i",
                        vid_file,
                        "-vn",
                        "-ac",
                        "1",
                        "-ab",
                        "32k",
                        "-codec:a",
                        "libmp3lame",
                        aud_file,
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )

            if os.path.exists(cache_file):
                with open(cache_file, "r", encoding="utf-8") as f:
                    segments = json.load(f)
            else:
                status_container.caption(
                    f"🧠 Synthesizing {hook_style.lower()} hooks via Gemini AI..."
                )
                segments = analyze_viral_segments(
                    api_key_to_use, aud_file, min_sec, max_sec, hook_style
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
            status_container.caption(
                f"🚀 Rendering {total_clips} viral clips in parallel..."
            )

            progress_bar = st.progress(0)
            telemetry_text = st.empty()

            export_log = []
            max_workers = min(total_clips, os.cpu_count() or 2)

            with ProcessPoolExecutor(max_workers=max_workers) as executor:
                future_to_clip = {}
                for i, seg in enumerate(segments):
                    out_name = f"{prefix}_{i+1}.mp4"
                    out_path = os.path.join(render_dir, out_name)
                    future = executor.submit(
                        crop_and_reframe_pro,
                        vid_file,
                        seg["start"],
                        seg["end"],
                        seg.get("position", "center"),
                        output_format,
                        color_grade_mode,
                        hardware_pref,
                        detected_enc,
                        export_profile,
                        out_path,
                        render_dir,
                    )
                    future_to_clip[future] = (i, seg, out_path)

                while True:
                    done_flags = [
                        fn
                        for fn in os.listdir(render_dir)
                        if fn.startswith("done_") and fn.endswith(".flag")
                    ]
                    done_count = min(total_clips, len(done_flags))
                    current_progress = int((done_count / total_clips) * 100)
                    progress_bar.progress(current_progress)
                    telemetry_text.caption(
                        f"⚡ Rendering in progress... Completed {done_count} of {total_clips} clips ({current_progress}%)"
                    )
                    if all(f.done() for f in future_to_clip.keys()):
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
                                "platform_profile": export_profile,
                                "hook_style": hook_style,
                                "generated_at": datetime.now().isoformat(),
                            }
                        )
                    except Exception as exc:
                        st.error(f"Error on clip {i+1}: {exc}")

            export_log.sort(key=lambda item: item["clip_index"])
            progress_bar.progress(100)
            status_container.empty()
            telemetry_text.empty()
            st.success("✨ Studio-grade viral distillation complete!")

            st.write("")
            st.markdown("### 🎬 Generated Viral Highlights")

            existing_clips = []
            for i, seg in enumerate(segments):
                out_path = os.path.join(render_dir, f"{prefix}_{i+1}.mp4")
                if os.path.exists(out_path):
                    existing_clips.append(out_path)
                    duration_str = f"{seg['end'] - seg['start']:.1f}s"
                    st.markdown(
                        f"""
                        <div class="clip-card">
                            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
                                <strong style="font-size: 1.05rem; color: #ffffff;">#{i+1}. {seg.get('title', 'Highlight')}</strong>
                                <span style="background: rgba(99, 102, 241, 0.15); color: #818cf8; padding: 2px 10px; border-radius: 6px; font-size: 0.8rem; font-weight: 600;">{duration_str}</span>
                            </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    st.video(out_path)
                    st.write("")

            zip_buffer = BytesIO()
            with zipfile.ZipFile(
                zip_buffer, "w", compression=zipfile.ZIP_DEFLATED
            ) as zipf:
                for clip_path in existing_clips:
                    zipf.write(clip_path, arcname=os.path.basename(clip_path))
            zip_buffer.seek(0)

            zip_filename = f"{prefix}_bundle.zip"
            log_filename = f"{prefix}_export_log.json"
            log_bytes = json.dumps(export_log, indent=4).encode("utf-8")

            col_dl1, col_dl2 = st.columns(2)
            with col_dl1:
                st.download_button(
                    label="📦 Download All Clips (.zip bundle)",
                    data=zip_buffer.getvalue(),
                    file_name=zip_filename,
                    mime="application/zip",
                    use_container_width=True,
                )
            with col_dl2:
                st.download_button(
                    label="📄 Download Metadata Log (JSON)",
                    data=log_bytes,
                    file_name=log_filename,
                    mime="application/json",
                    use_container_width=True,
                )


if __name__ == "__main__":
    run_app()