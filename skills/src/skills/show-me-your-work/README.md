# Show me your work

Keep a decision trail you can review after long-running or unattended work. The agent writes one TSV row per decision: what it chose, why, a pointer to the evidence, such as a commit or a screenshot, and the result. Before it reports back, it audits the log and has a second agent review it: Codex reviews Claude's work, or the reverse.

The log stays local by default. Commit it when a reviewer needs the trail to trust the result.

This is the library's adaptation of [pstack's](https://github.com/cursor/plugins/tree/main/pstack) `show-me-your-work`. pstack's version reads Cursor's transcript folder and takes its review model settings from poteto-mode; this one works in any agent harness. [5k-build](../../stacks/5k/skills/5k-build/) uses it for its decision log.
