---
tagline: Catch what one reviewer misses, with ten focused reviewers and one verified list.
summary: Review a change with ten focused reviewers and one ranked list.
cover: media/report.png
gallery:
  - file: media/trust.png
    alt: An agent reviewing its own change says everything looks good, and misses a bug that charges an empty cart.
    caption: You can't trust an agent to review its own work.
  - file: media/adversarial.png
    alt: A fresh reviewer with no stake in the change finds the empty-cart bug and the input that triggers it.
    caption: Have a fresh agent review it, skeptically.
  - file: media/overloaded.png
    alt: One reviewer surrounded by eight concerns, half of them faded as skimmed.
    caption: But one reviewer has too much to check.
  - file: media/panel.png
    alt: "Eight expert reviewers: acceptance criteria, correctness, security, rules, docs, supportability, performance, and architecture."
    caption: So split the review across a panel of experts.
  - file: media/customize.png
    alt: A reviewer's settings file with its model and effort, and reviewers added and removed.
    caption: Make every expert yours.
  - file: media/synthesis.png
    alt: 31 findings checked against the code become 22, then 8 ranked findings after duplicates merge.
    caption: One more agent checks every finding before you see it.
  - file: media/findings.png
    alt: A finding with its severity, file and line, evidence, and fix. Reviewers run read-only.
    caption: Findings, not fixes.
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

Ten experts each review the change for one thing, in depth, in their own read-only Claude Code, Codex, or Antigravity session: acceptance criteria, correctness, security, rules, docs, supportability, performance, architecture, conventions, and a skeptic that questions the approach itself on Gemini, GPT, and Claude at once. Give any expert its own prompt, model, and effort, add experts of your own, or remove the ones you don't need, for one repository or your whole organization.

## How it works

1. Each expert reports findings, with the evidence, the impact, and how likely real use is to hit it.
2. A live local page shows each expert's progress while they work.
3. A synthesis agent reads the code behind every finding, drops the false positives, merges duplicates, and ranks what's left.

## What you get

Findings, not fixes. The skill changes no code: each finding names its file and line, shows the evidence, and explains how to fix it, so you decide what to fix, or hand the list to an agent.
