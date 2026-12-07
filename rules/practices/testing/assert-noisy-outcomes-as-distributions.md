---
title: "Assert noisy outcomes over many runs"
whenToRead: "Before planning, writing, changing, or reviewing tests of behavior whose result varies between runs, such as randomized algorithms, simulations, load balancing, sampling, model outputs, or timing-dependent comparisons."
impact: "MEDIUM"
impactDescription: "A single-sample assertion on a noisy outcome certifies whatever one lucky run did, so it can pass while a systematic bias persists or fail when nothing is wrong."
tags: "testing, randomness, statistics, flakiness"
attribution:
  - url: https://github.com/dzhng/skills/tree/c363ed386ec75756d6cbd0a3d0d9e8d4427f3a5a/skills/implement/write-tests
    description: "Adapted from the deterministic and stochastic claims guidance in David Zhang's write-tests skill (MIT, notice retained in NOTICE.md): restated as a rule with examples and validation."
---

## Assert noisy outcomes over many runs

### Overview

Assert a claim that holds on every run with an exact check, and a claim about a noisy outcome as a band over a set of runs or seeds.
Never pin a noisy outcome to one sample.

### Implementation

- Separate the invariants, which hold on every run, from the tendencies, which hold on average, such as "A usually beats B" or "requests spread evenly".
- Check each invariant exactly, on a seeded run.
- Check a tendency over a fixed set of seeds or runs, and assert a band, such as "A wins at least 70 of 100 seeded games" or "no worker gets more than 30% of requests".
  Choose the band from the contract, not from what the current code happens to produce.
- Keep the seeds fixed, so the suite gives the same answer every time, and so a failure can be reproduced.
- Change one variable per comparison: give both arms the same seeds, counts, and configuration, and turn off mechanisms that aren't the subject.
- When a margin must stay narrow, say so in a comment next to the assertion, so a later failure is read as a possibly noisy margin before it is read as a bug.

### Rationale

A noisy outcome from one run is a sample, not a measurement.
Pinning it records whatever that sample did: the test can keep passing while a real bias shifts the average, and it can fail on a harmless change that reshuffles the random stream.
A band over many fixed seeds measures the tendency itself and stays reproducible.

Background: [Testing philosophy](../../assets/testing-philosophy.md).

### Examples

#### Application: A load balancer

**Incorrect (counterexample):**

A test sends 10 requests with seed 42 and asserts that worker 1 got exactly 4, worker 2 got 3, and worker 3 got 3.
Any change to how the balancer draws random numbers breaks it, and it would pass a balancer that always overloads worker 1 on other seeds.

**Correct:**

The test sends 1,000 requests for each of 20 fixed seeds and asserts that every worker gets between 25% and 42% of requests on every seed.
A separate exact test checks the invariant that every request goes to exactly one live worker.

### Validation

For each assertion on randomized or timing-dependent behavior, check whether it holds on every run.
If it does not, the assertion should cover a set of runs and assert a band.

An exact assertion on a seeded run is not a violation when the claim is an invariant that holds for every seed.
