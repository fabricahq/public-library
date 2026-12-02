---
tagline: Let your agent do more on its own by verifying its own work.
summary: Let agents prove their changes on the running app.
gallery:
  - file: media/slow.png
    alt: A short bar for the agent writing a change beside a long bar for you running and checking it.
    caption: Agents write code in minutes. Checking it is the slow part.
  - file: media/skill.png
    alt: "The generated verify-shop skill folder: SKILL.md, a control-shop CLI, and a features folder."
    caption: Give your agent its own way to use your app.
  - file: media/drive.png
    alt: A terminal in which the agent signs in, adds an item to the cart, and reads what the page shows.
    caption: It drives your app one step at a time.
  - file: media/prove.png
    alt: "Four steps: launch, doctor, drive one feature, and keep the evidence."
    caption: It proves the skill works before it hands it over.
  - file: media/forked-from.png
    alt: "The fork slide: the original skill's source, repository, path, and commit, and why the original couldn't be used."
    caption: This skill is a fork, and why.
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
