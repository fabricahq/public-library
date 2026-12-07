---
name: 5k-build
description: "Build one planned slice of work while the person who planned it is away: settle the done condition, decide reversible calls yourself, work in small verified units, prove the result on the real app, and write a summary with a decision log. Use when asked to build, implement, or carry out a planned feature, improvement, or bug fix, or to work through a plan without check-ins."
metadata:
  trailguide-skill-type: playbook
  display-name: 5k-build
  trailguide-rules-used: |
    practices/code-design/guard-only-against-real-risks
    practices/code-design/hide-implementation-decisions
    practices/code-design/make-lifecycles-explicit
    practices/code-design/remove-unnecessary-error-cases
    practices/testing/choose-tests-by-risk
    practices/testing/diagnose-failing-tests-before-changing-them
    practices/testing/run-focused-tests-while-iterating
    practices/testing/test-at-the-lowest-layer
    practices/testing/test-bug-fixes-before-fixing
    practices/testing/test-observable-behavior
  trailguide-skills-used: |
    pstack:skills/principle-attack-the-premise
    pstack:skills/principle-build-the-lever
    pstack:skills/principle-fix-root-causes
    pstack:skills/principle-guard-the-context-window
    pstack:skills/principle-never-block-on-the-human
    pstack:skills/principle-prove-it-works
    pstack:skills/principle-sequence-verifiable-units
    skills/show-me-your-work
  trailguide-forked-from: "https://github.com/cursor/plugins.git//pstack/skills/poteto-mode@699e1e7488c53c05ca13409f40da83cd37682091"
  trailguide-stack: "5k"
---

# 5k-build

You're building one slice of planned work, and the person who planned it isn't watching. When they come back, they'll check two things: that it works the way they wanted, and that any decision the plan didn't cover matches their judgment. Every step below serves the summary you write for them, so they shouldn't need to answer a question or read every line to trust the result.

Each step names the skill or rule it applies. The skills sit beside this one, at `../<name>/SKILL.md`; read each in full before the step that uses it. The project's own rules still apply throughout.

## Before you write code

1. **Find the plan and name the slice.** Read the plan, spec, issue, or task you were given. Name what this slice delivers and what it leaves out.
2. **Write the done condition as a check you can run.** For example, the tests for the new behavior pass and the flow works on the running app. Decide how you'll verify before you build:
   - **When the project has a verification skill** for driving its app, such as one `create-verification-skill` generated, update its feature map before you build. For each behavior this slice adds or changes that a user sees, write the journey a user takes through it, with what each step must show: what the user should be able to tell, and the end state that proves it. Output that users or scripts rely on word for word, such as machine-readable output, exit codes, or errors that get parsed, gets an automated test in the project's suite instead of a pinned line in the journey. Consider the ways it can go wrong or come back, such as a failure and its recovery, an undo, a change made by hand outside the app, or a run with nothing to do, and cover each one that applies to this behavior; in the summary, name any you judged don't apply. Those journeys, and the tests for that output, are your done condition.
   - **When it has none**, use the project's tests and the running app, and in the summary suggest running `create-verification-skill` as its own task. Don't stop to build one.
3. **Start a decision log** with the `show-me-your-work` skill.
4. **Settle consequential interfaces the plan leaves open.** Read `practices/code-design/hide-implementation-decisions`. For a new or materially changed boundary with an unresolved ownership or contract decision, sketch two genuinely different interfaces and walk a current use through each. Compare caller knowledge, dependencies, and failure semantics; record the choice in the log. Reuse a sound settled design when the plan already supplies one. Draft the chosen contract before its implementation, including ownership, ordering, and failures. If it is hard to explain simply, revise the interface. When defining success and failure, also read `practices/code-design/remove-unnecessary-error-cases`, and add guards, fallbacks, and migrations only as `practices/code-design/guard-only-against-real-risks` allows. When the slice adds something that moves through stages, such as a job, upload, or session, read `practices/code-design/make-lifecycles-explicit`: name its stages, give it one owner, and give every stage that isn't final a way out.

## While you build

