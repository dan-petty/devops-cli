# Design

## Decisions
- Watch `event="issues"` with `outcome!="rejected"` using `sum(increase(...[6h])) == 0 or absent(...)`: `increase()` detects a zero-initialized flat series after route startup (#3495) and preserves pre-restart increments across counter resets, while `absent()` fires if no matching series exists (for instance when `/metrics` scrape stops).
- Watch `issues` rather than low-frequency events like `release` or `pull_request_review` so quiet periods do not cause false positives.
- Set severity to `warning` to match the other webhook alerts and document both GitHub App subscriptions (#7944) and the `/metrics` scrape in `docs/CLUSTER.md` and alert annotations.

## Rejected alternatives
- Watching all events in `CONST_ROADMAP_WEBHOOK_EVENTS`: sparse events such as `release` can remain idle over 6 hours normally.
- Using only `absent_over_time()` or only `increase() == 0`: each misses one of the two failure modes (flat zero series vs missing series).
- Polling GitHub App hook deliveries from new Service code: duplicates telemetry already carried by `devops_cli_service_webhook_deliveries_total` and adds code to maintain.
