---
tagline: Trust work you didn't watch, with a log of every decision and its evidence.
summary: Review an agent's unattended work through a log of its decisions.
gallery:
  - file: media/unwatched.png
    alt: An agent's summary that says it's done, above three decisions it made with no reasons.
    caption: You can't review work you didn't watch.
  - file: media/log.png
    alt: A decision log with columns for the decision, why, evidence, and result.
    caption: Have the agent log every decision, with its evidence.
  - file: media/review.png
    alt: Claude did the work and a Codex model reviews the trail, flagging two rows.
    caption: Before it reports back, another model reviews the log.
  - file: media/forked-from.png
    alt: "The fork slide: the original skill's source, repository, path, and commit, and why the original couldn't be used."
    caption: This skill is a fork, and why.
---

Have your agent keep a decision log while it works, so you can review long or unattended work in minutes instead of reading its transcript.

## Why it exists

Long or unattended work hides its decisions in a transcript nobody reads. When you come back, you can see what changed, but not the calls the agent made along the way, or what it checked before it made them.

## What you get

A TSV log with one row per decision: what was decided, why, the evidence, and the result. It stays local by default; commit it when a reviewer needs the trail to trust the result.

## How it works

The agent writes a row as it makes each decision, not at the end. Before it reports back, a second agent reviews the log for gaps and unsupported claims, so the trail you read has already been checked.
