# Fabrica Public Library

<p>
  <a href="LICENSE.md"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue"></a>
  <a href="https://github.com/fabricahq/trailguide"><img alt="A Trail Guide library" src="https://img.shields.io/badge/Trail%20Guide-library-6f42c1"></a>
  <img alt="17 groups, 155 rules" src="https://img.shields.io/badge/rules-155-brightgreen">
</p>

Fabrica Public Library is a collection of engineering rules and skills that tell coding agents how to write and review production-grade code. Each rule covers one practice, such as reproducing a bug with a test before fixing it, or narrowing unknown values in TypeScript, with examples of what to do, what to avoid, and what a reviewer should check.

The rules live in [`rules/`](rules/) and are organized into groups. Practice groups (`practices/`) apply in any language, and technology groups (`techs/`) cover one language, framework, or tool. You choose the groups that match your stack, and you can leave out any rule you disagree with.

## What rules are included?

| Group | Rules | Description |
| --- | --: | --- |
| [Testing](rules/practices/testing/) | 8 | Where to spend testing effort, and how to write tests that stay reliable |
| [Code design](rules/practices/code-design/) | 12 | Taking the principled approach, and designing interfaces, names, modules, folders, and recorded state so code stays readable and correct |
| [Concurrency](rules/practices/concurrency/) | 3 | Keeping shared resources usable, rejecting obsolete results, and honoring cancellation throughout blocking operations |
| [Performance](rules/practices/performance/) | 1 | Making code faster where measurement shows it matters |
| [READMEs](rules/practices/readmes/) | 5 | Writing READMEs that say what a product does for the reader, get them to a first result, and fit the product's tier |
| [Documentation](rules/practices/documentation/) | 6 | Writing comments and agent guidance that carry only what the code and its owners don't already say, in sentences that read clearly the first time |
| [AGENTS.md](rules/practices/agents-md/) | 3 | Keeping AGENTS.md and other always-loaded agent instructions short, owned in one place, and enforced by checks where they can be |
| [Writing](rules/practices/writing/) | 6 | Writing blog posts, announcements, and page copy that readers can follow, believe, and finish |
| [TypeScript](rules/techs/typescript/) | 20 | Writing type-safe, maintainable TypeScript |
| [JavaScript](rules/techs/javascript/) | 8 | Async work, browser APIs, and build-friendly code in JavaScript and TypeScript |
| [React](rules/techs/react/) | 39 | Building correct, accessible, and fast React interfaces, on the client and server |
| [TanStack Query](rules/techs/tanstack-query/) | 15 | Fetching, caching, and updating server data with TanStack Query |
| [TanStack Router](rules/techs/tanstack-router/) | 10 | Typed routing, data loading, and navigation with TanStack Router |
| [Zustand](rules/techs/zustand/) | 10 | Managing shared client state with Zustand |
| [Playwright](rules/techs/playwright/) | 2 | Writing stable browser tests with Playwright |
| [Go](rules/techs/go/) | 6 | Writing clear, maintainable Go |
| [Goose](rules/techs/goose/) | 1 | Organizing SQL migrations managed by goose |

### Browse all 155 rules

<details>
<summary><strong>Testing</strong> · 8 rules</summary>

- [Choose tests by risk and cost](rules/practices/testing/choose-tests-by-risk.md)
- [Cover empty inputs and boundaries](rules/practices/testing/cover-boundary-cases.md)
- [Keep tests independent](rules/practices/testing/keep-tests-independent.md)
- [Name tests for the behavior and the condition](rules/practices/testing/name-tests-for-behavior-and-condition.md)
- [Run focused tests while iterating, and the full suite before finishing](rules/practices/testing/run-focused-tests-while-iterating.md)
- [Test at the lowest layer that proves the behavior](rules/practices/testing/test-at-the-lowest-layer.md)
- [Reproduce bugs with regression tests](rules/practices/testing/test-bug-fixes-before-fixing.md)
- [Test observable behavior](rules/practices/testing/test-observable-behavior.md)

</details>

<details>
<summary><strong>Code design</strong> · 12 rules</summary>

