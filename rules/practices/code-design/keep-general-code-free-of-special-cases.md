---
title: "Keep general code free of special cases"
whenToRead: "Before planning, writing, changing, or reviewing code that more than one feature uses, such as a shared component, library, queue, helper, or platform module, especially when one feature needs it to behave differently."
impact: "HIGH"
impactDescription: "Shared code that knows about one feature changes whenever that feature does, and can break every other caller each time."
tags: "code-design, modules, reuse, special-cases, coupling"
attribution:
  - url: https://web.stanford.edu/~ouster/cgi-bin/book.php
    description: "Informed by general-purpose modules and the special-general mixture red flag in John Ousterhout's A Philosophy of Software Design, second edition, chapters 6 and 9. Wording and examples are original."
---

## Keep general code free of special cases

### Overview

Keep code that serves several features ignorant of each of them, and put what is particular to one feature in that feature.

### Implementation

- Look for names from one feature inside shared code: a check for a message kind, a customer, a screen, or a provider.
  Each is a decision that belongs to that feature.
- Let the feature pass its decision in, as a value, a function, or a component, in terms any caller could use.
  A queue can accept a time to send. It shouldn't look up whether an invoice is due.
- When a feature needs something the shared code can't do, ask what the general ability is, and add that.
  If you can't describe it without naming the feature, keep the code in the feature.
- Give the shared code an interface that is somewhat general, and an implementation that does only what is needed today.
  Don't add options for callers that don't exist.
- Keep special cases out of the general path by choosing a representation in which they are ordinary, such as an empty selection rather than no selection.

Code that composes features, such as an entry point, a router, or a registry, names them by design.
So does a module that exists for one feature.

### Rationale

A special case in shared code couples every caller to one feature.
Its author must now test behavior they know nothing about, and the feature's author must edit code they don't own.
The first special case also shows the next author where to put the second.

### Examples

#### Application: A queue that knows what it carries

Reminders about unpaid invoices should be dropped once the invoice is paid.

**Incorrect (counterexample):**

```ts
async function deliver(message: Message) {
  if (message.kind === "invoice-reminder" && (await isPaid(message.invoiceId))) return;
  await transport.send(message);
}
```

The queue depends on invoices, and the next kind of message with a condition adds another line.

**Correct:**

```ts
async function deliver(message: Message) {
  if (message.stillNeeded && !(await message.stillNeeded())) return;
  await transport.send(message);
}
```

The invoice code supplies `stillNeeded`.
The queue gains an ability any sender can use, and knows nothing about invoices.
A queue that stores its messages would keep the name of a registered check instead of a function.

#### Application: Generality nobody asked for

**Incorrect (counterexample):**

A date field used by one form accepts a parser, a formatter, a calendar system, and a list of plugins, in case other forms need them.

**Correct:**

The field accepts a date and reports a date.
Its interface would suit another form as it is, and its implementation supports only what this one needs.

### Validation

Search the shared code for the names of the features that use it.
For each one, ask what a second caller, unlike the first, would have to know or avoid.

Then try removing the feature in your mind.
If shared code would keep a branch, field, or option that nothing uses, that part belongs to the feature.

A shared module with one caller today isn't a violation, and neither is a parameter every caller sets.
