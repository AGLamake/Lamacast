"""Make the WebP map pictures of the web UI from the PNG maps of the prototype.

WebP at quality 90 looks the same and weighs about a sixth of the PNG:
`uv run --with pillow python scripts/gen_map_images.py`.
"""

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "prototype" / "assets" / "tacmaps"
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
    TARGET.mkdir(parents=True, exist_ok=True)
    for png in sorted(SOURCE.glob("*.png")):
        target = convert(png)
        before, after = png.stat().st_size / 1e6, target.stat().st_size / 1e6
        print(f"{target.name}: {before:.1f} MB -> {after:.1f} MB")


if __name__ == "__main__":
    main()
