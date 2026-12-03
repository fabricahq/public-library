---
title: "Define each shared value once"
whenToRead: "When reviewing a change that adds or edits literal values other code may need to match, such as class lists, design tokens, constants, enum values, or repeated user-facing text."
impact: "HIGH"
impactDescription: "Copies of a shared value drift: one is edited and the others are not, so places that must agree silently stop agreeing."
tags: "code-design, single-source-of-truth, constants, tokens, review"
---

## Define each shared value once

### Overview

A value that several places must agree on has one home, and each place imports it.
Apply this rule when reviewing a change, by searching for the literals the change adds.

### Implementation

- For each literal the change adds or edits, search the codebase for it. If the project has a finder for repeated literals, run it.
- A match is a finding only when the copies must agree: ask whether changing one should change the others. A page size of 20 and a retry limit of 20 are two values.
- Fix a finding by moving the value to the module that owns its meaning, naming it for that meaning, and importing it where the copies were.

### Examples

**Incorrect (counterexample):**

```tsx
<input className="rounded-lg border bg-surface-raised text-primary" />
<textarea className="rounded-lg border bg-surface-raised text-secondary" />
```

The text area copied the input's classes. A later token rename updated one copy, so the fields now draw text in different colors.

**Correct:**

```tsx
// field-styles.ts
export const fieldStyles = { editable: "rounded-lg border bg-surface-raised text-primary" } as const;

<input className={fieldStyles.editable} />
<textarea className={fieldStyles.editable} />
```

### Validation

Before reporting a finding, name the places that must agree and the edit that would make them disagree.
