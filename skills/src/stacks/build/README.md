# Build

Hand an agent one planned slice of work and come back to a result you can check. The `build` skill follows the Build stage of [the Fabrica book](https://fabricahq.com/book): the agent settles a done condition, compares the interface choices the plan left open, works in small verified units, proves the result on the running app, and writes a summary with a decision log for you to review.

| Skill | What it does |
| --- | --- |
| [build](skills/build/) | Builds one planned slice of work while you're away, deciding reversible calls itself and stopping only before actions no one can undo. Recommended. |
| [show-me-your-work](skills/show-me-your-work/) | Keeps the decision log `build` hands back: one row per decision, with its reason and evidence, reviewed by a second agent before the summary. Installs with `build`. |

`build` also calls seven principles from [pstack](https://github.com/cursor/plugins/tree/main/pstack), Lauren Tan's skill collection, such as `principle-prove-it-works` and `principle-never-block-on-the-human`. The library pins them to a pstack commit it has reviewed, and they install only with `build`.

`show-me-your-work` adapts pstack's decision log so it works in any agent harness and has a Codex agent review Claude's work, or the reverse.

When the project has a verification skill, `build` uses it to prove each journey on the running app; the [verification stack](../verification/) creates one.
