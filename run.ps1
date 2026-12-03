Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

Set-Location -Path $PSScriptRoot

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Error "Python is not installed or not on PATH."
    exit 1
}

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Creating virtual environment in .venv..."
    python -m venv .venv
}

& ".venv\Scripts\Activate.ps1"

python -m pip install --upgrade pip
if (Test-Path "requirements.txt") {
    Write-Host "Installing dependencies from requirements.txt..."
    pip install -r requirements.txt
} else {
    Write-Error "requirements.txt not found in $PSScriptRoot"
    exit 1
}

Write-Host "Launching Clipper Pro..."
streamlit run app.py @args