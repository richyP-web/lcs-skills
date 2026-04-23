---
name: morning-note
description: Generate today's LCS Morning Note using Opus 4.7 as the AI provider — fetches movers/earnings/levels from trading.levincap.com, analyzes each mover inline using the LCS rubric, POSTs back to D1 so the page at trading.levincap.com/morning-note/{date} reflects the Opus analysis. Use when the user asks to "run the morning note", "generate today's note", or wants Claude-quality analysis instead of the free Workers-AI Llama cron output. Proactively offer this over the Llama cron on trade-critical days (earnings-heavy, macro inflection, held-widely name moving).
---

# Morning Note — Opus 4.7 Generator

## What this does

Overwrites the Worker's Llama-3.3-70B analysis for today (or any archived date) with Opus-4.7-generated analysis. Higher quality voice, more disciplined level selection, better held-widely/followed-name framing. Output lands on trading.levincap.com/morning-note/{date} and is archived in D1.

## Workflow

### 1. Ensure a base note exists for the date

The Worker must have already generated the raw inputs (movers, levels, news, classification). Cron auto-runs at 7:10am ET weekdays. For off-cron or same-day regeneration:

```bash
curl -s -X POST https://trading.levincap.com/morning-note/api/generate \
  -H 'Content-Type: application/json' \
  -d '{"send_email":false}' --max-time 180
```

This populates the `morning_notes` row with all the deterministic inputs + Llama-generated analysis.

### 2. Fetch the raw inputs

```bash
curl -s https://trading.levincap.com/morning-note/api/today > /tmp/raw.json
# or for an archived date:
curl -s "https://trading.levincap.com/morning-note/api/today?date=YYYY-MM-DD"
```

Claude reads `/tmp/raw.json` and focuses on these fields per mover:
- `ticker`, `company`, `cap_tier`, `mover.{price, change_pct, premarket_*, volume, avg_volume, market_cap}`
- `classification.{bucket, raw_reason, earnings_today}`
- `levels` (all — nearest support/resistance comes from these)
- `in_lcs_book`, `followed`, `account_count`, `total_market_value`, `related_tickers`
- `news[].title` (top 4)

### 3. Analyze each mover using the LCS rubric

