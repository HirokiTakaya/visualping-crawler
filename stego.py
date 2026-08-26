#!/usr/bin/env python3
"""
Pull flags out of images the *right* way: bit-level, not by eye.

Patterned / checkerboard images that show no visible text are the classic
carrier for LSB steganography. This does two things per image:

  1. LSB EXTRACTION: read the low bit(s) of each pixel channel, in several
     channel orders and bit depths, assemble the bits into bytes, and grep the
     resulting bytes for the flag. Covers the overwhelmingly common encodings.

  2. BIT-PLANE IMAGES: write out each bit-plane (bit 0..7) of each channel as a
     black/white image into ./planes/. If a flag is *drawn* into one bit-plane
     (not the pixel values you can see), it becomes visible there. Open the
     folder and look.

Usage:
    pip3 install pillow numpy
    python3 stego.py                       # all images under downloads/
    python3 stego.py downloads/static/img/pattern.png    # one image
    open planes
"""
import os
import re
import sys
import glob
import numpy as np
from PIL import Image

FLAG_RE = re.compile(rb"VISUALPING\{[0-9a-fA-F]{16}\}")
OUT_PLANES = "planes"
EXTS = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")


def bits_to_bytes(bits):
    """Pack a 1-D array of 0/1 into bytes (MSB-first within each byte)."""
    n = (len(bits) // 8) * 8
    bits = bits[:n]
    return np.packbits(bits).tobytes()


def try_lsb(arr, hits, label):
    """arr: HxWxC uint8. Try several LSB reading strategies."""
    H, W, C = arr.shape

    # Channel orderings to try
    orders = {
        "RGB": [0, 1, 2],
        "R": [0], "G": [1], "B": [2],
        "BGR": [2, 1, 0],
    }
    # How many low bits per channel to use
    for nbits in (1, 2):
        mask = (1 << nbits) - 1
        for oname, chans in orders.items():
            if max(chans) >= C:
                continue
            # row-major, channel-interleaved
            sub = arr[:, :, chans].reshape(-1)           # flatten
            low = sub & mask
            if nbits == 1:
                bits = low.astype(np.uint8)
            else:
                # expand each value's nbits into individual bits, MSB first
                bits = np.unpackbits(low.astype(np.uint8)[:, None], axis=1)[:, -nbits:].reshape(-1)
            data = bits_to_bytes(bits)
            for m in FLAG_RE.findall(data):
                hits.add(f"{m.decode()}   <- LSB {oname} {nbits}bit of {label}")


def dump_planes(arr, base):
    """Write each bit-plane of each channel as a b/w image."""
    H, W, C = arr.shape
    chan_names = ["R", "G", "B", "A"][:C]
    for ci, cn in enumerate(chan_names):
        for bit in range(8):
            plane = ((arr[:, :, ci] >> bit) & 1) * 255
            Image.fromarray(plane.astype(np.uint8), "L").save(
                os.path.join(OUT_PLANES, f"{base}_{cn}_bit{bit}.png"))


def process(path, hits):
    img = Image.open(path).convert("RGB")
    arr = np.array(img)
    label = os.path.basename(path)
    try_lsb(arr, hits, label)
    dump_planes(arr, os.path.splitext(label)[0])


def main():
    os.makedirs(OUT_PLANES, exist_ok=True)
    args = sys.argv[1:]
    if args:
        images = args
    else:
        images = [p for p in glob.glob("downloads/**/*", recursive=True)
                  if p.lower().endswith(EXTS)]
    if not images:
        print("No images. Run crawl.py first, or pass a path.")
        return

    hits = set()
    for p in sorted(images):
        try:
            process(p, hits)
            print(f"processed {p}")
        except Exception as e:
            print(f"skip {p}: {e}")

    print("\n" + "=" * 60)
    if hits:
        print(f"FLAGS via LSB: {len(hits)}")
        for h in sorted(hits):
            print("  " + h)
    else:
        print("No flags via LSB extraction.")
    print(f"\nBit-planes written to ./{OUT_PLANES}/ -- run:  open {OUT_PLANES}")
    print("Scan the bit0 / bit1 planes especially; a drawn-in flag shows there.")


if __name__ == "__main__":
    main()