---
tagline: See a pull request's shape before its lines, on one page.
summary: Review a pull request's big picture before its details.
cover: media/overview.png
gallery:
  - file: media/idea.png
    alt: A diff, lines in file order, beside a 5K PR review, which shows the schema, entities, decisions, verification, and dead code.
    caption: Review artifacts and insights, not code.
  - file: media/views.png
    alt: "Six cards for the views of a 5K PR review: what users can do, schema and entities, architecture decisions, design principles, verification, and dead code."
    caption: One page, with the big picture first.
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

Review a pull request's artifacts and insights, not its code: build a 5,000-foot view of it on one page, so you judge its schema, decisions, and verification before you read a line.

## Why it exists

When agents write the code, reading every line of a diff no longer scales, and the decisions that matter most hide among the lines. What a reviewer needs is the shape of the change: what it lets users do, what it decided, and how it was proved.

## What you get

One page with the pull request's big picture: what users can now do, its schema changes and entities, the architecture decisions it makes, ranked by how hard they are to reverse, how it fits the project's design principles, how it was verified, and the dead code it leaves behind.
