---
tagline: Keep your agents' proof honest by checking the verify skill against the app it describes.
summary: Keep a verify skill and its feature map in step with your app.
gallery:
  - file: media/slide-1.png
    alt: A table of features in a feature map beside what the app does today, with renamed, new, and removed features marked as drift.
    caption: Your app moves on. Your feature map doesn't.
  - file: media/slide-2.png
    alt: Three steps. Agents read the source behind each feature in parallel, one live session drives every feature, and confusing output counts as a finding.
    caption: It drives every feature the way a user would, then fixes what it proved.
  - file: media/slide-3.png
    alt: Two cards. One pull request of proven documentation and harness fixes, and product regressions reported separately.
    caption: One pull request of proven fixes, and regressions kept separate.
  - file: media/forked-from.png
    alt: Two cards. One names the original skill, pstack's maintain-verification-skill, and the commit it was forked from; the other says why this library forked it.
    caption: Where it was forked from, and why.
---

Audit your project's verify skill on a schedule, so its feature map, recipes, and harness still match the app your agents prove their work on.

## Why it exists

Every release renames a button, adds a flow, or drops a flag. A verify skill that still describes last quarter's app proves the wrong things, or nothing, and nobody notices until an agent reports a green check on a feature that changed.

## How it works

1. Agents read the source behind every feature in the map, in parallel, and note where the skill and the code disagree.
2. One live session drives every feature in the map the way a user would.
3. It reads the output like a user: confusing output is a finding, even when the end state is right.

## What you get

At most one pull request of corrections it proved on the running app, to the skill's documentation, harness, and feature map. Product regressions it finds are reported separately, not hidden in the fix.
