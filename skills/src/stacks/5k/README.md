# 5k

Work with your agents at 5,000 feet: close enough to see what's happening and judge it, high enough that you don't have to direct every step.

Each 5k skill takes one stage of shipping a change. The agent does the work, then hands back something you can check in a few minutes, with the decisions and evidence behind it, so you stay in charge without watching every step.

## How a change moves through the stack

1. **Settle the design.** [5k-grill-me](skills/5k-grill-me/) asks you about the open decisions one at a time, on a page you can see the whole design on. Your answers become the plan.
   Then [5k-to-spec](skills/5k-to-spec/) turns the conversation into a spec on your issue tracker, and [5k-to-issues](skills/5k-to-issues/) breaks it into tickets that each say what blocks them. Run them yourself as `/5k-to-spec` and `/5k-to-issues`. The first time, they point you to [5k-setup](skills/5k-setup/), which records where your issues live and checks the tools the rest of the stack needs.
2. **Build it.** [5k-build](skills/5k-build/) builds one planned slice while you're away. It proves the result on the running app and hands back a summary with every decision it made.
3. **Review it.** [5k-pr-review](https://github.com/fabricahq/5k) shows what a pull request does, in an app on your Mac, so you see the big picture first. It requires a Mac with Apple silicon. [5k-code-review](skills/5k-code-review/) has a panel of reviewers check the change and hands back one ranked list of what to fix.
4. **Look back.** [5k-retro](skills/5k-retro/) reads the sessions where you worked with agents since the last retro and finds the stage that slowed the work most, which of your corrections should have been unnecessary, and the fix that makes each repeated mistake impossible.

More stages join the stack as the library publishes them.

## Before you build

`5k-build` proves its work with your project's own verification skill, which shows it how to run and check your app. If your project doesn't have one yet, `/5k-setup` offers to make one with [create-verification-skill](../../skills/create-verification-skill/), or install that skill and ask your agent to make one.
