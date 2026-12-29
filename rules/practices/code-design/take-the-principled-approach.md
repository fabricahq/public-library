---
title: "Take the principled approach, not the shortcut"
whenToRead: "Before planning, writing, fixing, refactoring, or reviewing any code change, especially when a quicker way would work for now, such as a special case, a workaround, a copied block, a patch over a symptom, or a new way of doing something beside an existing one."
impact: "HIGH"
impactDescription: "A shortcut is read as the way things are done here. Later changes, by people and by agents, copy it and build on it, so its cost grows with every one of them."
tags: "code-design, maintainability, foundations, shortcuts, strategic-programming"
attribution:
  - url: https://web.stanford.edu/~ouster/cgi-bin/book.php
    description: "Informed by strategic and tactical programming, and by staying strategic when modifying existing code, in John Ousterhout's A Philosophy of Software Design, second edition, chapters 3 and 16. The guidance on code that agents copy, and all wording and examples, are original."
---

## Take the principled approach, not the shortcut

### Overview

When a quick way and a principled way would both work, take the principled one: leave the code as it would be if it had been designed for this requirement from the start.

### Implementation

- Before you write, ask where this change would live if the design had always known about it.
  Put it there. If the design has no such place, make one first, then add the change.
- Give little weight to the extra work now, and much to every change that comes after.
  Writing a change is cheap, and cheaper with agents. Reading, changing, and copying it goes on for as long as the code lives.
- Assume the next change will copy yours.
  An agent asked to add something similar finds the nearest example and follows it, so make the example one you would want repeated.
- Make the right way the easy way.
  Where it helps, leave a function to call, a type that refuses the wrong use, a check that fails, or a clear first example, so that the next author does the right thing without being told.
- Finish what you start.
  Move every caller to the new way and remove the old one in the same change, or in a planned series. Two ways to do one thing leave every later reader to guess which is current.
- Fix a fault where it begins, not where it shows.
- When the principled change is much larger than the task, say so and propose it as a change of its own that comes first.
  Don't quietly take the shortcut, and don't bury a redesign in an unrelated change.

Principled does not mean bigger.
It is the simplest design that is right for the requirements you have, without options, layers, or generality that nothing asks for yet.
Often it is less code than the shortcut, because it removes a case instead of adding one.

A shortcut is right when the code really is temporary: an experiment that will be deleted, or a stopgap during an outage.
Let the person responsible choose it, and leave a link to the issue that says when it goes away.

### Rationale

Each shortcut looks harmless, because its cost falls on later changes and never on its own.
Those costs add up: special cases must be remembered, two patterns must be kept in step, and each new author learns the wrong lesson from what is there.

Agents make this stronger in both directions.
They write a great deal of code, quickly, and take their direction from the code they find.
A sound foundation is then extended soundly by default, and a poor one spreads just as fast.

### Examples

#### Application: One customer needs something different

Exports must use semicolons for customers in some countries.

**Incorrect (counterexample):**

```ts
const separator = customer.id === "cus_481" ? ";" : ",";
```

It works today.
The next customer who asks gets a second condition here, and then a third in the import, because this line shows how it's done.

**Correct:**

```ts
const separator = separatorFor(customer.locale);
```

The rule depends on the reason, the locale, and the export and the import ask the same function.
The next customer needs no change at all.

#### Application: A second way beside the first

Every form saves through `useSave`, which reports failures and prevents double submission.
A new form needs to save two records at once, which `useSave` can't do.

**Incorrect (counterexample):**

The new form calls the API directly and handles its own errors, so that `useSave` doesn't have to change.
The next author finds two patterns and picks whichever file they opened first.

**Correct:**

`useSave` accepts the operation to run, the new form passes one that saves both records, and existing forms stay as they are.
There is still one way to save, and it now covers this case.

#### Application: Principled, not speculative

**Correct:**

A service sends one kind of email.
A plain `sendReceipt` function, in the module that owns receipts, is the principled design.
A message framework with pluggable channels isn't: nothing asks for it, and each reader would have to learn it.

### Validation

Read the finished change as if you hadn't seen the task, and ask:

- Would you be glad to see the next ten changes follow this example?
- If the requirement had existed from the start, would the code look like this? If not, what is different, and why?
- Is there now more than one way to do the same thing?

To report a violation, name the principled alternative, show that it was available for the requirements at hand, and name a likely later change that the shortcut makes harder.
A preference for another style isn't one, and neither is a small change that fits the existing design.
