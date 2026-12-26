# Design

## Decisions
- The query compares `max_over_time(timestamp(x)[$__range:1m])` of each series with the maximum of its repository, and keeps the last value of the newest one. `max by (repo)` then drops the labels of the pod.

## Rejected alternatives
- `max by (repo) (last_over_time(x[$__range]))`. It takes the largest value of all pods in the range: 9 and not 4 in the promtool case.
- A fixed window of 1 hour, as the panel of the suspended rows has. The row `alternatives` runs each 239 minutes when it has no backlog, so the panel would show no data for most of that time.
