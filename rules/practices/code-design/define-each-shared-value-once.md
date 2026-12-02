---
title: "Define each shared value once"
whenToRead: "Before writing or reviewing a literal that other code must match: a style or class list, a design token, a constant, a limit, an enum's values, a key or path pattern, a schema, or user-facing text that appears in more than one place. Read when copying a value from one file to another, adding a sibling component or field that should look or behave like an existing one, or fixing a bug where two places that should agree had drifted apart."
impact: "HIGH"
impactDescription: "A value copied into several places drifts: one copy is edited and the others are not, so things that must agree, such as two form fields' text color or a status list in code and in the database, silently stop agreeing."
tags: "code-design, single-source-of-truth, constants, tokens, schemas, consistency"
---

## Define each shared value once

### Overview

Give every value that several places must agree on one home, and have each place that uses it import it from there.
The evidence is concrete: search the codebase for the value's literal, and it appears in one file.

### Implementation

A shared value is anything two or more places must keep identical for the product to stay correct or consistent.
Examples include a style or class list, a design token, a constant such as a limit or a timeout, the members of an enum, a key or file path pattern, a schema, and a piece of user-facing text shown in several places.

- **Search before you write a literal.**
  Before typing a value that something else must match, search for it.
  If it already exists, import it.
  If it exists as a copy in several places, consolidate those copies into one home first, then use it.
- **Give the value one home, named for what it means.**
  Put it in the module that owns the concept, such as `fieldStyles.editable` in the forms module or `MAX_ATTACHMENT_BYTES` in the uploads module.
  Name it for its meaning, not its contents: `fieldStyles.editable`, not `textPrimaryRaisedBg`.
- **Import it everywhere it is used.**
  Each user refers to the named value.
  A component that should look like its sibling builds from the same named styles, not from a copy of the sibling's class string.
- **Cross a language or system boundary with generation or a contract test.**
  When a value must appear in a place that cannot import it, such as a database CHECK constraint that lists a Go enum's values, generate the second copy from the first.
  If generation is not practical, add a test that reads both and fails when they differ.
  A generated copy, or a copy a test ties to its source, counts as one home.
- **Share values that must agree, not values that happen to match.**
  Two values that are equal today but mean different things, such as a page size of 20 and a retry limit of 20, stay separate.
  Ask whether changing one should change the other. If yes, they are one value; if no, they are two.
- **Keep the value whole.**
  Share the complete value, such as the full set of classes for a field's editable state, rather than a fragment that each caller completes differently.
  A shared fragment still leaves each copy of the remainder free to drift.

### Rationale

A value copied into several places has several owners, and nothing tells the person editing one copy that the others exist.
When one copy changes, through a fix, a redesign, or a bulk token rename, the others keep the old value, and the places that should agree quietly diverge.
The bug usually shows up far from the edit, as an inconsistency a user notices, such as one form field drawing typed text in a dimmer color than the field beside it.

One home turns that silent divergence into a single edit.
It also gives agents and new contributors something to find: an agent searching for how fields are styled finds the named styles and reuses them, instead of copying the nearest component's literal and starting a new copy.

### Examples

These examples use TypeScript, but the practice applies in any language.

#### Application: Form fields that must look the same

A form has a single-line input and a multi-line text area, and both must draw typed text the same way.

**Incorrect (counterexample):**

```tsx
// input-field.tsx
<input className="rounded-lg border bg-surface-raised text-primary placeholder:text-placeholder" />

// textarea-field.tsx
<textarea className="rounded-lg border bg-surface-raised text-secondary placeholder:text-placeholder" />
```

Each field writes its own copy of the styles.
A bulk rename of color tokens changed one copy and not the other, so the text area draws typed text in the secondary color while the input uses the primary one.
Nothing links the two, so no review or test noticed.

**Correct:**

```tsx
// field-styles.ts
export const fieldStyles = {
  editable: "rounded-lg border bg-surface-raised text-primary placeholder:text-placeholder",
  readOnly: "rounded-lg border bg-surface-muted text-primary cursor-not-allowed",
} as const;

// input-field.tsx
<input className={fieldStyles.editable} />

// textarea-field.tsx
<textarea className={fieldStyles.editable} />
```

Both fields import the same named state.
Changing how editable fields look edits one line, and every field follows.
Searching for `text-primary placeholder:text-placeholder` finds one file.

#### Application: A list of values in code and in the database

A workflow event's type is a Go enum, and the database restricts the `type` column to the same values.

**Incorrect (counterexample):**

```go
// events.go
const (
	EventStarted   EventType = "workflow.started"
	EventCompleted EventType = "workflow.completed"
	EventSkipped   EventType = "step.skipped"
)
```

```sql
-- migration
check (type in ('workflow.started', 'workflow.completed'))
```

The constraint was written by hand and missed the new value, so the first `step.skipped` event fails to insert in production.

**Correct:**

Generate the constraint's list from `AllEventTypes()`, or keep the hand-written migration and add a test that reads the constraint from the migrated database and compares it with `AllEventTypes()`.
Either way the enum is the one home, and a mismatch fails before it ships.

#### Application: Values that only look alike

A list shows 20 rows per page, and an HTTP client retries 20 times.

**Incorrect (counterexample):**

```ts
export const TWENTY = 20;
```

Sharing the number ties two unrelated decisions together, so raising the page size would change the retry limit.

**Correct:**

```ts
export const ROWS_PER_PAGE = 20; // lists/pagination.ts
export const MAX_RETRIES = 20; // http/client.ts
```

Each value lives with the concept it belongs to, and changing one leaves the other alone.

### Validation

Pick a value that several places must agree on, such as a style, token, limit, list of values, or piece of copy, and search the codebase for its literal.

- If it appears in more than one hand-written file, ask whether changing one copy should change the others.
  If it should, move it to one home, import it everywhere, and search again until the literal appears once.
- If one copy must live where it cannot import the home, such as SQL, a config file, or another service, confirm that it is generated from the home or that a test fails when the two differ.
- If the matches mean different things, leave them separate, and give each a name that says what it means.

When adding a component, field, or variant that should match an existing one, check that it builds from the same named values rather than a copy of the existing one's literal.
Before reporting a problem, name the places that must agree and the change that would make them disagree.
