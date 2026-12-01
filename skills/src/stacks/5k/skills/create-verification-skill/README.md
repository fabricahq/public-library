# Create verification skill

Generate a project-local skill that proves your app works the way a user sees it. The generated skill launches the real app, drives each user-facing feature from a feature map, records proof, and cleans up after itself. It works for any language, framework, or platform.

The skill reports back only after a successful end-to-end run, and every proof reads the output as its user would. Exact output that users or scripts rely on stays with the project's automated tests.

In a Trail Guide project, the new skill goes in `.trailguide/skills/verify-<app>/`, and `trailguide project build` installs it for your agents.

Adapted from [pstack's](https://github.com/cursor/plugins/tree/main/pstack) `create-verification-skill`, which hardcodes `.cursor/skills/`. When the app changes, run [maintain-verification-skill](../maintain-verification-skill/).
