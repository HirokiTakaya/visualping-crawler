#!/usr/bin/env python3
"""
Read faint diagonal text in specific images.

Some images (diagram-1, pattern, ...) have a flag drawn very faintly, often
rotated ~45deg and living mostly in one colour channel. This blows a chosen
image up huge, isolates channels, cranks contrast, and also emits rotated
copies so the diagonal text becomes horizontal and readable.

Usage:
    python3 read_faint.py downloads/static/img/diagram-1.png
    python3 read_faint.py downloads/static/img/pattern.png
    open faint_out
"""
import os
import sys
from PIL import Image, ImageOps

OUT = "faint_out"
SCALE = 8


def dump(img, name):
    img.save(os.path.join(OUT, name + ".png"))


def process(path):
    os.makedirs(OUT, exist_ok=True)
    base = os.path.splitext(os.path.basename(path))[0]
    img = Image.open(path).convert("RGB")
    w, h = img.size
    big = img.resize((w * SCALE, h * SCALE), Image.LANCZOS)

    variants = {}
    variants["contrast"] = ImageOps.autocontrast(big, cutoff=0)
    r, g, b = big.split()
    for tag, ch in (("R", r), ("G", g), ("B", b)):
        variants[tag] = ImageOps.autocontrast(ch, cutoff=0).convert("RGB")
    gray = big.convert("L")
    variants["bw160"] = gray.point(lambda p: 255 if p > 160 else 0).convert("RGB")
    variants["bw210"] = gray.point(lambda p: 255 if p > 210 else 0).convert("RGB")

    # Emit each variant upright and rotated +/-45 so diagonal text reads flat.
    for tag, im in variants.items():
        dump(im, f"{base}_{tag}")
        dump(im.rotate(45, expand=True, fillcolor=(128, 128, 128)),
             f"{base}_{tag}_rot45")
        dump(im.rotate(-45, expand=True, fillcolor=(128, 128, 128)),
             f"{base}_{tag}_rotm45")

    print(f"done: {path} -> {OUT}/{base}_*")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("usage: python3 read_faint.py <image path> [more paths...]")
        sys.exit(1)
    for p in sys.argv[1:]:
        process(p)
    print(f"\nNow run:  open {OUT}")