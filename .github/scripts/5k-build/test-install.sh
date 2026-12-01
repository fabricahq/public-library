#!/usr/bin/env bash
set -euo pipefail

consumer=$(mktemp -d)
trap 'rm -rf "$consumer"' EXIT
cd "$consumer"
git init --quiet
trailguide project init --non-interactive
trailguide project add source fabrica --non-interactive \
  --repository "${SOURCE_REPOSITORY:?}" --ref "${SOURCE_REVISION:?}" \
  --skills skills/5k-build --skills pstack:skills/correct
trailguide project sync

# pstack's skills come from the pstack folder of cursor/plugins, through the source's path.
# 5k-build brings the principles and the skill it uses; correct is chosen by its ID.
cd .agents/skills
need() {
  [[ -f $1 ]] || { echo "::error::Missing installed skill file $1. Installed skills: $(ls -m)"; exit 1; }
}
need 5k-build/SKILL.md
need show-me-your-work/SKILL.md
need correct/SKILL.md
for principle in attack-the-premise build-the-lever fix-root-causes guard-the-context-window \
  never-block-on-the-human prove-it-works sequence-verifiable-units; do
  need "principle-$principle/SKILL.md"
done
