---
name: earnings-recap-portal
description: Build an Opus-authored post-earnings recap page and deploy it to research.levincap.com/{ticker}/earnings-recap. Use this after a ticker reports earnings when the user wants an LCS-branded recap hosted on the research site (not a DOCX, not a morning-note card). Triggers on "earnings recap for X", "build a recap for X's print", "run the stock-pitch skill on X earnings", "publish an earnings recap page on X", "push a post-earnings page for X". Takes a ticker, the IR update PDF URL, the 10-Q (or 10-K) URL, and an optional Bloomberg transcript PDF path. Produces a single `src/pages/{ticker}-earnings-recap.ts` file in `/home/eratner/lcs-portfolio-intel/`, wires the route, adds the ticker to `RESEARCH_CONTENT_PREFIXES`, deploys the Cloudflare Worker, and verifies the page.
---

# Earnings Recap Portal

Generates and deploys an LCS-branded post-earnings recap page at
`research.levincap.com/{ticker}/earnings-recap`. The canonical template is:

- `src/pages/hon-earnings-recap.ts` (HON Q1 2026, April 23, 2026) — **clone this one**

Prior reference implementations (refer for specific patterns only, not as the clone source):

- `src/pages/tsla-earnings-recap.ts` (TSLA Q1 2026, April 23, 2026)
- `src/pages/bsx-earnings-recap.ts` (BSX Q1 2026, April 22, 2026)

Keep the visual system consistent with those pages — same hero, same
metric ribbon, same `.take` / `.decision-box` / `.quote-grid` /
`.scenario-grid` components.

## Inputs

Ask the user (or infer from context) for:

1. **Ticker** (e.g. `UNP`). Always lowercase in URLs + code; uppercase in UI.
2. **IR update / press release PDF URL** — the primary source for the headline numbers + per-segment detail. Companies use different names for this: Tesla calls it "Q1 Update", BSX calls it "Q1 Earnings Press Release", UNP uses an 8-K exhibit.
3. **SEC filing URL** — 10-Q or 10-K (`tsla-20260331.htm`-style URL at `sec.gov/Archives/edgar/...`). Used to cross-check balance sheet and cash flow and to verify income-statement line items.
4. **Transcript PDF path (optional)** — Bloomberg final transcripts land in `/home/eratner/levincap/` in the form `{Company} Inc Earnings Call {YYYYMMDD} DN{id}.pdf.pdf`. Use the most recent for the ticker. If no transcript is available yet, note that in the recap and publish without it (the press release + 10-Q is enough for a v1).
5. **Current price + pre-market / after-hours context** — pull live from Yahoo (see Step 4).

## Preflight

Before starting, verify:

```bash
# 1. We're on the right machine + lcs-portfolio-intel is present
test -d /home/eratner/lcs-portfolio-intel/src/pages && echo "OK" || echo "MISSING"

# 2. pypdf is available for transcript extraction
python3 -c "from pypdf import PdfReader; print('OK')"

# 3. No prior file exists for this ticker
test -f /home/eratner/lcs-portfolio-intel/src/pages/{ticker}-earnings-recap.ts && \
  echo "EXISTS — will overwrite" || echo "NEW FILE"
```

If `pypdf` is missing: `pip install --user pypdf`. If lcs-portfolio-intel
is missing, stop and tell the user — this skill is only for that Worker.

## Workflow

### 1 & 2. Fetch and extract all source documents (preferred)

Use the bundled helper script — it downloads, verifies, and extracts in
one step:

```bash
python3 ~/.claude/skills/earnings-recap-portal/scripts/extract_sources.py \
  --ticker {ticker} \
  --ir-url  "<IR_PDF_URL>" \
  --sec-url "<SEC_URL>" \
  --transcript "<TRANSCRIPT_PATH>"   # omit if not yet available
```

Outputs: `/tmp/{ticker}-update.txt`, `/tmp/{ticker}-10q.txt`,
`/tmp/{ticker}-transcript.txt`.

**Manual fallback (if the script is unavailable):**

