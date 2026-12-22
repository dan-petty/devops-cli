# Proposal: #11055

## Why
The job `Design Tokens` passes a committed token output that no config and no `cat` line writes. `make design-tokens` only writes files, so the build does not touch such a file and git shows no difference. The package then ships CSS or JSON that no source builds.

## What Changes
- The target `design-tokens` of the `Makefile` deletes its outputs before it builds them: `docs/assets/css/tokens-*.css`, `src/devops_cli/design/tokens-*.css`, `src/devops_cli/design/tokens-*.json` and `src/devops_cli/design/hosted/*.css`.
- A test in `tests/invariants/test_workflow_contracts.py` runs the delete line of the target on a copy of the two folders.
- `docs/DESIGN.md` states the new behavior and the command that restores the outputs after a failed build.

## Capabilities
- `design-tokens` (modified): the requirement `CI compares the committed token outputs with the build`.

## Impact
A pull request that leaves a stale token output fails `Design Tokens`, and the log names the file. A build that fails leaves outputs deleted, where the old target left them unchanged. `git restore` gives them back.

## Feasibility
- The premise: with one stale file in the index, the old target and the script of the step `Check the Committed Token Outputs` gave exit 0.
- With one stale file for each of the four patterns, the new target and the script gave exit 1 and named the four files.
- With no stale file, the new target wrote each output again, equal to git, and the script gave exit 0.
- A broken config and a missing `style-dictionary` each gave exit code 2 of `make` and an error line.

## Existing Tool Considered
Style Dictionary 5.8.1 has the command `clean`. It deletes only the files that a config names, so it does not delete a stale file. `rm -f` does it in one line.
