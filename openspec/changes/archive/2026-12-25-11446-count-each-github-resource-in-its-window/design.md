# Design

## Context

`RequestWindows` in `src/devops_cli/roadmap/shared_state.py` keeps the moving windows. `GitHubRateLimiter.acquire` calls it through the request gate before each request, and it knows the resource from `detect_resource`. See `proposal.md` for the measured cost.

## Goals / Non-Goals

**Goals:**

- A request waits only for the window of its own resource.
- The windows of the requests that make content do not change.
- The metrics, the alert and the skip of the sweep keep their meaning.

**Non-Goals:**

- A limit for each resource of its own. GitHub gives `core` and `graphql` the same limit, and the headers of GitHub pace the search, which has a limit of one minute.
- Fewer requests. Other issues do that.

## Decisions

### The resource is the scope of the window

The key of a window is `roadmap:v1:limits:LIMITER/<installation>/<scope>/<limit>/1/<granularity>`. The scope `all` becomes the resource: `core/hour`, `graphql/hour`. A line of a long wait then names the resource that is full.

`clear` deletes the window of each name in `CONST_GITHUB_RATE_LIMIT_RESOURCES`, by its exact key, because the ACL users may not run `KEYS`.

### A place that was taken before a lock is a place of `core`

`pre_admitted_requests` takes the places of the `GET` and the `PATCH` of a job record before the writer takes the record lock. Both are REST requests. So only a `core` request uses such a place. A GraphQL request inside the block asks the gate, as each other request does.

### The budget is the window of `core`

`core` is the resource that comes near its limit. `spent`, `remaining_ratio` and `devops_cli_service_budget_spent_requests` read it. A request of another resource does not change the metric.

### The old key ends by itself

The first pods of the new release start with empty windows, while the last pods of the old release still count in `all/hour`. Until the last old pod ends, the installation can send more than the setting. An implement Job can run for 4 hours. GitHub permits 5,000 requests, the headers of GitHub pace each pod, and `limits` gives the old key a time to live of one hour. ADR 0021 accepts the same effect for a release with a new key name.

## Rejected alternatives

- **Raise `service.github_requests_per_hour`.** The limit protects `core`, which reached 4,167 of 5,000 requests. A higher value for all requests can use the full limit of `core`.
- **Count a GraphQL request with the cost that GitHub reports.** The cost is known only after the answer, and `limits` has no change of a place that was taken.
- **No window for GraphQL and search.** A loop in one job can then use the full limit of the installation, and each other job fails.

## Risks / Trade-offs

- [`core` gets the places that GraphQL and search used] → the jobs can send up to 4,000 counted `core` requests in one hour. GitHub counted 4,167 at most while the window was shared, so some requests do not count in the window. The rate limit headers of GitHub still pace each pod before its limit.
