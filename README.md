# Clipper Pro ⚡

An AI-powered video clipping studio built with **Streamlit**, **Google GenAI**, **OpenCV**, and **FFmpeg**. Give it a YouTube link or a local video file, choose the style of clips you want, and it automatically detects the best moments, crops and color-grades them, and exports ready-to-share clips in parallel.

---

## How the Workflow Works (End-to-End)

1. **Source Resolution:** Accepts either a local video file path on your computer or a YouTube URL (downloaded at up to 720p via `yt-dlp`).
2. **Audio Extraction:** Uses FFmpeg to extract a lightweight mono MP3 track (`32 kbps`) so the AI can analyze speech quickly.
3. **AI Hook Detection:** Uploads the audio to Google Gemini (`gemini-3.8-flash` with fallback to `gemini-3.5-flash-lite`) to identify non-overlapping, self-contained timestamps matching your chosen hook style and duration range.
4. **Parallel Video Rendering:** Uses Python's `ProcessPoolExecutor` to cut, reframe (`9:16` vertical with blurred background or `16:9` horizontal), color-grade, and loudness-normalize (`-14 LUFS`) all clips simultaneously using GPU acceleration if available.
5. **Preview & Export:** Displays each rendered clip in the browser and lets you download all clips as a `.zip` bundle along with a JSON metadata log.

---

## What Each File Does

| File | Role / What It Does |
| :--- | :--- |
| **`app.py`** | **Main Streamlit Application & Orchestrator.** Renders the web UI, handles user settings (API key, aspect ratio, duration bounds, hook style, GPU preference, export profile), downloads YouTube videos, extracts audio, caches AI results, runs parallel rendering workers, and serves video previews plus `.zip` and `.json` downloads. |
| **`hardware.py`** | **System Utilities & GPU Probing.** Locates the bundled `ffmpeg` executable (`imageio-ffmpeg`), creates the temporary workspace folder (`clipper_pro_workspace`), probes FFmpeg for hardware H.264 encoders (`h264_amf`, `h264_qsv`, `h264_nvenc`, or CPU `libx264`), and extracts clean JSON arrays from Gemini responses. |
| **`ai_analyzer.py`** | **Gemini AI Segment Analyzer.** Uploads the extracted MP3 audio to the Gemini Files API, prompts the model to find complete, non-cutting highlight hooks within your min/max duration, deletes the remote audio file afterward, and validates/sorts non-overlapping start and end timestamps. |
| **`video_engine.py`** | **Color Grading & FFmpeg Rendering Engine.** Samples the midpoint frame of each clip with OpenCV/NumPy to apply adaptive brightness/contrast grading (or cinematic high-contrast grading), builds the FFmpeg `filter_complex` pipeline for `9:16` or `16:9` framing, normalizes audio loudness, and falls back to `libx264` if a hardware encoder fails. |
| **`requirements.txt`** | Lists all required Python libraries (`streamlit`, `google-genai`, `opencv-python`, `numpy`, `imageio-ffmpeg`, `yt-dlp`). |
| **`setup.sh`** | First-time setup script for Linux: installs `python3-venv` if missing, creates `.venv`, installs `requirements.txt`, and launches `app.py`. |
| **`run_linux.sh`** | One-command launcher for Linux (sets up `.venv` if needed, ensures dependencies are installed, and starts Streamlit). |
| **`run_mac.sh`** | One-command launcher for macOS (sets up `.venv` if needed, installs dependencies, and starts Streamlit). |
| **`run.bat`** | Double-click launcher for Windows Command Prompt (creates `.venv`, installs dependencies, and starts Streamlit). |
| **`run.ps1`** | Launcher script for Windows PowerShell (creates `.venv`, installs dependencies, and starts Streamlit). |
| **`.gitignore`** | Prevents virtual environments (`.venv/`), Python cache (`__pycache__/`), temporary workspace files, rendered videos/audio, and API keys/secrets from being committed to Git. |

---

## How to Run It

### Prerequisites
* **Python 3.10+** installed on your system.
* A **Google Gemini API Key** (set as an environment variable or entered directly in the app's settings panel).

### Option A: Quick Start Using the Included Scripts

1. *(Optional)* Set your Gemini API key in your terminal before launching:
   * **Linux / macOS:**
     ```bash
     export GEMINI_API_KEY="your_gemini_api_key_here"
     ```
   * **Windows (PowerShell):**
     ```powershell
     $env:GEMINI_API_KEY="your_gemini_api_key_here"
     ```
   * **Windows (Command Prompt):**
     ```bat
     set GEMINI_API_KEY=your_gemini_api_key_here
     ```

2. Run the script for your operating system:
   * **Linux:**
     ```bash
     chmod +x setup.sh run_linux.sh
     ./run_linux.sh
     ```
   * **macOS:**
     ```bash
     chmod +x run_mac.sh
     ./run_mac.sh
     ```
   * **Windows (Command Prompt / Explorer):** Double-click `run.bat` or run `run.bat` in `cmd`.
   * **Windows (PowerShell):**
     ```powershell
     .\run.ps1
     ```

### Option B: Manual Setup & Run

1. **Create and activate a virtual environment:**
   * **Linux / macOS:**
     ```bash
     python3 -m venv .venv
     source .venv/bin/activate
     ```
   * **Windows (PowerShell):**
     ```powershell
     python -m venv .venv
     .\.venv\Scripts\Activate.ps1
     ```
   * **Windows (Command Prompt):**
     ```bat
     python -m venv .venv
     .venv\Scripts\activate.bat
     ```

2. **Install dependencies:**
   ```bash
   pip install --upgrade pip
   pip install -r requirements.txt