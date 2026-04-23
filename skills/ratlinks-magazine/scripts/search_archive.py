#!/usr/bin/env python3
"""
Search the cached ratlinks archive by keyword, tag, or date range.

Examples:
  search_archive.py --q "beach OR summer OR rosé"
  search_archive.py --tag essays --since 2025-01-01
  search_archive.py --theme "nostalgia" --limit 10
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

DEFAULT_DATA_DIR = Path.home() / "lcs-portfolio-intel" / "data" / "substack-archive"


def load_index(data_dir: Path) -> list[dict]:
    idx_path = data_dir / "index.json"
    if not idx_path.exists():
        sys.exit(f"no index at {idx_path} — run fetch_archive.py first")
    return json.loads(idx_path.read_text())


def load_body(data_dir: Path, slug: str) -> str:
    p = data_dir / "posts" / f"{slug}.md"
    return p.read_text() if p.exists() else ""


def build_query(q: str):
    """Simple OR/AND query: 'beach OR summer', 'nostalgia AND 90s'. Case-insensitive."""
    if not q:
        return lambda _: True
    or_terms = [t.strip() for t in re.split(r"\s+OR\s+", q, flags=re.I)]
    groups = [[a.strip().lower() for a in re.split(r"\s+AND\s+", t, flags=re.I)] for t in or_terms]

    def match(text: str) -> bool:
        t = text.lower()
        return any(all(a in t for a in g) for g in groups)

    return match


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
    ap.add_argument("--q", default="", help="search titles + subtitles + bodies")
    ap.add_argument("--title-only", action="store_true", help="restrict --q to title+subtitle")
    ap.add_argument("--tag", default="", help="exact tag match")
    ap.add_argument("--since", default="", help="YYYY-MM-DD")
    ap.add_argument("--until", default="", help="YYYY-MM-DD")
    ap.add_argument("--limit", type=int, default=25)
    ap.add_argument("--show-body", action="store_true", help="print body excerpt")
    args = ap.parse_args()

    data_dir = Path(args.data_dir)
    index = load_index(data_dir)
    match = build_query(args.q)

    hits = []
    for p in index:
        if args.tag and args.tag.lower() not in [t.lower() for t in p.get("tags", [])]:
            continue
        if args.since and p["date"] < args.since:
            continue
        if args.until and p["date"] > args.until:
            continue
        haystack = f'{p["title"]}\n{p.get("subtitle","")}'
        if not args.title_only:
            haystack += "\n" + load_body(data_dir, p["slug"])
        if match(haystack):
            hits.append(p)

    hits = hits[: args.limit]
    for p in hits:
        print(f'{p["date"]}  {p["title"]}')
        if p.get("subtitle"):
            print(f'            {p["subtitle"]}')
        print(f'            {p["url"]}  ({p.get("wordcount",0)} words)')
        if args.show_body:
            body = load_body(data_dir, p["slug"])
            # strip front-matter
            body = re.sub(r"^---.*?---\n", "", body, count=1, flags=re.S).strip()
            excerpt = body[:400].replace("\n", " ")
            print(f'            "{excerpt}..."')
        print()
    print(f"-- {len(hits)} hits --")
    return 0


if __name__ == "__main__":
    sys.exit(main())
