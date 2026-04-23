# lcs-skills

Levin Capital Strategies research desk skills for Claude Code.

## What's included

| Skill | Trigger | What it does |
|---|---|---|
| `earnings-recap-portal` | "earnings recap for X", "run the recap skill on X" | Builds an Opus-authored post-earnings recap page at `research.levincap.com/{ticker}/earnings-recap`, auto-updates the landing-page tile array, deploys the Cloudflare Worker, verifies live URL. Requires access to `lcs-portfolio-intel`. |
| `morning-note` | "run the morning note", "generate today's note" | Overwrites the 7:07 AM Worker cron's Llama analysis with Opus 4.7 analysis on trading.levincap.com/morning-note. Uses the LCS rubric (action, confidence, levels, position note). |
| `ratlinks-magazine` | "compose the next Ratlinks edition" | Composes the next edition of the Ratlinks magazine (ratlinks.com) by adapting the lcs-portfolio-intel template. |

Each skill has its own `SKILL.md` with the full runbook.

## Install — two paths

### Path A: raw skill copy (works on any Claude Code version)

```bash
git clone https://github.com/eratner15/lcs-skills.git
cd lcs-skills
./install-raw.sh
```

The script copies each directory under `./skills/` into `~/.claude/skills/`.
Restart Claude Code. Skills are discovered via their `SKILL.md` frontmatter — no manifest required.

### Path B: plugin install (requires current Claude Code)

```bash
/plugin marketplace add eratner15/lcs-skills
/plugin install lcs-skills@lcs
```

Then restart Claude Code. Skills appear under the `lcs-skills:` namespace.

If `/plugin` isn't recognized, your Claude Code is out of date:

```bash
brew upgrade claude-code           # macOS Homebrew
# or
npm update -g @anthropic-ai/claude-code
```

Restart your terminal and retry.

## Updating

**Path A**: `cd lcs-skills && git pull && ./install-raw.sh`

**Path B**: `/plugin marketplace update lcs` then `/plugin install lcs-skills@lcs` again (reinstall picks up the new version).

## Layout

```
lcs-skills/
├── .claude-plugin/
│   ├── plugin.json          # plugin manifest (Path B)
│   └── marketplace.json     # marketplace manifest (Path B)
├── skills/
│   ├── earnings-recap-portal/
│   │   └── SKILL.md
│   ├── morning-note/
│   │   └── SKILL.md
│   └── ratlinks-magazine/
│       └── SKILL.md
├── install-raw.sh           # Path A installer
└── README.md
```

## LCS-specific dependencies

These skills assume:
- `/home/eratner/lcs-portfolio-intel/` (Cloudflare Worker for research.levincap.com) — `earnings-recap-portal` deploys here.
- `trading.levincap.com/morning-note` (already deployed) — `morning-note` targets this.
- OAuth-authenticated `wrangler` for deploys — `unset CLOUDFLARE_API_TOKEN` before `npx wrangler deploy`.
- `NODE_EXTRA_CA_CERTS=/etc/ssl/certs/ca-certificates.crt` on WSL2.
- `pypdf` for transcript extraction (`pip install --user pypdf`).

Colleagues without access to the Worker source can still read the skills and adapt the patterns, but a clean end-to-end run requires the infra above.

## License

Internal — LCS team only. Not for public redistribution.
