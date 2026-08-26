#!/usr/bin/env python3
"""
Visualping crawler challenge
============================

Goal: crawl every reachable resource on the target site and extract all
      passwords of the form VISUALPING{<16 hex chars>}.

Design philosophy (this is what the submission is really testing):

  1. A browser doesn't only follow <a href>. It also fetches everything the
     page *references*: <img>, <script>, <link>, <source>, <iframe>, srcset,
     and CSS url(...). So neither do we. Every referenced resource becomes an
     edge in our crawl graph.

  2. A flag can live anywhere the server hands us bytes: visible HTML text,
     HTML comments, response HEADERS, a .css / .js file, a PDF's text, or a
     JPEG's EXIF / appended bytes. So we scan the raw bytes of *every*
     response, plus decoded text, plus specialised extractors (EXIF, PDF).

  3. "How do I know the crawl is complete?" -> the frontier queue empties out,
     every 2xx resource on the host has been fetched exactly once and scanned,
     and we print a full report of URLs + content-types seen. If a content-type
     shows up that we didn't scan, that's a visible gap to go fix.

Usage:
    pip install requests beautifulsoup4
    # optional but recommended for image/PDF flags:
    pip install pillow pypdf
    python crawl.py

Every non-HTML resource is also saved under ./downloads/ so you can eyeball
images by hand (a flag rendered *into* an image's pixels won't show up in bytes
or EXIF — you just have to look at it).
"""

import os
import re
import sys
import time
from collections import deque
from urllib.parse import urljoin, urlparse, urldefrag

import requests
from bs4 import BeautifulSoup

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
BASE_URL = "http://54.214.7.161/"
USERNAME = "hiroki.takaya"
PASSWORD = "6367271b9230ea306837"

DOWNLOAD_DIR = "downloads"
REQUEST_DELAY = 0.15          # be polite to their box
TIMEOUT = 20

# Spider-trap defence: a paginated space like /report/?page=N can be infinite.
# We cap how many parametrised URLs sharing the same path we'll follow, so the
# crawl always terminates and still covers the rest of the site. Real crawlers
# (Visualping included) must be robust to unbounded spaces exactly like this.
MAX_PER_PATH = 60

# VISUALPING{ + 16 hex + }. Case-insensitive on the hex, just in case.
FLAG_RE_BYTES = re.compile(rb"VISUALPING\{[0-9a-fA-F]{16}\}")
FLAG_RE_TEXT = re.compile(r"VISUALPING\{[0-9a-fA-F]{16}\}")

# HTML attributes that reference another resource a browser would fetch.
URL_ATTRS = ["href", "src", "poster", "data", "action"]

# Optional extractors (degrade gracefully if libs aren't installed)
try:
    from PIL import Image, ExifTags          # noqa
    HAVE_PIL = True
except Exception:
    HAVE_PIL = False

try:
    from pypdf import PdfReader               # noqa
    HAVE_PYPDF = True
except Exception:
    HAVE_PYPDF = False


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
BASE_HOST = urlparse(BASE_URL).netloc


def same_host(url: str) -> bool:
    """Only crawl the target host. Ignore mailto:, tel:, data:, external links."""
    p = urlparse(url)
    if p.scheme not in ("http", "https"):
        return False
    return p.netloc == BASE_HOST


def clean(url: str) -> str:
    """Drop the #fragment so we don't crawl the same page N times."""
    return urldefrag(url)[0]


def save_resource(url: str, content: bytes):
    """Persist every fetched resource so pages can be analysed offline.
    Includes the query string in the filename so ?page=N pages don't collide."""
    p = urlparse(url)
    path = p.path
    if not path or path.endswith("/"):
        path += "index.html"
    if p.query:                                   # keep ?page=1 etc. distinct
        safe_q = re.sub(r"[^A-Za-z0-9._-]", "_", p.query)
        path += "__" + safe_q + ".html"
    local = os.path.join(DOWNLOAD_DIR, path.lstrip("/"))
    try:
        os.makedirs(os.path.dirname(local), exist_ok=True)
        with open(local, "wb") as f:
            f.write(content)
    except OSError:
        pass


