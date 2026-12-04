import os
import subprocess
from dataclasses import dataclass

import cv2
import numpy as np

from hardware import FFMPEG_EXE
from media_utils import MediaManager


@dataclass
class RenderJob:
    input_video: str
    start_sec: float
    end_sec: float
    position: str
    output_format: str
    color_grade_mode: str
    hw_preference: str
    detected_default: str
    profile_pref: str
    output_path: str
    progress_dir: str | None = None
    layout_mode: str = "Standard (Blurred BG)"
    facecam_box: dict | None = None
    bottom_mode: str = "Blurred BG + Fit"


class VideoReframer:
    """Renders vertical or horizontal reframed clips with optional split-screen facecam."""

    @staticmethod
    def get_color_grade_filter(
        video_path: str, start_sec: float, end_sec: float, mode: str
    ) -> str:
        if mode == "None":
            return ""
        if mode == "Cinematic High-Contrast":
            return ",eq=contrast=1.15:saturation=1.2:brightness=0.02"

        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return ""

        mid_time = start_sec + ((end_sec - start_sec) / 2.0)
        cap.set(cv2.CAP_PROP_POS_MSEC, mid_time * 1000.0)
        success, frame = cap.read()
        cap.release()

        if not success or frame is None:
            return ",eq=contrast=1.08:saturation=1.1:brightness=0.0"

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        avg_brightness = float(np.mean(gray))

        if avg_brightness < 80:
            return ",eq=contrast=1.12:saturation=1.15:brightness=0.03"
        if avg_brightness > 180:
            return ",eq=contrast=1.10:saturation=1.08:brightness=-0.01"
        return ",eq=contrast=1.08:saturation=1.12:brightness=0.01"

    @staticmethod
    def _build_split_filter(
        lut_filter: str,
        facecam_box: dict | None,
        bottom_mode: str = "Blurred BG + Fit",
    ) -> str:
        box = facecam_box or {"left": 0.65, "top": 0.05, "width": 0.25, "height": 0.25}
        l = max(0.0, min(0.95, float(box.get("left", 0.65))))
        t = max(0.0, min(0.95, float(box.get("top", 0.05))))
        w = max(0.05, min(1.0 - l, float(box.get("width", 0.25))))
        h = max(0.05, min(1.0 - t, float(box.get("height", 0.25))))

        cam_branch = (
            f"[0:v]crop=iw*{w:.6f}:ih*{h:.6f}:iw*{l:.6f}:ih*{t:.6f},"
            f"scale=1080:960:force_original_aspect_ratio=increase,crop=1080:960,"
            f"setsar=1{lut_filter}[cam_top]"
        )

        if bottom_mode == "Fill / Crop":
            bot_branch = (
                f"[0:v]scale=1080:960:force_original_aspect_ratio=increase,crop=1080:960,"
                f"setsar=1{lut_filter}[bot_half]"
            )
        else:
            bot_branch = (
                f"[0:v]scale=1080:960:force_original_aspect_ratio=increase,crop=1080:960,"
                f"boxblur=20:20,setsar=1{lut_filter}[bot_bg];"
                f"[0:v]scale=1080:960:force_original_aspect_ratio=decrease,setsar=1{lut_filter}[bot_fg];"
                f"[bot_bg][bot_fg]overlay=(W-w)/2:(H-h)/2,setsar=1[bot_half]"
            )

        return f"{cam_branch};{bot_branch};[cam_top][bot_half]vstack=inputs=2,setsar=1[v_out]"

    @classmethod
    def _build_filter_complex(cls, job: RenderJob) -> str:
        is_vertical = "Vertical" in job.output_format
        lut_filter = cls.get_color_grade_filter(
            job.input_video, job.start_sec, job.end_sec, job.color_grade_mode
        )

        if is_vertical and "Split" in job.layout_mode:
            return cls._build_split_filter(
                lut_filter=lut_filter,
                facecam_box=job.facecam_box,
                bottom_mode=job.bottom_mode,
            )
        if is_vertical:
            return (
                f"[0:v]scale=1080:1920:force_original_aspect_ratio=increase,"
                f"crop=1080:1920,boxblur=25:25,setsar=1{lut_filter}[bg];"
                f"[0:v]scale=1080:-2,setsar=1{lut_filter}[fg];"
                f"[bg][fg]overlay=(W-w)/2:(H-h)/2[v_out]"
            )
        return (
            f"[0:v]scale=1920:1080:force_original_aspect_ratio=decrease,"
            f"setsar=1{lut_filter}[v_out]"
        )

    @staticmethod
    def _resolve_encoder_args(job: RenderJob) -> tuple[list[str], list[str]]:
        if "Auto-Detect" in job.hw_preference:
            active_enc = job.detected_default
        elif "AMD" in job.hw_preference:
            active_enc = "h264_amf"
        elif "Intel" in job.hw_preference:
            active_enc = "h264_qsv"
        elif "NVIDIA" in job.hw_preference:
            active_enc = "h264_nvenc"
        else:
            active_enc = "libx264"

        if "YouTube Shorts" in job.profile_pref:
            crf, qsv_q, amf_q = 16, 16, "speed"
        elif "Instagram Reels" in job.profile_pref:
            crf, qsv_q, amf_q = 20, 20, "balanced"
        else:
            crf, qsv_q, amf_q = 18, 18, "balanced"

        if active_enc == "h264_amf":
            codec_args = ["-c:v", "h264_amf", "-quality", amf_q]
        elif active_enc == "h264_qsv":
            codec_args = ["-c:v", "h264_qsv", "-global_quality", str(qsv_q)]
        elif active_enc == "h264_nvenc":
            codec_args = ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", str(crf)]
        else:
            codec_args = ["-c:v", "libx264", "-preset", "fast", "-crf", str(crf)]

        cpu_fallback_args = ["-c:v", "libx264", "-preset", "fast", "-crf", str(crf)]
        return codec_args, cpu_fallback_args

    @classmethod
    def render(cls, job: RenderJob) -> str:
        duration = max(0.5, float(job.end_sec) - float(job.start_sec))
        os.makedirs(os.path.dirname(os.path.abspath(job.output_path)), exist_ok=True)
        if os.path.exists(job.output_path):
            os.remove(job.output_path)

        filter_complex = cls._build_filter_complex(job)
        codec_args, cpu_fallback_args = cls._resolve_encoder_args(job)

        include_audio = MediaManager.has_audio_stream(job.input_video)
        media_args = (
            [
                "-map",
                "0:a?",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-af",
                "loudnorm=I=-14:TP=-1.5:LRA=11",
            ]
            if include_audio
            else ["-an"]
        )

        base_cmd = [
            FFMPEG_EXE,
            "-y",
            "-ss",
            str(max(0.0, float(job.start_sec))),
            "-i",
            job.input_video,
            "-t",
            str(duration),
            "-filter_complex",
            filter_complex,
            "-map",
            "[v_out]",
        ]

        try:
            subprocess.run(
                base_cmd + codec_args + media_args + [job.output_path],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
            )
        except subprocess.CalledProcessError:
            res = subprocess.run(
                base_cmd + cpu_fallback_args + media_args + [job.output_path],
                capture_output=True,
                text=True,
            )
            if res.returncode != 0:
                raise RuntimeError(
                    f"FFmpeg failed on {os.path.basename(job.output_path)}: {res.stderr[-400:]}"
                )

        if job.progress_dir:
            marker = os.path.join(
                job.progress_dir, f"done_{os.path.basename(job.output_path)}.flag"
            )
            with open(marker, "w", encoding="utf-8") as f:
                f.write("1")

        return job.output_path


def crop_and_reframe_pro(
    input_video: str,
    start_sec: float,
    end_sec: float,
    position: str,
    output_format: str,
    color_grade_mode: str,
    hw_preference: str,
    detected_default: str,
    profile_pref: str,
    output_path: str,
    progress_dir: str | None = None,
    layout_mode: str = "Standard (Blurred BG)",
    facecam_box: dict | None = None,
    bottom_mode: str = "Blurred BG + Fit",
) -> str:
    job = RenderJob(
        input_video=input_video,
        start_sec=start_sec,
        end_sec=end_sec,
        position=position,
        output_format=output_format,
        color_grade_mode=color_grade_mode,
        hw_preference=hw_preference,
        detected_default=detected_default,
        profile_pref=profile_pref,
        output_path=output_path,
        progress_dir=progress_dir,
        layout_mode=layout_mode,
        facecam_box=facecam_box,
        bottom_mode=bottom_mode,
    )
    return VideoReframer.render(job)
