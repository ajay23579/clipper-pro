from google import genai

from hardware import extract_json_array


def analyze_viral_segments(
    api_key: str, audio_path: str, min_sec: int, max_sec: int, hook_style: str
) -> list:
    client = genai.Client(api_key=api_key)
    audio_file = client.files.upload(file=audio_path, config={"mime_type": "audio/mp3"})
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

    target_models = ["gemini-3.8-flash", "gemini-3.5-flash-lite"]
    response = None
    last_err = None
    for model_name in target_models:
        try:
            response = client.models.generate_content(
                model=model_name, contents=[audio_file, prompt]
            )
            break
        except Exception as exc:
            last_err = exc
            continue

    try:
        client.files.delete(name=audio_file.name)
    except Exception:
        pass

    if not response or not response.text:
        raise RuntimeError(
            f"Gemini models are currently unavailable or failed: {last_err}"
        )

    segments = extract_json_array(response.text)
    valid_segments = []
    for seg in segments:
        try:
            start_val = float(seg["start"])
            end_val = float(seg["end"])
        except (KeyError, TypeError, ValueError):
            continue
        if start_val >= 0 and end_val > start_val:
            valid_segments.append(
                {
                    "start": start_val,
                    "end": end_val,
                    "title": str(seg.get("title") or "Highlight"),
                    "position": str(seg.get("position") or "center"),
                }
            )

    valid_segments.sort(key=lambda x: x["start"])
    non_overlapping = []
    last_end = -1.0
    for seg in valid_segments:
        if seg["start"] >= last_end:
            non_overlapping.append(seg)
            last_end = seg["end"]
    return non_overlapping