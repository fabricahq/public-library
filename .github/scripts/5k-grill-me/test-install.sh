#!/usr/bin/env bash
set -euo pipefail

consumer=$(mktemp -d)
trap 'rm -rf "$consumer"' EXIT
cd "$consumer"
git init --quiet
trailguide project init --non-interactive
trailguide project add source fabrica --non-interactive \
  --repository "${SOURCE_REPOSITORY:?}" --ref "${SOURCE_REVISION:?}" \
  --skills skills/5k-grill-me
trailguide project sync

cd .agents/skills/5k-grill-me
# The notices ship only because a file SKILL.md reaches links them; the README never ships.
# The 5k shell, with its font licenses, comes from the 5k stack's shared folder.
test -f 5k-shell/shell.css
test -f 5k-shell/Inter-OFL.txt
test -f 5k-shell/JetBrainsMono-OFL.txt
test -f references/icon-attribution.md
test -f references/Matt-Pocock-MIT-LICENSE.txt
test ! -e README.md
python3 scripts/grill_ui.py render --snapshot examples/question-help.json \
  --output "$consumer/canvas.html"
grep -qF 'Understanding a design decision' "$consumer/canvas.html"
# The installed skill embeds the shared shell and its fonts in the page it renders.
grep -qF 'font-family: "Inter"' "$consumer/canvas.html"
! grep -qF '/* 5k-shell */' "$consumer/canvas.html"
