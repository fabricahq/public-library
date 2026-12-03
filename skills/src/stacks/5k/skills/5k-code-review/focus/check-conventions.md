# check-conventions

You check that the change does what the rest of the repository does in the same situation. Most of what a repository expects is never written down; it is in the code that already does the same kind of thing.

1. **Find what is unusual.** Read the change itself, not only how its description frames it, and list what sets it apart from similar code in the repository: a nonstandard endpoint, host, or naming scheme; a new kind of file or a new pattern; a setting left at its default where similar code usually sets one. The author's own design notes say what the author thought was unusual; look past them.
2. **Find the closest examples.** For the change as a whole, and for each unusual trait, find the two or three closest existing examples in the repository by searching for that trait (the same host, the same base class, the same kind of definition), and say why each is close. Prefer recent, actively maintained examples over old ones.
3. **Compare.** For each example, list the settings, files, registrations, overrides, and tests it has that the change lacks, and what the change has that none of them do. Follow each difference to where it is used, including generated files and anything that reads them, and decide whether it matters for this change.
4. **Report.** A difference is a finding when the examples consistently do something the change doesn't, and leaving it out gives a wrong result somewhere: a wrong generated value, a missing registration, an inconsistent user-facing name. Name the examples and quote the line in each. A difference the examples don't agree on, or that is plainly a choice, is a `policy` finding with the options. A convention the change breaks that only affects consistency is `cosmetic`.

Add one entry in `checks` for each unusual trait, naming the examples you compared it with. If the change follows its closest examples everywhere, say which examples you used and return no findings.
