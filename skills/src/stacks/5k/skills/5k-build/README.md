# 5K Build

Hand an agent one planned slice of work, such as a feature, an improvement, or a bug fix, and come back to a result you can check. `5k-build` follows the Build stage of [the Fabrica book](https://fabricahq.com/book).

The agent:

1. Settles a done condition it can run, such as the tests for the new behavior passing and the flow working on the running app.
2. Compares two interfaces for each consequential boundary the plan left open, and records its choice.
3. Works in small units that each end verified, writing a failing test first for a bug.
4. Decides reversible calls itself and logs each one, stopping only before an action no one can undo, such as a deploy or a force-push.
5. Proves the result on the running app, using the project's verification skill when it has one.
6. Has a second agent review its decision log, then writes a summary of what it built, the evidence, and each decision the plan didn't settle.

It applies five of this library's code-design and testing rules, and calls [show-me-your-work](../../../../skills/show-me-your-work/) and seven pstack principles, which install with it.

5k-build is a fork of [pstack's](https://github.com/cursor/plugins/tree/main/pstack) `poteto-mode` skill by Lauren Tan. It takes poteto-mode's Feature and Autonomous run playbooks and turns them into one Build stage skill that works in any agent harness.
