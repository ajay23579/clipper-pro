#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if ! command -v python3 >/dev/null 2>&1; then
    echo "Error: python3 is not installed." >&2
    exit 1
fi

if ! python3 -m venv --help >/dev/null 2>&1; then
    echo "venv module missing. Installing python3-venv via apt..."
    sudo apt update
    sudo apt install -y python3-venv
fi

if [ ! -x ".venv/bin/python" ]; then
    echo "Creating virtual environment in .venv..."
    python3 -m venv .venv
fi

# shellcheck disable=SC1091
source ".venv/bin/activate"

python -m pip install --upgrade pip
if [ -f "requirements.txt" ]; then
    echo "Installing dependencies from requirements.txt..."
    pip install -r requirements.txt
else
    echo "Error: requirements.txt not found in $SCRIPT_DIR" >&2
    exit 1
fi

echo "Launching Clipper Pro..."
exec streamlit run app.py "$@"