# ---------------------------------------------------------------------------
# Flag extraction
# ---------------------------------------------------------------------------
def scan_bytes(label: str, data: bytes, found: dict):
    """Regex the raw bytes. Catches flags in EXIF, appended data, uncompressed
    PDF text, base64 that happens to contain literal ASCII, etc."""
    for m in FLAG_RE_BYTES.findall(data):
        found.setdefault(m.decode(), set()).add(label)


def scan_text(label: str, text: str, found: dict):
    for m in FLAG_RE_TEXT.findall(text):
        found.setdefault(m, set()).add(label)


def scan_headers(url: str, resp: requests.Response, found: dict):
    """Flags love hiding in custom response headers."""
    blob = "\n".join(f"{k}: {v}" for k, v in resp.headers.items())
    scan_text(f"{url} [headers]", blob, found)


def scan_exif(url: str, content: bytes, found: dict):
    if not HAVE_PIL:
        return
    import io
    try:
        img = Image.open(io.BytesIO(content))
        exif = img.getexif()
        if exif:
            blob = " ".join(str(v) for v in exif.values())
            scan_text(f"{url} [exif]", blob, found)
        # also PNG/JPEG textual metadata
        for k, v in (getattr(img, "info", {}) or {}).items():
            scan_text(f"{url} [img-info:{k}]", str(v), found)
    except Exception:
        pass


def scan_pdf(url: str, content: bytes, found: dict):
    if not HAVE_PYPDF:
        return
    import io
    try:
        reader = PdfReader(io.BytesIO(content))
        text = "\n".join((pg.extract_text() or "") for pg in reader.pages)
        scan_text(f"{url} [pdf-text]", text, found)
        # PDF metadata too
        if reader.metadata:
            scan_text(f"{url} [pdf-meta]", str(reader.metadata), found)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Link extraction
# ---------------------------------------------------------------------------
CSS_URL_RE = re.compile(r"""url\(\s*['"]?([^'")]+)['"]?\s*\)""")


def extract_links(url: str, content_type: str, text: str):
    """Return every URL this resource references, absolute-ised."""
    out = set()

    def add(raw):
        if not raw:
            return
        out.add(clean(urljoin(url, raw.strip())))

    if "html" in content_type:
        soup = BeautifulSoup(text, "html.parser")

        # standard attributes across all tags
        for tag in soup.find_all(True):
            for attr in URL_ATTRS:
                if tag.has_attr(attr):
                    add(tag[attr])
            # srcset: "a.jpg 1x, b.jpg 2x"
            if tag.has_attr("srcset"):
                for part in tag["srcset"].split(","):
                    add(part.strip().split(" ")[0])
            # inline style="background:url(...)"
            if tag.has_attr("style"):
                for m in CSS_URL_RE.findall(tag["style"]):
                    add(m)

        # <style> blocks
        for style in soup.find_all("style"):
            for m in CSS_URL_RE.findall(style.get_text()):
                add(m)

    elif "css" in content_type:
        for m in CSS_URL_RE.findall(text):
            add(m)

    return out


