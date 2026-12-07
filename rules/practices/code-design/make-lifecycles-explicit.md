---
title: "Hold each lifecycle in one explicit state with a way out of every step"
whenToRead: "Before planning, writing, changing, or reviewing code where something moves through stages over time, such as a request, upload, job, connection, session, or user flow tracked with flags, effects, callbacks, timers, or async work."
impact: "HIGH"
impactDescription: "A lifecycle spread across flags and callbacks allows states that should be impossible and can leave work stuck in a step nothing ever ends."
tags: "code-design, state, lifecycle, async, state-machines"
attribution:
  - url: https://github.com/dzhng/skills/tree/c363ed386ec75756d6cbd0a3d0d9e8d4427f3a5a/skills/review/find-state-machines
    description: "Adapted from David Zhang's find-state-machines skill (MIT, notice retained in NOTICE.md): restated as a rule for design and review, with implementation guidance, examples, and validation added."
---

## Hold each lifecycle in one explicit state with a way out of every step

### Overview

When something moves through stages, give its lifecycle one owner that holds the current stage as a single value and makes every transition.
Give every stage that isn't final a guaranteed way out: failure, cancellation, a timeout, or recovery after a restart, not only the success path.

### Implementation

- Name the stages, such as `idle`, `uploading`, `failed`, and `done`, and represent the current one as one value, such as a tagged union or an enum with its data.
  Avoid several booleans whose combinations stand for stages, such as `isLoading`, `hasError`, and `isDone`, because most combinations mean nothing.
- Keep each stage's data with that stage, so data that only exists while uploading can't be read once the upload has failed.
- Make transitions in the owner, in one place or one function per event.
  Effects, callbacks, and timers send events to the owner rather than setting stage flags themselves.
- For each stage that isn't final, list how it ends when the expected event never comes: an error, the user canceling, a timeout, or the process restarting with the stage persisted.
  Persisted stages need a recovery path on startup, or work stays stuck after a crash.
- Ignore or reject events that don't apply to the current stage, such as a late success after the user canceled.

A value with two states and no data, such as an open or closed panel, needs no state machine.

### Rationale

When a lifecycle's stage lives in several flags and its transitions live in several callbacks, no one place says which stages exist or how each one ends.
Combinations that should be impossible become reachable, such as loading and failed at once, and a stage that waits for one callback stays forever when the callback never fires.
One value with explicit transitions makes impossible states unrepresentable and makes a missing exit visible as a stage with no outgoing transition.

### Examples

#### Application: Flags standing in for stages

**Incorrect (counterexample):**

```ts
let isUploading = false;
let error: string | null = null;
let url: string | null = null;

async function upload(file: File) {
  isUploading = true;
  url = await send(file);
  isUploading = false;
}
```

If `send` rejects, `isUploading` stays true forever and the UI shows a spinner that never ends.
Nothing stops `error` and `url` from both being set.

**Correct:**

```ts
type Upload =
  | { stage: 'idle' }
  | { stage: 'uploading'; controller: AbortController }
  | { stage: 'failed'; error: string }
  | { stage: 'done'; url: string };
```

One owner moves between these stages.
`uploading` ends in `done`, in `failed` on an error or a timeout, or in `idle` when the user cancels, and a result that arrives after a cancel is ignored.

#### Application: A persisted stage with no recovery

**Incorrect (counterexample):**

A job record is set to `running` when a worker picks it up and to `finished` in the worker's completion callback.
When a worker crashes, the job stays `running` and no worker will pick it up again.

**Correct:**

The job records a lease that expires.
On startup and on a schedule, jobs whose lease expired return to `queued` or move to `failed` after a retry limit.

### Validation

List the stages of each lifecycle in a change and find the one value that holds the current stage.
For each stage that isn't final, find the transition that ends it on failure, cancellation, timeout, and restart where they apply.
A stage that only the success callback ends is a violation.

A simple two-state toggle with no data is not a violation, and neither is a lifecycle a library already manages, such as a data-fetching library's request state, when the code reads that state rather than duplicating it.
