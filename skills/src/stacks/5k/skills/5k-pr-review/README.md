# 5k-pr-review

See a pull request from 5,000 feet before you read its lines. The agent reads the pull request, runs its migrations and dead-code tools at the base and the head, and writes one self-contained page: a section rail, a pannable canvas, and windows that open on what you click. The page shows what the pull request created and changed, how the pieces relate, and how it was verified. It describes; it doesn't hunt for bugs, which [5k-code-review](../5k-code-review/) does.

| Section | What it shows |
| --- | --- |
| Overview | What users can now do, grouped by the system's own things |
| Blast radius | How much attention the change needs, from what getting it wrong would cost, with the factors behind the verdict and where to spend your time |
| Skeptic | Whether the approach could be cleaner and simpler: a few insight cards, each the problem and then the recommendation, with the approach today drawn beside the simpler one |
| Database | Each table created or changed, from real schema dumps at the base and the head |
| Backend | New and changed types, views, rules, store interfaces, and API operations |
| Frontend | New and changed components, bottom-up, with live previews in each state |
| Architecture | Interactive map of bounded contexts, internal layers, data flows, and state machines, plus architectural decisions with before and after diagrams |
| Principles | How the change fits a set of design principles, with red flags and fixes |
| Verification | What was checked, what was fixed along the way, and what wasn't verified |
| Dead code | What the change left unused, apart from what was already unused |

The skeptic follows the [Elephant-Goldfish Model](https://egm.dev): the author knows the whole history and stops seeing the assumptions it rests on, so fresh reviewers who know only the pull request's description and its code ask the questions the author can't. Each states the problem, sketches the simplest approach it would take before reading the diff, and only then compares. One runs on each model family, Gemini 4 Carbon through the Antigravity CLI (`agy`), GPT-6.3 Astra through Codex and Fable 5.2 through Claude Code, each in its own read-only session, and the agent merges what they found into cards, noting which reviewers agree and which parts of the approach hold up. Any of the three CLIs that isn't installed or fails is left out, the others go on, and the page says which didn't run and why.

Published on claude.ai, the page also has a chat. Ask about the pull request, or switch to **Change the page** and ask for something the page doesn't show, such as a security posture analysis: the agent watching the page builds it from the code and adds it as a section. **Make permanent** on that section gives you a prompt to paste to your coding agent, which makes it a built-in section of this skill.

The same works with any agent, off claude.ai: `render.py serve SNAPSHOT.json` hosts the page locally and queues its requests in a file, and the agent takes each one by running `scan.py wait`. Where no agent can be reached, Change the page copies the request as a prompt instead.

## Install with Trail Guide

From a project that does not already have a `fabrica` source:

```sh
trailguide project init --non-interactive
trailguide project add source fabrica \
  --repository https://github.com/fabricahq/public-library.git \
  --skills skills/5k-pr-review \
  --non-interactive
trailguide project sync
```

This selects only this skill from the latest library release. If your project already has a `fabrica` source, add `skills/5k-pr-review` to that source's `skills.include` list and run `trailguide project update`.

## Use it

Invoke `/5k-pr-review` in Claude Code or `$5k-pr-review` in Codex, naming the pull request. The agent writes a JSON snapshot and renders it with the bundled script, which you can also run yourself:

```sh
python3 PATH_TO_SKILL/scripts/render.py SNAPSHOT.json OUT.html
```

[examples/invoice-installments.json](examples/invoice-installments.json) is a made-up pull request that uses every field.

## Settings

The skill reads optional settings from `5k-pr-review/settings.yaml` in the organization's `<owner>/.fabrica` repository and from the repository's own `.fabrica/5k-pr-review/settings.yaml`; each key the repository sets replaces the organization's. Settings name the product's personas, the project's component catalog, which the page uses for previews, and, under `skeptic.reviewers`, who the skeptic runs in place of its three reviewers.

## Look and feel

The page shares the 5k skills' shell, the fonts, palette, top bar, ⋯ menu, Settings modal, and About dialog, from the 5k stack's shared [5k-shell.css](../../shared/5k-shell/5k-shell.css). It embeds Inter and JetBrains Mono under the SIL Open Font License 1.1.
