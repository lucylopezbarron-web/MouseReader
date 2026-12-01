#!/usr/bin/env bash
# Make one file that runs on any Linux: dist/MouseReader
set -e
cd "$(dirname "$0")/.."
python3 -m pip install --upgrade pip >/dev/null
python3 -m pip install -r requirements.txt pyinstaller
export PYTHONPATH="$PWD/src"
# The voice is too big for the repository, so it is fetched once before packing.
[ -f assets/kokoro-v1.0.onnx ] || python3 -m mousereader.fetch_voice
python3 -m PyInstaller --noconfirm --clean --onefile --windowed \
  --name MouseReader --paths src \
  --collect-all faster_whisper --collect-all ctranslate2 --collect-all onnxruntime \
  --add-data "assets:assets" run.py
echo "done: dist/MouseReader"