- [Choose names that say one thing precisely](rules/practices/code-design/choose-names-that-say-one-thing.md)
- [Compare two designs before you choose one](rules/practices/code-design/compare-two-designs-before-choosing.md)
- [Define each shared value once](rules/practices/code-design/define-each-shared-value-once.md)
- [Express operations as meaningful steps](rules/practices/code-design/express-operations-as-meaningful-steps.md)
- [Hide implementation decisions behind meaningful interfaces](rules/practices/code-design/hide-implementation-decisions.md)
- [Keep general code free of special cases](rules/practices/code-design/keep-general-code-free-of-special-cases.md)
- [Name the provider that settings belong to](rules/practices/code-design/name-the-provider-behind-a-setting.md)
- [Organize code by feature](rules/practices/code-design/organize-code-by-feature.md)
- [Record facts when they happen](rules/practices/code-design/record-facts-when-they-happen.md)
- [Remove unnecessary error cases through contract design](rules/practices/code-design/remove-unnecessary-error-cases.md)
- [Separate pure computation from effects](rules/practices/code-design/separate-pure-computation-from-effects.md)
- [Take the principled approach, not the shortcut](rules/practices/code-design/take-the-principled-approach.md)

</details>

<details>
<summary><strong>Concurrency</strong> · 3 rules</summary>

- [Apply asynchronous results only while they remain valid](rules/practices/concurrency/apply-async-results-only-while-valid.md)
- [Honor cancellation and deadlines across every blocking stage](rules/practices/concurrency/honor-cancellation-across-blocking-stages.md)
- [Keep shared resources alive until their users finish](rules/practices/concurrency/keep-shared-resources-alive-until-users-finish.md)

</details>

<details>
<summary><strong>Performance</strong> · 1 rule</summary>

- [Optimize measured hot paths by removing repeated work](rules/practices/performance/optimize-measured-hot-paths.md)

</details>

<details>
<summary><strong>READMEs</strong> · 5 rules</summary>

- [Give a quick start that runs as written](rules/practices/readmes/give-a-quick-start-that-runs-as-written.md)
- [Keep the README an entry point, and link to the full documentation](rules/practices/readmes/keep-the-readme-an-entry-point.md)
- [Match the README's presentation to the product's tier](rules/practices/readmes/match-presentation-to-product-tier.md)
- [Open with what the product does for the reader](rules/practices/readmes/open-with-what-the-product-does.md)
- [State what the product does not do](rules/practices/readmes/state-what-the-product-does-not-do.md)

</details>

<details>
<summary><strong>Documentation</strong> · 6 rules</summary>

