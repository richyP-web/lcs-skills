#!/usr/bin/env python3
"""
Fetch current price + pre-market / after-hours context from Yahoo Finance.

Prints a structured summary Claude can paste directly into the recap hero:
  - regular session close and date
  - pre-market or after-hours last print and % move (if available)
  - 52-week high / low
  - market-cap tier (approx)

Usage:
  fetch_price.py --ticker UNP
  fetch_price.py --ticker TSLA --range 5d
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from datetime import datetime, timezone


UA = "Mozilla/5.0 (LevinCapitalResearch research@levincap.com)"
YAHOO_CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?range={range}&interval=5m&includePrePost=true"


def fetch(ticker: str, range_: str) -> dict:
    url = YAHOO_CHART.format(ticker=ticker.upper(), range=range_)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read())


def pct(a: float, b: float) -> str:
    if not b:
        return "n/a"
    return f"{(a - b) / b * 100:+.1f}%"


def fmt_price(p: float | None) -> str:
    return f"${p:.2f}" if p is not None else "n/a"


def fmt_cap(cap: float | None) -> str:
    if cap is None:
        return "n/a"
    if cap >= 1e12:
        return f"${cap / 1e12:.1f}T"
    if cap >= 1e9:
        return f"${cap / 1e9:.1f}B"
    return f"${cap / 1e6:.0f}M"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ticker", required=True, help="ticker symbol, e.g. UNP")
    ap.add_argument("--range", default="2d", dest="range_", help="Yahoo Finance range (default: 2d)")
    ap.add_argument("--json", action="store_true", dest="as_json", help="emit raw JSON for scripting")
    args = ap.parse_args()

    ticker = args.ticker.upper()
    try:
        data = fetch(ticker, args.range_)
    except Exception as e:
        sys.exit(f"Yahoo Finance request failed: {e}")

    results = data.get("chart", {}).get("result")
    if not results:
        err = data.get("chart", {}).get("error", {})
        sys.exit(f"no data for {ticker}: {err.get('description', 'unknown error')}")

    r = results[0]
    meta = r.get("meta", {})

    regular_close = meta.get("regularMarketPrice") or meta.get("chartPreviousClose")
    prev_close = meta.get("chartPreviousClose") or meta.get("previousClose")
    pre_price = meta.get("preMarketPrice")
    pre_change = meta.get("preMarketChangePercent")
    post_price = meta.get("postMarketPrice")
    post_change = meta.get("postMarketChangePercent")
    w52_high = meta.get("fiftyTwoWeekHigh")
    w52_low = meta.get("fiftyTwoWeekLow")
    market_cap = meta.get("marketCap")
    currency = meta.get("currency", "USD")
    exchange = meta.get("exchangeName", "")
    market_state = meta.get("marketState", "")  # PRE / REGULAR / POST / CLOSED

    # determine which extended-hours print to surface
    ext_label: str | None = None
    ext_price: float | None = None
    ext_pct: str | None = None
    if market_state == "PRE" and pre_price:
        ext_label = "pre-market"
        ext_price = pre_price
        ext_pct = f"{pre_change * 100:+.1f}%" if pre_change is not None else pct(pre_price, prev_close)
    elif market_state in ("POST", "POSTPOST") and post_price:
        ext_label = "after-hours"
        ext_price = post_price
        ext_pct = f"{post_change * 100:+.1f}%" if post_change is not None else pct(post_price, regular_close)
    elif pre_price and abs((pre_price - (regular_close or pre_price)) / max(regular_close or pre_price, 0.01)) > 0.001:
        # stale pre-market data still present
        ext_label = "pre-market (stale)"
        ext_price = pre_price
        ext_pct = pct(pre_price, regular_close)

    out = {
        "ticker": ticker,
        "currency": currency,
        "exchange": exchange,
        "market_state": market_state,
        "regular_close": regular_close,
        "prev_close": prev_close,
        "session_change_pct": pct(regular_close, prev_close) if regular_close and prev_close else "n/a",
        "extended_label": ext_label,
        "extended_price": ext_price,
        "extended_pct": ext_pct,
        "w52_high": w52_high,
        "w52_low": w52_low,
        "market_cap": market_cap,
        "as_of": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }

    if args.as_json:
        print(json.dumps(out, indent=2))
        return 0

    # human-readable summary for Claude
    lines = [
        f"=== {ticker} price context ({out['as_of']}) ===",
        f"  Market state : {market_state}",
        f"  Last close   : {fmt_price(regular_close)}  ({out['session_change_pct']} vs prev close {fmt_price(prev_close)})",
    ]
    if ext_label and ext_price is not None:
        lines.append(f"  {ext_label:<13}: {fmt_price(ext_price)}  ({ext_pct})")
    else:
        lines.append("  Extended hrs : no print available (market closed or data unavailable)")
    lines += [
        f"  52w range    : {fmt_price(w52_low)} – {fmt_price(w52_high)}",
        f"  Market cap   : {fmt_cap(market_cap)}",
        f"  Exchange     : {exchange}  ({currency})",
        "",
        "Hero framing hint:",
    ]

    if ext_label and ext_pct and ext_pct != "n/a":
        # suggest hero wording
        num = ext_pct.lstrip("+")
        direction = "up" if ext_pct.startswith("+") else "down"
        lines.append(f'  "{ticker} shares {direction} ~{num} {ext_label} after the print"')
    elif market_state == "REGULAR":
        change = out["session_change_pct"]
        direction = "up" if change.startswith("+") else "down"
        lines.append(f'  "shares {direction} {change} intraday; extended-hours reaction pending"')
    else:
        lines.append('  market closed and no extended-hours print — omit magnitude from hero')

    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
