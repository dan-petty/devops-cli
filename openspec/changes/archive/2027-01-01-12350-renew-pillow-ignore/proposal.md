# Proposal: #12350

## Why
The `uv audit` ignore entry of GHSA-rr9w-vmjp-9cg9 (`pillow`, severity medium) ends on 2027-01-03 (#12350). From one day before that date, `devops scan report` exits 1, so the check `Static Analysis` fails on each pull request.

## What Changes
The entry ends on 2027-01-05. No code changes, so the change has no spec delta.

## Capabilities
None. The scan report reads the date as before.

## Impact
The check passes until 2027-01-03. This is the last renewal that an agent can make: the entry is of 2026-12-22, and `SECURITY.md` permits 14 days in all. Issue #10969 tracks the bump of `pillow` and the removal of the entry. The change fits one pull request.

## Feasibility
**Premise verdict:** holds

Read on 2027-01-01: the newest release of `pillow` on PyPI is 13.0.0, which `uv.lock` pins. The advisory gives 13.0.0 as the last affected version and names no fixed version.

The branch `main` of `pillow` (13.1.0.dev0) holds the fix, in `DIV_I` and `MOD_I` of `src/_imagingmath.c`. Its `RELEASING.md` plans the next release for 2 January.

No file in `src` or `tests` uses `ImageMath`, the module with the fault.

`evaluate_ignore_expiry` with the day 2027-01-02 gives the exit code 1 for `pyproject.toml` of `main` and 0 for the changed file. With the changed file it gives 0 for 2027-01-03 and 1 for 2027-01-04.

## Existing Tool Considered
`uv audit` has the setting `ignore-until-fixed`, which holds the entry. No new tool is necessary.
