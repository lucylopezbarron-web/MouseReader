"""Getting the voice, once, from the place it is published.

The voice is 340 MB, too big to keep in a git repository. So when the app is
run from source and the files are not there yet, it fetches them once and
keeps them in assets/. The installers have the files inside already.
"""

import urllib.request
from pathlib import Path

from .paths import assets_dir, model_path, voices_path

BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"

FILES = (
    ("kokoro-v1.0.onnx", BASE + "/kokoro-v1.0.onnx"),
    ("voices-v1.0.bin", BASE + "/voices-v1.0.bin"),
)


def voice_present() -> bool:
    return model_path().exists() and voices_path().exists()


def missing():
    folder = assets_dir()
    return [(name, url) for name, url in FILES if not (folder / name).exists()]


def _download(url: str, target: Path, say):
    part = target.with_suffix(target.suffix + ".part")
    with urllib.request.urlopen(url) as answer, open(part, "wb") as out:
        total = int(answer.headers.get("Content-Length") or 0)
        got = 0
        shown = -10
        while True:
            chunk = answer.read(1 << 20)
            if not chunk:
                break
            out.write(chunk)
            got += len(chunk)
            if total:
                percent = got * 100 // total
                if percent >= shown + 10:
                    shown = percent - percent % 10
                    say("  %d%%" % shown)
    part.replace(target)


def ensure(say=print) -> bool:
    """Fetch what is missing. True when the voice can speak."""
    todo = missing()
    if not todo:
        return True
    folder = assets_dir()
    folder.mkdir(parents=True, exist_ok=True)
    say("The voice is not here yet. Fetching it once, about 340 MB.")
    for name, url in todo:
        say("  %s" % name)
        try:
            _download(url, folder / name, say)
        except Exception as error:
            say("  could not fetch %s: %s" % (name, error))
            return False
    say("The voice is here.")
    return voice_present()


if __name__ == "__main__":
    raise SystemExit(0 if ensure() else 1)
