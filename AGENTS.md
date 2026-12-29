# Fabrica Public Library agent guide

This repository is a [Trail Guide](https://github.com/fabricahq/trailguide) library, at library schema version 3. `.trailguide/library.yaml` is its manifest; groups and rules live in `rules/`, shared rule files in `rules/assets/`, skill sources in `skills/src/`, the built skills projects install in `skills/dist/`, and change notes in `.trailguide/changes/`. The [README](README.md) explains what it contains and how to contribute.

Use the Trail Guide version that `.github/workflows/trailguide.yml` pins, so your checks match CI.

## Rules

Write and revise rules with the [Trail Guide rule rubric and template](https://trailguide.fabricahq.com/reference/rule-authoring/). When you add, remove, rename, or retitle a rule or group, update the README's rule count badge, group table, rule lists, and install command to match.

## Skills

Write skills in `skills/src/`, never in `skills/dist/`. Skills that work together go in a stack, `skills/src/stacks/<stack>/`, with a `README.md` that describes the stack, its skills in `skills/`, and the files only they share in `shared/`; a skill that stands alone goes in `skills/src/skills/<name>/`. A skill's ID is `skills/<name>` wherever it sits, so moving it between stacks changes nothing for projects. Give each skill a `README.md`: it's the skill's page on GitHub and Skillmart, and it never ships, so link anything the installed skill needs, such as a license notice, from `SKILL.md` or a file it links to. After every change, run `trailguide library build` and commit `skills/dist/` and `skills/README.md` with the source.

`5k-pr-review` lives in [fabricahq/5k](https://github.com/fabricahq/5k), with an app of its own; the library curates it from the `fabrica-5k` source. Its skill only finds that app, so move the pin when the skill's own files change, not when a section does.

`5k-build` follows the Build stage of [the Fabrica book](https://fabricahq.com/book) and calls skills from [pstack](https://github.com/cursor/plugins/tree/main/pstack). The `pstack` source in `.trailguide/library.yaml` pins a `cursor/plugins` commit, because its skills go straight into agents' build instructions: pstack's changes reach projects only when the library moves the pin and publishes a library release. The library recommends pstack's `correct` for direct invocation. Curate other pstack skills only when one of the library's skills calls them: name them in that skill's `trailguide-skills-used`, and they install with it as dependencies. Leave out any skill that picks subagent models or depends on Cursor-only paths or services. The library's own skills take change notes the way rules do, as [Change notes](#change-notes) describes; curated skills need none.

`5k-build` (from pstack's `poteto-mode`), `5k-to-spec`, `5k-to-issues`, `5k-setup` (from Matt Pocock's `to-spec`, `to-tickets`, and `setup-matt-pocock-skills`), `show-me-your-work`, `create-verification-skill`, `maintain-verification-skill`, and `ratchet-files` are forks recorded under `skills.forks` in `.trailguide/library.yaml`. The verification skills are independently recommended; their mutual follow-up suggestions are not calls. Declare each skill's direct calls in `trailguide-skills-used` so Trail Guide resolves transitive dependencies; do not infer calls from every skill name mentioned in prose. To move the pin, read each curated skill's changes at the new commit against the criteria above, port the changes that fit from each fork's upstream diff that `trailguide library check` then lists, and update the commit in NOTICE.md. When you add, drop, or move a skill, update the README's skills section, NOTICE.md, and the CI paths in `.github/` to match.

The 5k skills with a page (`5k-grill-me`, `5k-code-review`, `5k-retro`) share one shell, the fonts, palette, top bar, ⋯ menu, Settings modal, and About dialog, as the 5k stack's shared asset `skills/src/stacks/5k/shared/5k-shell/5k-shell.css`, with the fonts' licenses beside it. Each page has a `/* 5k-shell */` comment where its script puts the shell, and each skill's `SKILL.md` links the three files so the build copies them in. Link the files, not the folder: projects can't install a built skill that links a folder. Change the shell only there, never inside a page or in `skills/dist/`, and give a new 5k page the same comment and links.

## Change notes

Each rule has its own version, and library releases publish rule changes to projects. Once the library has published its first library release, a `release/1` tag, every new, changed, or retired rule needs a change note in `.trailguide/changes/`. Record it with `trailguide library change` in the same pull request as the rule change:

- **Changed rule:** `trailguide library change RULE_ID --bump major|minor|patch --summary '...'`. Choose the level from what the change does to the rule's obligation, as `trailguide library change --help` defines it. When unsure, choose the larger level.
- **New rule:** `trailguide library change RULE_ID --summary '...'`. A new rule starts at version 1.0.0, so it takes no `--bump`.
- **Retired rule:** delete the rule's Markdown file and asset directory, then run `trailguide library change RULE_ID --retire --summary '...'`, adding `--replaced-by NEW_RULE_ID` when another rule replaces it. A rename or move retires the old ID and adds the new one; see [Rename a rule](https://trailguide.fabricahq.com/guides/version-rules/#rename-a-rule).

Write each summary as one line for project maintainers deciding whether to update: what changed in the obligation or guidance, not how you edited the file. Group descriptions in `_group.yaml` and shared files in `rules/assets/` are library-wide and need no note. Change notes stay in `.trailguide/changes/` permanently; to reword one before it's published, edit it. See [Version your rules](https://trailguide.fabricahq.com/guides/version-rules/) for the full workflow.

## Validate

Before you push, run these from the repository root:

```sh
trailguide library check
uv run .github/scripts/check-readme.py
```

`trailguide library check` fails when a rule change is missing a note or a note doesn't match a change, and otherwise previews the pending library release. The **Trail Guide** and **README** workflows run these checks on every pull request.

## Library releases

The maintainer publishes library releases with `trailguide library release`, which tags `release/<number>` and creates the GitHub Release page. Your part ends at the pull request: you may preview a library release with `trailguide library release --dry-run`, and leave publishing, `release/*` tags, and GitHub Release pages to the maintainer.
