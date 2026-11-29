# Proposal: #4560

## Why
At each rollout of the roadmap Service, no replica receives incoming webhook deliveries for about 116 seconds, and GitHub does not redeliver failed deliveries automatically. A failed App hook delivery must be redelivered until it receives a 2xx answer or ages past GitHub's 3-day window.

## What Changes
- Add optional `token` Bearer authentication override to `GitHubSession.rest()`, `RestTransport.send()`, and `SessionGitHubAPI._exchange()` while keeping rate limiting, request budget admission, and `devops_cli_github_requests_total` accounting.
- Add App hook redelivery in `src/devops_cli/github/hook_redelivery.py` using App JWT (`GET /app/hook/deliveries` and `POST /app/hook/deliveries/{delivery_id}/attempts`), persisting cursor and pending failed `guid` entries in `redeliver.json` for up to 3 days, and setting `devops_cli_service_webhook_unresolved_deliveries`.
- Add the no-clone status-lane row `redeliver` with `DEFAULT_ROADMAP_REDELIVER_INTERVAL_MINUTES = 7` and `first_run_due=True`.
- Change `DeliveryLRUCache` and the webhook router to mark delivery IDs per consumer only after that consumer returns without raising, run all subscribed takers, and answer HTTP 500 if any target raised.
- Add a Grafana panel for `devops_cli_service_webhook_unresolved_deliveries` in `k8s/devops/dashboards/roadmap-service-telemetry.json` and update `docs/CLUSTER.md`, `docs/SERVICE_PATTERNS.md`, and ADR 0009.

## Capabilities

### Modified Capabilities
- `roadmap-service-webhooks`: Redeliver failed App webhook deliveries via App JWT and `GitHubSession.rest()`, track unresolved delivery identities in `redeliver.json` and Prometheus gauge `devops_cli_service_webhook_unresolved_deliveries`, and mark delivery IDs per consumer in the webhook router.

## Impact
- Webhook deliveries lost during Service rollouts or transient consumer errors are retried within 7 minutes without waiting for full reconcile sweeps or manually redelivering failed hooks.

## Feasibility
Confirmed against `src/devops_cli/github/session.py`, `src/devops_cli/github/session_transport.py`, `src/devops_cli/github/hook_deliveries.py`, `src/devops_cli/server/routes/webhooks.py`, and `src/devops_cli/roadmap/run.py`.

## Existing Tool Considered
`gidgethub` (Apache-2.0 AND MIT, in-use): provides REST framing and App JWT signing (`gidgethub.apps.get_jwt`), while selection, `redeliver.json` cursor/pending state, unresolved gauge reporting, and per-consumer router marking are implemented in-repo (~60,000 tokens / 3 hours initial build).
