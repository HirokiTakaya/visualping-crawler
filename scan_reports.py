#!/usr/bin/env python3
"""
Deep-scan the /report/?page=N space concurrently.

The main crawler caps this pagination at 60 pages to avoid the spider trap.
This script checks whether a flag hides *deeper* in that space, fast: it fires
many requests in parallel and greps each page for the flag pattern.

If it finds nothing across a few thousand pages, we can confidently say the
report pagination is a pure trap (no flag), and the missing flags are elsewhere
(images, encoded blobs, etc.).

Usage:
    python3 scan_reports.py
    python3 scan_reports.py 8000    # scan up to page 8000 instead of default
"""
import re
import sys
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE = "http://54.214.7.161/report/?page={}"
AUTH = ("hiroki.takaya", "6367271b9230ea306837")
FLAG = re.compile(r"VISUALPING\{[0-9a-fA-F]{16}\}")

MAX_PAGE = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
WORKERS = 30
TIMEOUT = 15


def check(n):
    try:
        r = requests.get(BASE.format(n), auth=AUTH, timeout=TIMEOUT)
    except requests.RequestException:
        return (n, "ERR", [], 0)
    return (n, r.status_code, FLAG.findall(r.text), len(r.content))


def main():
    found = {}          # flag -> page
    statuses = {}       # status code -> count
    print(f"Scanning /report/?page=1..{MAX_PAGE} with {WORKERS} workers...")

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futures = {ex.submit(check, n): n for n in range(1, MAX_PAGE + 1)}
        done = 0
        for fut in as_completed(futures):
            n, status, flags, size = fut.result()
            statuses[status] = statuses.get(status, 0) + 1
            for f in flags:
                if f not in found:
                    found[f] = n
                    print(f"  >>> FLAG on page {n}: {f}")
            done += 1
            if done % 500 == 0:
                print(f"  ...{done}/{MAX_PAGE} scanned")

    print("\n" + "=" * 60)
    print("Status codes seen:", statuses)
    print(f"Flags found in report space: {len(found)}")
    for f, n in sorted(found.items(), key=lambda x: x[1]):
        print(f"  page {n}: {f}")
    if not found:
        print("No flags in the report pagination -> it's a pure trap. "
              "Look elsewhere (images, encoded data).")


if __name__ == "__main__":
    main()