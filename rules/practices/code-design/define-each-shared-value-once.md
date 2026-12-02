---
title: "Define each shared value once"
whenToRead: "Before writing, copying, or reviewing a literal that other code must match, such as a style, token, constant, enum's values, schema, or repeated user-facing text, or when fixing a bug where two such copies drifted apart."
impact: "HIGH"
impactDescription: "Copies of a shared value drift: one is edited and the others are not, so places that must agree silently stop agreeing."
tags: "code-design, single-source-of-truth, constants, tokens, schemas, consistency"
---

## Define each shared value once

### Overview

Give every value that several places must agree on one home, named for what it means, and import it everywhere it's used.
A search for its literal finds one file.

### Implementation

- **Search before you write a literal.** If the value exists, import it; if it exists as several copies, consolidate them first.
- **Cross a boundary with generation or a test.** When a copy must live where it can't import the home, such as a SQL CHECK listing a Go enum's values, generate it from the home, or add a test that fails when the two differ.
- **Share only values that must agree.** A page size of 20 and a retry limit of 20 stay separate: if changing one shouldn't change the other, they are two values.

### Examples

**Incorrect (counterexample):**

```tsx
<input className="rounded-lg border bg-surface-raised text-primary" />
<textarea className="rounded-lg border bg-surface-raised text-secondary" />
```

A token rename updated one copy and not the other, so the two fields now draw text in different colors.

**Correct:**

```tsx
// field-styles.ts
export const fieldStyles = { editable: "rounded-lg border bg-surface-raised text-primary" } as const;

<input className={fieldStyles.editable} />
<textarea className={fieldStyles.editable} />
```

### Validation

Search for the literal of each shared value the change adds or touches.
If it appears in more than one hand-written file and the copies must agree, move it to one home; if a copy can't import the home, confirm it's generated or tied to it by a test.
