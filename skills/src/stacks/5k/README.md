# 5k

Work with your agents at 5,000 feet: close enough to see what's happening and judge it, high enough that you don't have to direct every step.

Each 5k skill takes one stage of shipping a change. The agent does the work, then hands back something you can check in a few minutes, with the decisions and evidence behind it, so you stay in charge without watching every step.

## How a change moves through the stack

1. **Settle the design.** [5k-grill-me](skills/5k-grill-me/) asks you about the open decisions one at a time, on a page you can see the whole design on. Your answers become the plan.
   Then [5k-to-spec](https://github.com/mattpocock/skills/blob/fe3b143d813e0d9f0b22531e4e4c5f239745d643/skills/engineering/to-spec/SKILL.md) turns the conversation into a spec on your issue tracker, and [5k-to-issues](https://github.com/mattpocock/skills/blob/fe3b143d813e0d9f0b22531e4e4c5f239745d643/skills/engineering/to-tickets/SKILL.md) breaks it into tickets that each say what blocks them. Both are Matt Pocock's `to-spec` and `to-tickets`, which the library installs unchanged under these names; run them yourself as `/5k-to-spec` and `/5k-to-issues`.
2. **Build it.** [5k-build](skills/5k-build/) builds one planned slice while you're away. It proves the result on the running app and hands back a summary with every decision it made.
3. **Review it.** [5k-pr-review](skills/5k-pr-review/) shows a pull request's shape on one page, so you see the big picture first. [5k-code-review](skills/5k-code-review/) has a panel of reviewers check the change and hands back one ranked list of what to fix.

More stages join the stack as the library publishes them.

## Before you build

`5k-build` proves its work with your project's own verification skill, which shows it how to run and check your app. If your project doesn't have one yet, install [create-verification-skill](../../skills/create-verification-skill/) and ask your agent to make one.
