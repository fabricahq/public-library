---
tagline: Split a plan into thin, buildable tickets that each say what blocks them.
summary: Break a plan or spec into tracer-bullet tickets on your issue tracker.
---

Break a plan, spec, or conversation into tracer-bullet tickets: thin vertical slices that each work end to end, in the order they can be built.

## Why it exists

A whole spec is too big for one build. Thin slices, each with its blockers named, can go to an agent one at a time, and each lands something you can check.

## How it works

1. It proposes the slices and the edges between them, and you approve or reshape them.
2. It publishes them to your tracker, blockers first, with native blocking links where the tracker has them.
3. Each ticket is a slice `5k-build` can take on.

Run it yourself as `/5k-to-issues`. A fork of Matt Pocock's `to-tickets`.
