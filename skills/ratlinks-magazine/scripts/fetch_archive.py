#!/usr/bin/env python3
"""
Pull the ratlinks.substack.com archive into a local cache.

Source of truth: https://ratlinks.substack.com/api/v1/archive (public, paginated at limit=12).
Each post in the listing carries body_html / body_json / wordcount, so no detail fetch is needed.

Cache layout (under DATA_DIR):
  index.json                -- list[{slug, title, post_date, url, wordcount, tags, subtitle, description}]
  posts/<slug>.json         -- full API payload (canonical)
  posts/<slug>.md           -- title + metadata front-matter + markdown body (for editorial adaptation)

Idempotent. Re-run adds new posts + rewrites index.json. Pass --refresh to re-pull every post.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

API = "https://ratlinks.substack.com/api/v1/archive"
POST_API = "https://ratlinks.substack.com/api/v1/posts/"  # + slug
UA = "ratlinks-magazine-skill/0.1 (+cache; contact=evan)"
PAGE = 12  # substack caps limit at 12

DEFAULT_DATA_DIR = Path.home() / "lcs-portfolio-intel" / "data" / "substack-archive"


def fetch_page(offset: int) -> list[dict]:
    url = f"{API}?sort=new&offset={offset}&limit={PAGE}"
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read())
    if isinstance(data, dict) and "errors" in data:
        raise RuntimeError(f"API error at offset={offset}: {data['errors']}")
    return data


def fetch_detail(slug: str) -> dict:
    """Detail endpoint — the archive listing returns an empty body_html for most posts,
    but /api/v1/posts/<slug> always has the real body."""
    url = POST_API + slug
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())


def html_to_markdown(h: str) -> str:
    """Minimal HTML -> markdown. Substack body_html is clean enough for a crude pass."""
    if not h:
        return ""
    s = h
    s = re.sub(r"<h1[^>]*>(.*?)</h1>", r"\n# \1\n", s, flags=re.S | re.I)
    s = re.sub(r"<h2[^>]*>(.*?)</h2>", r"\n## \1\n", s, flags=re.S | re.I)
    s = re.sub(r"<h3[^>]*>(.*?)</h3>", r"\n### \1\n", s, flags=re.S | re.I)
    s = re.sub(r"<h4[^>]*>(.*?)</h4>", r"\n#### \1\n", s, flags=re.S | re.I)
    s = re.sub(r"<blockquote[^>]*>(.*?)</blockquote>", lambda m: "\n" + "\n".join("> " + l for l in re.sub(r"<[^>]+>", "", m.group(1)).strip().splitlines()) + "\n", s, flags=re.S | re.I)
    s = re.sub(r'<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', r"[\2](\1)", s, flags=re.S | re.I)
    s = re.sub(r"<(strong|b)[^>]*>(.*?)</\1>", r"**\2**", s, flags=re.S | re.I)
    s = re.sub(r"<(em|i)[^>]*>(.*?)</\1>", r"*\2*", s, flags=re.S | re.I)
    s = re.sub(r"<li[^>]*>(.*?)</li>", r"- \1\n", s, flags=re.S | re.I)
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"<p[^>]*>(.*?)</p>", r"\n\1\n", s, flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", "", s)           # strip any remaining tags
    s = html.unescape(s)
    s = re.sub(r"\n{3,}", "\n\n", s).strip()
    return s


def write_post(post: dict, posts_dir: Path) -> None:
    slug = post["slug"]
    (posts_dir / f"{slug}.json").write_text(json.dumps(post, indent=2, ensure_ascii=False))

    md_path = posts_dir / f"{slug}.md"
    tags = [t.get("name", "") for t in (post.get("postTags") or [])]
    fm = [
        "---",
        f'title: "{post.get("title","").replace(chr(34), chr(39))}"',
        f'subtitle: "{(post.get("subtitle") or "").replace(chr(34), chr(39))}"',
        f"slug: {slug}",
        f'date: {post.get("post_date","")[:10]}',
        f'url: {post.get("canonical_url","")}',
        f'wordcount: {post.get("wordcount", 0)}',
        f"tags: {tags}",
        "---",
        "",
    ]
    body = html_to_markdown(post.get("body_html") or "")
    md_path.write_text("\n".join(fm) + body + "\n")


def summarize(post: dict) -> dict:
    return {
        "slug": post["slug"],
        "title": post.get("title", ""),
        "subtitle": post.get("subtitle") or "",
        "date": (post.get("post_date") or "")[:10],
        "url": post.get("canonical_url", ""),
        "wordcount": post.get("wordcount", 0),
        "tags": [t.get("name", "") for t in (post.get("postTags") or [])],
        "description": (post.get("description") or "")[:500],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
    ap.add_argument("--refresh", action="store_true", help="re-pull every post, not just new ones")
    ap.add_argument("--max-offset", type=int, default=200, help="safety ceiling")
    args = ap.parse_args()

    data_dir = Path(args.data_dir)
    posts_dir = data_dir / "posts"
    posts_dir.mkdir(parents=True, exist_ok=True)

    existing = {p.stem for p in posts_dir.glob("*.json")}
    all_posts: list[dict] = []

    offset = 0
    while offset < args.max_offset:
        print(f"fetching offset={offset}...", flush=True)
        page = fetch_page(offset)
        if not page:
            break
        for post in page:
            slug = post["slug"]
            cached_path = posts_dir / f"{slug}.json"
            cached_has_body = False
            if cached_path.exists():
                try:
                    cached = json.loads(cached_path.read_text())
                    cached_has_body = bool((cached.get("body_html") or "").strip())
                    if cached_has_body and not args.refresh:
                        all_posts.append(cached)
                        continue
                except Exception:
                    cached_has_body = False

            # Listing body_html is often empty — fetch detail endpoint for the real body
            if not (post.get("body_html") or "").strip():
                try:
                    detail = fetch_detail(slug)
                    post = {**post, **{k: detail[k] for k in detail if k not in ("comments",)}}
                    time.sleep(0.3)
                except Exception as e:
                    print(f"  ! detail fetch failed for {slug}: {e}")
            write_post(post, posts_dir)
            all_posts.append(post)
            print(f"  + {post['post_date'][:10]} {slug}  ({len(post.get('body_html') or '')} body chars)")
        offset += PAGE
        time.sleep(0.4)

    all_posts.sort(key=lambda p: p.get("post_date", ""), reverse=True)
    index = [summarize(p) for p in all_posts]
    (data_dir / "index.json").write_text(json.dumps(index, indent=2, ensure_ascii=False))
    print(f"\ncached {len(index)} posts to {data_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
