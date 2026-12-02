---
tagline: Keep your agents' proof honest by checking the verify skill against the app it describes.
summary: Keep a verify skill and its feature map in step with your app.
gallery:
  - file: media/drift.png
    alt: The app's features today beside a three-month-old feature map with a renamed step and a missing feature.
    caption: Your app moves on. Your feature map doesn't.
  - file: media/audit.png
    alt: "Audit results for four features: one passes, one map fixed, one added, and one regression."
    caption: Drive every feature again, and fix the map from what you see.
  - file: media/result.png
    alt: A pull request of proven fixes to the verify skill beside a separate regression report.
    caption: One pull request of proven fixes, regressions kept apart.
  - file: media/forked-from.png
    alt: "The fork slide: the original skill's source, repository, path, and commit, and why the original couldn't be used."
    caption: This skill is a fork, and why.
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
