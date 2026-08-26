#!/usr/bin/env python3
"""
Make faint rendered-in text pop, for hand inspection.

For every image under downloads/ this writes enhanced variants into
./enhanced/ :
  *_contrast.png   autocontrast + 3x upscale
  *_bw.png         hard black/white threshold (reveals low-contrast text)
  *_R/_G/_B.png    single colour channels (text hidden in one channel)
  *_invert.png     inverted (light-on-light or dark-on-dark cases)

Then just open the enhanced/ folder and look. This finds the classic
"flag drawn in #f8f8f8 on a #ffffff background" trick that the eye and
byte-scanners both miss.

    pip3 install pillow
    python3 img_enhance.py
    open enhanced
"""
import os
import glob
from PIL import Image, ImageOps

SRC_GLOB = "downloads/**/*"
OUT = "enhanced"
EXTS = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")
UPSCALE = 3


def save(img, base, tag):
    path = os.path.join(OUT, f"{base}_{tag}.png")
    img.save(path)


def enhance(path):
    base = os.path.splitext(os.path.basename(path))[0]
    img = Image.open(path).convert("RGB")
    w, h = img.size
    big = img.resize((w * UPSCALE, h * UPSCALE), Image.LANCZOS)

    # autocontrast (stretch histogram) -> faint text gains contrast
    save(ImageOps.autocontrast(big, cutoff=1), base, "contrast")

    # hard threshold to pure b/w
    gray = big.convert("L")
    save(gray.point(lambda p: 255 if p > 200 else 0), base, "bw")

    # inverted
    save(ImageOps.invert(big), base, "invert")

    # per-channel (text stashed in a single channel)
    r, g, b = big.split()
    for tag, ch in (("R", r), ("G", g), ("B", b)):
        save(ImageOps.autocontrast(ch, cutoff=1), base, tag)


def main():
    os.makedirs(OUT, exist_ok=True)
    images = [p for p in glob.glob(SRC_GLOB, recursive=True)
              if p.lower().endswith(EXTS)]
    if not images:
        print("No images under downloads/. Run crawl.py first.")
        return
    for p in sorted(images):
        try:
            enhance(p)
            print(f"enhanced: {p}")
        except Exception as e:
            print(f"skip {p}: {e}")
    print(f"\nDone. Now run:  open {OUT}")
    print("Look through every variant — flags hide in the low-contrast ones.")


if __name__ == "__main__":
    main()