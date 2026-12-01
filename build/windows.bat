@echo off
rem Make one file people can double click: dist\MouseReader.exe
setlocal
cd /d "%~dp0.."
python -m pip install --upgrade pip
python -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto :fail
set PYTHONPATH=%CD%\src
rem The voice is too big for the repository, so it is fetched once before packing.
if not exist assets\kokoro-v1.0.onnx python -m mousereader.fetch_voice
if errorlevel 1 goto :fail
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name MouseReader --paths src --icon assets\icon.ico ^
  --collect-all faster_whisper --collect-all ctranslate2 --collect-all onnxruntime ^
  --collect-all kokoro_onnx --collect-all espeakng_loader --collect-all spellchecker ^
  --add-data "assets;assets" run.py
if errorlevel 1 goto :fail
echo done: dist\MouseReader.exe
exit /b 0
:fail
echo something went wrong, see the lines above
exit /b 1
