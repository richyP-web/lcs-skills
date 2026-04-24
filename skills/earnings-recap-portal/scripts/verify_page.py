#!/usr/bin/env python3
"""
Verify a deployed earnings-recap page on research.levincap.com.

Runs the three checks from SKILL.md Step 8:
  1. HTTP 200 at /{ticker}/earnings-recap
  2. <title> contains the ticker (case-insensitive)
  3. metric-val tiles are present and non-empty

Usage:
  verify_page.py --ticker UNP
  verify_page.py --ticker TSLA --host research.levincap.com
"""
from __future__ import annotations

import argparse
import re
import sys
import time
import urllib.request
from urllib.error import HTTPError, URLError


UA = "Mozilla/5.0 (LevinCapitalResearch research@levincap.com)"
DEFAULT_HOST = "research.levincap.com"


def fetch(url: str) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except HTTPError as e:
        return e.code, ""
    except URLError as e:
        raise SystemExit(f"network error: {e.reason}") from e


def check_status(url: str, retries: int = 3, delay: float = 5.0) -> tuple[int, str]:
    for attempt in range(retries):
        status, body = fetch(url)
        if status == 200:
            return status, body
        if attempt < retries - 1:
            print(f"  got {status}, retrying in {delay:.0f}s …", flush=True)
            time.sleep(delay)
            delay *= 2
    return status, body


def extract_title(html: str) -> str | None:
    m = re.search(r"<title[^>]*>([^<]+)</title>", html, re.I)
    return m.group(1).strip() if m else None


def extract_metric_vals(html: str) -> list[str]:
    return re.findall(r'class="metric-val"[^>]*>([^<]+)', html)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ticker", required=True, help="ticker symbol, e.g. UNP")
    ap.add_argument("--host", default=DEFAULT_HOST, help=f"hostname (default: {DEFAULT_HOST})")
    ap.add_argument("--retries", type=int, default=3, help="retry count on non-200 (default: 3)")
    args = ap.parse_args()

    ticker = args.ticker.lower()
    url = f"https://{args.host}/{ticker}/earnings-recap?x={int(time.time())}"

    print(f"verifying {url} …", flush=True)
    status, body = check_status(url, retries=args.retries)

    passed = 0
    failed = 0

    # check 1: HTTP 200
    if status == 200:
        print(f"  [PASS] HTTP {status}")
        passed += 1
    else:
        print(f"  [FAIL] HTTP {status} — page not found or error")
        failed += 1

    if not body:
        print(f"\n{failed} check(s) failed — cannot inspect body without a 200 response")
        return 1

    # check 2: title contains ticker
    title = extract_title(body)
    if title and ticker.upper() in title.upper():
        print(f"  [PASS] title: {title!r}")
        passed += 1
    else:
        print(f"  [FAIL] title missing ticker — got: {title!r}")
        failed += 1

    # check 3: metric tiles present
    vals = extract_metric_vals(body)
    non_empty = [v.strip() for v in vals if v.strip()]
    if non_empty:
        print(f"  [PASS] metric tiles ({len(non_empty)}): {', '.join(non_empty[:5])}" +
              (" …" if len(non_empty) > 5 else ""))
        passed += 1
    else:
        print("  [FAIL] no metric-val tiles found in page")
        failed += 1

    print(f"\n{passed} passed, {failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
