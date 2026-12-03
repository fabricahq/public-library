# 5k-setup

Set a repository up once for [5k-to-spec](../5k-to-spec/) and [5k-to-issues](../5k-to-issues/): where issues live (GitHub, GitLab, local Markdown, or a tracker you describe, such as Linear), the triage label names, and where the domain glossary and decision records are. It asks before it writes, then records the answers in `docs/agents/` and an `## Agent skills` section of `CLAUDE.md` or `AGENTS.md`.

Then it checks the tools the other installed 5k skills need: Python, Node, Git, a signed-in Claude Code, Codex if you want it, and Playwright's Chromium. It offers to add missing runtimes to the repository's `mise.toml` and run `mise install`, and tells you the steps mise can't do, such as signing in. It also looks for a verification skill for [5k-build](../5k-build/), and offers to make one with `create-verification-skill`.

Run it yourself as `/5k-setup`. The other two install it with them, and point you to it when a repository isn't set up yet.

## Install with Trail Guide

From a project that does not already have a `fabrica` source:

```sh
trailguide project init --non-interactive
trailguide project add source fabrica \
  --repository https://github.com/fabricahq/public-library.git \
  --skills skills/5k-setup \
  --non-interactive
trailguide project sync
```

If your project already has a `fabrica` source, add `skills/5k-setup` to that source's `skills.include` list and run `trailguide project update`.

## Credit

A fork of Matt Pocock's [setup-matt-pocock-skills](https://github.com/mattpocock/skills/tree/fe3b143d813e0d9f0b22531e4e4c5f239745d643/skills/engineering/setup-matt-pocock-skills) at commit `fe3b143d813e`, under [his MIT license](https://github.com/mattpocock/skills/blob/fe3b143d813e0d9f0b22531e4e4c5f239745d643/LICENSE), which [NOTICE.md](../../../../../NOTICE.md) reproduces. The fork renames it, names the skills it sets up by their 5k names, always sets up the triage labels they use, keeps an existing `origin` remote, and adds the tool and verification-skill checks in [5k-tools.md](5k-tools.md); the rest of its text is upstream's.
