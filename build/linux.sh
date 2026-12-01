#!/usr/bin/env bash
# Make one file that runs on any Linux: dist/MouseReader
set -e
cd "$(dirname "$0")/.."
python3 -m pip install --upgrade pip >/dev/null
python3 -m pip install -r requirements.txt pyinstaller
export PYTHONPATH="$PWD/src"
# The voice is too big for the repository, so it is fetched once before packing.
[ -f assets/kokoro-v1.0.onnx ] || python3 -m mousereader.fetch_voice
# Newer Qt will not open a window without this library, so it goes inside the file.
extra=()
for lib in /usr/lib/x86_64-linux-gnu/libxcb-cursor.so.0 vendor/extracted/usr/lib/x86_64-linux-gnu/libxcb-cursor.so.0; do
  if [ -e "$lib" ]; then extra+=(--add-binary "$lib:."); break; fi
done
python3 -m PyInstaller --noconfirm --clean --onefile --windowed \
  --name MouseReader --paths src \
  --collect-all faster_whisper --collect-all ctranslate2 --collect-all onnxruntime \
  --collect-all kokoro_onnx --collect-all espeakng_loader --collect-all spellchecker \
  --add-data "assets:assets" "${extra[@]}" run.py
echo "done: dist/MouseReader"