```bash
# Download
curl -sSL -A "Mozilla/5.0 (LevinCapitalResearch research@levincap.com)" \
  "<IR_PDF_URL>" -o /tmp/{ticker}-update.pdf --max-time 30
curl -sSL -A "Mozilla/5.0 (LevinCapitalResearch research@levincap.com)" \
  "<SEC_URL>" -o /tmp/{ticker}-10q.html --max-time 30

# Extract IR PDF
python3 -c "
from pypdf import PdfReader
r = PdfReader('/tmp/{ticker}-update.pdf')
with open('/tmp/{ticker}-update.txt','w') as f:
    for i,p in enumerate(r.pages):
        f.write(f'\n=== PAGE {i+1} ===\n')
        f.write(p.extract_text() or '')
print(f'{len(r.pages)} pages extracted')
"

# Extract transcript (if provided)
python3 -c "
from pypdf import PdfReader
r = PdfReader('<TRANSCRIPT_PATH>')
with open('/tmp/{ticker}-transcript.txt','w') as f:
    for i,p in enumerate(r.pages):
        f.write(f'\n--- page {i+1} ---\n')
        f.write(p.extract_text() or '')
print(f'{len(r.pages)} pages extracted')
"
```

Verify with `file /tmp/{ticker}-update.pdf` — should report a real PDF.
If you get a 403, SEC wants a contact email in the UA — include one.

Bloomberg transcript text is letter-spaced — each page opens with a
participant roster and the body text has spaces between characters. It
still greps cleanly for keywords; just tolerate the spacing when quoting.

### 3. Read the source material

Read `/tmp/{ticker}-update.txt` end-to-end. The press release + update
PDF has everything you need for the headline tiles, the income statement
table, the balance-sheet table, the cash-flow table, and segment color.
10-Q is a cross-check for line items and for any new risk disclosure
("Legal Proceedings", commitments, changes in accounting).

Capture, at minimum:
- Revenue by segment / product line, YoY + QoQ
- Gross margin, operating margin, operating income
- GAAP EPS, non-GAAP EPS, weighted diluted shares
- Operating cash flow, capex, free cash flow
- Cash + ST investments, total debt, total equity
- Any one-time benefits or charges management explicitly calls out
- Guidance changes (reiterated / raised / cut / introduced / withdrawn)
- Operating metrics specific to the name (deliveries, subs, GWh, etc.)

### 4. Pull the stock price context

Use the bundled helper script:

```bash
python3 ~/.claude/skills/earnings-recap-portal/scripts/fetch_price.py --ticker {TICKER}
```

The script prints: last close, pre-market or AH print (if present),
52w high/low, market cap, and a suggested hero framing line.

Add `--json` to get machine-readable output if you need to programmatically
extract the numbers.

**Manual fallback:**

```python
import json, urllib.request
req = urllib.request.Request(
    f"https://query1.finance.yahoo.com/v8/finance/chart/{TICKER}?range=2d&interval=5m&includePrePost=true",
    headers={"User-Agent": "Mozilla/5.0 (LevinCapitalResearch research@levincap.com)"},
)
d = json.load(urllib.request.urlopen(req, timeout=10))
m = d["chart"]["result"][0]["meta"]
# Fields: regularMarketPrice, preMarketPrice, postMarketPrice,
#         fiftyTwoWeekHigh, fiftyTwoWeekLow, marketCap, marketState
```

Frame the reaction concisely in the hero (e.g. "pre-market -3%", "AH +2%",
or "post-call unchanged"). Do NOT fabricate magnitude if the market is
closed and no AH print is available — say so.

### 5. Draft the page

Create `/home/eratner/lcs-portfolio-intel/src/pages/{ticker}-earnings-recap.ts`
by cloning `hon-earnings-recap.ts` (the newest reference — it has the
TL;DR chip strip and the LCS favicon) and customizing. The structure is
non-negotiable — keep the components in this order so reads stay
consistent across tickers:

1. `<head>` — include BOTH of these after the `<title>`:
   - `<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,...">` — LCS favicon (navy square + gold LCS text). Copy verbatim from `hon-earnings-recap.ts`. Do not fall back to a default browser globe icon.
   - Google Fonts preconnect + Inter stylesheet.
2. `<nav>` — LCS branding + badge + ticker chip
3. `<section class="hero">` — NO massive wall of text. The hero must be:
   - `<div class="hero-eyebrow">` (date)
   - `<h1>` (one-sentence thesis, 1–2 lines max)
   - ONE `<p class="hero-sub">` — short summary, <2 sentences
   - **`.tldr` 3-chip strip**: `What beat` (good, green accent) / `What missed` or `What tempers` (bad, red accent) / `What's new` or `What's ahead` (flag, gold accent). Each chip holds 1–2 sentences MAX with key bolded numbers.
   - `<div class="hero-meta">` (key facts strip)
   - `<span class="hero-action">` (LCS view, one line)
   Never use three dense paragraphs — the user has explicitly flagged wall-of-text heroes as unacceptable.
4. `.metrics-wrap` ribbon — 5 tiles, pick the most decision-relevant
   numbers for this print
