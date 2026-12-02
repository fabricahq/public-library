---
tagline: Catch what one reviewer misses, with eight focused reviewers and one verified list.
summary: Review a change with eight focused reviewers and one ranked list.
gallery:
  - file: media/report.png
    alt: The review report, with findings ranked by severity, each with its file, line, and the reviewers that raised it.
    caption: One verified, ranked list of findings.
  - file: media/reviewer.png
    alt: The correctness reviewer's findings on the report page, with the evidence for each.
    caption: Each reviewer checks one thing in depth.
  - file: media/slide-1.png
    alt: Eight reviewer focuses, acceptance criteria, correctness, security, rules, docs, supportability, performance, and architecture, feeding one synthesis.
    caption: Eight focused reviewers instead of one generalist.
---

Review a branch or pull request with a panel of eight focused reviewers, and get back one verified, ranked list of what to fix.

## Why it exists

One reviewer, human or agent, reads for everything at once and misses what falls between their concerns. A panel of specialists each reads for one thing, in depth.

## How it works

1. Eight read-only Claude Code or Codex sessions each review the change for one focus: acceptance criteria, correctness, security, rules, docs, supportability, performance, or architecture.
2. A live local page shows each reviewer's progress while they work.
3. A synthesis reads the code behind every finding, drops the false positives, merges duplicates, and ranks what's left.

## What you get

A report with one ranked list of verified findings, each with its file, line, evidence, and the reviewers who raised it.
