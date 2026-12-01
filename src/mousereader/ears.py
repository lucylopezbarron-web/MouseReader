"""The listening half: a microphone, and words out of it.

The microphone is Qt's, so it works the same on Linux, Windows and the Mac.
The words come from a Whisper model that runs on the processor, the same way the
voice does. The first time it is used it fetches itself, about 75 MB, then it
never asks again.
"""

import threading

import numpy as np

WANTED_RATE = 16000
MODEL_NAME = "base"

_model = None
_model_lock = threading.Lock()
_run_lock = threading.Lock()
_last_language = "en"


def last_language() -> str:
    """The language of the last thing heard, so the spelling can follow it."""
    return _last_language


def _samples_from(raw: bytes, fmt) -> np.ndarray:
    """Whatever the microphone gave, as quiet floats, one ear, 16 kHz."""
    from PySide6.QtMultimedia import QAudioFormat

    kind = fmt.sampleFormat()
    channels = max(1, fmt.channelCount())
    if kind == QAudioFormat.Int16:
        data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif kind == QAudioFormat.Int32:
        data = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    elif kind == QAudioFormat.Float:
        data = np.frombuffer(raw, dtype=np.float32).copy()
    else:
        data = np.frombuffer(raw, dtype=np.uint8).astype(np.float32) / 128.0 - 1.0
    if channels > 1 and data.size >= channels:
        data = data[: data.size - (data.size % channels)].reshape(-1, channels).mean(axis=1)
    rate = fmt.sampleRate()
    if rate != WANTED_RATE and data.size:
        span = np.arange(int(data.size * WANTED_RATE / rate))
        data = np.interp(span * (rate / WANTED_RATE), np.arange(data.size), data).astype(np.float32)
    return data


class Ears:
    """Holds the microphone open while the person talks."""

    def __init__(self):
        self._source = None
        self._device = None
        self._format = None
        self._pieces = []

    def available(self) -> bool:
        try:
            from PySide6.QtMultimedia import QMediaDevices

            return not QMediaDevices.defaultAudioInput().isNull()
        except Exception:
            return False

    def start(self):
        from PySide6.QtMultimedia import QAudioSource, QMediaDevices

        device = QMediaDevices.defaultAudioInput()
        if device.isNull():
            raise RuntimeError("no microphone was found")
        fmt = device.preferredFormat()
        self._format = fmt
        self._pieces = []
        self._source = QAudioSource(device, fmt)
        self._device = self._source.start()
        if self._device is None:
            raise RuntimeError("the microphone would not open")

    def pour(self):
        """Take whatever has arrived since last time."""
        if self._device is None:
            return
        try:
            chunk = self._device.readAll()
        except Exception:
            return
        if chunk is not None and chunk.size():
            self._pieces.append(bytes(chunk.data()))

    def snapshot(self):
        """Everything caught so far, without stopping. For typing as you talk."""
        self.pour()
        if self._format is None or not self._pieces:
            return None
        return _samples_from(b"".join(self._pieces), self._format)

    def stop(self) -> np.ndarray:
        samples = np.zeros(0, dtype=np.float32)
        try:
            self.pour()
            if self._source is not None:
                self._source.stop()
            if self._format is not None and self._pieces:
                samples = _samples_from(b"".join(self._pieces), self._format)
        finally:
            self._source = None
            self._device = None
            self._pieces = []
        return samples


def fresh(samples, since: int, overlap: int = WANTED_RATE * 2 // 5):
    """The sound not looked at yet, with a little of the end taken again.

    Typing as the person talks used to hand the whole recording over every
    time, so a long speech got slower and slower. Only the new part is given.
    """
    if samples is None or len(samples) <= since:
        return None, since
    start = max(0, since - overlap)
    return samples[start:], len(samples)


def loaded() -> bool:
    return _model is not None


def load():
    """Bring the listening model into memory, once."""
    global _model
    with _model_lock:
        if _model is None:
            from faster_whisper import WhisperModel

            _model = WhisperModel(MODEL_NAME, device="cpu", compute_type="int8")
    return _model


def transcribe(samples) -> str:
    """Sound in, words out."""
    if samples is None or len(samples) < WANTED_RATE // 3:
        return ""
    model = load()
    global _last_language
    with _run_lock:
        segments, info = model.transcribe(
            np.asarray(samples, dtype=np.float32),
            beam_size=1,
            vad_filter=True,
            condition_on_previous_text=False,
        )
        text = " ".join(part.text.strip() for part in segments).strip()
    if text and getattr(info, "language", None):
        _last_language = info.language
    return text
