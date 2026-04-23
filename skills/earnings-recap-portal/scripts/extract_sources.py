#!/usr/bin/env python3
"""
Download and extract text from earnings source documents for a given ticker.

Downloads the IR update PDF, the SEC 10-Q/10-K HTML, and an optional Bloomberg
transcript PDF, then writes plain-text versions to /tmp/{ticker}-*.txt so Claude
can read them without dealing with binary formats.

Usage:
  extract_sources.py --ticker UNP \\
    --ir-url "https://example.com/unp-q1-2026-update.pdf" \\
    --sec-url "https://www.sec.gov/Archives/edgar/data/.../unp-20260331.htm" \\
    --transcript "/home/eratner/levincap/Union Pacific Corp Earnings Call 20260425 DN12345.pdf.pdf"
"""
from __future__ import annotations

import argparse
import re
import sys
import urllib.request
from pathlib import Path


UA = "Mozilla/5.0 (LevinCapitalResearch research@levincap.com)"
TIMEOUT = 30


def download(url: str, dest: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        dest.write_bytes(resp.read())


def extract_pdf(pdf_path: Path, out_path: Path) -> int:
    try:
        from pypdf import PdfReader
    except ImportError:
        sys.exit("pypdf not found — run: pip install --user pypdf")
    r = PdfReader(str(pdf_path))
    with out_path.open("w") as f:
        for i, page in enumerate(r.pages):
            f.write(f"\n=== PAGE {i + 1} ===\n")
            f.write(page.extract_text() or "")
    return len(r.pages)


def strip_html(raw: str) -> str:
    s = re.sub(r"<style[^>]*>.*?</style>", " ", raw, flags=re.S | re.I)
    s = re.sub(r"<script[^>]*>.*?</script>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"</(p|div|td|th|tr|li|h[1-6])>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"&nbsp;", " ", s)
    s = re.sub(r"&amp;", "&", s)
    s = re.sub(r"&lt;", "<", s)
    s = re.sub(r"&gt;", ">", s)
    s = re.sub(r"&#\d+;", " ", s)
    s = re.sub(r"&[a-z]+;", " ", s)
    s = re.sub(r" {4,}", "   ", s)
    s = re.sub(r"\n{4,}", "\n\n\n", s)
    return s.strip()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ticker", required=True, help="e.g. UNP (case-insensitive; lowercased for filenames)")
    ap.add_argument("--ir-url", help="URL of the IR update / press release PDF")
    ap.add_argument("--sec-url", help="URL of the SEC 10-Q or 10-K HTML filing")
    ap.add_argument("--transcript", help="local path to Bloomberg transcript PDF (optional)")
    ap.add_argument("--out-dir", default="/tmp", help="directory to write text files (default: /tmp)")
    args = ap.parse_args()

    ticker = args.ticker.lower()
    out = Path(args.out_dir)

    if not args.ir_url and not args.sec_url and not args.transcript:
        ap.error("supply at least one of --ir-url, --sec-url, or --transcript")

    # --- IR update PDF ---
    if args.ir_url:
        ir_pdf = out / f"{ticker}-update.pdf"
        ir_txt = out / f"{ticker}-update.txt"
        print(f"downloading IR update → {ir_pdf} ...", flush=True)
        download(args.ir_url, ir_pdf)
        size = ir_pdf.stat().st_size
        print(f"  {size:,} bytes  ({ir_pdf})")
        if size < 1_000:
            print("  WARNING: file is very small — may be a redirect or error page", file=sys.stderr)
        print(f"extracting text → {ir_txt} ...", flush=True)
        pages = extract_pdf(ir_pdf, ir_txt)
        print(f"  {pages} pages  ({ir_txt.stat().st_size:,} chars)")

    # --- SEC 10-Q / 10-K HTML ---
    if args.sec_url:
        sec_html = out / f"{ticker}-10q.html"
        sec_txt = out / f"{ticker}-10q.txt"
        print(f"downloading 10-Q/K → {sec_html} ...", flush=True)
        download(args.sec_url, sec_html)
        size = sec_html.stat().st_size
        print(f"  {size:,} bytes  ({sec_html})")
        print(f"stripping HTML → {sec_txt} ...", flush=True)
        raw = sec_html.read_text(errors="replace")
        sec_txt.write_text(strip_html(raw))
        print(f"  {sec_txt.stat().st_size:,} chars  ({sec_txt})")

    # --- Transcript PDF (local path) ---
    if args.transcript:
        transcript_path = Path(args.transcript)
        if not transcript_path.exists():
            print(f"  ERROR: transcript not found at {transcript_path}", file=sys.stderr)
            return 1
        trans_txt = out / f"{ticker}-transcript.txt"
        print(f"extracting transcript → {trans_txt} ...", flush=True)
        pages = extract_pdf(transcript_path, trans_txt)
        print(f"  {pages} pages  ({trans_txt.stat().st_size:,} chars)")

    print("\ndone — text files ready in", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
