---
title: "Guard only against risks worth their complexity"
whenToRead: "Before planning, writing, changing, or reviewing protective code, such as guards, fallbacks, retries, defensive validation, compatibility shims, or data migrations, or when deciding whether one is needed."
impact: "MEDIUM"
impactDescription: "Protection against cases that never happen, or that cost little when they do, adds code paths every reader must understand and every change must preserve."
tags: "code-design, simplicity, validation, migrations, compatibility"
attribution:
  - url: https://github.com/dzhng/skills/tree/c363ed386ec75756d6cbd0a3d0d9e8d4427f3a5a/skills/review/find-overengineering
    description: "Adapted from David Zhang's find-overengineering skill (MIT, notice retained in NOTICE.md): restated as a rule, with the user-count condition tied to what the project states, and examples and validation added."
---

## Guard only against risks worth their complexity

### Overview

Add protective code only when the case it handles can plausibly happen and costs more when it does than the protection costs to keep.
Keep checks on input the code does not control.

### Implementation

For each proposed guard, fallback, retry, validation, compatibility path, or migration, name the case it handles and judge two things:

- **Can it happen?** Input from users, files, networks, other services, and stored data from older versions can be anything, so keep checks on it.
  A value the same module produced, or one the type system or an earlier check already constrains, cannot be anything; don't check it again.
- **What does it cost when it does?** Data loss, security exposure, and actions that can't be undone warrant protection even when rare.
  A rare case whose failure is visible, harmless, and easy to retry, an edge case of an edge case, usually does not.

When the case is unlikely and cheap, leave the protection out, and let the failure surface through the normal error path rather than a silent fallback.

Skip migrations, backward compatibility, and deprecation paths only when the project states that nothing depends on the old form, such as an AGENTS.md that says the product has no users yet or that stored data can be discarded.
Without that statement, assume someone depends on it.

When reviewing existing code, remove protection that fails both tests, together with the tests and configuration that exist only for it.

### Rationale

Every branch is code that someone must read, test, and preserve through later changes.
Protection for a case that can't happen never pays that cost back, and a fallback that hides a failure makes the real cause harder to find when something else goes wrong.
Checks on uncontrolled input are different: that input can be anything, and those checks are what keep it from reaching code that assumes otherwise.

### Examples

#### Application: Re-checking a value the code produced

**Incorrect (counterexample):**

A function builds a list of IDs from a database query, then passes it to a helper that checks for null entries, duplicate IDs, and non-string values, and logs and skips any it finds.
The query cannot return any of those, so the checks never run, and a reader must work out that they can't.

**Correct:**

The helper trusts its caller's list.
The request handler that receives IDs from a client still validates them, because a client can send anything.

#### Application: A migration for a product with no users

The project's AGENTS.md says the product is pre-launch and its development databases can be reset.

**Incorrect (counterexample):**

A schema change ships with a two-phase migration, a dual-write period, and a backfill script.

**Correct:**

The change edits the schema directly and notes that development databases need a reset.
In a project that doesn't make that statement, the migration is required.

### Validation

For each guard, fallback, or compatibility path in a change, check that the change or its context names the case it handles and that the case can come from outside the code's control or would cost real harm.
Check that any migration or compatibility path the change skips is backed by a statement in the project that nothing depends on the old form.

A check on input from users, files, networks, other services, or stored data is not a violation.
Neither is protection for a rare case that could lose data, expose it, or cause an action that can't be undone.
