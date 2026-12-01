# 5k

Work with your agents at 5,000 feet: close enough to see what's happening and judge it, high enough that you don't have to direct every step. Each 5k skill takes one stage of shipping a change and hands back a result you can check quickly, with the decisions and evidence behind it.

| Skill | What it does |
| --- | --- |
| [5k-build](skills/5k-build/) | Forked from pstack's `poteto-mode`. Builds one planned slice of work while you're away: settles a done condition, works in small verified units, proves the result on the running app, and hands back a summary with a decision log. Recommended. |
| [5k-grill-me](skills/5k-grill-me/) | Explores design decisions with you on a local canvas, one question at a time, and publishes the follow-up questions your answers reveal. Recommended. |
| [5k-code-review](skills/5k-code-review/) | Reviews a branch or pull request with a panel of eight focused reviewer sessions, then hands back one verified, ranked list of findings, with a live local page of their progress. |
| [5k-pr-review](skills/5k-pr-review/) | Shows a pull request's big picture on one page, its schema changes, entities, architecture decisions, verification, and dead code, so a reviewer sees its shape before its lines. |

Today the stack covers grilling a design, building it, and reviewing the result. Skills for the other stages join it as the library publishes them.

## One shared look

`5k-grill-me`, `5k-code-review`, and `5k-pr-review` each show a page, and the pages share one shell: the Inter and JetBrains Mono fonts, the palette, the top bar, the ⋯ menu, the Settings modal, and the About dialog. The stack keeps it once, in [shared/5k-shell/](shared/5k-shell/): `5k-shell.css`, with the fonts embedded, and the fonts' licenses. Each skill's `SKILL.md` links those files, so `trailguide library build` copies them into every built skill beside its `SKILL.md`, and each installed skill still stands alone. Each skill's script puts `5k-shell.css` where its page writes `/* 5k-shell */`. Change the shell in the shared folder, run `trailguide library build`, and every page picks it up.

## Skills the stack uses

The 5k skills call these standalone skills, which you can also install and use on their own:

- [show-me-your-work](../../skills/show-me-your-work/) keeps the decision log `5k-build` hands back, reviewed by a second agent before the summary. It installs with `5k-build`.
- [create-verification-skill](../../skills/create-verification-skill/) generates the project-local skill `5k-build` uses to prove its work on the running app, and [maintain-verification-skill](../../skills/maintain-verification-skill/) keeps it accurate.

`5k-build` also calls seven principles from [pstack](https://github.com/cursor/plugins/tree/main/pstack), Lauren Tan's skill collection, such as `principle-prove-it-works` and `principle-never-block-on-the-human`. The library pins them to a pstack commit it has reviewed, and they install only with `5k-build`.
