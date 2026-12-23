"""Optimize documentation images. Requires Pillow (a documentation tool only, not a Nexo dependency).

    python3 optimize.py ASSETS_DIR                 # recompress PNGs in brand/, banner/, diagrams/ and navigator/
    python3 optimize.py ASSETS_DIR --city CAPTURES  # import raw city captures (PNG) into city/

City captures become 1600 px wide JPEGs in city/. Keep the full-resolution captures outside the repository.
The images are not retouched: only resized and compressed.
"""
import sys
from pathlib import Path

try:
    from PIL import Image, ImageChops
except ImportError:  # pragma: no cover - optional tool
    sys.exit("optimize.py needs Pillow: python3 -m pip install Pillow")

WIDTH = 1600
ACCENT = (234, 217, 162)  # --amber-t in brand.css


def keep_accent(image: Image.Image) -> Image.Image:
    """Reduce to 255 tones plus the accent, which covers too few pixels to get a palette entry by itself."""
    small = image.quantize(colors=255, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG)
    small.putpalette((small.getpalette() + [0] * 765)[:765] + list(ACCENT))
    red, _, blue = image.split()
    small.paste(255, mask=ImageChops.subtract(red, blue).point(lambda value: 255 if value > 45 else 0))
    return small


def recompress(assets: Path) -> None:
    for folder in ("brand", "banner", "diagrams", "navigator"):
        for png in sorted((assets / folder).glob("*.png")):
            image = Image.open(png)
            image.load()
            if folder in ("diagrams", "navigator"):
                # Flat graphite diagrams and interface captures survive an adaptive 256-colour palette without visible loss.
                image = image.convert("RGB").quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
            elif folder == "banner":
                # The banner is almost monochrome: 255 dithered tones and the accent keep the city render intact at a third of the size.
                image = keep_accent(image.convert("RGB"))
            image.save(png, optimize=True)
            print(f"{png.relative_to(assets)}: {png.stat().st_size // 1024} KB")


def import_city(assets: Path, captures: Path) -> None:
    for raw in sorted(captures.glob("*.png")):
        image = Image.open(raw).convert("RGB")
        small = image.resize((WIDTH, round(image.height * WIDTH / image.width)), Image.Resampling.LANCZOS)
        doc = assets / "city" / f"{raw.stem}.jpg"
        small.save(doc, "JPEG", quality=86, optimize=True, progressive=True)
        print(f"{raw.name}: {doc.stat().st_size // 1024} KB")


if __name__ == "__main__":
    root = Path(sys.argv[1])
    if len(sys.argv) == 4 and sys.argv[2] == "--city":
        import_city(root, Path(sys.argv[3]))
    else:
        recompress(root)