Produce one AIAnalysis object per ticker. **Strict rules** (from the Worker's system prompt — keep consistent so outputs are interchangeable):

1. **Never invent fundamentals** not in the input (EBITDA, earnings, revenue numbers).
2. **Never invent levels** — pick support/resistance/stops/targets ONLY from the `levels` object. Prefer candidates within 15% of current price. A resistance >15% away is not intraday-actionable.
3. **Never invent catalysts** — if `news[].title` doesn't name the ticker, the analysis must say "no company-specific news — positioning/flow" rather than confabulate.
4. **Parabolic premkt (>+15%) w/o M&A or earnings → FADE.** Never BUY parabolic.
5. **-15%+ on unquantified guide-down → AVOID.** Never bottom-fish day 1.
6. **If `in_lcs_book=true` OR `followed=true`** — add a book-impact note in why_actionable and bias toward HOLD/trim language. Followed names: surface "FOLLOWED — prior LCS coverage" in the voice.
7. **position_note discipline**:
   - BUY/SELL/FADE: complete trade command with size + level + stop. "Half-size short to $X, stop $Y, target $Z."
   - AVOID/HOLD: one sentence with the SPECIFIC reason. Do not repeat wording across cards.
   - Banned phrases: "re-assess after the print", "no position recommended", "monitor closely", "wait and see", "suggests a potential", "could potentially", "may continue".
8. **Confidence calibration**: default 5. 6-7 needs clean setup + proximate levels. 8+ requires named catalyst + levels within 3% + durability thesis. 3-4 for ambiguous small-cap noise.

### 4. Output format

Strict JSON per ticker matching this shape (the set-analysis endpoint coerces missing fields):

```json
{
  "catalyst_bucket": "earnings|analyst|ma_corp|guidance|regulatory|quant|macro",
  "action": "BUY|SELL|FADE|HOLD|AVOID",
  "confidence": 1-10,
  "headline": "<90 chars",
  "what_moved": "2-3 sentences, grounded facts only",
  "why_actionable": "2-3 sentences, what's tradeable in next 4 hours",
  "levels": {
    "support": number|null,
    "resistance": number|null,
    "stop_if_short": number|null,
    "target_short": number|null,
    "stop_if_long": number|null,
    "target_long": number|null,
    "stretch_target": number|null
  },
  "position_note": "one sentence, trade command or specific skip reason",
  "references": ["headline 1", "headline 2"]
}
```

### 5. POST back to save

Bundle all per-ticker analyses under a single `analyses` object and POST:

```bash
curl -s -X POST https://trading.levincap.com/morning-note/api/set-analysis \
  -H 'Content-Type: application/json' \
  --data @/tmp/opus-analyses.json --max-time 30
```

Body shape:
```json
{
  "date": "2026-04-22",
  "ai_provider": "opus-4-7",
  "analyses": {
    "CAR": { ...AIAnalysis... },
    "NVTS": { ...AIAnalysis... },
    ...
  }
}
```

Response: `{ "ok": true, "date": "...", "updated": N, "missed": [], "total": N }`

### 6. Verify

```bash
# Canonical page
curl -sI https://trading.levincap.com/morning-note/2026-04-22
# Short date (redirects to canonical)
curl -sI https://trading.levincap.com/morning-note/4-22-26
# Verify source flipped
curl -s https://trading.levincap.com/morning-note/api/today | python3 -c "import json,sys; d=json.load(sys.stdin); print(d['stats']['ai_provider'])"
# Expected: opus-4-7
```

## Inline analysis — one-screen format

Additionally render the analysis inline in Claude's response for the user's morning call — grouped by conviction:

1. **★ In the book / followed names** — call out each with action + levels
2. **Top calls (conviction 7-8)** — BUY/FADE setups with clear levels
3. **Mid-conviction (5-6)** — HOLD/trim/conflict names
4. **Pass list** — AVOIDs in a tight table with one-line reasons
5. **Macro tape observation** — any sector-wide themes (gold miners flushing, pre-earnings parabolics, etc.)
6. **Today's bias** — 1 sentence summarizing the desk's leanings

## Reasonable defaults / guardrails

- **Do not regenerate** via `/api/generate` if a note already exists for the date AND the user wants Opus quality — that would replace the inputs. Instead just pull `/api/today` and run the Opus analysis.
- **Do re-generate** if the date is fresh (no existing note) OR the raw data is stale (premarket data now available when it wasn't).
- **Check LOAR and other followed tickers** — they may not be LB-position-linked. The Worker's `FOLLOWED_TICKERS` set (in `src/lib/morning-note/dispatch.ts`) controls this — edit and redeploy to add/remove.
- **Short URLs**: `/morning-note/M-D-YY` (e.g. `/4-22-26`) and `/morning-note/M-D-YYYY` both redirect to `/morning-note/YYYY-MM-DD`. Safe to share either format.
- **Do not send email from a manual run** unless the user asks — leave `send_email:false` or omit. The 7:10am cron handles delivery.
- **Type-check + deploy if you modify Worker code**: `cd /home/eratner/lcs-portfolio-intel && unset CLOUDFLARE_API_TOKEN CLOUDFLARE_ACCOUNT_ID && source ~/.nvm/nvm.sh && nvm use 20 && NODE_EXTRA_CA_CERTS=/etc/ssl/certs/ca-certificates.crt npx wrangler deploy`

## Endpoints summary

| URL | Purpose |
|---|---|
| `POST /morning-note/api/generate` | Run full Llama pipeline, save to D1 |
| `GET  /morning-note/api/today` | Fetch today's saved note (JSON) |
| `GET  /morning-note/api/today?date=YYYY-MM-DD` | Fetch archived date |
| `POST /morning-note/api/set-analysis` | Overwrite per-mover analyses (Opus path) |
| `POST /morning-note/api/score` | Run outcome scoring for yesterday |
| `GET  /morning-note/api/stats?days=30` | Hit rate by action, 30d default |
| `GET  /morning-note/api/email-preview` | Render email HTML without sending |
| `GET  /morning-note/{YYYY-MM-DD}` | Archived page |
| `GET  /morning-note/{M-D-YY}` | Short URL → redirects to canonical |
| `GET  /morning-note/archive` | All editions + hit rate |
| `GET  research.levincap.com/morning-action/{ticker}` | Deep-dive for held/followed names |

## When to use this skill vs the Llama cron

| Situation | Use |
|---|---|
| Daily 7:10am ET auto-delivery | Cron (Llama) — already shipped |
| Quick glance, no decisions pending | Cron |
| About to put on real trades today | **Opus path — this skill** |
| Held-widely or followed name is moving | **Opus path** |
| Earnings-heavy day, many setups | **Opus path** |
| Archive / look-back | Whatever was saved |
