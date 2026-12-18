#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"
VENV_DIR=".venv"

if ! command -v "$PYTHON" >/dev/null 2>&1; then
    echo "Error: $PYTHON not found. Install Python 3 first." >&2
    exit 1
fi

if [ "$(uname)" = "Linux" ] && ! command -v iw >/dev/null 2>&1; then
    echo "Warning: 'iw' not found. WISP needs it to read Wi-Fi RSSI on Linux." >&2
    echo "         On Debian/Ubuntu/Raspberry Pi OS: sudo apt install iw" >&2
fi

if [ ! -d "$VENV_DIR" ]; then
    echo "Creating virtual environment in $VENV_DIR..."
    "$PYTHON" -m venv "$VENV_DIR"
fi

echo "Installing requirements..."
"$VENV_DIR/bin/pip" install --upgrade pip >/dev/null
"$VENV_DIR/bin/pip" install -r requirements.txt

echo "Setup complete. Run ./start.sh to start WISP."
