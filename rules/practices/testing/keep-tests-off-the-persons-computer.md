---
title: "Run tests without disturbing the person's computer"
whenToRead: "Before planning, writing, changing, or reviewing tests or test harnesses that open windows, launch apps, read or write user configuration or files, use audio, start processes or servers, or otherwise touch the machine the suite runs on."
impact: "MEDIUM"
impactDescription: "A suite that takes focus, changes the person's settings, or leaves processes running gets run less, and can damage the person's own data."
tags: "testing, isolation, desktop, cleanup"
attribution:
  - url: https://github.com/dzhng/skills/tree/c363ed386ec75756d6cbd0a3d0d9e8d4427f3a5a/skills/implement/write-tests
    description: "Adapted from the guidance on tests that run on someone's live machine in David Zhang's write-tests skill (MIT, notice retained in NOTICE.md): restated as a rule, generalized beyond macOS, with examples and validation."
---

## Run tests without disturbing the person's computer

### Overview

Write tests so the suite can run on a person's computer while they keep working.
A test takes no focus, writes nothing where the person keeps their own state, and leaves nothing running.

### Implementation

- **Take no focus.** Don't activate or raise windows, move the pointer, send clicks or keystrokes to the session, or play sound.
  Build the window or view, drive its model or handler, and assert on what it renders.
  Where an image is the evidence, capture the window's own rendering offscreen rather than the screen.
- **Write to scratch locations.** Point every test at a temporary home directory, preferences domain, config directory, database, and install location.
  Production code can read an override that tests set, and must behave normally without it.
- **Batch anything that has to be visible.** When a check needs a real app launch, make all of its observations in one launch, and say in the test or its report that it is visible.
- **Clean up, including on failure.** Stop every process, server, and window the test started, and remove its temporary files, in teardown that runs when the test fails.

Agents running tests count as people here: a suite that grabs the screen interrupts whoever is at the computer while the agent works.

### Rationale

A suite that steals focus or changes someone's settings is a suite people stop running, and tests that aren't run don't catch anything.
Writing to the person's real configuration or data can also destroy it, which no test result is worth.
Leftover processes hold ports and files and make the next run fail for reasons unrelated to the code.

Background: [Testing philosophy](../../assets/testing-philosophy.md).

### Examples

#### Application: A test of a settings window

**Incorrect (counterexample):**

The test launches the app, brings the settings window to the front, clicks the "Dark mode" checkbox with simulated input, and reads the user's real preferences file to confirm the change.
It takes the person's screen for several seconds and leaves their theme changed.

**Correct:**

The test builds the settings view offscreen with a scratch preferences store, calls the checkbox's handler, and asserts that the scratch store records dark mode and that the rendered view shows it checked.

### Validation

Run the suite while using the computer, and check that nothing takes focus, moves the pointer, or plays sound.
Afterward, check that the person's configuration and data are unchanged and that no process the suite started is still running, including after a failing run.

A clearly labeled, separately run suite that needs a real launch is not a violation when it batches its observations into as few launches as it can.
