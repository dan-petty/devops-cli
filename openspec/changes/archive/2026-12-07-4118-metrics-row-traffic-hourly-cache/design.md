# Design

## Decisions

### The traffic read is held in the process for 1 hour

`get_repository_traffic_metrics` keeps the last complete `TrafficSummaryMetric` of a repository in a `TTLCache` of 1 hour, keyed on the repository name, with the clock seam `devops_cli.core.clock.monotonic` as the timer. One pod runs the rows, so the hold needs no state record. A read is complete when `repos/<repo>` and each traffic endpoint gave an answer, or when GitHub refused the traffic to the token. A read with a failure that is not a refusal is not held, so the next round asks again.

### The delivery list is held for the interval of the row

`hook_deliveries` holds the pages of `GET /app/hook/deliveries` for 13 minutes, keyed on the App. The list is App-wide, so one read serves each repository. A held read records the oldest time it covers: `since` when it met an older delivery or the list ended, the oldest delivery when the page cap cut it. A repository that counts from an earlier time gets a new read.

### The repository of a delivery comes from `repository_id`

The list item holds `repository_id`. The row finds the id of the repository in the traffic report (`repos/<repo>` field `id`), so it sends no detail request. An id of 0, which means that the read of the repository gave no answer, raises `GitHubOperationError`, and the row fails and tries again, as for a failed read of the hooks (#4052).

### A repository counts from the time of the read that served it

`_read_at` holds the time of the read that served the repository, not the time of its round. A delivery that arrived after a shared read and before the round of the repository is then inside the window of the next read.

### The check after the rollout

`docs/CLUSTER.md` step 12 gives the query `sum(increase(devops_cli_github_requests_total{job="roadmap-service", row="metrics", status="none"}[24h])) / 24 / count(count by (repo) (increase(devops_cli_github_requests_total{job="roadmap-service", row="metrics"}[24h]) > 0))` and the limit 15. An agent runs it 24 hours after the rollout and comments the value.

## Rejected alternatives

- A state file in the data directory. It adds a second writer and a state record for values that a restart may drop with no harm.
- No cache for the traffic. The 5 reads stay about 19.6 of the 27.0 status `none` requests an hour for each repository.
- Keep the detail read for each failed delivery. One failed delivery costs one read for each watched repository, and the list item already holds `repository_id`.
- Read the list once an hour. The gauge would report failures older than its window of 15 minutes.
- A fallback detail read when the id is unknown. It keeps the old code path beside the new one for a read that fails rarely and is asked again in the next round.
- A limit of 288 for the whole row. It fails when the Service watches more repositories.
