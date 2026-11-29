# Design

## Decisions
- **Use `GitHubSession.rest(..., token=jwt)`**: Sends `Authorization: Bearer <jwt>` through `SessionGitHubAPI._exchange` and `_request` using a request-scoped `ContextVar`, so rate-limit pacing, `RequestBudget` gating, and `devops_cli_github_requests_total` under `row="redeliver"` apply uniformly.
- **Cursor and pending map in `redeliver.json`**: Tracks newest seen delivery `id` alongside a pending `guid -> PendingDelivery` map. Any unseen 2xx attempt removes the `guid`, entries older than 3 days are dropped, and remaining unresolved guids trigger `attempts` POST requests for their newest failed attempt `id`.
- **Per-consumer delivery ID tracking in router**: Keys `DeliveryLRUCache` by `(delivery_id, consumer.name)` and records each consumer's ID only when `_deliver_to_consumer` succeeds, delivering to every subscribed taker and returning HTTP 500 if any raises.

## Rejected alternatives
- **Global delivery cache mark before consumer execution**: Previously prevented retrying a delivery if a consumer raised.
- **Standalone gidgethub client**: Bypassed session rate limiting, request budget, and GitHub request telemetry.
