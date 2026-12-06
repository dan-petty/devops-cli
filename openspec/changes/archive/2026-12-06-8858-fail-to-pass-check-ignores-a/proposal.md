# Proposal: #8858

## Why
`devops test fail-to-pass` counts each changed `.py` file under `src/` as source code by its path. A pull request with a fix title that changes only comments, such as #8792 and #8823, then needs a test that fails on base. No such test exists, because a comment has no effect on behavior. The check stayed red until the owner changed the title, and a red check keeps a Service pull request from `devops pr ready`.

## What Changes
- A changed source file counts as source code only when its syntax tree (`ast`) differs between the merge base and the head. A change of comments or layout leaves the tree as it is.
- A file that is new, a file that does not parse and a change of a docstring keep counting as a change.
- The dry run lists the reads that compare the trees. The message, `docs/TESTING.md`, `CONTRIBUTING.md` and the workflow comment state the rule.

## Capabilities
- `ci-fail-to-pass`: the requirement "A fix that changes no source code needs no failing proof" now covers a change of comments or layout.

## Impact
A fix that changes code is as strict as before. A pull request that changes only comments of source files passes with no replay.

## Feasibility
`changed_tests` in `src/devops_cli/core/fail_to_pass.py` filled `source_files` by path only. Run on the real commits, the command now exits 0 with "The fix changes no source code" for the squash commits of #8792 and #8823. On main, #8792 asked for a replay: `0 failed on base` and "The fix changes no tests".

## Existing Tool Considered
The standard library `ast` module, through `parse_tests` and `is_file_changed` of `src/devops_cli/core/changed_tests.py`, which the gate already uses for test files (#3124, #6372). No new parser and no new dependency.
