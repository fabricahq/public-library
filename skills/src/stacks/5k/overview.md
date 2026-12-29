---
tagline: Work with your agents at 5,000 feet, from first idea to lessons learned.
summary: Grill a design, plan it, build it while you're away, review it from above, and learn from it.
gallery:
  - file: media/problem.png
    alt: Bars for lines agents write each week, growing past a flat line for the lines you can review.
    caption: Agents write more than you can read line by line.
  - file: media/stack.png
    alt: "The eight 5k skills by stage: plan with 5k-grill-me, 5k-to-spec, and 5k-to-issues; build with 5k-build; review with 5k-pr-review and 5k-code-review; look back with 5k-retro; and 5k-setup run once per repository first."
    caption: "Work at 5,000 feet, from first idea to lessons learned."
  - file: media/flow.png
    alt: Six cards in a row, each naming what one 5k skill hands the next, with an arrow from 5k-retro back to 5k-grill-me.
    caption: Each skill hands the next one something you can check.
---

Hand your agents whole stages of shipping a change, and check each result at a glance: settle the design, plan it, build it while you're away, review it from above, and turn what went wrong into lasting fixes.

## Why it exists

Directing an agent step by step keeps you at ground level, and letting it run unchecked leaves you guessing. At 5,000 feet you're close enough to judge what's happening and high enough that you don't direct every step. Each 5k skill takes one stage and hands back a result you can check quickly, with the decisions and evidence behind it.

## The skills

Run `/5k-setup` once per repository first. It records where your issues live and your label names, where your glossary and decision records go, checks the tools the other skills need, and offers to make the verification skill `5k-build` proves its work with.

Then each change moves through the skills in order, and each hands the next something you can check:

1. **5k-grill-me** settles the design with you, one question at a time, on a local canvas, and hands on the decisions and a `GLOSSARY.md` of the project's terms.
2. **5k-to-spec** turns that conversation into a spec on your tracker. Run it yourself as `/5k-to-spec`.
3. **5k-to-issues** splits the spec into tickets that each name the tickets that block them. Run it yourself as `/5k-to-issues`.
4. **5k-build** builds one ticket while you're away, proves it works on the running app, and hands back a pull request with a log of every decision it made.
5. **5k-pr-review** shows what the pull request does, how data moves through it, and the decisions behind it, before its lines, and **5k-code-review** has nine focused reviewers check the change and hands back one verified, ranked list.
6. **5k-retro** reads your agent sessions since the last retro, finds the stage that slowed the work most and the corrections that should have been unnecessary, and proposes rules, checks, skills, and verification updates so the next change starts better.

`5k-to-spec`, `5k-to-issues`, and `5k-setup` fork Matt Pocock's `to-spec`, `to-tickets`, and `setup-matt-pocock-skills`. The pages the skills show share one look, so moving from one stage to the next feels like one tool.