4. `<section>`s in this order:
   - **The Quarter At A Glance** — opening `lead`, LCS `take`, income
     statement `table.data`
   - **Margin Decomposition** (or equivalent segment breakdown) —
     two-column `.panel` layout, LCS `take`
   - **Capex / Cash / Balance Sheet** where relevant to the thesis
   - **Segment / Product deep dive** — `.two-col` with color-dot panels
   - **Management Quotes** — `.quote-grid` with 4–6 verbatim quotes
     pulled from the transcript. Attribute speaker + role + context.
   - **Scenarios** — bull / base / bear `.scenario-card`s with a
     6-month target + catalyst
   - **LCS Decision** — navy `.decision-box` with action, rationale,
     verdict tiles (current price / tactical floor / base case / bear)
5. `<div class="src-list">` — every URL cited, one per `<li>`
6. `<section class="footer-disclosure">` — how the page was assembled,
   LCS holding status, `${LCS_DISCLOSURE_BARE}`, sig line

Use the CSS block from `tsla-earnings-recap.ts` verbatim. Do NOT restyle;
the LCS visual language is locked.

### 6. Anti-hallucination rules

- Every number on the page must be traceable to the IR update, 10-Q, or
  transcript. If you cite a number that isn't in any source, stop.
- Every quote must be verbatim from the transcript text file. Verify the
  speaker name + role against the transcript's participant roster.
- If consensus data is not provided by the user, do NOT write "beat
  consensus by X cents". Say "beat on revenue and non-GAAP EPS" and
  leave magnitude unquantified, or omit the claim.
- If guidance is reiterated vs changed, quote the actual numbers from
  both periods.

### 7. Wire the route + landing-page tile + deploy

#### 7a. Route handler + prefix allowlist

Add the new module to `src/index.ts`:

1. Import alongside the existing recap imports:
   ```ts
   import { {ticker}EarningsRecapHTML } from './pages/{ticker}-earnings-recap';
   ```
2. Add route handlers next to the other recap routes (search for
   `'/lcs/bsx/earnings-recap'` to find the block):
   ```ts
   if (path === '/lcs/{ticker}' || path === '/lcs/{ticker}/') return c.html({ticker}EarningsRecapHTML);
   if (path === '/lcs/{ticker}/earnings-recap' || path === '/lcs/{ticker}/earnings-recap.html' || path === '/lcs/{ticker}/earnings-recap/') return c.html({ticker}EarningsRecapHTML);
   ```
3. Add `'{ticker}'` to `RESEARCH_CONTENT_PREFIXES`:
   ```ts
   const RESEARCH_CONTENT_PREFIXES = new Set([
     ..., '{ticker}', ...
   ]);
   ```

#### 7b. Landing-page tile (MANDATORY — do not skip)

The research.levincap.com landing page reads its tile list from the
`EARNINGS` array at the top of
`src/pages/research-magazine.ts`. If you do not append the new recap
here, it will NOT appear on the landing page, even though the
`/{ticker}/earnings-recap` URL will work. The user has explicitly
called this out as a bug-class requirement: every new recap must
auto-update the landing page.

Append a new entry as the FIRST element of `EARNINGS` (newest on top):

```ts
{
  slug: '{ticker}/earnings-recap',
  ticker: '{TICKER}',                                  // uppercase
  title: '{Company} {Quarter} {Year} &middot; {one-line thesis}',
  rating: 'EVENT',
  sector: '{Sector} &middot; Post-Earnings',
  date: '{YYYY-MM-DD}',
  bluf: '{2-3 sentence TL;DR with key numbers; matches the hero TL;DR chip strip on the recap page}',
  secondary: [ { label: 'Full recap', href: '/{ticker}/earnings-recap' } ],
},
```

If the ticker has existing LCS pitch material (memo, model,
consensus), add those as additional `secondary` entries — same
pattern BX and NOW use.

Deploy:

```bash
cd /home/eratner/lcs-portfolio-intel && \
  unset CLOUDFLARE_API_TOKEN && \
  source ~/.nvm/nvm.sh && nvm use 20 && \
  NODE_EXTRA_CA_CERTS=/etc/ssl/certs/ca-certificates.crt npx wrangler deploy
```

Wrangler will print a `Current Version ID`. Proceed only if you see it.

### 8. Verify

Use the bundled helper script — it runs all three checks and retries on non-200:

```bash
python3 ~/.claude/skills/earnings-recap-portal/scripts/verify_page.py --ticker {ticker}
```

The script checks: HTTP 200, `<title>` contains the ticker, and metric tiles
are present. It prints PASS/FAIL for each and exits non-zero if any fail.

