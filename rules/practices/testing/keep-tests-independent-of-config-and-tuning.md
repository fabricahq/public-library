---
title: "Keep tests independent of configuration and tuning values"
whenToRead: "Before planning, writing, changing, or reviewing tests of code that reads configuration, feature flags, defaults, or tuning data such as prices, limits, ranges, rates, or timings, or when a test fails after a configuration change that didn't change logic."
impact: "MEDIUM"
impactDescription: "Tests keyed to live configuration or today's tuning values fail on legitimate edits that change no logic, which teaches people to skip or re-pin them."
tags: "testing, configuration, fixtures, test-doubles"
attribution:
  - url: https://github.com/dzhng/skills/tree/c363ed386ec75756d6cbd0a3d0d9e8d4427f3a5a/skills/implement/write-tests
    description: "Adapted from the seams guidance in David Zhang's write-tests skill (MIT, notice retained in NOTICE.md): restated as a rule with examples and validation."
---

## Keep tests independent of configuration and tuning values

### Overview

Give the code under test the configuration and tuning values the test needs, rather than reading the project's live values or copying today's numbers into assertions.
A test should break only when logic changes, not when someone edits a flag, default, or tuned number.

### Implementation

- Pass fixed configuration to the code under test as input, or replace the configuration lookup with a fake that returns values the test defines.
- For a boundary test, such as in range or out, allowed or over the limit, define the bound in the test's own fixture and probe either side of it.
  Do not read the shipped limit, and do not hard-code today's value in the assertion.
- For any other test, choose inputs far from every bound, so retuning doesn't move the test across one.
- Do not make an assertion conditional on configuration, such as skipping it when a flag is off.
  A skipped assertion hides the coupling and stops covering the path; set the flag the test needs instead.

A test of the configuration itself, such as a check that a shipped config file parses or that two environments agree on a value, reads the real values by design.

### Rationale

Configuration and tuning data change for product reasons, often and on purpose.
A test that depends on their current values fails on those edits even when every rule in the code still holds, and the usual response, re-pinning the number or adding a skip, removes the coverage the test was for.
A test that sets its own values keeps proving the logic through every retune.

Background: [Testing philosophy](../../assets/testing-philosophy.md).

### Examples

#### Application: A limit read from shipped configuration

A plan allows a number of projects set in `plans.yaml`, currently 5.

**Incorrect (counterexample):**

A test creates 5 projects, expects the sixth to be rejected, and asserts the message `Free plans allow 5 projects`.
Raising the limit to 10 breaks the test, though the limit check still works.

**Correct:**

The test supplies a plan whose limit is 2, creates 2 projects, and asserts that the third is rejected with the plan's limit in the error.

#### Application: An assertion that depends on a flag

**Incorrect (counterexample):**

```ts
it.skipIf(!flags.newCheckout)('should apply the discount at checkout', ...);
```

When the flag is off in the shipped defaults, the test silently stops running.

**Correct:**

The test sets `newCheckout` on for itself and asserts the discount; a second test sets it off if the old path still needs coverage.

### Validation

For each test, ask whether changing a configuration value or tuned number, with no logic change, would make it fail.
If it would, the test reads live configuration or pins a value it should define itself.

A test whose purpose is the configuration itself is not a violation.
