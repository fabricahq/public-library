---
tagline: Hand off a planned slice of work and come back to a result you can check.
summary: Build a planned slice while you're away, and prove it works.
gallery:
  - file: media/handoff.png
    alt: An agent says it finished, with three unanswered questions about what it decided and proved.
    caption: Hand off a build, and you come back to a mystery.
  - file: media/build.png
    alt: "Four steps: settle what done means, small verified steps, prove it on the app, and log every decision."
    caption: Hand off a planned slice, and come back to proof.
  - file: media/result.png
    alt: A summary of what was built, what was proved, what was decided, and a question for you.
    caption: What it built, the proof, and every call the plan didn't settle.
  - file: media/forked-from.png
    alt: "The fork slide: the original skill's source, repository, path, and commit, and why the original couldn't be used."
    caption: This skill is a fork, and why.
---

Hand your agent one planned slice of work and step away: it settles a done condition, makes the reversible calls itself, and proves the result on your running app.

## Why it exists

Agents can build for hours, but most stop to ask about calls they could have made, or hand back code nobody has tried. 5k-build keeps going on anything you could undo after seeing it, and doesn't call the work done until it has proof.

## How it works

1. It states the slice's goals and key constraints, and checks them with you before it writes code.
2. It settles a done condition it can run, such as the new tests passing and the flow working in the app.
3. It works in small verified units, and logs each decision the plan didn't settle with [show-me-your-work](../../../../skills/show-me-your-work/).
4. It proves the result on the running app with your project's verify skill.

## What you get back

A summary that leads with any change to the goals you confirmed, then what it built, the evidence for each part, and the decisions for you to review, already checked by a second agent.
