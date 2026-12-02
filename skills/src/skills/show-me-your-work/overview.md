---
tagline: Trust work you didn't watch, with a log of every decision and its evidence.
summary: Review an agent's unattended work through a log of its decisions.
gallery:
  - file: media/slide-1.png
    alt: A decision log table with one row per decision, giving what was decided, why, the evidence, and the result.
    caption: Every call the agent made, with why and the proof.
  - file: media/slide-2.png
    alt: Steps in which the agent writes a row for each decision as it works, and a second agent reviews the log before the report.
    caption: Before it reports back, another agent reviews the log.
  - file: media/forked-from.png
    alt: Two cards. One names the original skill, pstack's show-me-your-work, and the commit it was forked from; the other says why this library forked it.
    caption: Where it was forked from, and why.
---

Have your agent keep a decision log while it works, so you can review long or unattended work in minutes instead of reading its transcript.

## Why it exists

Long or unattended work hides its decisions in a transcript nobody reads. When you come back, you can see what changed, but not the calls the agent made along the way, or what it checked before it made them.

## What you get

A TSV log with one row per decision: what was decided, why, the evidence, and the result. It stays local by default; commit it when a reviewer needs the trail to trust the result.

## How it works

The agent writes a row as it makes each decision, not at the end. Before it reports back, a second agent reviews the log for gaps and unsupported claims, so the trail you read has already been checked.
