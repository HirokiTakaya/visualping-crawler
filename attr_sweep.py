#!/usr/bin/env python3
"""
Exhaustive offline sweep of every saved HTML page.

We've seen flags hide in: plain text, a data- attribute, JS char-arrays,
response headers, an image. This pulls EVERYTHING out of every saved page and
decodes each fragment, so any remaining attribute/comment/meta hiding place is
covered:

  - every attribute value of every tag (title, alt, content, data-*, aria-*, ...)
  - every HTML comment
  - <meta> name/content pairs
  - text of <script>/<style>/<template>/<noscript> blocks
Each extracted fragment is also run through char-array / base64 / hex / escape
decoders before matching.

    pip3 install beautifulsoup4
    python3 attr_sweep.py
"""
import os
import re
import glob
import base64
import binascii
from bs4 import BeautifulSoup

FLAG = re.compile(r"VISUALPING\{[0-9a-fA-F]{16}\}")
CHARARRAY_RE = re.compile(r"\d{1,3}(?:\s*,\s*\d{1,3}){6,}")
B64_RE = re.compile(r"[A-Za-z0-9+/]{20,}={0,2}")
HEX_RE = re.compile(r"(?:[0-9a-fA-F]{2}){16,}")


def decode_fragments(s):
    """Yield decoded variants of a string fragment."""
    yield s
    for blob in CHARARRAY_RE.findall(s):
        try:
            yield "".join(chr(int(n)) for n in blob.split(",") if int(n) < 0x110000)
        except Exception:
            pass
    for blob in B64_RE.findall(s):
        try:
            yield base64.b64decode(blob + "=" * (-len(blob) % 4)).decode("latin1")
        except Exception:
            pass
    for blob in HEX_RE.findall(s):
        try:
            yield binascii.unhexlify(blob[:len(blob) - len(blob) % 2]).decode("latin1")
        except Exception:
            pass


def scan(text, path, hits):
    soup = BeautifulSoup(text, "html.parser")

    # every attribute value of every tag
    for tag in soup.find_all(True):
        for k, v in (tag.attrs or {}).items():
            vals = v if isinstance(v, list) else [v]
            for val in vals:
                for dec in decode_fragments(str(val)):
                    for f in FLAG.findall(dec):
                        hits.setdefault(f, set()).add(f"{path} [attr:{k}]")

    # comments
    from bs4 import Comment
    for c in soup.find_all(string=lambda s: isinstance(s, Comment)):
        for dec in decode_fragments(str(c)):
            for f in FLAG.findall(dec):
                hits.setdefault(f, set()).add(f"{path} [comment]")

    # script/style/template/noscript bodies
    for tagname in ("script", "style", "template", "noscript"):
        for t in soup.find_all(tagname):
            for dec in decode_fragments(t.get_text()):
                for f in FLAG.findall(dec):
                    hits.setdefault(f, set()).add(f"{path} [{tagname}]")


def main():
    files = [p for p in glob.glob("downloads/**/*", recursive=True)
             if os.path.isfile(p) and p.lower().endswith((".html", ".htm"))]
    hits = {}
    for p in files:
        try:
            with open(p, encoding="utf-8", errors="replace") as fh:
                scan(fh.read(), p, hits)
        except Exception as e:
            print(f"skip {p}: {e}")
    print(f"Swept {len(files)} HTML files.\n" + "=" * 60)
    if hits:
        print(f"FLAGS: {len(hits)}")
        for f, locs in sorted(hits.items()):
            print(f"  {f}")
            for l in sorted(list(locs)[:5]):
                print(f"      <- {l}")
    else:
        print("Nothing new in attributes/comments/meta.")


if __name__ == "__main__":
    main()