- [Comment intent, and point at the owner instead of describing it](rules/practices/documentation/comments-state-intent.md)
- [Head a file with its purpose only when its name can't say it](rules/practices/documentation/file-header-when-name-falls-short.md)
- [Give every lint or type-checker suppression a reason](rules/practices/documentation/give-every-suppression-a-reason.md)
- [Link every TODO and workaround to where it will be resolved](rules/practices/documentation/link-todos-and-workarounds.md)
- [State the current model and its reasons, not how it got there](rules/practices/documentation/state-the-current-model.md)
- [Write comments in plain, direct language](rules/practices/documentation/write-comments-in-plain-language.md)

</details>

<details>
<summary><strong>AGENTS.md</strong> · 3 rules</summary>

- [End AGENTS.md with a section on maintaining it](rules/practices/agents-md/end-agents-md-with-a-maintenance-section.md)
- [Hold a size budget for always-loaded agent instructions](rules/practices/agents-md/hold-a-budget-for-always-loaded-instructions.md)
- [Keep AGENTS.md to what almost every session needs and can't see](rules/practices/agents-md/keep-agents-md-to-what-every-session-needs.md)

</details>

<details>
<summary><strong>Writing</strong> · 6 rules</summary>

- [Build the explanation in steps](rules/practices/writing/build-the-explanation-in-steps.md)
- [Give the reader a map, then follow it](rules/practices/writing/give-the-reader-a-map.md)
- [Make important abstractions concrete](rules/practices/writing/make-abstractions-concrete.md)
- [Make the actor and action clear](rules/practices/writing/name-who-acts.md)
- [Take a side and earn it](rules/practices/writing/take-a-side.md)
- [Write to one reader as if they're across the table](rules/practices/writing/write-to-one-reader.md)

</details>

<details>
<summary><strong>TypeScript</strong> · 20 rules</summary>

- [Annotate types at module boundaries and where they narrow](rules/techs/typescript/annotate-types-at-boundaries.md)
- [Avoid silencing the type checker](rules/techs/typescript/avoid-silencing-the-type-checker.md)
- [Give exported TypeScript interfaces and non-obvious functions doc comments stating their intent](rules/techs/typescript/comment-role-result-and-constraints.md)
- [Declare constants with as const, and satisfies when a type exists](rules/techs/typescript/declare-constants-with-as-const.md)
- [Define every property of a domain type](rules/techs/typescript/define-domain-type-properties.md)
- [Distinguish null from undefined](rules/techs/typescript/distinguish-null-from-undefined.md)
- [Generate service types from their contracts](rules/techs/typescript/generate-service-types-from-contracts.md)
- [Model distinct states as discriminated unions](rules/techs/typescript/model-variants-as-discriminated-unions.md)
- [Narrow unknown values before use](rules/techs/typescript/narrow-unknown-values.md)
- [Prefer literal unions over enums](rules/techs/typescript/prefer-literal-unions-over-enums.md)
- [Prefer type aliases over interfaces](rules/techs/typescript/prefer-type-aliases.md)
- [Preserve caller-owned data](rules/techs/typescript/preserve-caller-owned-data.md)
- [Require caller-owned inputs and document defaults](rules/techs/typescript/require-properties-and-name-parameters.md)
- [Import types with import type](rules/techs/typescript/separate-type-imports.md)
- [Use Boolean() for explicit boolean coercion](rules/techs/typescript/use-boolean-for-explicit-boolean-coercion.md)
- [Follow consistent naming conventions](rules/techs/typescript/use-consistent-naming.md)
- [Use one array type syntax](rules/techs/typescript/use-generic-array-types.md)
- [Use named exports](rules/techs/typescript/use-named-exports.md)
- [Use predictable file names](rules/techs/typescript/use-predictable-file-names.md)
- [Use template literal types for patterned strings](rules/techs/typescript/use-template-literal-types-for-patterned-strings.md)

</details>

<details>
<summary><strong>JavaScript</strong> · 8 rules</summary>

- [Avoid layout thrashing](rules/techs/javascript/avoid-layout-thrashing.md)
- [Await only on paths that need the result](rules/techs/javascript/await-only-on-paths-that-need-the-result.md)
- [Defer non-critical browser work to idle time](rules/techs/javascript/defer-non-critical-work-to-idle-time.md)
- [Keep dynamic import and file paths statically analyzable](rules/techs/javascript/keep-import-and-file-paths-analyzable.md)
- [Load measurement scripts the way their vendors document](rules/techs/javascript/load-measurement-scripts-as-documented.md)
- [Start independent asynchronous work concurrently](rules/techs/javascript/start-independent-async-work-concurrently.md)
- [Mark scroll-related listeners passive when they never cancel scrolling](rules/techs/javascript/use-passive-scroll-and-touch-listeners.md)
- [Version and minimize data in browser storage](rules/techs/javascript/version-and-minimize-browser-storage.md)

</details>

<details>
<summary><strong>React</strong> · 39 rules</summary>

- [Give every interactive element a role and an accessible name](rules/techs/react/accessibility-roles-and-names.md)
- [Run app-wide initialization once per app load](rules/techs/react/advanced-init-once.md)
- [Build complex components from composable parts](rules/techs/react/architecture-compound-components.md)
- [Create explicit component variants instead of boolean mode props](rules/techs/react/architecture-explicit-variants.md)
- [Stream slow data behind Suspense boundaries](rules/techs/react/async-suspense-boundaries.md)
- [Avoid loading large barrel files](rules/techs/react/bundle-barrel-imports.md)
- [Keep non-critical scripts off the critical path](rules/techs/react/bundle-defer-non-critical-scripts.md)
- [Load heavy optional code on demand](rules/techs/react/bundle-load-heavy-code-on-demand.md)
- [Share client data requests through a caching data layer](rules/techs/react/client-share-data-requests.md)
- [Read the latest callbacks in Effects without resubscribing](rules/techs/react/effects-read-latest-values-without-resubscribing.md)
- [Name generic components by capability, not by first caller](rules/techs/react/generic-components-by-capability.md)
- [Name Effect and non-trivial Hook callbacks](rules/techs/react/hooks-name-callbacks.md)
- [Avoid copying props to state](rules/techs/react/official-avoid-copying-props-to-state.md)
- [Avoid unnecessary Effects](rules/techs/react/official-avoid-unnecessary-effects.md)
- [Follow the Rules of Hooks](rules/techs/react/official-follow-rules-of-hooks.md)
- [Keep components and Hooks pure](rules/techs/react/official-keep-components-and-hooks-pure.md)
- [Accept ref as a prop in React 19](rules/techs/react/react19-no-forwardref.md)
- [Use Activity to hide UI that should keep its state](rules/techs/react/rendering-activity.md)
- [Use a boolean condition for conditional rendering](rules/techs/react/rendering-conditional-render.md)
- [Skip off-screen rendering work in long lists](rules/techs/react/rendering-content-visibility.md)
- [Render client-only preferences without a flash or hydration error](rules/techs/react/rendering-hydration-no-flicker.md)
- [Suppress only expected hydration mismatches](rules/techs/react/rendering-hydration-suppress-warning.md)
- [Hint critical resources with React DOM resource APIs](rules/techs/react/rendering-resource-hints.md)
- [Subscribe to and depend on only the values you use](rules/techs/react/rerender-depend-on-narrow-values.md)
- [Use functional updates when new state depends on old state](rules/techs/react/rerender-functional-setstate.md)
- [Initialize expensive state lazily](rules/techs/react/rerender-lazy-state-init.md)
- [Keep input responsive by marking non-urgent updates](rules/techs/react/rerender-mark-non-urgent-updates.md)
- [Memoize deliberately](rules/techs/react/rerender-memoize-deliberately.md)
- [Do not define components inside components](rules/techs/react/rerender-no-inline-components.md)
- [Keep values that do not affect rendering in refs](rules/techs/react/rerender-use-ref-transient-values.md)
- [Run post-response work after the response](rules/techs/react/server-after-nonblocking.md)
- [Authenticate and authorize inside every Server Action](rules/techs/react/server-auth-actions.md)
- [Deduplicate per-request server work with cache](rules/techs/react/server-cache-react.md)
- [Pass only the data Client Components use](rules/techs/react/server-minimize-serialized-props.md)
- [Keep request data out of shared module state](rules/techs/react/server-no-shared-module-state.md)
- [Compose independent server data fetches as siblings](rules/techs/react/server-parallel-fetching.md)
- [Reuse request-independent server data across requests](rules/techs/react/server-reuse-request-independent-data.md)
- [Lift shared component state into a provider behind an interface](rules/techs/react/state-lift-shared-state-into-providers.md)
- [Give repeated and persistent surfaces stable test ids](rules/techs/react/testing-ship-stable-e2e-scope-test-ids.md)

</details>

<details>
<summary><strong>TanStack Query</strong> · 15 rules</summary>

- [Use initialData only for complete data](rules/techs/tanstack-query/cache-placeholder-vs-initial.md)
- [Set staleTime from how fast data changes](rules/techs/tanstack-query/cache-stale-time.md)
- [Reset query errors when an error boundary retries](rules/techs/tanstack-query/err-error-boundaries.md)
- [Derive infinite query page params from the server's response](rules/techs/tanstack-query/inf-page-params.md)
- [Invalidate or update every query a mutation changes](rules/techs/tanstack-query/mut-invalidate-queries.md)
- [Read mutation state from other components with useMutationState](rules/techs/tanstack-query/mut-mutation-state.md)
- [Make optimistic updates reversible, and decide them once](rules/techs/tanstack-query/mut-optimistic-updates.md)
- [Make offline behavior explicit](rules/techs/tanstack-query/offline-behavior.md)
- [Fetch a dynamic set of queries with useQueries](rules/techs/tanstack-query/parallel-use-queries.md)
- [Derive component views of query data with a stable select](rules/techs/tanstack-query/perf-select-transform.md)
- [Prefetch likely next data on user intent](rules/techs/tanstack-query/pf-intent-prefetch.md)
- [Define hierarchical query keys and options in factories](rules/techs/tanstack-query/qk-factory-pattern.md)
- [Key each query by every input it uses](rules/techs/tanstack-query/qk-include-dependencies.md)
- [Pass the query's AbortSignal to the request](rules/techs/tanstack-query/query-cancellation.md)
- [Prefetch on the server and hydrate the query cache](rules/techs/tanstack-query/ssr-dehydration.md)

</details>

<details>
<summary><strong>TanStack Router</strong> · 10 rules</summary>

- [Provide shared dependencies through typed router context](rules/techs/tanstack-router/ctx-router-context.md)
- [Throw notFound for missing resources and render it with notFoundComponent](rules/techs/tanstack-router/err-not-found.md)
- [With TanStack Query, load route data into the Query cache](rules/techs/tanstack-router/load-ensure-query-data.md)
- [Load route data in loaders, in parallel](rules/techs/tanstack-router/load-use-loaders.md)
- [Use Link for navigation users can open, and redirect in the router](rules/techs/tanstack-router/nav-link-component.md)
- [Mask modal routes with the resource's canonical URL](rules/techs/tanstack-router/nav-route-masks.md)
- [Set app-wide navigation behavior in router defaults](rules/techs/tanstack-router/router-default-options.md)
- [Validate search params with defaults at the route](rules/techs/tanstack-router/search-validation.md)
- [Split route components out of the main bundle](rules/techs/tanstack-router/split-route-code.md)
- [Register the router and read route data through typed route APIs](rules/techs/tanstack-router/ts-route-type-inference.md)

</details>

<details>
<summary><strong>Zustand</strong> · 10 rules</summary>

- [Create stores once, outside render](rules/techs/zustand/create-stores-at-module-scope.md)
- [Define typed state and named actions](rules/techs/zustand/define-typed-state-and-named-actions.md)
- [Keep store state serializable](rules/techs/zustand/keep-store-state-serializable.md)
- [Keep each store focused on one domain](rules/techs/zustand/keep-stores-domain-focused.md)
- [Persist only safe, versioned state](rules/techs/zustand/persist-only-safe-versioned-state.md)
- [Rehydrate persisted stores after React hydration](rules/techs/zustand/rehydrate-persisted-stores-after-hydration.md)
- [Subscribe with narrow, stable selectors](rules/techs/zustand/subscribe-with-selectors.md)
- [Reset stores between tests and test actions directly](rules/techs/zustand/test-actions-and-reset-stores.md)
- [Update store state functionally and immutably](rules/techs/zustand/use-functional-and-immutable-updates.md)
- [Use Zustand only for shared client state](rules/techs/zustand/use-zustand-only-for-shared-client-state.md)

</details>

<details>
<summary><strong>Playwright</strong> · 2 rules</summary>

- [Synchronize with auto-waiting actions and web-first assertions](rules/techs/playwright/auto-waiting-actions-and-web-first-assertions.md)
- [Scope locators by test id, then select controls by role and name](rules/techs/playwright/domain-scope-and-user-facing-locators.md)

</details>

<details>
<summary><strong>Go</strong> · 6 rules</summary>

- [Define every domain field, and comment other struct fields whose meaning the type does not show](rules/techs/go/comment-non-obvious-struct-fields.md)
- [Separate package documentation from file headers](rules/techs/go/comments-package-doc-vs-file-header.md)
- [Give exported Go identifiers and non-obvious functions doc comments stating their intent](rules/techs/go/doc-comments-state-intent.md)
- [Add operation and identifier context to errors at boundaries](rules/techs/go/errors-include-useful-diagnostic-data.md)
- [Expose error identity only for contract errors](rules/techs/go/errors-use-contract-errors-deliberately.md)
- [Give text and its parsed form one owner](rules/techs/go/one-owner-for-text-and-parsed-form.md)

</details>

<details>
<summary><strong>Goose</strong> · 1 rule</summary>

- [Keep the SQL migration directory for migration files only](rules/techs/goose/migrations-directory-contains-only-sql.md)

</details>

## What skills are included?

Skills are step-by-step procedures for one kind of task, installed into the folders your agents read. The library recommends these; a project installs them by including `recommended` from this source. Their sources are in [`skills/src/`](skills/src/), and projects install the built copies in `skills/dist/`. The [skills index](skills/README.md) lists every skill with its level and origin.

Skills that work together are grouped into stacks. The library has one so far:

- **[5k](skills/src/stacks/5k/)**: work with your agents at 5,000 feet, checking each stage's result and the decisions behind it without directing every step.
  - [5k-build](skills/src/stacks/5k/skills/5k-build/): build one planned slice of work while you're away. The agent settles a done condition, compares unresolved interface choices, works in small verified units, checks the resulting design, proves the result on the running app, and hands back a decision log for you to review. It follows the Build stage of [the Fabrica book](https://fabricahq.com/book), and forks pstack's `poteto-mode`.
  - [5k-grill-me](skills/src/stacks/5k/skills/5k-grill-me/): explore design decisions on a local canvas, answer one question at a time, and see the agent publish follow-up questions. Includes explanations, dependency tracking, saved answers, and live project documents. Runs on macOS or Linux with Python 3.10+; the bundled workflow works without other skills.
  - [5k-to-spec](skills/src/stacks/5k/skills/5k-to-spec/): turn the current conversation into a spec and publish it to your issue tracker, without another interview. Run it as `/5k-to-spec`.
  - [5k-to-issues](skills/src/stacks/5k/skills/5k-to-issues/): break a plan or spec into tracer-bullet tickets, each naming the tickets that block it, on your tracker. Run it as `/5k-to-issues`.
  - [5k-setup](skills/src/stacks/5k/skills/5k-setup/): set a repository up once for the 5k stack: where issues live, the triage label names, and where the domain docs are, for the two above, which install it with them; then the tools the other 5k skills need, installing missing runtimes with mise, and a verification skill for `5k-build`. Run it as `/5k-setup`.

    These three fork Matt Pocock's [to-spec](https://github.com/mattpocock/skills/tree/fe3b143d813e0d9f0b22531e4e4c5f239745d643/skills/engineering/to-spec), [to-tickets](https://github.com/mattpocock/skills/tree/fe3b143d813e0d9f0b22531e4e4c5f239745d643/skills/engineering/to-tickets), and [setup-matt-pocock-skills](https://github.com/mattpocock/skills/tree/fe3b143d813e0d9f0b22531e4e4c5f239745d643/skills/engineering/setup-matt-pocock-skills), changing their names and how they name each other, so the stack installs its own setup. `5k-setup` also adds the tool and verification-skill checks.
  - [5k-code-review](skills/src/stacks/5k/skills/5k-code-review/): review a branch or pull request with a panel of nine focused reviewers (acceptance criteria, correctness, security, rules, docs, supportability, performance, architecture, and conventions), each a separate read-only Claude Code or Codex session, then get one verified, ranked list of findings and the questions only you can answer. A live local page shows each reviewer's progress. Runs on macOS or Linux with Python 3.10+ and a signed-in Claude Code; Codex is optional.
  - [5k-pr-review](skills/src/stacks/5k/skills/5k-pr-review/): see a pull request's big picture on one page before its lines: its schema changes, entities, architecture decisions, design-principle fit, verification, and dead code, plus a skeptic that asks, on three model families, whether the approach could be simpler.
  - [5k-retro](skills/src/stacks/5k/skills/5k-retro/): look back over the agent sessions, commits, and pull requests since the last retro on one page: the bottleneck from idea to merged, each correction you gave judged as the creative process or a real miss, a fix for each class of miss at the highest layer of Lauren Tan's trust pyramid, and the judgment calls agents made, for you to mark. It runs `maintain-verification-skill` and follows pstack's `correct`. Install it by name, such as with `--skills skills/5k-retro`.

  The 5k skills with a page share one look, kept once in the stack's [shared folder](skills/src/stacks/5k/shared/5k-shell/) and copied into each skill when the library builds.

These stand alone. The 5k skills use the first four, and you can install any of them on its own:

- [show-me-your-work](skills/src/skills/show-me-your-work/): keep a reviewable decision log during long or unattended work, adapted from pstack's so it works in any agent harness and has a Codex agent review Claude's work, or the reverse. It installs with `5k-build`.
- [create-verification-skill](skills/src/skills/create-verification-skill/): generate a project-local skill that launches the real app, drives its user-facing features, records proof, and cleans up. Includes a feature-map example and requires a successful end-to-end run before it reports back.
- [maintain-verification-skill](skills/src/skills/maintain-verification-skill/): check an existing verification skill against source and live behavior, then open one PR for proven documentation, harness, or feature-map corrections. Product regressions are reported separately.
- [correct](https://github.com/cursor/plugins/blob/699e1e7488c53c05ca13409f40da83cd37682091/pstack/skills/correct/SKILL.md) helps prevent mistakes that agents keep repeating. Run `/correct` to find a recurring mistake in project history, change the design or add a check that catches it, and prove the fix against a past example.
- [ratchet-files](skills/src/skills/ratchet-files/): keep every source file small enough for an agent to read in one pass. Find files over a token budget, split them by concept, and set up the pre-commit ratchet that stops them from growing. Adapted from [dzhng/skills](https://github.com/dzhng/skills).

`5k-build` calls seven principles from [pstack](https://github.com/cursor/plugins/tree/main/pstack), Lauren Tan's skill collection, and they install only with it: `principle-attack-the-premise`, `principle-build-the-lever`, `principle-fix-root-causes`, `principle-guard-the-context-window`, `principle-never-block-on-the-human`, `principle-prove-it-works`, and `principle-sequence-verifiable-units`. The library pins them, and `correct`, to a pstack commit it has reviewed, and moves the pin only in a new library release.

From library release 16 on, the library takes pstack's skills from the `pstack` folder of `cursor/plugins`, so their IDs no longer repeat the folder name. If your project names `fabrica:pstack:pstack/skills/correct` in its configuration, change it to `fabrica:pstack:skills/correct`.

The two verification skills are also adapted from the pinned pstack source. Both are recommended and can be selected independently. Neither calls a fixed skill: creation offers maintenance as a later task, while maintenance discovers the project's authored verification skill and suggests creation only when no target exists. These suggestions are not `trailguide-skills-used` dependencies, so installing either one alone does not install the other. Their bundled references are ordinary files, not additional skills.

## How does it relate to Trail Guide?

[Trail Guide](https://github.com/fabricahq/trailguide) is the tool, and this repository is content for it:

- **Trail Guide** is a command-line tool that manages the rules your agents follow in a project. It imports rules from libraries, tracks the version of each rule, and builds the guidance your agents read.
- **This library** is one collection of rules and skills you can import with it. [Fabrica](https://fabricahq.com) wrote or curated these rules from its own experience and publishes them in library releases.

It's the same relationship as a package manager and a package. You install Trail Guide once, then add this library to each project, alongside any others, such as your own team's rules.

### How are rules versioned?

Each rule has its own semantic version, such as `1.2.0`. A major version means code that followed the previous version could fail the new one. Changes reach your project in library releases, tagged `release/1`, `release/2`, and so on. Each one lists every changed rule with a summary of the change. Your project keeps the rule versions it has until you run `trailguide project update`, which shows what changed and applies it only when you confirm. See [Version your rules](https://trailguide.fabricahq.com/guides/version-rules/) and [Update rules](https://trailguide.fabricahq.com/guides/update/).

## How do I use this repo?

1. [Install Trail Guide](https://trailguide.fabricahq.com/start-here/install/) 0.13.0 or later on your local computers. Library releases from release 16 on take pstack's skills from its folder of the `cursor/plugins` repository, which earlier versions can't do.
2. [Set up your project](https://trailguide.fabricahq.com/start-here/set-up-project/) to use Trail Guide.
3. Add this library as a source. Within the project directory, run the command below. It selects every group and the recommended skills; delete the `--rules` lines you don't need, or the `--skills` line. Each rule follows its newest version when you update.

   ```sh
   trailguide project add source fabrica \
     --repository https://github.com/fabricahq/public-library.git \
     --rules 'practices/agents-md/*' \
     --rules 'practices/code-design/*' \
     --rules 'practices/concurrency/*' \
     --rules 'practices/documentation/*' \
     --rules 'practices/performance/*' \
     --rules 'practices/readmes/*' \
     --rules 'practices/testing/*' \
     --rules 'practices/writing/*' \
     --rules 'techs/go/*' \
     --rules 'techs/goose/*' \
     --rules 'techs/javascript/*' \
     --rules 'techs/playwright/*' \
     --rules 'techs/react/*' \
     --rules 'techs/tanstack-query/*' \
     --rules 'techs/tanstack-router/*' \
     --rules 'techs/typescript/*' \
     --rules 'techs/zustand/*' \
     --skills recommended
   ```

   To take every group, including ones added in future library releases, pass a single wildcard instead: `--rules '*'` for everything, `--rules 'practices/*'` for all practice groups, or `--rules 'techs/*'` for all technology groups. Quote the wildcard so your shell doesn't expand it. See [Select groups from each source](https://trailguide.fabricahq.com/guides/select-rules/#select-groups-from-each-source).

   You can also leave out individual rules from a group you import. See [Exclude a rule](https://trailguide.fabricahq.com/guides/select-rules/#exclude-a-rule).

4. Download the rules and build the guidance your agent reads:

   ```sh
   trailguide project sync
   ```

5. If you haven't already, [tell your agent to read the rules](https://trailguide.fabricahq.com/start-here/set-up-project/#5-give-the-rules-to-your-agent), then commit the `.trailguide/` directory.

## FAQs

### What does a rule look like?

A rule is a Markdown file. Its YAML frontmatter gives the rule a title, says when an agent should read it, and describes why it matters. Its body states one obligation, then gives implementation guidance, incorrect and correct examples, and the evidence a reviewer should look for. For a representative example, read [Reproduce bugs with regression tests](rules/practices/testing/test-bug-fixes-before-fixing.md).

Every rule in this library follows the Trail Guide [rule rubric and template](https://trailguide.fabricahq.com/reference/rule-authoring/).

### Do I have to follow every rule?

No. These rules are opinions on specific technologies and practices. In some cases, you may not be using that technology, or following that practice. In some cases, you may outright disagree with the rule.

Trail Guide is designed to allow importing whatever collection of rules you want, so you can import one rule from this library, or all of them.

### What if I find a mistake in a rule?

Open a pull request that fixes it. See [How do I contribute?](#how-do-i-contribute) for how to check your change before you submit it.

These rules come from Fabrica's own real-world experience, and yours may differ. If a rule is wrong or incomplete, we welcome the fix, and everyone who uses Fabrica Public Library benefits from it.

## How do I contribute?

Open a pull request!

Be sure to follow the [Trail Guide authoring rubric](https://trailguide.fabricahq.com/reference/rule-authoring/).

When you change, add, or retire a rule, record a change note in the same pull request with `trailguide library change`. The note says how large the change is (`major`, `minor`, or `patch`) and summarizes it in one line for the people deciding whether to update. For example:

```sh
trailguide library change practices/testing/cover-boundary-cases \
  --bump minor \
  --summary 'Add an example of testing the largest allowed input.'
```

A new rule leaves out `--bump`, and a retired rule uses `--retire`. See [Change rules after the first library release](https://trailguide.fabricahq.com/guides/version-rules/#change-rules-after-the-first-library-release) for how to choose the level and record each kind of change.

When you change a skill, edit its source in `skills/src/`, never `skills/dist/`, then rebuild the copies projects install and commit them with the source:

```sh
trailguide library build
```

Then validate the library from its root before you push:

```sh
trailguide library check
uv run .github/scripts/check-readme.py
```

The first command checks the rules, the skills and their built copies, and the change notes, and previews the next library release. The second checks that this README still lists every group and rule. Pull request checks run both.

Maintainers review changes in pull requests, then publish them to projects in the next library release. For the file format, see [Library format](https://trailguide.fabricahq.com/reference/library-format/).

## License and sources

The library is [MIT licensed](LICENSE.md), with copyright attributed to Fabrica Systems LLC.

Some rules adapt material from third parties, and others draw on official documentation. Adapted rules carry attribution in their metadata, and [NOTICE.md](NOTICE.md) preserves the required third-party notices. The curated pstack skills stay under pstack's own MIT license, and the skills forked from Matt Pocock's under his; NOTICE.md reproduces both.
