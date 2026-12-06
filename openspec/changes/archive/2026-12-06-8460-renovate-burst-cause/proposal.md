# Proposal: #8460

## Why
`docs/CLUSTER.md:287` notes that Renovate `45.14.1` opened 11 pull requests between 20:18 and 20:21 UTC on 2026-11-23 despite the default `prHourlyLimit` of `2`, and ends with "The cause of the burst is not known." Six other hours showed more than 2 new Renovate pull requests, with no tracked root cause.

## What Changes
- Replace the unknown-cause text in the `The hourly limit` bullet of `docs/CLUSTER.md` with the verified root cause and primary source links in Renovate `45.14.1` (`lib/config/options/index.ts#L2610-L2616`, `lib/workers/repository/dependency-dashboard.ts`, `lib/workers/repository/update/branch/index.ts#L191-L195`, `lib/workers/repository/update/pr/index.ts#L565-L567`), plus the GitHub `userContentEdits` 100-entry window finding and the fact that Renovate has no preset option to force `prHourlyLimit` over selected Dependency Dashboard checkboxes.

## Capabilities
- Docs-only change (`skip_specs: true`); no behavioral or CLI code change.

## Impact
Operators reading `docs/CLUSTER.md` see the exact Renovate behavior and why `dan-petty/infra` needs no preset edit.

## Feasibility
Verified directly against `renovatebot/renovate@45.14.1` source code, Dependency Dashboard `#6030` `userContentEdits`, and pull request timelines (`#6854`, `#6913`, `#6917`–`#6919`, and November 29–December 3 bursts).

## Existing Tool Considered
Inspection of existing `renovatebot/renovate@45.14.1` source and GitHub API history; no tool needed.
