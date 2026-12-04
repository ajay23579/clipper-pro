from google import genai
from google.genai import types

from hardware import JsonExtractor


class ViralSegmentAnalyzer:
    """Analyzes extracted audio via Gemini models to identify high-retention clips."""

    MODELS = ("gemini-3.8-flash", "gemini-3.5-flash-lite")

    def __init__(self, api_key: str):
        self.client = genai.Client(api_key=api_key)

    def analyze(
        self, audio_path: str, min_sec: int, max_sec: int, hook_style: str
    ) -> list[dict]:
        audio_file = self.client.files.upload(
            file=audio_path, config={"mime_type": "audio/mp3"}
        )
        prompt = f"""Analyze this audio stream thoroughly. Find up to 4 high-value hooks ({min_sec}-{max_sec}s each) tailored specifically for this style: {hook_style}.

CRITICAL RULES:
1. Do NOT cut mid-sentence or omit vital context. Every clip must contain a clear beginning, middle, and standalone takeaway or punchline.
2. Return ONLY a raw JSON array matching this exact structure:
[
  {{
    "start": float,
    "end": float,
    "title": "string",
    "position": "center"
  }}
]"""

        response = None
        last_err = None
        for model_name in self.MODELS:
            try:
                response = self.client.models.generate_content(
                    model=model_name,
                    contents=[audio_file, prompt],
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json"
                    ),
                )
                break
            except Exception as exc:
                last_err = exc
                continue

        try:
            self.client.files.delete(name=audio_file.name)
        except Exception:
            pass

        if not response or not response.text:
            raise RuntimeError(
                f"Gemini models are currently unavailable or failed: {last_err}"
            )

        raw_segments = JsonExtractor.extract_array(response.text)
        return self._sanitize_segments(raw_segments)

    @staticmethod
    def _sanitize_segments(raw_segments: list) -> list[dict]:
        valid: list[dict] = []
        for seg in raw_segments:
            if not isinstance(seg, dict):
                continue
            try:
                start_val = float(seg["start"])
                end_val = float(seg["end"])
            except (KeyError, TypeError, ValueError):
                continue
            if start_val >= 0.0 and end_val > start_val:
                valid.append(
                    {
                        "start": start_val,
                        "end": end_val,
                        "title": str(seg.get("title") or "Highlight"),
                        "position": str(seg.get("position") or "center"),
                    }
                )

        valid.sort(key=lambda item: item["start"])
        deduped: list[dict] = []
        last_end = -1.0
        for seg in valid:
            if seg["start"] >= last_end:
                deduped.append(seg)
                last_end = seg["end"]
        return deduped


def analyze_viral_segments(
    api_key: str, audio_path: str, min_sec: int, max_sec: int, hook_style: str
) -> list[dict]:
    return ViralSegmentAnalyzer(api_key).analyze(
        audio_path, min_sec, max_sec, hook_style
    )
