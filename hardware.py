import json
import os
import subprocess
from dataclasses import dataclass

import imageio_ffmpeg
import streamlit as st

FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WORK_DIR = os.path.join(BASE_DIR, "workspace")
os.makedirs(WORK_DIR, exist_ok=True)


@dataclass(frozen=True)
class EncoderInfo:
    codec: str
    label: str
    is_hardware: bool


class HardwareDetector:
    """Detects available FFmpeg H.264 encoders with caching."""

    @staticmethod
    @st.cache_resource
    def detect_h264_encoder() -> EncoderInfo:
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
                return EncoderInfo("h264_amf", "AMD AMF (GPU)", True)
            if "h264_qsv" in out:
                return EncoderInfo("h264_qsv", "Intel QuickSync (GPU)", True)
            if "h264_nvenc" in out:
                return EncoderInfo("h264_nvenc", "NVIDIA NVENC (GPU)", True)
        except Exception:
            pass
        return EncoderInfo("libx264", "CPU (libx264)", False)


class JsonExtractor:
    """Extracts and parses JSON arrays from LLM responses."""

    @staticmethod
    def extract_array(raw_text: str) -> list:
        cleaned = (raw_text or "").strip()
        if "```" in cleaned:
            cleaned = cleaned.replace("```json", "").replace("```", "").strip()
        start_idx = cleaned.find("[")
        end_idx = cleaned.rfind("]")
        if start_idx == -1 or end_idx == -1 or end_idx <= start_idx:
            raise ValueError(
                f"Model did not return a valid JSON array: {cleaned[:300]}"
            )
        return json.loads(cleaned[start_idx : end_idx + 1])
