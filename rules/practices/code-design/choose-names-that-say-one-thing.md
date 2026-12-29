---
title: "Choose names that say one thing precisely"
whenToRead: "Before writing, renaming, or reviewing the names of functions, types, variables, fields, files, settings, or concepts, including names that appear in an interface, a database, or a user's screen."
impact: "MEDIUM"
impactDescription: "A vague or shared name lets readers form a wrong picture of the code without noticing, and they write bugs that follow from it."
tags: "code-design, naming, readability, consistency"
attribution:
  - url: https://web.stanford.edu/~ouster/cgi-bin/book.php
    description: "Informed by precise and consistent names, and by the vague name and hard to pick name red flags, in John Ousterhout's A Philosophy of Software Design, second edition, chapter 14. Wording and examples are original."
---

## Choose names that say one thing precisely

### Overview

Give each concept one name that says what it is, and use that name for it everywhere and for nothing else.

### Implementation

- Imagine someone who sees only the name, without its declaration or its comment.
  Choose the words that let them guess right about what it holds or does.
- Say what kind of thing it is where a reader could mistake it: `blockIndex` or `blockId` rather than `block`, `timeoutMs` rather than `timeout`.
- Say what makes it different from its neighbors: `draftInvoice` and `sentInvoice` rather than `invoice` and `invoice2`.
- Name a function for its result or its effect, and let the name admit every effect a caller would care about.
  `getUser` must not create one.
- Name a condition for what is true when it holds, such as `isExpired` or `hasUnsavedChanges`, not `flag` or `status`.
- Avoid words that fit anything, such as `data`, `info`, `manager`, `process`, and `handle`, unless what surrounds them makes the meaning exact.
- Use the word the product and its people use, and use it in the code, the database, and the interface alike.
- When no short name fits, look at the design before you settle for a poor name.
  A thing that is hard to name often does two jobs, or has no clear one.

A short name is fine where its whole life is in view, such as `i` in a loop of three lines.

### Rationale

Readers don't look up most names; they take them at their word.
When the word is loose, each reader fills the gap with a guess, and nothing in the code says that the guess was wrong.
When one word means two things, a value of one kind ends up where the other was expected, and both look right on the page.

### Examples

#### Application: One word for two things

A file system stores both a position within a file and a position on the disk, and calls each of them `block`.

**Incorrect (counterexample):**

```ts
function read(file: File, block: number): Buffer {
  return disk.read(block);
}
```

The caller passed a position within the file.
The code reads that position on the disk, and returns another file's contents.

**Correct:**

```ts
function read(file: File, fileBlock: number): Buffer {
  const diskBlock = file.locate(fileBlock);
  return disk.read(diskBlock);
}
```

The two names can't be confused, and passing `fileBlock` to the disk would look wrong at a glance.

#### Application: A name that hides an effect

**Incorrect (counterexample):**

`checkSubscription(user)` returns whether the subscription is active, and renews it when it has lapsed.
A report calls it for every user, and renews them all.

**Correct:**

`isSubscriptionActive(user)` answers the question and changes nothing.
`renewSubscription(user)` renews it.

### Validation

For each new name, cover its declaration and say what you would expect from the name alone.
Then compare that with what the code does.

Search for the concept under other names, and for the name with other meanings.

To report a violation, state the wrong conclusion that a careful reader could draw from the name.
A name you would merely have chosen differently isn't one.
