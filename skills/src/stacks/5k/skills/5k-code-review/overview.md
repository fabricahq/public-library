---
tagline: Catch what one reviewer misses, with eight focused reviewers and one verified list.
summary: Review a change with eight focused reviewers and one ranked list.
cover: media/report.png
gallery:
  - file: media/adversarial.png
    alt: A friendly review that approves what it expects, beside an adversarial review that traces real inputs and reports only what it can show.
    caption: Review the change as if you're trying to break it.
  - file: media/panel.png
    alt: "Eight expert cards: acceptance criteria, correctness, security, rules, docs, supportability, performance, and architecture."
    caption: A panel of experts, each looking for one kind of problem.
  - file: media/experts.png
    alt: A table of the eight experts and what each one checks.
    caption: What each expert checks.
  - file: media/customize.png
    alt: "Four cards: give each expert its own prompt, its own model and effort, add or remove experts, and share settings across a repository or organization."
    caption: Customize every expert, and add or remove them.
  - file: media/synthesis.png
    alt: Three steps. Experts report findings, a synthesis agent verifies each against the code, and duplicates merge into one ranked list.
    caption: Every expert reports findings. A synthesis agent checks them all.
  - file: media/findings.png
    alt: "Three cards: each finding says where, why, and how to fix it."
    caption: It changes nothing. It tells you exactly what to fix, and why.
  - file: media/report.png
    alt: The review report, with findings ranked by severity, each with its file, line, and the reviewers that raised it.
    caption: One verified, ranked list of findings.
  - file: media/reviewer.png
    alt: The correctness reviewer's findings on the report page, with the evidence for each.
    caption: Each expert checks one thing in depth.
---

Run an adversarial review of a branch or pull request with a panel of expert reviewers, and get back one verified, ranked list of what to fix.

## Why it exists

A reviewer, human or agent, tends to agree with the change in front of it. An adversarial review assumes the change is wrong somewhere and goes looking for where. One generalist also reads for everything at once and misses what falls between concerns, so the panel splits the work among specialists.

## The panel

Eight experts each review the change for one thing, in depth, in their own read-only Claude Code or Codex session: acceptance criteria, correctness, security, rules, docs, supportability, performance, and architecture. Give any expert its own prompt, model, and effort, add experts of your own, or remove the ones you don't need, for one repository or your whole organization.

## How it works

1. Each expert reports findings, with the evidence, the impact, and how likely real use is to hit it.
2. A live local page shows each expert's progress while they work.
3. A synthesis agent reads the code behind every finding, drops the false positives, merges duplicates, and ranks what's left.

## What you get

Findings, not fixes. The skill changes no code: each finding names its file and line, shows the evidence, and explains how to fix it, so you decide what to fix, or hand the list to an agent.
