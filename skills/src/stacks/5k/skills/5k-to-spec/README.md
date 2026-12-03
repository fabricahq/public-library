# 5k-to-spec

Turn the conversation you've just had into a spec and publish it to your issue tracker. It doesn't interview you again: it reads the code, checks the test seams with you, and writes the problem, solution, user stories, implementation and testing decisions, and what's out of scope.

Run it yourself as `/5k-to-spec`, usually after [5k-grill-me](../5k-grill-me/) settles the design. It installs [5k-setup](../5k-setup/) with it, which you run once per repository to say where issues live.

## Install with Trail Guide

From a project that does not already have a `fabrica` source:

```sh
trailguide project init --non-interactive
trailguide project add source fabrica \
  --repository https://github.com/fabricahq/public-library.git \
  --skills skills/5k-to-spec \
  --non-interactive
trailguide project sync
```

If your project already has a `fabrica` source, add `skills/5k-to-spec` to that source's `skills.include` list and run `trailguide project update`.

## Credit

A fork of Matt Pocock's [to-spec](https://github.com/mattpocock/skills/tree/fe3b143d813e0d9f0b22531e4e4c5f239745d643/skills/engineering/to-spec) at commit `fe3b143d813e`, under [his MIT license](https://github.com/mattpocock/skills/blob/fe3b143d813e0d9f0b22531e4e4c5f239745d643/LICENSE), which [NOTICE.md](../../../../../NOTICE.md) reproduces. The fork renames it, points it at `5k-setup` instead of `setup-matt-pocock-skills`, and reads the files `5k-setup` writes before asking you to run it; the rest of its text is upstream's.
