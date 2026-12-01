"""Playing the sound, and stopping it the moment it is told to."""

import os
import shutil
import subprocess
import sys
import tempfile
import threading
import wave

import numpy as np

from .paths import state_dir


def _linux_player():
    for name, extra in (("pw-play", []), ("paplay", []), ("aplay", ["-q"])):
        if shutil.which(name):
            return [name] + extra
    return []


def _write_wav(samples, rate, volume) -> str:
    """A small wav file in the app's own state folder, loudness already applied."""
    pcm = (np.clip(np.asarray(samples, dtype=np.float32) * float(volume), -1.0, 1.0) * 32767).astype(np.int16)
    handle, path = tempfile.mkstemp(prefix="say-", suffix=".wav", dir=str(state_dir()))
    os.close(handle)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(rate))
        w.writeframes(pcm.tobytes())
    return path


class Player:
    """One sound at a time. A new one always cuts the old one dead."""

    def __init__(self):
        self._proc = None
        self._lock = threading.Lock()

    def playing(self) -> bool:
        with self._lock:
            return self._proc is not None and self._proc.poll() is None

    def play(self, samples, rate, volume=0.8):
        self.stop()
        path = _write_wav(samples, rate, volume)
        proc = self._start(path)
        with self._lock:
            self._proc = proc
        return path

    def _start(self, path):
        if sys.platform == "win32":
            import winsound

            def run():
                try:
                    winsound.PlaySound(path, winsound.SND_FILENAME)
                finally:
                    _forget(path)
            t = threading.Thread(target=run, daemon=True)
            t.start()
            return t

        if sys.platform == "darwin":
            cmd = ["afplay", path]
        else:
            base = _linux_player()
            if not base:
                _forget(path)
                raise RuntimeError("no sound player found on this system")
            cmd = base + [path]
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            _forget(path)
            raise
        threading.Thread(target=_wait_then_forget, args=(proc, path), daemon=True).start()
        return proc

    def stop(self):
        with self._lock:
            proc = self._proc
            self._proc = None
        if proc is None:
            return
        try:
            if isinstance(proc, threading.Thread):
                # On Windows the sound plays on its own thread and has to be
                # told to stop, or it keeps talking after a click.
                if sys.platform == "win32":
                    import winsound
                    winsound.PlaySound(None, winsound.SND_PURGE)
                return
            if proc.poll() is None:
                proc.kill()
        except Exception:
            pass


def _wait_then_forget(proc, path):
    try:
        proc.wait()
    except Exception:
        pass
    _forget(path)


def _forget(path):
    try:
        os.unlink(path)
    except Exception:
        pass
