#!/usr/bin/env python3
"""
Offline deep-decode pass over everything already downloaded.

Flags that never showed up in a plain regex scan may be *encoded* in the page
source. This reads every text file under downloads/ and:

  1. finds base64-looking blobs, decodes them, greps the result for a flag
  2. finds long hex runs, decodes them, greps
  3. URL-decodes (%xx) the whole file and greps
  4. pulls HTML comments and data-* attribute values out and greps those
  5. greps the raw text too (belt and suspenders)

No network needed — operates on the ./downloads/ mirror.

    python3 decode_hunt.py
"""
import os
import re
import glob
import base64
import binascii
import urllib.parse

FLAG = re.compile(r"VISUALPING\{[0-9a-fA-F]{16}\}")
TEXT_EXTS = (".html", ".htm", ".js", ".css", ".json", ".txt", ".xml", ".svg", "")

B64_RE = re.compile(r"[A-Za-z0-9+/]{24,}={0,2}")
HEX_RE = re.compile(r"(?:[0-9a-fA-F]{2}){16,}")
COMMENT_RE = re.compile(r"<!--(.*?)-->", re.DOTALL)
DATA_ATTR_RE = re.compile(r'data-[\w-]+\s*=\s*"([^"]*)"')
# [86, 73, 83, ...] style char-code arrays (String.fromCharCode / bytes)
CHARARRAY_RE = re.compile(r"\[\s*(\d{1,3}(?:\s*,\s*\d{1,3}){6,})\s*\]")
# \x56\x49... hex escape runs and \u0056... unicode escape runs
XESC_RE = re.compile(r"(?:\\x[0-9a-fA-F]{2}){6,}")
UESC_RE = re.compile(r"(?:\\u00[0-9a-fA-F]{2}){6,}")


def add(hits, flag, where):
    hits.setdefault(flag, set()).add(where)


def scan_text(text, path, hits):
    # 0) raw
    for f in FLAG.findall(text):
        add(hits, f, f"{path} [raw]")

    # 1) char-code arrays -> decode to string
    for blob in CHARARRAY_RE.findall(text):
        try:
            chars = "".join(chr(int(n)) for n in blob.split(",") if 0 <= int(n) < 0x110000)
            for f in FLAG.findall(chars):
                add(hits, f, f"{path} [char-array]")
        except Exception:
            pass

    # 2) \xNN and \uNNNN escape runs
    for rx, tag in ((XESC_RE, "x-escape"), (UESC_RE, "u-escape")):
        for blob in rx.findall(text):
            try:
                dec = blob.encode().decode("unicode_escape")
                for f in FLAG.findall(dec):
                    add(hits, f, f"{path} [{tag}]")
            except Exception:
                pass

    # 1) base64 blobs
    for blob in B64_RE.findall(text):
        try:
            dec = base64.b64decode(blob + "=" * (-len(blob) % 4), validate=False)
            for f in FLAG.findall(dec.decode("latin1")):
                add(hits, f, f"{path} [base64]")
        except Exception:
            pass

    # 2) hex runs
    for blob in HEX_RE.findall(text):
        try:
            dec = binascii.unhexlify(blob[: len(blob) - (len(blob) % 2)])
            for f in FLAG.findall(dec.decode("latin1")):
                add(hits, f, f"{path} [hex]")
        except Exception:
            pass

    # 3) url-decoded
    try:
        dec = urllib.parse.unquote(text)
        for f in FLAG.findall(dec):
            add(hits, f, f"{path} [urldecode]")
    except Exception:
        pass

    # 4) comments + data attributes (decode base64 inside them too)
    for chunk_re, tag in ((COMMENT_RE, "comment"), (DATA_ATTR_RE, "data-attr")):
        for m in chunk_re.findall(text):
            for f in FLAG.findall(m):
                add(hits, f, f"{path} [{tag}]")
            for blob in B64_RE.findall(m):
                try:
                    dec = base64.b64decode(blob + "=" * (-len(blob) % 4))
                    for f in FLAG.findall(dec.decode("latin1")):
                        add(hits, f, f"{path} [{tag}/base64]")
                except Exception:
                    pass


def main():
    files = [p for p in glob.glob("downloads/**/*", recursive=True)
             if os.path.isfile(p) and p.lower().endswith(TEXT_EXTS)]
    hits = {}
    scanned = 0
    for p in files:
        try:
            with open(p, "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except Exception:
            continue
        # skip obvious binaries
        if "\x00" in text[:1000]:
            continue
        scan_text(text, p, hits)
        scanned += 1

    print(f"Scanned {scanned} text files.\n" + "=" * 60)
    if hits:
        print(f"FLAGS: {len(hits)}")
        for f, locs in sorted(hits.items()):
            print(f"  {f}")
            for l in sorted(locs):
                print(f"      <- {l}")
    else:
        print("No flags found via decode pass over downloaded files.")
    print("\nNote: this only sees what crawl.py saved. HTML pages are saved only")
    print("if crawl.py wrote them — check that .html files exist under downloads/.")


if __name__ == "__main__":
    main()