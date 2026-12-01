#!/usr/bin/env bash
# Make MouseReader.app, then a dmg to hand out: dist/MouseReader.dmg
set -e
cd "$(dirname "$0")/.."
python3 -m pip install --upgrade pip >/dev/null
python3 -m pip install -r requirements.txt pyinstaller
export PYTHONPATH="$PWD/src"
[ -f assets/kokoro-v1.0.onnx ] || python3 -m mousereader.fetch_voice
python3 -m PyInstaller --noconfirm --clean --windowed \
  --name MouseReader --paths src --icon assets/icon.icns \
  --collect-all faster_whisper --collect-all ctranslate2 --collect-all onnxruntime \
  --collect-all kokoro_onnx --collect-all espeakng_loader --collect-all spellchecker \
  --add-data "assets:assets" run.py
hdiutil create -volname MouseReader -srcfolder dist/MouseReader.app -ov -format UDZO dist/MouseReader.dmg
echo "done: dist/MouseReader.dmg"
