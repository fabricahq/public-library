---
tagline: Keep every file small enough for an agent to read whole, and stop files from growing back.
summary: Split oversized files and stop them from growing back.
gallery:
  - file: media/why.png
    alt: A long file in which the agent read only the first 2,000 lines and missed a caller at line 4,612.
    caption: Agents can't read a big file whole.
  - file: media/how.png
    alt: A 24,100-token file split by concept into four files under the 8,000-token budget.
    caption: Keep every file under a token budget.
  - file: media/ratchet.png
    alt: A terminal in which a commit is blocked because a file grew past the budget, then passes after a split.
    caption: A file can only get smaller.
  - file: media/forked-from.png
    alt: "The fork slide: the original skill's source, repository, path, and commit, and why the original couldn't be used."
    caption: This skill is a fork, and why.
---

Find every file over a token budget, split the ones in your way by the concepts they already own, and add a ratchet so files only ever get smaller.

## Why it exists

Agents read big files in pieces, and miss the pieces they skip. A file an agent can read whole is a file it can change without breaking what it didn't see.

## How it works

1. It measures every source file against a token budget, 8,000 by default, and lists the ones over it.
2. It splits an oversized file by the concepts it already holds, so each new file has one job and a name that says so.
3. With your OK, it adds a pre-commit check: a file can't grow past the budget, and one already over it can't grow further.
