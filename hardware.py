import json
import os
import subprocess
import tempfile

import imageio_ffmpeg
import streamlit as st

FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()
WORK_DIR = os.path.join(tempfile.gettempdir(), "clipper_pro_workspace")
os.makedirs(WORK_DIR, exist_ok=True)


@st.cache_resource
def detect_gpu_hardware() -> tuple[str, str]:
    """Probes FFmpeg encoders, prioritizing AMD and Intel hardware acceleration."""
    try:
        res = subprocess.run(
            [FFMPEG_EXE, "-encoders"],
            capture_output=True,
            text=True,
            check=True,
            timeout=3,
        )
        out = res.stdout
        if "h264_amf" in out:
            return "h264_amf", "AMD AMF (GPU)"
        if "h264_qsv" in out:
            return "h264_qsv", "Intel QuickSync (GPU)"
        if "h264_nvenc" in out:
            return "h264_nvenc", "NVIDIA NVENC (GPU)"
    except Exception:
        pass
    return "libx264", "CPU (libx264)"


def extract_json_array(raw_text: str) -> list:
    cleaned = raw_text.strip()
    if "```" in cleaned:
        cleaned = cleaned.replace("```json", "").replace("```", "").strip()
    start_idx = cleaned.find("[")
    end_idx = cleaned.rfind("]")
    if start_idx == -1 or end_idx == -1 or end_idx <= start_idx:
        raise ValueError(f"Model did not return a valid JSON array: {raw_text[:300]}")
    return json.loads(cleaned[start_idx : end_idx + 1])