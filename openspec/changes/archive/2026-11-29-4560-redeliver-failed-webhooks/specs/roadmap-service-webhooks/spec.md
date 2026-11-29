## ADDED Requirements

### Requirement: Redeliver failed App webhook deliveries via App JWT
The `redeliver` status-lane row SHALL list recent `/app/hook/deliveries` through `GitHubSession.rest()` using an App JWT, track cursor and pending `guid` entries in `redeliver.json` for up to 3 days, clear any `guid` on a later 2xx attempt, and request redelivery for remaining unresolved `guid` identities.

#### Scenario: Failed delivery retried until later 2xx or 3-day expiry
- **WHEN** `GET /app/hook/deliveries` returns a failed `guid` younger than 3 days with no later 2xx attempt
- **THEN** `redeliver_failed_deliveries` sends one `POST /app/hook/deliveries/{delivery_id}/attempts` with `Authorization: Bearer <jwt>`, keeps it in `redeliver.json` across cursor advances, and drops it once a 2xx attempt arrives or after 3 days

### Requirement: Schedule redeliver row and expose unresolved gauge
The Service SHALL schedule `redeliver` as a no-clone status-lane row (`first_run_due` true, interval `DEFAULT_ROADMAP_REDELIVER_INTERVAL_MINUTES = 7`), set `devops_cli_service_webhook_unresolved_deliveries` to the pending count (0 on 404 or empty list), and chart it on the telemetry dashboard.

#### Scenario: No App webhook returns 404
- **WHEN** `GET /app/hook/deliveries` returns HTTP 404 or an empty list
- **THEN** the row returns cleanly without sending redelivery requests and sets `devops_cli_service_webhook_unresolved_deliveries` to 0

### Requirement: Per-consumer webhook delivery marking and 500 on consumer error
The webhook router SHALL hand a delivery to every subscribed taker, record the `(delivery_id, consumer.name)` entry in `DeliveryLRUCache` only after that consumer target returns without raising, and answer HTTP 500 if any consumer target raised.

#### Scenario: One of two consumers raises on delivery
- **WHEN** a signed delivery reaches two subscribed consumers and the first raises
- **THEN** both consumers run, the route answers HTTP 500, and a retry with the same delivery ID invokes only the consumer that raised
