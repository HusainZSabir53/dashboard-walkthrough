#!/bin/bash
# One-time setup for the stills tour: a Python venv (Pillow, numpy, kokoro-onnx) and the Kokoro model (~340 MB).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="${PYTHON:-$(command -v python3.12 || command -v python3.11 || command -v python3.10 || command -v python3)}"
[ -x "$HERE/.venv/bin/python" ] || "$PY" -m venv "$HERE/.venv"
"$HERE/.venv/bin/pip" install -q pillow numpy kokoro-onnx
KDIR="${KOKORO_DIR:-$HOME/.cache/kokoro}"; mkdir -p "$KDIR"
REL=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
for f in kokoro-v1.0.onnx voices-v1.0.bin; do
  [ -s "$KDIR/$f" ] || curl -fL --progress-bar -o "$KDIR/$f" "$REL/$f"
done
command -v ffmpeg >/dev/null || [ -x "$HERE/../lib/node_modules/ffmpeg-static/ffmpeg" ] || \
  echo "No ffmpeg on PATH: install it, or run 'npm install' in lib/ once (ffmpeg-static)."
echo "Ready: $HERE/.venv/bin/python, Kokoro in $KDIR"
