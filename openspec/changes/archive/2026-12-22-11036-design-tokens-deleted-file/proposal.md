# Proposal: #11036

## Why
The job `Design Tokens` builds the token outputs and compares them with git. It passes when the build removes a committed output. `git add --intent-to-add` stages the removal of a tracked file, so `git diff` of the working tree shows no difference.

## What Changes
- The step `Check the Committed Token Outputs` of `.github/workflows/design-tokens.yml` runs `git add` with `--ignore-removal`. The index entry stays, and the diff shows the file as deleted.
- A test in `tests/invariants/test_workflow_contracts.py` takes the script of the step from the workflow and runs it in a git repository.
- `docs/DESIGN.md` and `docs/SDLC.md` name the differences that fail the job.

The capability `design-tokens` had no requirement for this check, so the change adds one.

## Capabilities
- `design-tokens` (modified): the new requirement `CI compares the committed token outputs with the build`.

## Impact
A pull request whose token build removes a committed output fails `Design Tokens`. Each other result of the job stays the same.

## Feasibility
- The premise: in a git repository with one committed output, the old script gave exit 0 after the removal of the file. The new script gave exit 1 and named the file (git 2.55.0).
- `make web-ui-check` uses the same option for the UI bundle (`Makefile`, #10939).

## Existing Tool Considered
`git add --ignore-removal` is a standard option of git. The change adds no comparison code.
