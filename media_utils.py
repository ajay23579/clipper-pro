import hashlib
import os
import subprocess
import sys
from dataclasses import dataclass

import cv2
import streamlit as st
from PIL import Image

from hardware import FFMPEG_EXE, WORK_DIR


@dataclass
class ClipSegment:
    start: float
    end: float
    title: str
    position: str = "center"

    def to_dict(self) -> dict:
        return {
            "start": self.start,
            "end": self.end,
            "title": self.title,
            "position": self.position,
        }


class MediaManager:
    """Handles video stream inspection, yt-dlp downloading, frame previews, and fallback segments."""

    @staticmethod
    def _probe_text(file_path: str) -> str:
        probe = subprocess.run(
            [FFMPEG_EXE, "-hide_banner", "-i", file_path],
            capture_output=True,
            text=True,
        )
        return f"{probe.stderr or ''}\n{probe.stdout or ''}"

    @classmethod
    def has_audio_stream(cls, video_path: str | None) -> bool:
        if (
            not video_path
            or not os.path.isfile(video_path)
            or os.path.getsize(video_path) == 0
        ):
            return False
        return "Audio:" in cls._probe_text(video_path)

    @classmethod
    def has_video_stream(cls, file_path: str | None) -> bool:
        if (
            not file_path
            or not os.path.isfile(file_path)
            or os.path.getsize(file_path) == 0
        ):
            return False

        cap = cv2.VideoCapture(file_path)
        if cap.isOpened():
            w = cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0
            h = cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0
            cap.release()
            if w > 0 and h > 0:
                return True

        return "Video:" in cls._probe_text(file_path)

    @classmethod
    def find_downloaded_video(cls, source_id: str, target_path: str) -> str | None:
        candidates = []
        if os.path.isfile(target_path):
            candidates.append(target_path)

        prefix = f"source_video_{source_id}."
        for fname in os.listdir(WORK_DIR):
            if fname.startswith(prefix) and not fname.endswith(
                (".part", ".ytdl", ".temp")
            ):
                full = os.path.join(WORK_DIR, fname)
                if full not in candidates and os.path.isfile(full):
                    candidates.append(full)

        video_only_fallback = None
        for cand in candidates:
            if cls.has_video_stream(cand):
                if cls.has_audio_stream(cand):
                    return cand
                if video_only_fallback is None:
                    video_only_fallback = cand
        return video_only_fallback

    @classmethod
    def ensure_local_video(cls, clean_source: str, status_slot=None) -> str | None:
        if not clean_source:
            return None
        if os.path.isfile(clean_source):
            if not cls.has_video_stream(clean_source):
                raise RuntimeError(f"Local file has no video stream: {clean_source}")
            return clean_source

        dl_cache = st.session_state.setdefault("downloaded_videos", {})
        cached = dl_cache.get(clean_source)
        if cached and cls.has_video_stream(cached) and cls.has_audio_stream(cached):
            return cached

        source_id = hashlib.md5(clean_source.encode("utf-8")).hexdigest()[:10]
        vid_file = os.path.join(WORK_DIR, f"source_video_{source_id}.mp4")

        existing = cls.find_downloaded_video(source_id, vid_file)
        if existing and cls.has_audio_stream(existing):
            dl_cache[clean_source] = existing
            return existing

        if status_slot is not None:
            status_slot.caption("📥 Downloading video + audio into workspace...")

        attempts = [
            [
                "--extractor-args",
                "youtube:player_client=tv,web_safari,mweb",
                "-f",
                "bestvideo[height<=720]+bestaudio/best[height<=720]/bestvideo+bestaudio/best",
                "--merge-output-format",
                "mp4",
            ],
            [
                "-f",
                "bestvideo[height<=720]+bestaudio/best[height<=720]/bestvideo+bestaudio/best",
                "--merge-output-format",
                "mp4",
            ],
            [
                "-f",
                "bestvideo+bestaudio/best",
                "--merge-output-format",
                "mp4",
            ],
        ]

        last_err = None
        for extra_args in attempts:
            cmd = [
                sys.executable,
                "-m",
                "yt_dlp",
                "--no-warnings",
                "--ffmpeg-location",
                FFMPEG_EXE,
                *extra_args,
                "--output",
                vid_file,
                clean_source,
            ]
            res = subprocess.run(cmd, capture_output=True, text=True)
            found = cls.find_downloaded_video(source_id, vid_file)
            if res.returncode == 0 and found:
                dl_cache[clean_source] = found
                return found
            details = (res.stderr or res.stdout or "").strip()[-400:]
            last_err = RuntimeError(
                details
                or f"yt-dlp downloaded no playable video stream for {clean_source}"
            )

        if existing:
            dl_cache[clean_source] = existing
            return existing
        if last_err is not None:
            raise last_err
        return None

    @staticmethod
    def extract_mono_mp3(video_path: str, audio_out_path: str) -> None:
        res = subprocess.run(
            [
                FFMPEG_EXE,
                "-y",
                "-i",
                video_path,
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-b:a",
                "32k",
                "-codec:a",
                "libmp3lame",
                audio_out_path,
            ],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            raise RuntimeError(
                f"Audio extraction failed (exit {res.returncode}): "
                f"{(res.stderr or res.stdout or '')[-500:]}"
            )

    @staticmethod
    def get_duration_sec(video_path: str) -> float:
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return 0.0
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        frames = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0
        cap.release()
        return (frames / fps) if fps > 0 and frames > 0 else 0.0

    @classmethod
    def build_fallback_segments(
        cls, video_path: str, min_sec: int, max_sec: int, max_clips: int = 4
    ) -> list[dict]:
        total_dur = cls.get_duration_sec(video_path)
        clip_len = max(5.0, min(float(max_sec), max(float(min_sec), 25.0)))
        if total_dur <= 0:
            return [ClipSegment(0.0, clip_len, "Highlight 1").to_dict()]

        if total_dur <= clip_len:
            return [ClipSegment(0.0, round(total_dur, 2), "Highlight 1").to_dict()]

        segments: list[dict] = []
        step = max(clip_len, total_dur / max_clips)
        cur = 0.0
        idx = 1
        while cur + 1.0 < total_dur and len(segments) < max_clips:
            end = min(total_dur, cur + clip_len)
            if end - cur >= min(5.0, float(min_sec)):
                segments.append(
                    ClipSegment(
                        round(cur, 2), round(end, 2), f"Highlight {idx}"
                    ).to_dict()
                )
                idx += 1
            cur += step

        return segments or [
            ClipSegment(
                0.0, round(min(total_dur, clip_len), 2), "Highlight 1"
            ).to_dict()
        ]

    @staticmethod
    def get_frame_at_ratio(
        video_path: str | None, ratio: float = 0.5
    ) -> Image.Image | None:
        if not video_path or not os.path.isfile(video_path):
            return None

        clamped_ratio = max(0.0, min(1.0, float(ratio)))
        mtime = os.path.getmtime(video_path)
        cache_key = f"{video_path}|{mtime}|{clamped_ratio:.4f}"
        frame_cache = st.session_state.setdefault("preview_frames", {})
        if cache_key in frame_cache:
            return frame_cache[cache_key]

        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return None

        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        total_frames = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0
        total_duration = (total_frames / fps) if total_frames > 0 else 0.0
        target_sec = total_duration * clamped_ratio

        cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, target_sec) * 1000.0)
        ok, frame = cap.read()
        cap.release()

        if not ok or frame is None:
            return None

        pil_img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        frame_cache[cache_key] = pil_img
        return pil_img
