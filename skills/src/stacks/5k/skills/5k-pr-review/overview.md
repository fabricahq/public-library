---
tagline: See a pull request's shape before its lines, on one page.
summary: Review a pull request's big picture before its details.
gallery:
  - file: media/overview.png
    alt: The Overview view of a 5K PR review, listing what users can do after the pull request, with its size and commit count, beside a sidebar of views from Database to Dead code.
    caption: The big picture first, in what users can now do.
  - file: media/schema.png
    alt: The Database view, showing the new payment_plans and installments tables, the changed invoices table, and how they relate.
    caption: Schema changes, drawn as tables and relations.
  - file: media/decisions.png
    alt: The Architecture view, grouping the pull request's decisions into foundational ones that are hard to reverse and significant ones.
    caption: Architecture decisions, ranked by how hard they are to reverse.
  - file: media/verification.png
    alt: The Verification view, listing the journeys walked in the app, the bugs found and fixed, the checks run, and what wasn't verified.
    caption: What was proved, what was fixed, and what wasn't verified.
---

Build a 5,000-foot view of a pull request on one page, so you review its schema changes, entities, and architecture decisions before you read its lines.

## Why it exists

A diff shows lines in file order, and the decisions that matter most hide among them. Reviewing a pull request's shape first tells you whether the design is right before you spend time on details that might change.

## What you get

One page with the pull request's big picture: its schema changes and entities, the architecture decisions it makes and how they fit the design principles, how it was verified, and the dead code it leaves behind.
