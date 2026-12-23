"""Make the WebP map pictures of the web UI from a folder of PNG maps.

WebP at quality 90 looks the same and weighs about a sixth of the PNG:
`uv run --with pillow python scripts/gen_map_images.py FOLDER`.
"""

import argparse
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "web" / "public" / "maps"
QUALITY = 90


def convert(png: Path) -> Path:
    picture = Image.open(png)
    if picture.mode == "RGBA" and picture.getchannel("A").getextrema() == (255, 255):
        picture = picture.convert("RGB")  # an alpha channel that is all opaque only adds weight
    target = TARGET / f"{png.stem}.webp"
    picture.save(target, "WEBP", quality=QUALITY, method=6)
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description="PNG maps to WebP for the web UI")
    parser.add_argument("source", type=Path, help="folder with the PNG maps")
    source = parser.parse_args().source
    TARGET.mkdir(parents=True, exist_ok=True)
    for png in sorted(source.glob("*.png")):
        target = convert(png)
        before, after = png.stat().st_size / 1e6, target.stat().st_size / 1e6
        print(f"{target.name}: {before:.1f} MB -> {after:.1f} MB")


if __name__ == "__main__":
    main()
