---
tagline: Keep every file small enough for an agent to read whole, and stop files from growing back.
summary: Split oversized files and stop them from growing back.
gallery:
  - file: media/why.png
    alt: "Three cards on why small files help agents: they read a file whole, spend less context, and find code by clear names."
    caption: An agent changes safely only what it has read.
  - file: media/how.png
    alt: Three steps. Measure every file against a token budget, split oversized files by concept, and add a pre-commit ratchet.
    caption: ratchet-files finds the big files, splits them, and keeps them small.
  - file: media/slide-2.png
    alt: A terminal in which a commit is blocked because a file grew past the token budget.
    caption: A file can't grow past the budget, and one already over it can't grow further.
  - file: media/forked-from.png
    alt: Two cards. One names the original skill, ratchet-files from dzhng/skills, and the commit it was forked from; the other says why this library forked it.
    caption: Where it was forked from, and why.
---

Find every file over a token budget, split the ones in your way by the concepts they already own, and add a ratchet so files only ever get smaller.

## Why it exists

Agents read big files in pieces, and miss the pieces they skip. A file an agent can read whole is a file it can change without breaking what it didn't see.

## How it works

1. It measures every source file against a token budget, 8,000 by default, and lists the ones over it.
2. It splits an oversized file by the concepts it already holds, so each new file has one job and a name that says so.
3. With your OK, it adds a pre-commit check: a file can't grow past the budget, and one already over it can't grow further.
