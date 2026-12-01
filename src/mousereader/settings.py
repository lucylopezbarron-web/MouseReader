"""The handful of choices the app remembers between runs."""

import json

from .paths import data_dir

DEFAULTS = {
    "on": True,
    "voice": "af_bella",
    "speed": 1.0,
    "volume": 0.8,
    "wait": 2.5,
    "read_highlight": True,
    "read_copy": True,
    "click_stops": True,
    "greet": True,
    "queue": False,
    "skip_links": True,
    "skip_code": True,
    "skip_emoji": True,
    "on_top": True,
    "fade": False,
    "auto_min": True,
}


class Settings:
    def __init__(self):
        self.file = data_dir() / "settings.json"
        self.values = dict(DEFAULTS)
        self.load()

    def load(self):
        try:
            with open(self.file, "r", encoding="utf-8") as f:
                saved = json.load(f)
            for key, value in saved.items():
                if key in DEFAULTS:
                    self.values[key] = value
        except Exception:
            pass
        return self

    def save(self):
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.file, "w", encoding="utf-8") as f:
                json.dump(self.values, f, indent=2)
        except Exception:
            pass

    def __getitem__(self, key):
        return self.values.get(key, DEFAULTS.get(key))

    def __setitem__(self, key, value):
        self.values[key] = value
        self.save()
