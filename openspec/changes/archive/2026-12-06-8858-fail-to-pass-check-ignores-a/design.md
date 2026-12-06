# Design

## Decisions
- `changed_tests` keeps a source path only when `_source_syntax_changed` is true. The function reads the head from the working tree for `HEAD`, else from the revision, and reads the merge base only when the head holds the file.
- `is_file_changed(parse_tests(base), parse_tests(head))` compares the dumps of the two trees. It treats a new file and a file that does not parse as changed, so the check never passes on a file that it cannot read.
- A docstring is a constant in the tree, so a change of a docstring counts as a change. This keeps the rule simple and strict.
- The dry run plan lists the extra `ls-tree` and `cat-file` reads, so the plan and the real run keep the same order.

## Rejected alternatives
- Retitle the pull request by hand: it hides the cause and costs a Service run each time.
- Skip the check for a path list such as `.ast-grep/`: a comment change of a `.py` file would still fail.
- Parse tokens with `tokenize` and drop comments: `ast` gives the same answer and the gate already uses it.
