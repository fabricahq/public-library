# 5k-retro

Look back over the work since the last retro, from 5,000 feet, and find what to fix so the same mistakes can't happen again. The agent reads the sessions where you worked with agents (Claude Code, Codex, Gemini and claude.ai project threads), the commits and pull requests in the window, and the project's rules and skills, and writes one self-contained page with the same rail, canvas, and windows as [5k-pr-review](../5k-pr-review/).

The retro proposes; it doesn't change your code. It saves its snapshot under `.fabrica/5k-retro/retros/`, so the next retro starts where this one ended, and it runs [maintain-verification-skill](../../../../skills/maintain-verification-skill/), which may open one pull request against the project's verification skill.

| Section | What it shows |
| --- | --- |
| Overview | Every finding from the other sections, each with a handoff an agent can act on, and where the fixes land on the trust pyramid |
| Bottleneck | A value stream map from idea to merged over the Fabrica book's stages, touch time against waiting, the constraint, and Goldratt's five focusing steps |
| Feedback | Each correction you gave, judged as the creative process, something that should have been right the first time, or unclear |
| Increasing trust | Each class of real miss, fixed at the highest layer of the trust pyramid that works, and why the layers above it don't |
| Nuance points | Decisions agents made with judgment, rated by blast radius, for you to mark Fine, Wrong, or Remove the nuance |
| Verification updates | What maintain-verification-skill found and changed |
| Rules and skills | Proposed edits to rules and skills, and what enforces each rule today |
| Since last retro | Whether each class of mistake from the last retro held or came back |

The trust pyramid is from Lauren Tan's (poteto) talk on trusting agents: from cheapest to most expensive, the codebase itself, static analysis, verification, prose, and human review. The retro follows her [correct](https://github.com/cursor/plugins/tree/main/pstack/skills/correct) skill and puts each fix as high as it can go.

## Install with Trail Guide

From a project that does not already have a `fabrica` source:

```sh
trailguide project init --non-interactive
trailguide project add source fabrica \
  --repository https://github.com/fabricahq/public-library.git \
  --skills skills/5k-retro \
  --non-interactive
trailguide project sync
```

This selects this skill and the skills it uses from the latest library release. If your project already has a `fabrica` source, add `skills/5k-retro` to that source's `skills.include` list and run `trailguide project update`.

## Use it

Invoke `/5k-retro` in Claude Code or `$5k-retro` in Codex from the project's repository. The bundled script finds the window, reads the sessions, and checks, renders, and saves the snapshot; you can run it yourself:

```sh
python3 PATH_TO_SKILL/scripts/retro.py window --repo .
python3 PATH_TO_SKILL/scripts/retro.py collect --repo . --since SINCE --out sessions.jsonl
python3 PATH_TO_SKILL/scripts/render.py SNAPSHOT.json OUT.html
```

[examples/billing-retro.json](examples/billing-retro.json) is a made-up retro that uses every field.

## Settings

The skill reads optional settings from `5k-retro/settings.yaml` in the organization's `<owner>/.fabrica` repository and from the repository's own `.fabrica/5k-retro/settings.yaml`; each key the repository sets replaces the organization's. `first_window` sets how far back the first retro looks (default `2d`), `sources` picks which agents' sessions it reads, and `wait_thresholds` sets when a wait between stages turns yellow and red (default `2h` and `8h`).

## Look and feel

The page shares the 5k skills' shell, the fonts, palette, top bar, ⋯ menu, Settings modal, and About dialog, from the 5k stack's shared [5k-shell.css](../../shared/5k-shell/5k-shell.css). It embeds Inter and JetBrains Mono under the SIL Open Font License 1.1.
