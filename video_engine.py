import os
import subprocess

import cv2
import numpy as np

from hardware import FFMPEG_EXE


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
) -> str:
    duration = max(0.5, float(end_sec) - float(start_sec))
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    if os.path.exists(output_path):
        os.remove(output_path)

    is_vertical = "Vertical" in output_format
    lut_filter = get_color_grade_filter(input_video, start_sec, end_sec, color_grade_mode)

    if is_vertical:
        filter_complex = (
            f"[0:v]scale=1080:1920:force_original_aspect_ratio=increase,"
            f"crop=1080:1920,boxblur=30:30,setsar=1{lut_filter}[bg];"
            f"[0:v]scale=1080:-2,setsar=1{lut_filter}[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2[v_out]"
        )
    else:
        filter_complex = (
            f"[0:v]scale=1920:1080:force_original_aspect_ratio=decrease,"
            f"setsar=1{lut_filter}[v_out]"
        )

    if "Auto-Detect" in hw_preference:
        active_enc = detected_default
    elif "AMD" in hw_preference:
        active_enc = "h264_amf"
    elif "Intel" in hw_preference:
        active_enc = "h264_qsv"
    elif "NVIDIA" in hw_preference:
        active_enc = "h264_nvenc"
    else:
        active_enc = "libx264"

    if "YouTube Shorts" in profile_pref:
        target_crf = 16
        qsv_qual = 16
        amf_quality = "speed"
    elif "Instagram Reels" in profile_pref:
        target_crf = 20
        qsv_qual = 20
        amf_quality = "balanced"
    else:
        target_crf = 18
        qsv_qual = 18
        amf_quality = "balanced"

    if active_enc == "h264_amf":
        codec_args = ["-c:v", "h264_amf", "-quality", amf_quality]
    elif active_enc == "h264_qsv":
        codec_args = ["-c:v", "h264_qsv", "-global_quality", str(qsv_qual)]
    elif active_enc == "h264_nvenc":
        codec_args = ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", str(target_crf)]
    else:
        codec_args = ["-c:v", "libx264", "-preset", "medium", "-crf", str(target_crf)]

    cmd = [
        FFMPEG_EXE,
        "-y",
        "-ss",
        str(start_sec),
        "-i",
        input_video,
        "-t",
        str(duration),
        "-filter_complex",
        filter_complex,
        "-map",
        "[v_out]",
        "-map",
        "0:a?",
    ] + codec_args + [
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-af",
        "loudnorm=I=-14:TP=-1.5:LRA=11",
        output_path,
    ]

    try:
        subprocess.run(
            cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
    except subprocess.CalledProcessError:
        fallback_cmd = [
            FFMPEG_EXE,
            "-y",
            "-ss",
            str(start_sec),
            "-i",
            input_video,
            "-t",
            str(duration),
            "-filter_complex",
            filter_complex,
            "-map",
            "[v_out]",
            "-map",
            "0:a?",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            str(target_crf),
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-af",
            "loudnorm=I=-14:TP=-1.5:LRA=11",
            output_path,
        ]
        subprocess.run(
            fallback_cmd,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    if progress_dir:
        marker = os.path.join(
            progress_dir, f"done_{os.path.basename(output_path)}.flag"
        )
        with open(marker, "w", encoding="utf-8") as f:
            f.write("1")

    return output_path