# 5K

Work with your agents at 5,000 feet: close enough to see what's happening and judge it, high enough that you don't have to direct every step. Each 5K skill takes one stage of shipping a change and hands back a result you can check quickly, with the decisions and evidence behind it.

| Skill | What it does |
| --- | --- |
| [build](skills/build/) | Builds one planned slice of work while you're away: settles a done condition, works in small verified units, proves the result on the running app, and hands back a summary with a decision log. Recommended. |
| [create-verification-skill](skills/create-verification-skill/) | Generates a project-local skill that drives your app the way a user does and records proof, so `build` can prove its work. Recommended. |
| [maintain-verification-skill](skills/maintain-verification-skill/) | Checks that verification skill against the source and the live app, and opens one pull request of proven corrections. Recommended. |
| [show-me-your-work](skills/show-me-your-work/) | Keeps the decision log `build` hands back, reviewed by a second agent before the summary. Installs with `build`. |

Today the stack covers the Build stage. Skills for the other stages, named `5k-` because they're the ones you start, join it as the library publishes them; the skills they call keep their own names, and you can install each one on its own.

`build` also calls seven principles from [pstack](https://github.com/cursor/plugins/tree/main/pstack), Lauren Tan's skill collection, such as `principle-prove-it-works` and `principle-never-block-on-the-human`. The library pins them to a pstack commit it has reviewed, and they install only with `build`. The verification skills and `show-me-your-work` adapt pstack's versions so they work in any agent harness.
