#!/usr/bin/env python3
"""
Scan the RESPONSE HEADERS of every page for flags.

One flag already lived in a header (filter-gateway). There may be more on other
pages. This reads the URL list from crawl_log.txt, re-requests each with a HEAD/
GET, and greps every response header value for the flag pattern. Concurrent, so
the whole site's headers are checked in well under a minute.

Usage:
    python3 header_hunt.py
"""
import re
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed

AUTH = ("hiroki.takaya", "6367271b9230ea306837")
FLAG = re.compile(r"VISUALPING\{[0-9a-fA-F]{16}\}")
LOG = "crawl_log.txt"
WORKERS = 25
TIMEOUT = 15


def urls_from_log():
    urls = set()
    rx = re.compile(r"\]\s+(http://\S+?)\s+\(")
    with open(LOG, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            m = rx.search(line)
            if m:
                urls.add(m.group(1))
    return sorted(urls)


def check(url):
    try:
        r = requests.get(url, auth=AUTH, timeout=TIMEOUT)
    except requests.RequestException:
        return (url, [])
    blob = "\n".join(f"{k}: {v}" for k, v in r.headers.items())
    return (url, FLAG.findall(blob))


def main():
    urls = urls_from_log()
    print(f"Checking headers of {len(urls)} URLs...")
    found = {}
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futures = {ex.submit(check, u): u for u in urls}
        done = 0
        for fut in as_completed(futures):
            url, flags = fut.result()
            for f in flags:
                found.setdefault(f, set()).add(url)
                print(f"  >>> {f}  in headers of {url}")
            done += 1
            if done % 200 == 0:
                print(f"  ...{done}/{len(urls)}")

    print("\n" + "=" * 60)
    print(f"Header flags: {len(found)}")
    for f, locs in sorted(found.items()):
        print(f"  {f}")
        for l in sorted(locs):
            print(f"      <- {l}")
    if not found:
        print("No flags in any response headers (unexpected — check the log path).")


if __name__ == "__main__":
    main()