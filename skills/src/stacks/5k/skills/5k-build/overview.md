---
tagline: Hand off a planned slice of work and come back to a result you can check.
summary: Build a planned slice while you're away, and prove it works.
gallery:
  - file: media/slide-1.png
    alt: A comparison of agents that stop to ask or hand back untried code with 5k-build, which decides reversible calls itself and proves its work.
    caption: Hand off a planned slice of work. Come back to a result you can check.
  - file: media/slide-2.png
    alt: Three cards. A done condition it can run, small verified steps, and proof on the running app.
    caption: Small verified steps, logged decisions, proof on the running app.
  - file: media/slide-3.png
    alt: A summary table listing what was built, the evidence for each part, and the decisions to review.
    caption: What it built, the evidence, and every decision the plan didn't settle.
  - file: media/forked-from.png
    alt: Two cards. One names the original skill, pstack's poteto-mode, and the commit it was forked from; the other says why this library forked it.
    caption: Where it was forked from, and why.
---

Hand your agent one planned slice of work and step away: it settles a done condition, makes the reversible calls itself, and proves the result on your running app.

## Why it exists

Agents can build for hours, but most stop to ask about calls they could have made, or hand back code nobody has tried. 5k-build keeps going on anything you could undo after seeing it, and doesn't call the work done until it has proof.

## How it works

1. It settles a done condition it can run, such as the new tests passing and the flow working in the app.
2. It works in small verified units, and logs each decision the plan didn't settle with [show-me-your-work](../../../../skills/show-me-your-work/).
3. It proves the result on the running app with your project's verify skill.

## What you get back

A summary of what it built, the evidence for each part, and the decisions for you to review, already checked by a second agent.
