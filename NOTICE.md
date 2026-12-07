# Source notices

Some React, TypeScript, code-design, and testing rules adapt the [TypeScript Style Guide](https://github.com/mkosir/typescript-style-guide/tree/86bebd58a987e23277dba02028c0ee2d6ffb5073) by mkosir at commit 86bebd58a987e23277dba02028c0ee2d6ffb5073. Its notice follows unchanged:

## TypeScript Style Guide

MIT License

Copyright (c) 2022 mkosir

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## Vercel Agent Skills

React, JavaScript, and Performance rules include adaptations of Vercel Labs Agent Skills at commit `4ec6f84b61cd3c931046c3e6e398f3ae7de372f7`, including its React best practices and composition patterns. Each adapted rule identifies its original file.

The [upstream README at that revision](https://github.com/vercel-labs/agent-skills/blob/4ec6f84b61cd3c931046c3e6e398f3ae7de372f7/README.md#license) declares MIT. That revision contains no separate license file, and its README supplies no copyright notice. We credit Vercel Labs and the upstream contributors; we do not claim ownership of their work. The MIT permission and warranty terms are reproduced below.

MIT License

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## React documentation references

The `official-*` React rules express documented React behavior in their own wording and examples, with links to the relevant official pages. The React documentation itself is licensed under [CC BY 4.0](https://github.com/reactjs/react.dev/blob/main/LICENSE-DOCS.md); this library's MIT declaration does not relicense that documentation. Other React rules retain their cited documentation references.

## TanStack Agent Skills

TanStack Query and TanStack Router rules include adaptations of Deckard Gerritsen's TanStack Agent Skills at commit `0e8bcdc6af4959739e0f6a2dfb35dc70d513940a`. Each adapted rule identifies its original file.

The [README at the source revision](https://github.com/DeckardGer/tanstack-agent-skills/blob/0e8bcdc6af4959739e0f6a2dfb35dc70d513940a/README.md#license) declares MIT. That revision has no separate license file. The following notice is reproduced unchanged from the [upstream LICENSE at `b2fc14c`](https://github.com/DeckardGer/tanstack-agent-skills/blob/b2fc14c974b2ca09b38de09c28237f240175205b/LICENSE); the rule text remains attributed to its original revision.

MIT License

Copyright (c) 2026 Deckard Gerritsen

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## Zustand references

The Zustand rules are original guidance informed by documentation and examples, not copies of an upstream rule set. They retain references to the relevant APIs and draw on:

- [ExplainX's rendering of Zustand guidance from jezweb/claude-skills](https://explainx.ai/skills/jezweb/claude-skills/zustand-state-management).
- [Zustand guidance in awesome-cursor-rules-mdc](https://github.com/sanjeed5/awesome-cursor-rules-mdc/blob/main/rules-mdc/zustand.mdc).

These references do not transfer ownership of the upstream material to Fabrica.

## pstack

The library curates skills from [pstack](https://github.com/cursor/plugins/tree/main/pstack) by Lauren Tan, at commit `699e1e7488c53c05ca13409f40da83cd37682091` of `cursor/plugins`. The recommended `correct` skill comes directly from that commit. Projects fetch those skills from that repository, so the skills are not part of this library and its MIT declaration does not cover them. pstack's own MIT license covers them; it keeps the notice in [`pstack/LICENSE`](https://github.com/cursor/plugins/blob/699e1e7488c53c05ca13409f40da83cd37682091/pstack/LICENSE) rather than in each skill folder, so it is reproduced unchanged below.

Four of the library's own skills draw on pstack, and the notice below also applies to the material they copy. `show-me-your-work` adapts pstack's skill of that name at commit `699e1e7488c53c05ca13409f40da83cd37682091`, changing the steps that read Cursor's transcripts and choose the review model, adding an outcome for harnesses that can't start a reviewer, and dropping its mentions of pstack skills the library doesn't install. `5k-build` adapts steps from the Feature and Autonomous run playbooks of pstack's `poteto-mode` skill. `create-verification-skill`, including its feature-map examples, and `maintain-verification-skill` adapt the corresponding skills at the same pinned commit to use project-owned skill locations instead of Cursor-only paths; both also make a proof read the output as its user would and judge it by what the user should be able to tell, leaving exact output that users or scripts rely on to the project's automated tests; maintenance also bounds source reviews by the host's concurrency limit and supports sequential review. Unlike upstream, which reuses existing Playwright or Cypress specs first, the generated skill ships a tested `control-<app>` CLI that the agent drives one command at a time, with named setup sequences for reaching a feature and existing specs read only for selectors and setup; maintenance treats replayed specs and unchecked command lists as drift. The bundled search example restores its query before capturing evidence, and adds an unavailable-search step that shows how output can reach the right end state and still mislead its user. `5k-build`'s design decisions follow this library's interface and error-contract rules; it does not curate pstack's `principle-laziness-protocol`.

MIT License

Copyright (c) 2026 Lauren Tan

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## Software design reference

The code-design rules and related build, comment, parameter, and component guidance draw on John Ousterhout's [A Philosophy of Software Design, second edition](https://web.stanford.edu/~ouster/cgi-bin/book.php), especially chapters 4-11, 13, 15, and 16. This library expresses those ideas in original guidance and examples; it does not reproduce the book's text or diagrams, and its MIT license does not cover the book.

## Testing philosophy reference

[`rules/assets/testing-philosophy.md`](rules/assets/testing-philosophy.md) is based on Yevgeniy Brikman's talk [Agility Requires Safety](https://www.ybrikman.com/blog/2016/02/14/agility-requires-safety/) (2016). The asset paraphrases and extends its ideas in original wording; no text or slides from the talk are reproduced, and the talk remains his work.

## dzhng/skills

The `ratchet-files` skill adapts [dzhng/skills](https://github.com/dzhng/skills/tree/dc8f546c3adaa615ab86e8328449ae6efe23aca4/skills/engineering/ratchet-files) by David Zhang at commit dc8f546c3adaa615ab86e8328449ae6efe23aca4: the skill's frontmatter is quoted for YAML and a link to a sibling skill is made absolute, and the script rejects a `--max-tokens` value that isn't a positive whole number and reads staged renames from `git diff -z` output. The code-design rules `guard-only-against-real-risks` and `make-lifecycles-explicit` adapt its [find-overengineering](https://github.com/dzhng/skills/tree/c363ed386ec75756d6cbd0a3d0d9e8d4427f3a5a/skills/review/find-overengineering) and [find-state-machines](https://github.com/dzhng/skills/tree/c363ed386ec75756d6cbd0a3d0d9e8d4427f3a5a/skills/review/find-state-machines) skills at commit c363ed386ec75756d6cbd0a3d0d9e8d4427f3a5a, restated as rules with examples added. The testing rules `assert-noisy-outcomes-as-distributions`, `diagnose-failing-tests-before-changing-them`, `keep-tests-independent-of-config-and-tuning`, and `keep-tests-off-the-persons-computer` adapt parts of its [write-tests](https://github.com/dzhng/skills/tree/c363ed386ec75756d6cbd0a3d0d9e8d4427f3a5a/skills/implement/write-tests) skill at the same commit, and step 13 of `5k-build` adapts the false-confidence prompts of its [audit-tests](https://github.com/dzhng/skills/tree/c363ed386ec75756d6cbd0a3d0d9e8d4427f3a5a/skills/review/audit-tests) skill. Its notice follows unchanged:

MIT License

Copyright (c) 2026 David Zhang

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## runner-up

The AGENTS.md rule "End AGENTS.md with a section on maintaining it" quotes Kun Chen's "Maintaining this file" section verbatim, as a starting template projects may adapt, from his repositories: [runner-up's AGENTS.md](https://github.com/kunchenguid/runner-up/blob/main/AGENTS.md) and [backpass's AGENTS.md](https://github.com/kunchenguid/backpass/blob/main/AGENTS.md). He describes that footer in [Your AGENTS.md is a neural net](https://blog.kunchenguid.com/p/your-agentsmd-is-a-neural-net). The text in this library is taken from runner-up at commit aba66beab5956684c23b21a08317711648b5107b. Both repositories publish the MIT notice below; it follows unchanged:

MIT License

Copyright (c) 2026 Kun Chen

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## 5k skills' fonts

The 5k skills' pages (`5k-pr-review`, `5k-code-review`, `5k-grill-me` and `5k-retro`) each embed [Inter](https://github.com/rsms/inter) and [JetBrains Mono](https://github.com/JetBrains/JetBrainsMono) under the SIL Open Font License 1.1. The 5k stack keeps the fonts and their licenses once, in its shared [5k-shell](skills/src/stacks/5k/shared/5k-shell/) folder, and each built skill ships a copy with both licenses, such as [Inter-OFL.txt](skills/dist/5k-code-review/Inter-OFL.txt) and [JetBrainsMono-OFL.txt](skills/dist/5k-code-review/JetBrainsMono-OFL.txt). The fonts keep their own license; the library's MIT license does not replace it.

## Matt Pocock's skills

Three of the library's skills fork [Matt Pocock's skills](https://github.com/mattpocock/skills) at commit `fe3b143d813e0d9f0b22531e4e4c5f239745d643`: `5k-to-spec` forks `to-spec`, `5k-to-issues` forks `to-tickets`, and `5k-setup` forks `setup-matt-pocock-skills`, including its tracker, label, and domain-doc templates. The forks change the skills' names and how they refer to each other, with small fixes to how they find and write their setup; `5k-setup` also adds Fabrica's tool and verification-skill checks. Matt Pocock's [MIT license](https://github.com/mattpocock/skills/blob/fe3b143d813e0d9f0b22531e4e4c5f239745d643/LICENSE) covers the material they copy; his repository keeps the notice at its root rather than in each skill folder, so it is reproduced unchanged below.

MIT License

Copyright (c) 2026 Matt Pocock

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## 5k-grill-me

Fabrica's `5k-grill-me` skill provides a canvas and local reply transport for Matt Pocock's [grill-me](https://github.com/mattpocock/skills/blob/main/skills/productivity/grill-me/SKILL.md), [grilling](https://github.com/mattpocock/skills/blob/main/skills/productivity/grilling/SKILL.md), and [grill-with-docs](https://github.com/mattpocock/skills/blob/main/skills/engineering/grill-with-docs/SKILL.md) workflow, and bundles the glossary and ADR formats from his [domain-modeling](https://github.com/mattpocock/skills/blob/fe3b143d813e0d9f0b22531e4e4c5f239745d643/skills/engineering/domain-modeling/SKILL.md) skill unchanged. The bundle retains [his MIT notice](skills/dist/5k-grill-me/references/Matt-Pocock-MIT-LICENSE.txt). Its design-tree approach also draws on Fred Brooks' *The Design of Design*.

The canvas embeds Font Awesome Free 7.2.0 brand icon paths under CC BY 4.0, with [source links and attribution](skills/dist/5k-grill-me/references/icon-attribution.md). These marks retain their own license; the library's MIT license does not replace it.

## 5k-code-review

Fabrica's `5k-code-review` skill embeds Font Awesome Free 7.2.0 brand icon paths for Claude and OpenAI under CC BY 4.0, with [source links and attribution](skills/dist/5k-code-review/references/icon-attribution.md). These marks keep their own license; the library's MIT license does not replace it. The architecture reviewer's focus draws on John Ousterhout's *A Philosophy of Software Design*.

## 5k-retro

Fabrica's `5k-retro` skill draws its trust pyramid (codebase, static analysis, verification, prose, and human review) from Lauren Tan's (poteto) talk on trusting coding agents, and follows the order of preference in pstack's `correct` skill, which the library curates at the pinned commit above. Its bottleneck analysis follows Eliyahu Goldratt's theory of constraints, and its idea of comparing each retro with the last comes from the `/retro` skill in Garry Tan's [gstack](https://github.com/garrytan/gstack). The skill copies no text or code from either.

## Overview page slides

The slides in skills' and stacks' `media/` folders draw icons from [Lucide](https://lucide.dev) 0.460.0, under the ISC License, Copyright (c) Lucide Contributors 2022, with portions Copyright (c) Cole Bemis 2013-2022 as part of Feather (MIT). Overview pages never ship in built skills.
