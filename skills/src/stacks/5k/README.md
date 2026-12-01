# 5k

Work with your agents at 5,000 feet: close enough to see what's happening and judge it, high enough that you don't have to direct every step. Each 5k skill takes one stage of shipping a change and hands back a result you can check quickly, with the decisions and evidence behind it.

| Skill | What it does |
| --- | --- |
| [5k-build](skills/5k-build/) | Forked from pstack's `poteto-mode`. Builds one planned slice of work while you're away: settles a done condition, works in small verified units, proves the result on the running app, and hands back a summary with a decision log. Recommended. |
| [5k-grill-me](skills/5k-grill-me/) | Explores design decisions with you on a local canvas, one question at a time, and publishes the follow-up questions your answers reveal. Recommended. |

Today the stack covers grilling a design and building it. Skills for the other stages join it as the library publishes them.

## Skills the stack uses

The 5k skills call these standalone skills, which you can also install and use on their own:

- [show-me-your-work](../../skills/show-me-your-work/) keeps the decision log `5k-build` hands back, reviewed by a second agent before the summary. It installs with `5k-build`.
- [create-verification-skill](../../skills/create-verification-skill/) generates the project-local skill `5k-build` uses to prove its work on the running app, and [maintain-verification-skill](../../skills/maintain-verification-skill/) keeps it accurate.

`5k-build` also calls seven principles from [pstack](https://github.com/cursor/plugins/tree/main/pstack), Lauren Tan's skill collection, such as `principle-prove-it-works` and `principle-never-block-on-the-human`. The library pins them to a pstack commit it has reviewed, and they install only with `5k-build`.
