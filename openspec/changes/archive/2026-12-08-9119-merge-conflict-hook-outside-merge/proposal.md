# Proposal: #9119

## Why
Three files on `main` hold a stray git conflict marker line: `docs/TESTING.md:275`, `openspec/specs/roadmap-alternatives/comment/spec.md:235` and `openspec/specs/roadmap-alternatives/inventory/spec.md:87`. The hook `check-merge-conflict` did not stop them, because it returns 0 when the repository is not in a merge (`pre_commit_hooks/check_merge_conflict.py:37`, v6.0.0). A rebase in code is not a merge state.

## What Changes
- `.pre-commit-config.yaml` gives `check-merge-conflict` the argument `--assume-in-merge`, so it checks each file outside a merge too.
- The 3 marker lines are deleted.

## Capabilities
None. The change fixes a hook argument and 3 lines of text, and adds no behavior to the product.

## Impact
A commit that holds a line that starts with a conflict marker fails the hook. No tracked file outside the 3 lines holds such a line.

## Feasibility
`uv run pre-commit run check-merge-conflict --files docs/TESTING.md` printed `Passed` on `main` with the marker in the file. With the argument, the hook fails on a file that holds `<<<<<<< HEAD`.

## Existing Tool Considered
pre-commit-hooks `check-merge-conflict`, already in the configuration, with its own `--assume-in-merge` option. No build.