**Manual fallback (if the script is unavailable):**

```bash
# 1. HTTP 200
curl -sSI "https://research.levincap.com/{ticker}/earnings-recap?x=$(date +%s)" | head -3

# 2. Title renders with the right ticker
curl -sS "https://research.levincap.com/{ticker}/earnings-recap?x=$(date +%s)" | grep -oE '<title>[^<]+</title>'

# 3. Sanity-check the metric tiles
curl -sS "https://research.levincap.com/{ticker}/earnings-recap?x=$(date +%s)" | grep -oE 'metric-val[^<]*>[^<]+' | head -10
```

If the page 404s: CF might be caching the old route map for ~60 seconds.
Re-hit with a new `?x=...` param. If it still 404s after 90 seconds,
check that the ticker is in `RESEARCH_CONTENT_PREFIXES` and the handler
path matches.

### 9. Report to the user

One short paragraph:

- Live URL: `https://research.levincap.com/{ticker}/earnings-recap`
- What shipped: 5 metric tiles, N sections, M quotes, decision call
- LCS action (if in book): HOLD / ADD / TRIM
- Any flags the user should know: data not disclosed, transcript pending,
  consensus not cited, etc.

## Persisting to Git

`/home/eratner/lcs-portfolio-intel/` is not currently a git repo. If
the user asks to "push to github", do NOT `git init` there without
asking which repo name / owner / visibility they want. Propose
`eratner15/lcs-portfolio-intel` private and confirm before running
`git init && git remote add origin ... && git push -u origin main`.

Separately, this skill file itself lives at
`~/.claude/skills/earnings-recap-portal/SKILL.md`. If the user wants the
skill in a github-versioned skill library, push it to their existing
skills repo — do NOT create a new one unless they explicitly ask.

## Reference prior runs (newest first — copy from the newest)

- **HON Q1 2026** — `src/pages/hon-earnings-recap.ts`, shipped
  April 23, 2026. **Canonical template going forward.** Adds the LCS
  favicon (inline SVG data URL) and the TL;DR 3-chip hero strip. Use
  this file as the starting clone for any new recap.
- **TSLA Q1 2026** — `src/pages/tsla-earnings-recap.ts`, shipped
  April 23, 2026. Back-ported favicon + TL;DR chip strip. Heavier
  emphasis on capex inflection narrative + management quotes.
- **BSX Q1 2026** — `src/pages/bsx-earnings-recap.ts`, shipped
  April 22, 2026. Original hero prose style (pre-favicon, pre-tldr).
  Do not mimic the hero format — use it only for its clinical-trial
  card grid pattern if the ticker has medical-device trials to show.

## Common mistakes to avoid

- Do not try to use `Read` on a large PDF without the `pages` parameter —
  it will fail unless you use `pypdf` directly.
- Do not set `RESEND_API_KEY` or email the page from this skill — the
  page is hosted, not emailed. Email is a separate morning-note path.
- Do not deploy with `CLOUDFLARE_API_TOKEN` set in env — lcs-portfolio-intel
  requires the OAuth refresh pattern (unset, use the stored wrangler
  config). If you get a 403 on deploy, the token is interfering.
- Do not cite consensus data the user didn't provide. The Q1 update
  PDFs never include consensus. Bloomberg transcripts sometimes do in
  analyst Q&A — quote only if the analyst said the number.
- Do not change the CSS. The LCS design system is locked; future recaps
  must render identically.
- **Do not omit the favicon.** Browsers default to a globe icon if
  `<link rel="icon">` is missing — that looks unbranded. Always include
  the inline SVG data URL from `hon-earnings-recap.ts` (LCS monogram,
  navy square, gold text).
- **Do not write a 3-paragraph hero.** The user explicitly called
  "massive wall of text" in the hero unacceptable. The canonical hero
  is: eyebrow + H1 + ONE short hero-sub + `.tldr` 3-chip strip + meta
  row + action line. Anything longer goes into a later section.
- **Do not use `text-align: justify` for prose.** Earlier versions used
  `.section.justified` with `text-align: justify` on `.lead` and `p`
  which caused inconsistency: `.take` (LCS take box) and `.flag-box`
  (call-out) rendered left-aligned while surrounding prose was
  justified, and the visual mismatch was obvious. The canonical rule is:
  ```css
  .section.justified .lead,.section.justified p,.section.justified .take p,.section.justified .flag-box p{text-align:left;max-width:1016px}
  ```
  Everything is left-aligned; no justify; no hyphens. Keeps call-outs
  visually consistent with surrounding copy.
