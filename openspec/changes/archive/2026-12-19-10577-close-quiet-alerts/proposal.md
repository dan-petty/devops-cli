# Proposal: #10577

## Why
The Service opens an issue for each alert and closes it only when the stage job finds a merged fix. On 2026-12-18, 8 of 19 alert issues stayed open although their alert was quiet for 24 hours or more.

## What Changes
- The incident step closes an open alert issue as completed when `max_over_time(ALERTS{alertname="<Name>"}[24h])` gives no series, the same query for `Watchdog` gives one, no open pull request closes the issue, and no person reopened it in the last 24 hours.
- The close comment names the query.
- `GitHubClient.last_reopened_at` reads the reopen time.

## Capabilities
- `incident-quiet-alert-close` (new).

## Impact
Mode `on` of the incident step with `prometheus.url` set.

## Feasibility
`PrometheusClient` and the issue search of the incident job exist.

## Existing Tool Considered
None found for this close (alternatives check of 2026-12-18).
