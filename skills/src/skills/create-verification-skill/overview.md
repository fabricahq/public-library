---
tagline: Let your agent do more on its own by verifying its own work.
summary: Let agents prove their changes on the running app.
gallery:
  - file: media/slide-1.png
    alt: Bars comparing how long each step takes. The agent writes the change and CI runs the tests quickly; proving it works, by hand every time, takes far longer.
    caption: Agents write code in minutes. Checking it is now the slow part.
  - file: media/slide-2.png
    alt: Cards describing what the generated verify skill holds, written for your app and stack.
    caption: A verify skill written for your app, in your stack.
  - file: media/slide-3.png
    alt: Steps from reading the repository to proving one feature end to end before handing the skill over.
    caption: It proves one feature end to end before it hands the skill over.
  - file: media/forked-from.png
    alt: Two cards. One names the original skill, pstack's create-verification-skill, and the commit it was forked from; the other says why this library forked it.
    caption: Where it was forked from, and why.
---

Generate a verify skill for your project, so any agent can launch your real app, drive a feature the way a user would, and hand back evidence that it works.

## Why it exists

Coding agents finish a change long before anyone can confirm it works. Tests check exact output, but they never open the app a user sees, so every change still waits for someone to try it by hand. An agent that can drive the app itself can prove its own work, and you review the proof instead of repeating it.

## What you get

A `verify-<app>` skill that lives in your repository and works in any language, framework, or platform: the commands to launch your app, check that it's ready, drive it, and tear it down, a map of the features a user touches, and a recipe for proving each one. Any agent that reads it can drive your app the same way.

## How it works

1. It reads the repository to learn how the app starts, what a user touches, and what can drive it: a browser, a terminal, an API, or a device.
2. It writes the skill and its feature map, and a harness when your app needs one.
3. It proves one feature end to end with the new skill before it hands it over, so you know the skill works on day one.

Keep the skill accurate as your app changes with [maintain-verification-skill](../maintain-verification-skill/).
