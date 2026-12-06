# Proposal: #8461

## Why
`docs/CLUSTER.md:51` tells operators to check the GitHub App webhook configuration and deliveries with `uv run devops gh api app/hook/config` and `uv run devops gh api 'app/hook/deliveries?per_page=100'`, and `openspec/specs/roadmap-service-deployment/spec.md:137` uses the same deliveries read in the scenario "A release of the Service". Both commands always fail with HTTP 401 `A JSON web token could not be decoded`, because `devops gh api` sends the login token of `gh` while GitHub `/app/...` endpoints require an App JWT.

## What Changes
- Update `docs/CLUSTER.md` step 8 so checking the App webhook configuration points to row 12 of `uv run devops repos onboard <repo>` (`Webhook`, which calls `app_webhook_config` with the Service App JWT), and checking failed deliveries points to the `devops_cli_service_webhook_delivery_failures` gauge via `uv run devops prometheus query`.
- Modify requirement `The Service rolls with a surge release` in `roadmap-service-deployment` so scenario `A release of the Service` replaces `uv run devops gh api 'app/hook/deliveries?per_page=100'` with `uv run devops prometheus query 'max_over_time(devops_cli_service_webhook_delivery_failures{code=~"5.."}[2h])'`, returning no sample above 0 (empty result passes).

## Capabilities
- `roadmap-service-deployment`: Replace the failing `/app/hook/deliveries` check in `A release of the Service` with a Prometheus range check on `devops_cli_service_webhook_delivery_failures`.

## Impact
Operators and release checks use working App-JWT-backed and telemetry-backed commands without adding duplicate JWT logic to `devops gh api`.

## Feasibility
Confirmed in source and cluster: `devops prometheus query 'max_over_time(devops_cli_service_webhook_delivery_failures{code=~"5.."}[2h])'` exits 0 (`No results.`), and `docs/repos/onboard.md:70` documents row 12 reading `GET /app/hook/config` with the Service App JWT.

## Existing Tool Considered
Reuses existing `devops repos onboard` row 12 and `devops prometheus query` on `devops_cli_service_webhook_delivery_failures`; no new code required.
