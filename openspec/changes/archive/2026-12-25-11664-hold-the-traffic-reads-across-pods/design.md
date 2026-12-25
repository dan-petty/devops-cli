# Design

## Decision

`get_repository_traffic_metrics` takes its mapping from one place. For the ACL user `sweep` it is a `TieredMapping` with the TTL of the hold, and for each other process it is the `TTLCache` that it has now. The value is the `TrafficSummaryMetric` as JSON. A release that changes the model gives another schema key, so an old value is a miss.

A traffic that GitHub refuses to the token is held too, as in one process before. After an operator grants the permission, the row reads the traffic in the next hour.

## Rejected alternatives

- The store `valkey-roadmap`, which `install_shared_windows` uses. ADR 0047 gives it the locks and the budget keys of the jobs, and `valkey-devops` stays the cache that can evict a key. Its ACL user `sweep` has no pattern for a traffic key, so the change would need a new grant and a push of the ACL secret.
- The shared tier for each process. ADR 0071 item 8 lets only the user `sweep` put the data of a private repository in it, and the other users cannot write `valkey:roadmap:*`.
- A JSON file on the claim `roadmap-service-home`, which the pod mounts. It needs its own expiry, its own lock and its own read of a damaged file, and `TieredMapping` has these. A row that leaves the claim, as `roadmap-intake` did (#4567), would lose the hold.
