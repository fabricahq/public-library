# 5k-to-issues

Break a plan, spec, or conversation into tracer-bullet tickets, thin vertical slices that each name the tickets that block them, and publish them to your issue tracker once you approve the split.

Run it yourself as `/5k-to-issues`, usually after [5k-to-spec](../5k-to-spec/). Each ticket is a slice [5k-build](../5k-build/) can take on. It installs [5k-setup](../5k-setup/) with it, which you run once per repository to say where issues live.

## Install with Trail Guide

From a project that does not already have a `fabrica` source:

```sh
trailguide project init --non-interactive
trailguide project add source fabrica \
  --repository https://github.com/fabricahq/public-library.git \
  --skills skills/5k-to-issues \
  --non-interactive
trailguide project sync
```

If your project already has a `fabrica` source, add `skills/5k-to-issues` to that source's `skills.include` list and run `trailguide project update`.

## Credit

A fork of Matt Pocock's [to-tickets](https://github.com/mattpocock/skills/tree/fe3b143d813e0d9f0b22531e4e4c5f239745d643/skills/engineering/to-tickets) at commit `fe3b143d813e`, under [his MIT license](https://github.com/mattpocock/skills/blob/fe3b143d813e0d9f0b22531e4e4c5f239745d643/LICENSE), which [NOTICE.md](../../../../../NOTICE.md) reproduces. The fork renames it, points it at `5k-setup` instead of `setup-matt-pocock-skills`, and reads the files `5k-setup` writes before asking you to run it; the rest of its text is upstream's.
