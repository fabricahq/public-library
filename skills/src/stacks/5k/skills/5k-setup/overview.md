---
tagline: Set a repository up once for the whole 5k stack.
summary: Set up the issue tracker, labels, domain docs, and tools the 5k skills need.
---

Answer a few questions once, and the 5k skills know where your issues live, which labels to use, where your glossary and decision records are, and that the tools they run are installed.

## Why it exists

Without setup, every planning run starts by asking the same questions, and a missing tool stops a review halfway through. One pass up front saves both.

## How it works

1. It looks at the repository and proposes the issue tracker, triage labels, and domain-doc layout, one question at a time.
2. It writes the answers to `docs/agents/` and points your agent instructions at them.
3. It checks the tools the installed 5k skills need, adds missing Python and Node to `mise.toml` with your OK, and tells you what mise can't do.
4. It looks for a verification skill for `5k-build`, and offers to make one.

Run it yourself as `/5k-setup`. A fork of Matt Pocock's `setup-matt-pocock-skills`.
