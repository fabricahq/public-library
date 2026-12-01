# Maintain verification skill

Keep your project's verification skill and its feature map honest as the app changes. The agent reads the source for each feature in parallel, then drives every feature in one live session, reading each step's output as its user would, so confusing output is a finding even when the end state is right.

It opens at most one pull request, with only the documentation, harness, and feature-map corrections it proved. It reports product regressions separately instead of papering over them.

Run it from time to time, such as after a release. When the project has no verification skill yet, it suggests [create-verification-skill](../create-verification-skill/) instead.

Adapted from [pstack's](https://github.com/cursor/plugins/tree/main/pstack) `maintain-verification-skill`, which reads only a Cursor-only folder.
