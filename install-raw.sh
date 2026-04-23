#!/usr/bin/env bash
# Path A: raw-skill install. Works regardless of Claude Code version.
# Copies each skill directory in ./skills/ into ~/.claude/skills/.
# Existing skill dirs with the same name are overwritten.

set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILLS_SRC="$REPO_DIR/skills"
SKILLS_DST="$HOME/.claude/skills"

if [ ! -d "$SKILLS_SRC" ]; then
  echo "ERROR: $SKILLS_SRC does not exist. Run this from the cloned repo root." >&2
  exit 1
fi

mkdir -p "$SKILLS_DST"

for skill_dir in "$SKILLS_SRC"/*/; do
  name="$(basename "$skill_dir")"
  echo "Installing $name -> $SKILLS_DST/$name"
  rm -rf "$SKILLS_DST/$name"
  cp -r "$skill_dir" "$SKILLS_DST/"
done

echo ""
echo "Done. Restart Claude Code to pick up the new skills."
echo "Then try: /earnings-recap-portal, /morning-note, /ratlinks-magazine"
