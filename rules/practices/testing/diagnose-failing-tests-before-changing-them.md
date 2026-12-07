---
title: "Find out why a test fails before changing it"
whenToRead: "Before changing a test, its expected values, or the code under test after a test fails, such as after a refactor, a dependency or configuration change, or a new feature that breaks existing tests, and when reading the results of a test run."
impact: "MEDIUM-HIGH"
impactDescription: "Re-pinning a failing test to whatever the code now does records bugs as the expected result, and changing code on a guess about the cause wastes effort and breaks neighboring tests."
tags: "testing, debugging, regressions"
attribution:
  - url: https://github.com/dzhng/skills/tree/c363ed386ec75756d6cbd0a3d0d9e8d4427f3a5a/skills/implement/write-tests
    description: "Adapted from the triage, design contract, control variable, and probe guidance in David Zhang's write-tests skill (MIT, notice retained in NOTICE.md): restated as a rule with examples and validation."
---

## Find out why a test fails before changing it

### Overview

When a test fails, establish why before you edit the test or the code.
Make the expected result come from the contract, never from whatever the code currently produces.

### Implementation

- Trust the runner's exit code, not its output: a run that prints nothing can still have failed.
- Read every failing test before fixing any of them; several failures often share one cause.
- Work through the likely causes in this order:
  1. **The test pinned old semantics** that the change removed on purpose, such as an accident of the old implementation.
     Rewrite it to the contract's real claim.
  2. **The test lost control of a variable**, such as a new mechanism, shared state, or configuration leaking into it.
     Pin or isolate that variable.
  3. **A margin was too narrow** for a noisy outcome.
     Widen it, and say so in a comment.
  4. **The code is wrong.**
     Find the mechanism and fix it.
- Don't guess the cause, such as which path ran or where a failure came from, and act on the guess.
  Write a short probe that reads public state and prints it, and let the result decide.
  Delete the probe when the question is answered, or turn it into a real test if the behavior deserves one.
- Write the expected value from the contract, such as a specification, documentation, or the issue.
  Don't measure the new output and paste it in; change an expected value only when the contract itself changed, and when there is no contract, ask its owner.
- After changing a constant or threshold to fix one test, rerun the tests around it.
  If two adjustments in a row each break a different test, stop adjusting and find the mechanism.

### Rationale

A failing test is evidence about either the code or the test, and the fix depends on which.
Re-pinning the expected value to the current output makes the test pass by encoding whatever the code now does, including the bug that made it fail.
Guessing at causes is often wrong, while a probe that reads the real state settles the question in one run.

Background: [Testing philosophy](../../assets/testing-philosophy.md).

### Examples

#### Application: A failing expected value after a change

A change to the tax calculation makes a test that expected a total of 108.00 report 107.99.

**Incorrect (counterexample):**

Change the expected value to 107.99 so the test passes.
If the rounding change was the bug, the test now certifies it.

**Correct:**

Check the contract: the specification says to round each line before summing.
Probe the per-line amounts, find that the change now rounds only the sum, and fix the code so the test passes against 108.00.
If the specification had changed to round the sum, updating the expected value would be correct.

#### Application: Several tests fail at once

**Incorrect (counterexample):**

Fix the first failing test, rerun, fix the next, and so on, changing a different piece of code each time.

**Correct:**

Read all the failures first, notice that each one reads a fixture that a new default now changes, and fix that one cause.

### Validation

For each changed expected value in a change, find the contract that supports the new value.
An expected value changed to match new output, with no contract change behind it, is a violation.

Updating a test because the contract changed on purpose is not a violation.
