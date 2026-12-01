"""Where the app keeps its things, on any of the three systems."""

import os
import sys
from pathlib import Path


def app_dir() -> Path:
    """The folder the app runs from, bundled into one file or run from source."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return Path(__file__).resolve().parents[2]


def assets_dir() -> Path:
    """The voice files. They travel with the app."""
    for place in (app_dir() / "assets",
                  Path(sys.executable).resolve().parent / "assets",
                  Path(sys.executable).resolve().parent):
        if (place / "kokoro-v1.0.onnx").exists():
            return place
    return app_dir() / "assets"


def model_path() -> Path:
    return assets_dir() / "kokoro-v1.0.onnx"


def voices_path() -> Path:
    return assets_dir() / "voices-v1.0.bin"


def data_dir() -> Path:
    """Settings, kept in the normal place for each system."""
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "MouseReader"


def state_dir() -> Path:
    """The log and the temporary sound files."""
    d = data_dir() / "state"
    d.mkdir(parents=True, exist_ok=True)
    return d
