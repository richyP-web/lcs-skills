---
name: ratlinks-magazine
description: Compose Ratlinks magazine editions (lcs-portfolio-intel) by adapting real prior posts from ratlinks.substack.com — never fabricate pieces. Pulls/caches the archive API, searches it by theme/date, and feeds passages into the current issue.
---

# Ratlinks Magazine

A monthly magazine authored by Evan Ratner. Source material is the existing
Substack at **https://ratlinks.substack.com** (109+ posts, Jul 2019 → present).

## Hard rule

**Magazine content is adapted from prior Substack posts. Do not invent pieces.**
If a section needs material the archive doesn't cover, flag it and ask — don't
paper over the gap with fabrication.

## Where things live

| Path | What |
|------|------|
| `~/lcs-portfolio-intel/src/pages/ratlinks-*.ts` | Issue source (HTML-as-template-literal per issue, one file per edition) |
| `~/lcs-portfolio-intel/src/pages/ratlinks-index.ts` | Current issue (in progress) |
| `~/lcs-portfolio-intel/RATLINKS-CRITIQUE-*.md` | Self-audits driving the next issue's brief |
| `~/lcs-portfolio-intel/data/substack-archive/` | Cached archive (this skill writes here) |
| `~/lcs-portfolio-intel/data/substack-archive/index.json` | Metadata for all posts |
| `~/lcs-portfolio-intel/data/substack-archive/posts/<slug>.{json,md}` | Per-post canonical JSON + markdown body |

## Workflow

### 1. Refresh the cache (always first)

```
python3 ~/.claude/skills/ratlinks-magazine/scripts/fetch_archive.py
```

Incremental by default (only pulls new slugs). Pass `--refresh` to re-pull bodies
(only needed if a post was edited on Substack).

### 2. Find source material for the issue

```
# By theme (OR / AND, case-insensitive, searches body + title):
python3 ~/.claude/skills/ratlinks-magazine/scripts/search_archive.py --q "nostalgia OR 90s"

# By date window:
python3 ~/.claude/skills/ratlinks-magazine/scripts/search_archive.py --since 2025-01-01

# By tag:
python3 ~/.claude/skills/ratlinks-magazine/scripts/search_archive.py --tag essays

# Show body excerpt for quick triage:
python3 ~/.claude/skills/ratlinks-magazine/scripts/search_archive.py --q "white claw" --show-body
```

Post bodies live at `data/substack-archive/posts/<slug>.md`. Read them
directly to pull quotes, observations, and structural patterns.

### 3. Plan the issue from the critique

Read the most recent `RATLINKS-CRITIQUE-*.md`. It contains prescriptions and
success criteria for the in-progress issue. Match Substack source material to
each prescribed section before drafting.

### 4. Adapt, don't copy

Each magazine piece should:
- **Cite the source post** in an editorial footnote or byline (`Adapted from "Title," Month Year`)
- **Reshape for print voice** — Substack posts are conversational; magazine voice is tighter, more deliberate
- **Combine or excerpt** where needed — a single-section "commonplace book" can pull one paragraph from each of 4–6 posts
- **Preserve specifics** — proper nouns, dates, and observed details are what make the archive worth using

### 5. Land in the issue file

Edit the current issue TS file (e.g. `ratlinks-index.ts`). The HTML structure
follows the April 2026 template: cover + roll (TOC) + editor's note + features
+ commonplace book + colophon.

## Archive shape

- **Cadence:** monthly (1st of month) since Sep 2019, a few gaps early on
- **Recurring titles:** most use `RATLINKS: ALLCAPS` format
- **Off-cycle posts:** occasional standalone essays (e.g., `blood-money-and-bad-beats`, `our-position-on-the-online-safety`, `the-art-of-staying-put`)
- **Wordcount range:** typically 1500–4000 per post

## Editorial cues from the April 2026 critique

The No. 76 audit calls for No. 77 to include:
- A polemical piece (not meditative)
- Tonal variety across departments
- A "Letters to the Editor" section (can be fictional)
- A single deeply-observed piece replacing the "noticing roundup"
- The Catalog reframed as a commonplace book (quotes, not purchases)
- A recurring feature to plant for future issues

Match archive posts to these slots before writing anything new.

## Don'ts

- Don't fabricate a magazine piece "in the style of" Ratlinks. Use actual Substack text as the spine.
- Don't summarize a post and call it adaptation. Adaptation means: pick a passage, recut the prose, frame it for the issue's theme.
- Don't commit cache refreshes into git noise — `data/substack-archive/` can be gitignored if it isn't already.