5. **Work in small units that each end verified**, per `principle-sequence-verifiable-units`. Build a unit, check it, commit it, then start the next.
6. **Choose and write tests by the project's testing rules.** Test what is likely or costly to break, per `practices/testing/choose-tests-by-risk`, at the lowest layer that proves it, per `practices/testing/test-at-the-lowest-layer`. For a bug, write the failing test first, per `practices/testing/test-bug-fixes-before-fixing`. Assert what users of the code can observe, per `practices/testing/test-observable-behavior`.
7. **Run the focused tests while you iterate**, per `practices/testing/run-focused-tests-while-iterating`, and the full suite before you write the summary. When a test fails, find out why before you change it or the code, per `practices/testing/diagnose-failing-tests-before-changing-them`. Before each push, run the project's checks that cover your change, and push fixes together instead of one at a time: each push can rerun the project's CI, so CI should confirm the work, not find its problems.
8. **Decide reversible calls yourself**, per `principle-never-block-on-the-human`, and log each one. Stop and wait only before an action no one can undo, such as a deploy, deleting data, a force-push to a shared branch, or a message sent outside the project.
9. **Fix causes, not symptoms**, per `principle-fix-root-causes`. After two fixes that share a premise fail, test the premise, per `principle-attack-the-premise`. When a bug shows up only on the running app, the test harness skipped something production sets: fix the harness too, so the tests can catch it next time.
10. **Keep scope and commits focused.** Choose the implementation that leaves the simplest coherent design for the slice, including refactoring its affected owners when needed. Evaluate caller knowledge, duplicated decisions, and special cases rather than diff size. Keep unrelated redesign out of the slice. When a check would take repeated manual work, build the script that does it, per `principle-build-the-lever`.
11. **Keep bulk output out of your context**, per `principle-guard-the-context-window`, so a long run still has room to finish.

## Before you write the summary

12. **Prove it works on the real artifact**, per `principle-prove-it-works`. Run the done condition from step 2: drive every step of each journey on the built app and check its end state. Then read what each step showed as its user would, judging only from the captured output and the user's task, not filling gaps with what you know of the implementation: is anything missing, repeated, contradictory, or in the app's internal terms, and is it clear what happens next? Report what you find with the evidence; the right end state on confusing output isn't a pass, and output a script would notice changing calls for a test. A result that's inconclusive, or a check on the wrong surface, isn't a pass. If the feature map was wrong about behavior this slice didn't touch, fix only what the slice needs, and in the summary suggest running `maintain-verification-skill`.
13. **Check the checks.** For each test you added, ask whether it would fail if the code were plausibly wrong, and fix any that wouldn't. Look for these signs that a test proves less than it claims:
    - **Circular evidence:** the expected value comes from the code under test, or a fixture copies production data the test then compares against.
    - **The harness does the job:** a fake supplies the behavior, ordering, or acknowledgement production must produce, or the test reads a store the real path never writes.
    - **The wrong cause goes red:** a failure case hits a different check than the one it names, or a table row never reaches its claim.
    - **A declaration posing as behavior:** the test checks an import, flag, or call shape while the user's path could still be broken.
    - **Code kept alive by tests:** a function or hook that only tests call. Delete it with its test, after checking that production doesn't use it.

    For each regression test, break the code the way the bug would, confirm the test fails for that reason, and restore it. Confirm the break took effect: if the failing run's numbers match the passing run's, you tested the unbroken code.
14. **Review the resulting design**, using `practices/code-design/hide-implementation-decisions`. Check each new or changed boundary from a caller, identify the decision it hides, and trace a plausible implementation change. Resolve leaked knowledge, duplicated ownership, and unnecessary special cases in the affected design, or record a concrete constraint and remaining risk. Recheck drafted contracts against the implementation. Then read the diff for protective code that `practices/code-design/guard-only-against-real-risks` wouldn't allow, and for a lifecycle whose stage is spread across flags, effects, or callbacks, or has a stage with no way out, per `practices/code-design/make-lifecycles-explicit`. Fix what's inside the slice and log each fix. Don't wait for approval of a larger restructure: list it in the summary as a follow-up.
15. **Audit the decision log and get it reviewed**, as `show-me-your-work` describes. When your harness can't start a reviewer, write the summary with the review outstanding, as that skill says, instead of waiting for one.
16. **Write the summary.** Say what you built, the done condition's result with its evidence, and each decision the plan didn't settle, so the person can check it against their judgment. End with the Attention section from `show-me-your-work`. Leave the work committed on its own branch, ready to validate.
