#!/usr/bin/env python3
"""
Probe downloaded images for flags that aren't in EXIF.

For each image under ./downloads/ it tries, in order:
  1. QR / barcode decode           (flag encoded as a QR code)
  2. raw-byte string scan          (flag appended to the file or in a chunk)
  3. PNG textual chunks + all PIL metadata dumped and scanned
  4. reports images that yielded NOTHING -> those are the ones to eyeball
     (flag is likely rendered into the visible pixels)

Deps (install what you can; each is optional):
    pip3 install pillow
    pip3 install pyzbar        # QR decode; also needs the zbar system lib:
                               #   macOS:  brew install zbar
Usage:
    python3 img_probe.py
"""
import os
import re
import glob

FLAG_RE_TEXT = re.compile(r"VISUALPING\{[0-9a-fA-F]{16}\}")
FLAG_RE_BYTES = re.compile(rb"VISUALPING\{[0-9a-fA-F]{16}\}")
IMG_GLOB = "downloads/**/*"
EXTS = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")

try:
    from PIL import Image
    HAVE_PIL = True
except Exception:
    HAVE_PIL = False

try:
    from pyzbar.pyzbar import decode as qr_decode
    HAVE_ZBAR = True
except Exception:
    HAVE_ZBAR = False


def scan_qr(path, hits):
    if not (HAVE_PIL and HAVE_ZBAR):
        return
    try:
        for obj in qr_decode(Image.open(path)):
            payload = obj.data.decode("utf-8", "replace")
            for f in FLAG_RE_TEXT.findall(payload):
                hits.add(f"{f}   <- QR in {path}")
            # even if the QR payload isn't a flag directly, show it
            if not FLAG_RE_TEXT.findall(payload):
                print(f"    [qr] {path} -> {payload!r}")
    except Exception:
        pass


def scan_raw(path, hits):
    try:
        with open(path, "rb") as fh:
            data = fh.read()
        for m in FLAG_RE_BYTES.findall(data):
            hits.add(f"{m.decode()}   <- raw bytes of {path}")
    except Exception:
        pass


def scan_meta(path, hits):
    if not HAVE_PIL:
        return
    try:
        img = Image.open(path)
        blob = " ".join(f"{k}={v}" for k, v in (img.info or {}).items())
        for f in FLAG_RE_TEXT.findall(blob):
            hits.add(f"{f}   <- metadata of {path}")
    except Exception:
        pass


def main():
    images = [p for p in glob.glob(IMG_GLOB, recursive=True)
              if p.lower().endswith(EXTS)]
    if not images:
        print("No images found under downloads/. Run crawl.py first.")
        return

    print(f"Probing {len(images)} images...\n")
    if not HAVE_ZBAR:
        print("[i] pyzbar not available -> skipping QR decode. "
              "To enable: brew install zbar && pip3 install pyzbar\n")

    hits = set()
    clean = []
    for path in sorted(images):
        before = len(hits)
        scan_qr(path, hits)
        scan_raw(path, hits)
        scan_meta(path, hits)
        if len(hits) == before:
            clean.append(path)

    print("=" * 60)
    if hits:
        print(f"FLAGS from images: {len(hits)}")
        for h in sorted(hits):
            print("  " + h)
    else:
        print("No flags extracted mechanically from images.")

    print("\nImages that yielded nothing -> OPEN THESE AND LOOK:")
    for p in clean:
        print("  open " + p)


if __name__ == "__main__":
    main()