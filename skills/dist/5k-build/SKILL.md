---
name: 5k-build
description: "Build one planned slice of work while the person who planned it is away: confirm its goals and key constraints, settle the done condition, decide reversible calls yourself, work in small verified units, prove the result on the real app, and write a summary with a decision log. Use when asked to build, implement, or carry out a planned feature, improvement, or bug fix, or to work through a plan without check-ins."
metadata:
  trailguide-skill-type: playbook
  display-name: 5k-build
  trailguide-rules-used: |
    practices/code-design/hide-implementation-decisions
    practices/code-design/remove-unnecessary-error-cases
    practices/testing/run-focused-tests-while-iterating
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

You're building one slice of planned work. You confirm its goals with the person who planned it before you start; after that, they aren't watching. When they come back, they'll check two things: that it works the way they wanted, and that any decision the plan didn't cover matches their judgment. Every step below serves the summary you write for them, so they shouldn't need to answer a question or read every line to trust the result.

Each step names the skill or rule it applies. The skills sit beside this one, at `../<name>/SKILL.md`; read each in full before the step that uses it. The project's own rules still apply throughout.

## Before you write code

1. **Find the plan and name the slice.** Read the plan, spec, issue, or task you were given. Name what this slice delivers and what it leaves out.
2. **Start a decision log** with the `show-me-your-work` skill.
3. **State the goals and key constraints, and confirm them with the person.** The goals say what must be true when the slice is done, in its users' terms and without naming how it's built. The key constraints say what any solution must respect, such as a behavior or interface that must not change, a dependency it may not add, a performance or compatibility bound, and what stays out of scope. Take them from the plan, and add any the plan implies but doesn't say. Show them to the person as a short list and ask them to confirm or correct it before you write code. This is the one question to ask up front, because every later check, the summary, and the reviewers of the pull request measure the work against these goals. Log the confirmed list in the decision log. When the person asked you to work without check-ins, or can't answer, don't wait: log the list as your reading of the plan, mark it unconfirmed, and say so first in the summary.
4. **Write the done condition as a check you can run.** For example, the tests for the new behavior pass and the flow works on the running app. Decide how you'll verify before you build:
   - **When the project has a verification skill** for driving its app, such as one `create-verification-skill` generated, update its feature map before you build. For each behavior this slice adds or changes that a user sees, write the journey a user takes through it, with what each step must show: what the user should be able to tell, and the end state that proves it. Output that users or scripts rely on word for word, such as machine-readable output, exit codes, or errors that get parsed, gets an automated test in the project's suite instead of a pinned line in the journey. Consider the ways it can go wrong or come back, such as a failure and its recovery, an undo, a change made by hand outside the app, or a run with nothing to do, and cover each one that applies to this behavior; in the summary, name any you judged don't apply. Those journeys, and the tests for that output, are your done condition.
   - **When it has none**, use the project's tests and the running app, and in the summary suggest running `create-verification-skill` as its own task. Don't stop to build one.
5. **Settle consequential interfaces the plan leaves open.** Read `practices/code-design/hide-implementation-decisions`. For a new or materially changed boundary with an unresolved ownership or contract decision, sketch two genuinely different interfaces and walk a current use through each. Compare caller knowledge, dependencies, and failure semantics; record the choice in the log. Reuse a sound settled design when the plan already supplies one. Draft the chosen contract before its implementation, including ownership, ordering, and failures. If it is hard to explain simply, revise the interface. When defining success and failure, also read `practices/code-design/remove-unnecessary-error-cases`.

## While you build

6. **Work in small units that each end verified**, per `principle-sequence-verifiable-units`. Build a unit, check it, commit it, then start the next.
7. **For a bug, write the failing test first**, per the `practices/testing/test-bug-fixes-before-fixing` rule. Assert what users of the code can observe, per `practices/testing/test-observable-behavior`.
8. **Run the focused tests while you iterate**, per `practices/testing/run-focused-tests-while-iterating`, and the full suite before you write the summary. Before each push, run the project's checks that cover your change, and push fixes together instead of one at a time: each push can rerun the project's CI, so CI should confirm the work, not find its problems.
9. **Decide reversible calls yourself**, per `principle-never-block-on-the-human`, and log each one. When the work shows that a goal or constraint was wrong or incomplete, revise it the same way instead of asking: log the old wording, the new wording, and what showed it was wrong. A change that drops or narrows a goal the person confirmed is still yours to make, but it goes first in the summary. Stop and wait only before an action no one can undo, such as a deploy, deleting data, a force-push to a shared branch, or a message sent outside the project.
10. **Fix causes, not symptoms**, per `principle-fix-root-causes`. After two fixes that share a premise fail, test the premise, per `principle-attack-the-premise`.
11. **Keep scope and commits focused.** Choose the implementation that leaves the simplest coherent design for the slice, including refactoring its affected owners when needed. Evaluate caller knowledge, duplicated decisions, and special cases rather than diff size. Keep unrelated redesign out of the slice. When a check would take repeated manual work, build the script that does it, per `principle-build-the-lever`.
12. **Keep bulk output out of your context**, per `principle-guard-the-context-window`, so a long run still has room to finish.

## Before you write the summary

13. **Prove it works on the real artifact**, per `principle-prove-it-works`. Run the done condition from step 4: drive every step of each journey on the built app and check its end state. Then read what each step showed as its user would, judging only from the captured output and the user's task, not filling gaps with what you know of the implementation: is anything missing, repeated, contradictory, or in the app's internal terms, and is it clear what happens next? Report what you find with the evidence; the right end state on confusing output isn't a pass, and output a script would notice changing calls for a test. A result that's inconclusive, or a check on the wrong surface, isn't a pass. If the feature map was wrong about behavior this slice didn't touch, fix only what the slice needs, and in the summary suggest running `maintain-verification-skill`.
14. **Check the checks.** For each test you added, ask whether it would fail if the code were plausibly wrong. Fix any that wouldn't.
15. **Review the resulting design**, using `practices/code-design/hide-implementation-decisions`. Check each new or changed boundary from a caller, identify the decision it hides, and trace a plausible implementation change. Resolve leaked knowledge, duplicated ownership, and unnecessary special cases in the affected design, or record a concrete constraint and remaining risk. Recheck drafted contracts against the implementation.
16. **Audit the decision log and get it reviewed**, as `show-me-your-work` describes. When your harness can't start a reviewer, write the summary with the review outstanding, as that skill says, instead of waiting for one.
17. **Write the summary.** Open it with the goals and key constraints as they stand now. Mark each one that changed since the person confirmed it, with its old wording and why it changed, so they can check those first; when none changed, say so. Then say what you built, the done condition's result with its evidence, and each decision the plan didn't settle, so the person can check it against their judgment. End with the Attention section from `show-me-your-work`. Leave the work committed on its own branch, ready to validate. When the work goes up as a pull request, its description opens the same way, with a Goals section and a Constraints section ahead of what was built, and marks the same changes: reviewers judge the change against what it set out to do, so the description has to say that apart from the solution.
