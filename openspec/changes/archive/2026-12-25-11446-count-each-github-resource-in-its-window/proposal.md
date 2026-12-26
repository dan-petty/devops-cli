# Proposal

## Why

The jobs of the roadmap Service wait too long for the shared request window, and a slow sweep then ends at its deadline of 600 seconds. The window `all/hour` counts each GitHub request. GitHub does not: it has one limit for the REST API (`core`), one for GraphQL and one for the search. So a GraphQL request takes a place that a REST request then waits for (#11446).

Measured over 24 hours on 2026-12-24 and 2026-12-25, with a window of 4,000 requests:

| Resource | Requests of the jobs in one hour | Limit of GitHub |
| --- | --- | --- |
| `core` | up to 4,167 | 5,000 in one hour |
| `graphql` | about 616 sent, 417 counted by GitHub | 5,000 in one hour |
| `search` | about 130 | 30 in one minute |

GraphQL and search requests take 19 % of the window. The jobs waited 2,000 to 11,500 seconds for it in most hours.

## What Changes

- Each rate-limit resource of GitHub gets its own window of one hour in `valkey-roadmap`. The setting `service.github_requests_per_hour` is the limit of each one.
- The request gate gets the resource of the request, which the rate limiter already knows.
- The windows of the requests that make content count each such request as before, whatever its resource is.
- `spent`, `remaining_ratio`, the metric of the spent budget and the near-cap skip of the sweep read the window of `core`. The alert `RoadmapServiceGitHubRequestsHigh` keeps its meaning.
- The alert `RoadmapStageGitHubRequestsHigh` compares only the `core` requests of a stage Job with the limit.
- The counter of the holds adds 1 for each hold of a window, also when a request of another resource passes during the hold.
- `GET` of the budgets in the read API gives one row for each resource, such as `core_per_hour`, in place of `all_per_hour`.

## Capabilities

### Modified Capabilities

- `roadmap-state/coordination`: the windows of an installation and the line of a long wait.
- `roadmap-sweep`: the near-cap skip and the key in the scenario of the cleanup.
- `roadmap-service-limits`: the spent requests are the ones of `core`, a hold of a window counts one time, and the budget holds for each resource.
- `roadmap-stage/job`: the request alert of the stage Jobs reads `core`, and the end line names the REST requests.
- `roadmap-task-row`: the scenario of one spent read names the resource `core`.

## Impact

- Code: `src/devops_cli/roadmap/shared_state.py`, `src/devops_cli/github/rate_limiter.py`, `src/devops_cli/server/roadmap_reader.py`, `src/devops_cli/config/constants.py`, and the text of one setting.
- Documents: `docs/CLUSTER.md`, `docs/SERVICE_PATTERNS.md`, the generated `docs/CONFIGURATION.md` and `docs/ENV_VARS.md`, and one status line in ADR 0021 and ADR 0047.
- Cluster: the Valkey ACL permits `roadmap:v1:limits:*`, so it does not change.

## Existing Tool Considered

The library `limits` stays. Its key takes one more identifier, and the change gives it the resource in place of the fixed word `all`.
