# Design

## Decisions

- Store the maintenance pause in `valkey-roadmap` under key `roadmap:pause` with value equal to the canonical UTC ISO-8601 end time and Redis TTL equal to `ceil(until - now)` seconds, so expiry happens automatically even if no resume command runs.
- Gate only new runner Job launches during Service poll rounds (`service_poll_context`) while still letting Service polling reconcile running/completed Jobs and leaving manual CLI runs unblocked.
- Keep `devops ai quiesce` independent from `roadmap:pause` so AI gating and maintenance windows never interfere with one another.
- Expose `pause.until` on `GET /api/v1/status` and mount `status_router` on `create_service_app()` so operators can inspect the active window directly on the Service.

## Rejected alternatives

- Adopting Kueue `ClusterQueue`: adds cluster-wide queue dependencies and provides neither auto-expiry TTL nor Service status visibility.
- Stopping Service polling completely during a pause: prevents reporting completed Jobs and reconciling item labels/status.
- Reusing `devops ai quiesce`: conflates AI call throttling with Kubernetes runner Job creation.
