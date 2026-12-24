# Proposal: #11235

## Why
The `uv audit` ignore entry of GHSA-rr9w-vmjp-9cg9 (`pillow`, severity medium) ends on 2026-12-25. From one day before that date, `devops scan report` exits 1, so the check `Static Analysis` fails on each pull request.

## What Changes
The entry ends on 2026-12-28. No code changes, so the change has no spec delta.

## Capabilities
None. The scan report reads the date as before.

## Impact
The checks pass again until 2026-12-26. Issue #10969 tracks the bump of `pillow` and the removal of the entry.

## Feasibility
On 2026-12-24 the newest release of `pillow` on PyPI is 13.0.0. The advisory gives 13.0.0 as the last affected version and names no fixed version.

## Existing Tool Considered
`uv audit` has the setting `ignore-until-fixed`, which holds the entry. No new tool is necessary.
