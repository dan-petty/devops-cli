# Proposal

## Why

Issue #12359: the `watch` row fails for a full repository when one open pull request has a commit status. GitHub gives `null` for a commit status, because the App of the Service has no permission for statuses. `_latest_contexts` raises `'NoneType' object has no attribute 'get'` on this node.

Since #12237, the row reads the checks of every open pull request. Renovate writes the commit status `renovate/artifacts` on its pull requests in one repository. So the row failed there in 33 rounds between 2026-12-31 06:27 UTC and 2027-01-01 01:36 UTC. After six failed rounds, the Service stops the row for one hour. In this time, no pull request of the repository gets a review, a fix Job or the ready mark.

## What Changes

- The row leaves out a node that is `null`, in one function for the two places that read the rollup.
- A head whose rollup holds only such nodes reads as "no checks reported". It does not read as green.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-watch-row`: the new requirement "A commit status that the App cannot read is no check".
- `roadmap-renovate-repair`: the scenario "A failed commit status" names its condition.

## Impact

- `src/devops_cli/roadmap/watch_row.py`.
- With no `statuses` permission, the Renovate repair round cannot see a failed commit status. A pull request that is red only because of `renovate/artifacts` gets no issue. This was so before the change too, because the round failed.

## Feasibility

**Premise verdict:** holds

- The four new test cases fail without the change, with the error of the live log.
- The head of the open Renovate pull request in that repository holds the commit status `renovate/artifacts`, and a user token reads the same rollup with a `StatusContext` node and no `null`.
- `read_check_runs` names the missing permission (#2865) and reads the check runs only.

## Existing Tool Considered

None. The change corrects the reader of the project. The permission `statuses: read` of the App is the other repair, but only a person can grant it, and the row needs no commit status.
