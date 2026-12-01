"""Turn assets/icon.png into the two files the packs want: .ico and .icns.

Windows wants .ico, macOS wants .icns, Linux is happy with the png itself.
Run this after changing the picture, then commit what it writes:

    python3 tools/make_icons.py
"""

import struct
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent.parent
ASSETS = HERE / "assets"
SOURCE = ASSETS / "icon.png"

ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)

# The .icns chunks macOS reads. Each one is the same picture at another size.
ICNS_CHUNKS = (
    (b"ic11", 32),    # 16pt at 2x
    (b"ic12", 64),    # 32pt at 2x
    (b"ic07", 128),
    (b"ic13", 256),
    (b"ic08", 256),
    (b"ic09", 512),
)


def main() -> None:
    picture = Image.open(SOURCE).convert("RGBA")
    square = picture.resize((512, 512), Image.LANCZOS)

    square.save(ASSETS / "icon.png")

    square.save(
        ASSETS / "icon.ico",
        format="ICO",
        sizes=[(s, s) for s in ICO_SIZES],
    )

    chunks = []
    for tag, size in ICNS_CHUNKS:
        small = square.resize((size, size), Image.LANCZOS)
        png = ASSETS / f".icon-{size}.png"
        small.save(png)
        data = png.read_bytes()
        png.unlink()
        chunks.append(tag + struct.pack(">I", len(data) + 8) + data)

    body = b"".join(chunks)
    (ASSETS / "icon.icns").write_bytes(b"icns" + struct.pack(">I", len(body) + 8) + body)

    for name in ("icon.png", "icon.ico", "icon.icns"):
        print(name, (ASSETS / name).stat().st_size, "bytes")


if __name__ == "__main__":
    main()
