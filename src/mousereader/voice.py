"""The voice. It lives in this app; nothing outside is asked to speak."""

import threading

import numpy as np
from kokoro_onnx import Kokoro

from .paths import model_path, voices_path

# The good ones, said in plain words. The rest are shown by their own names.
NICE_NAMES = {
    "af_heart": "Heart (US woman)",
    "af_bella": "Bella (US woman)",
    "af_nicole": "Nicole (US woman, soft)",
    "af_sarah": "Sarah (US woman)",
    "af_sky": "Sky (US woman, young)",
    "am_michael": "Michael (US man)",
    "am_adam": "Adam (US man)",
    "am_onyx": "Onyx (US man, deep)",
    "bf_emma": "Emma (UK woman)",
    "bf_isabella": "Isabella (UK woman)",
    "bm_george": "George (UK man)",
    "bm_lewis": "Lewis (UK man)",
    "bm_daniel": "Daniel (UK man)",
}

PREFERRED_ORDER = [
    "af_bella", "af_heart", "af_nicole", "af_sarah", "af_sky",
    "am_michael", "am_adam", "am_onyx",
    "bf_emma", "bf_isabella", "bm_george", "bm_lewis", "bm_daniel",
]


LANG_WORDS = {
    "a": "US English", "b": "UK English", "e": "Spanish", "f": "French",
    "h": "Hindi", "i": "Italian", "j": "Japanese", "p": "Portuguese",
    "z": "Chinese",
}
WHO_WORDS = {"f": "woman", "m": "man"}

# What the voice library wants to be told, per first letter of the voice name.
LANG_CODES = {
    "a": "en-us", "b": "en-gb", "e": "es", "f": "fr-fr", "h": "hi",
    "i": "it", "j": "ja", "p": "pt-br", "z": "cmn",
}


def nice_name(voice_id: str) -> str:
    if voice_id in NICE_NAMES:
        return NICE_NAMES[voice_id]
    lang = LANG_WORDS.get(voice_id[:1], "")
    who = WHO_WORDS.get(voice_id[1:2], "")
    short = voice_id.split("_", 1)[-1].title()
    bits = ", ".join(part for part in (lang, who) if part)
    return "%s (%s)" % (short, bits) if bits else voice_id


def language_of(voice_id: str) -> str:
    return LANG_CODES.get(voice_id[:1], "en-us")


class Voice:
    def __init__(self, model=None, voices=None):
        self.model = str(model or model_path())
        self.voices = str(voices or voices_path())
        self._kokoro = None
        self._lock = threading.Lock()
        self._names = None

    def ready(self) -> bool:
        return self._kokoro is not None

    def warm(self):
        """Load the voice into memory. Half a second, once."""
        with self._lock:
            if self._kokoro is None:
                if not (self.model and self.voices):
                    raise RuntimeError("the voice files are missing")
                self._kokoro = Kokoro(self.model, self.voices)
        return self._kokoro

    def names(self):
        if self._names is None:
            try:
                found = list(self.warm().get_voices())
            except Exception:
                found = []
            preferred = [v for v in PREFERRED_ORDER if v in found]
            rest = sorted(v for v in found if v not in preferred)
            self._names = preferred + rest
        return self._names

    def say(self, text: str, voice: str, speed: float = 1.0):
        """Text in, sound out. Returns (samples, rate)."""
        kokoro = self.warm()
        audio, rate = kokoro.create(
            text, voice=voice, speed=float(speed), lang=language_of(voice)
        )
        return np.asarray(audio, dtype=np.float32), int(rate)
