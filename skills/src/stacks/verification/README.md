# Verification

Give your agents a way to prove a change works the way a user sees it, not only that its tests pass. A verification skill launches the real app, drives its user-facing features from a feature map, records proof, and cleans up. These two skills create one for your project and keep it accurate as the app changes.

| Skill | What it does |
| --- | --- |
| [create-verification-skill](skills/create-verification-skill/) | Generates a project-local verification skill for any language, framework, or platform, and requires a successful end-to-end run before it reports back. Recommended. |
| [maintain-verification-skill](skills/maintain-verification-skill/) | Checks an existing verification skill against the source and the live app, then opens one pull request of proven corrections. It reports product regressions separately. Recommended. |

Start with `create-verification-skill`, then run `maintain-verification-skill` from time to time, such as after a release. Each installs on its own: creation suggests maintenance as a later task, and maintenance suggests creation only when the project has no verification skill yet.

Both adapt skills from [pstack](https://github.com/cursor/plugins/tree/main/pstack), Lauren Tan's skill collection, so that they work in any agent harness and read the project's own skill folders instead of Cursor's.

The [build skill](../build/) uses the project's verification skill to prove its work on the running app.