# ---------------------------------------------------------------------------
# Crawl
# ---------------------------------------------------------------------------
def crawl():
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    session = requests.Session()
    session.auth = (USERNAME, PASSWORD)          # Basic Auth on EVERY request
    session.headers["User-Agent"] = "hiroki-visualping-crawler/1.0"

    found = {}          # flag -> set(locations where it was seen)
    visited = set()
    log = []            # (url, status, content_type, length)

    from collections import defaultdict
    pattern_count = defaultdict(int)   # path (ignoring query) -> how many enqueued
    warned = set()

    queue = deque()

    def enqueue(link):
        """Add a link to the frontier, but cap parametrised pagination so an
        infinite ?page=N space can't stall the crawl."""
        if link in visited or not same_host(link):
            return
        p = urlparse(link)
        if p.query:                        # only capped for parametrised URLs
            key = p.path
            if pattern_count[key] >= MAX_PER_PATH:
                if key not in warned:
                    warned.add(key)
                    print(f"[trap?] capping {key}?<query> at {MAX_PER_PATH} "
                          f"pages -- looks like unbounded pagination, skipping rest")
                return
            pattern_count[key] += 1
        queue.append(link)

    # Seed the queue. Homepage + a couple of conventional spots worth a look.
    for seed in (BASE_URL, urljoin(BASE_URL, "robots.txt"),
                 urljoin(BASE_URL, "sitemap.xml")):
        queue.append(clean(seed))

    while queue:
        url = queue.popleft()
        if url in visited or not same_host(url):
            continue
        visited.add(url)

        try:
            resp = session.get(url, timeout=TIMEOUT)
        except requests.RequestException as e:
            log.append((url, f"ERR {e.__class__.__name__}", "-", 0))
            continue

        ctype = resp.headers.get("Content-Type", "").lower()
        content = resp.content
        log.append((url, resp.status_code, ctype, len(content)))
        print(f"[{resp.status_code}] {url}  ({ctype}, {len(content)}B)")

        # Always scan headers + raw bytes, regardless of type.
        scan_headers(url, resp, found)
        scan_bytes(url, content, found)

        if resp.status_code != 200:
            time.sleep(REQUEST_DELAY)
            continue

        # Save every fetched resource (HTML included) for offline analysis.
        save_resource(url, content)

        # Type-specific handling.
        if "html" in ctype or "xml" in ctype or ctype.startswith("text"):
            text = resp.text
            scan_text(url, text, found)                 # visible text + comments
            for link in extract_links(url, ctype, text):
                enqueue(link)
        if "css" in ctype:
            for link in extract_links(url, ctype, resp.text):
                enqueue(link)
        if ctype.startswith("image/"):
            scan_exif(url, content, found)
        if "pdf" in ctype:
            scan_pdf(url, content, found)

        time.sleep(REQUEST_DELAY)

    return found, visited, log


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------
def report(found, visited, log):
    print("\n" + "=" * 70)
    print(f"Crawl complete. {len(visited)} URLs fetched.")
    print("=" * 70)

    # Coverage by content-type — this is your completeness argument.
    from collections import Counter
    types = Counter(row[2].split(";")[0] for row in log)
    print("\nContent-types seen:")
    for t, n in types.most_common():
        print(f"  {n:3d}  {t}")

    print(f"\nFLAGS FOUND: {len(found)} / 8")
    print("-" * 70)
    for i, (flag, locs) in enumerate(sorted(found.items()), 1):
        print(f"{i}. {flag}")
        for loc in sorted(locs):
            print(f"      <- {loc}")

    if len(found) < 8:
        print("\n[!] Fewer than 8 flags. Things to try next:")
        print("    - Eyeball every image in ./downloads/ (flag rendered in pixels)")
        print("    - Check for base64/hex-encoded blobs in JS/HTML you can decode")
        print("    - pip install pillow pypdf and re-run (EXIF / PDF extractors)")
        print("    - Diff Content-Types above against what you actually parsed")

    if not (HAVE_PIL and HAVE_PYPDF):
        missing = []
        if not HAVE_PIL:
            missing.append("pillow")
        if not HAVE_PYPDF:
            missing.append("pypdf")
        print(f"\n[i] Optional libs not installed: {', '.join(missing)} "
              f"(image/PDF flags may be missed). pip install {' '.join(missing)}")


if __name__ == "__main__":
    found, visited, log = crawl()
    report(found, visited, log)
    # Exit non-zero if we didn't get all 8, handy for iterating.
    sys.exit(0 if len(found) >= 8 else 1)