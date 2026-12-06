# Design

## Decisions
- Document in `docs/CLUSTER.md` (`The hourly limit (#8460)`) that selecting Dependency Dashboard checkboxes (`Create all awaiting schedule PRs`, `Create all rate-limited PRs`, `Approve all pending PRs`, or individual branch boxes) sets `dependencyDashboardChecks[branchName]`, causing both `branch/index.ts#L191-L195` and `pr/index.ts#L565-L567` to bypass `prHourlyLimit` (along with `schedule`, `dependencyDashboardApproval`, and closed-PR suppression).
- Document why `#6030`'s `userContentEdits` GraphQL list showed no `dan-petty` edit before `2026-11-28`: GitHub caps `userContentEdits` at `100` entries (creation edit plus newest 99 edits).
- File no issue in `dan-petty/infra` because Renovate exposes no preset option to apply `prHourlyLimit` to dashboard-checked updates.

## Rejected alternatives
- Filing a `dan-petty/infra` preset issue when no setting exists to disable the dashboard checkbox bypass.
