---
title: "Compare two designs before you choose one"
whenToRead: "Before planning or reviewing a design that others will build on or that is costly to change later, such as a public interface, a data model, a module boundary, a protocol, a storage or concurrency strategy, or a new dependency."
impact: "MEDIUM-HIGH"
impactDescription: "The first design that comes to mind is often accepted without its weaknesses being seen, and they surface once other code depends on it."
tags: "code-design, planning, alternatives, decisions"
attribution:
  - url: https://web.stanford.edu/~ouster/cgi-bin/book.php
    description: "Informed by chapter 11, Design it Twice, in John Ousterhout's A Philosophy of Software Design, second edition. Wording and examples are original."
---

## Compare two designs before you choose one

### Overview

Before you build something that is costly to change, sketch at least two designs that differ in kind, compare them, and write down why you chose one.

### Implementation

- Make the second design really different: another owner for the data, another place for the work, or another shape for the interface.
  The same design with other names isn't a second one.
- Include the simplest thing that could work, even when you expect to reject it.
  Include what the codebase or the platform already offers.
- Sketch only what tells them apart, usually the interface and how one typical call goes.
  Minutes are often enough.
- Compare them from the caller's side first: which is simpler to use, which handles the common case in one step, and which needs fewer special cases.
  Then compare what each makes hard to change, and what happens when something fails.
- Look for a third design that takes the best of both.
- Record the choice where decisions are kept, such as a decision record or the pull request: what else was considered, in a sentence each, and what decided it.

Skip this for a change that is easy to undo, or that follows a pattern the codebase has already settled.

### Rationale

A single design can only be judged against nothing, so its weaknesses look like facts of the problem.
Next to an alternative, they turn out to be choices.
The comparison costs little before there is code, and a great deal once other code relies on the result.

A recorded alternative also saves the next person from proposing it again, or tells them that the reason against it no longer holds.

### Examples

#### Application: Showing progress of a long import

**Incorrect (counterexample):**

The plan says that the page opens a socket and the server pushes progress.
It lists the steps to build that, and no other way.
A reviewer can't tell whether polling was rejected or never came up.

**Correct:**

> **Considered**
>
> - **Push over a socket.** Immediate, but needs a connection registry and a way to resume after a lost connection.
> - **Ask again every second (chosen).** The page already has a request that returns the import, and a lost connection mends itself. It costs one small request a second while an import runs, which is rare.
>
> We would choose the socket if progress had to appear within a fraction of a second.

#### Application: A choice that needs no comparison

**Correct:**

A new settings page follows the layout, loading, and saving of the other settings pages.
The design was settled when the first was built, so there is nothing to compare.

### Validation

In a plan or a review, find where the alternatives are written down.
Check that at least one differs in kind, that the comparison is about this problem, and that the reason for the choice would let someone tell when it stops being true.

A missing record isn't a violation when the change is easy to undo or follows a settled pattern.
