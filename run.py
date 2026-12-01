"""Start MouseReader from a checkout of the source, without installing it."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from mousereader.main import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
