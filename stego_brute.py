#!/usr/bin/env python3
"""
Brute-force LSB steganography extraction (a poor-man's zsteg).

Tries every combination of:
  - channel subset: R, G, B, A, and RGB / BGR interleaved
  - bit index: 0..7 (not just the lowest bit)
  - pixel traversal: row-major and column-major
  - bit order within byte: MSB-first and LSB-first
  - direction: forward and reversed
For each combination it packs bits into bytes and greps for the flag.

This is aimed at the two PNGs that behaved oddly (diagram-1, pattern) but takes
any image path.

    pip3 install pillow numpy
    python3 stego_brute.py downloads/static/img/diagram-1.png downloads/static/img/pattern.png
"""
import sys
import re
import numpy as np
from PIL import Image

FLAG = re.compile(rb"VISUALPING\{[0-9a-fA-F]{16}\}")


def packbits(bits, msb_first=True):
    n = (len(bits) // 8) * 8
    b = bits[:n].copy()
    if not msb_first:
        b = b.reshape(-1, 8)[:, ::-1].reshape(-1)
    return np.packbits(b).tobytes()


def channel_streams(arr):
    """Yield (name, 2D uint8 array) for each channel and interleavings."""
    H, W, C = arr.shape
    names = ["R", "G", "B", "A"][:C]
    for i, nm in enumerate(names):
        yield nm, arr[:, :, i]
    if C >= 3:
        # interleaved RGB and BGR as a flat per-pixel stream
        yield "RGB", arr[:, :, :3].reshape(H, W * 3)
        yield "BGR", arr[:, :, [2, 1, 0]].reshape(H, W * 3)


def extract(plane2d, bit, order, direction):
    if order == "col":
        plane2d = plane2d.T
    flat = plane2d.reshape(-1)
    if direction == "rev":
        flat = flat[::-1]
    bits = ((flat >> bit) & 1).astype(np.uint8)
    return bits


def hunt(path):
    img = Image.open(path).convert("RGBA")
    arr = np.array(img)
    hits = set()
    for cname, plane in channel_streams(arr):
        for bit in range(8):
            for order in ("row", "col"):
                for direction in ("fwd", "rev"):
                    bits = extract(plane, bit, order, direction)
                    for msb in (True, False):
                        data = packbits(bits, msb)
                        for m in FLAG.findall(data):
                            hits.add((m.decode(), cname, bit, order, direction,
                                      "MSB" if msb else "LSB"))
    return hits


def main():
    paths = sys.argv[1:] or [
        "downloads/static/img/diagram-1.png",
        "downloads/static/img/pattern.png",
    ]
    any_hit = False
    for p in paths:
        print(f"--- {p} ---")
        try:
            hits = hunt(p)
        except Exception as e:
            print(f"  error: {e}")
            continue
        if hits:
            any_hit = True
            for flag, ch, bit, order, direction, msb in sorted(hits):
                print(f"  {flag}   [ch={ch} bit={bit} {order}-major "
                      f"{direction} {msb}-first]")
        else:
            print("  nothing")
    if not any_hit:
        print("\nNo LSB stego found in these images with any tried combo.")


if __name__ == "__main__":
    main()