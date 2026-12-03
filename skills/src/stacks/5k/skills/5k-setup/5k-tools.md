# Tools for the 5k stack

The other 5k skills run scripts and command-line tools. Check what the installed ones need, so the first real run doesn't stop on a missing tool. Work out which 5k skills are installed from the skill folders beside this one (`../5k-*/SKILL.md`), and check only what those need.

## What each skill needs

| Skill | Needs | Optional |
| --- | --- | --- |
| `5k-grill-me` | Python 3.10+ | |
| `5k-code-review` | Python 3.10+, Git, Claude Code (`claude`) signed in | Codex (`codex`) signed in, so four reviewers run on another model family |
| `5k-pr-review` | Python 3.10+, Node, Playwright's Chromium | TypeScript in the repository, for reading component properties |
| `5k-build` | A verification skill for this repository; see below | |

Check each one without changing anything: `python3 --version`, `git --version`, `node --version`, `command -v claude`, `command -v codex`. Check that Claude Code and Codex are signed in with their own status commands, such as `claude auth status` and `codex login status`, when those exist; otherwise say you couldn't tell. When `5k-pr-review` is installed, check Playwright the way its screenshot script uses it: from that skill's `scripts/` folder, run `node -e "require('playwright').chromium.launch().then(b => b.close())"`. A `Cannot find module` error means the package is missing; an error about a missing executable means the browser is.

Present one short list: what's ready, what's missing, and what you couldn't check.

## Install what's missing with mise

Use [mise](https://mise.jdx.dev) for the language runtimes, Python and Node, so everyone who works in the repository gets the same versions from one checked-in file:

1. If the repository already pins tools another way, such as `.tool-versions`, `.nvmrc`, `.python-version`, a Nix flake, or devbox, add the missing runtime there instead, and skip the rest of this section.
2. If `mise` isn't installed, give the user [mise's install page](https://mise.jdx.dev/getting-started.html) and wait for them to install it. Don't install it yourself.
3. Show the user the lines you'd add to the repository's `mise.toml`, creating it if it doesn't exist, for example:

   ```toml
   [tools]
   python = "3.12"
   node = "lts"
   ```

   Keep any versions it already pins, and add only what's missing. Write it when they agree, then run `mise install` and check the versions again.

Claude Code and Codex belong to the person, not the repository: they update themselves and carry the person's sign-in. Don't add them to `mise.toml`. When one is missing, point the user to its install page, [Claude Code](https://code.claude.com/docs/en/setup) or [Codex](https://developers.openai.com/codex/cli), and when one isn't signed in, tell them to run `claude` and sign in, or `codex login`.

Playwright's browser is a download mise doesn't manage. When the package is missing, offer to add `playwright` as a dev dependency of the repository with its package manager. When the browser is missing, offer to run `npx playwright install chromium` from the repository, so it matches the package version the script loads. Run each when the user agrees, then repeat the check.

## A verification skill for 5k-build

`5k-build` proves its work by driving the running app with the repository's own verification skill. Look for one among the repository's skills: a skill whose description says it launches or drives this app, such as a `verify-<app>` skill that `create-verification-skill` generated. When there's none:

- If `create-verification-skill` is installed, offer to run it now. It takes a while, since it has to launch the app and prove a feature end to end, so the user may prefer to run it later.
- Otherwise, tell the user `5k-build` works best with one, and that `create-verification-skill` from the same library makes it.

Don't block the rest of setup on it.
