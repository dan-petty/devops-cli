## Why

The Service replaced per-repository webhooks with one GitHub App webhook (#4417) and reads failed deliveries through `GET /app/hook/deliveries` with an App JWT (#4118). No code reads `repos/<owner>/<repo>/hooks`, yet the Service metrics token sets still requested `repository_hooks: read`, and `docs/CLUSTER.md`, alert descriptions, docstrings, ADR 0059, and living specs still described per-repository hooks.

## What Changes

- Remove `repository_hooks: read` from `CONST_GITHUB_APP_METRICS_TOKEN_PERMISSIONS` (`src/devops_cli/config/constants.py`) and `ROW_TOKEN_PERMISSIONS[ServiceRow.METRICS]` (`src/devops_cli/github/app_installation.py`).
- Update `_run_metrics_adapter` docstring (`src/devops_cli/roadmap/run.py`), `RoadmapServiceWebhooksRejected` and `RoadmapServiceWebhookDeliveriesFailed` descriptions (`k8s/devops/monitoring/prometheus-rules-values.yaml` + `tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml`), and `docs/CLUSTER.md` (steps 1, 8, 12, Webhook route, Alerts, Go-live check step 3, Stop switch step 5).
- Record the out-of-date fact in the `## Status History` of ADR 0059 without modifying its accepted body.
- Update identity and onboard tests and living OpenSpec specs (`roadmap-service-alerts`, `github-app-identity`).

## Capabilities

### Modified Capabilities
- `roadmap-service-alerts`: Replace repository-hook delivery reads with the App-wide list read via App JWT, remove `The installation token reads the hooks`, and rename `Failed deliveries of the hooks warn` to `Failed App deliveries warn`.
- `github-app-identity`: Remove `repository_hooks` from the Service metrics installation token scenarios.

## Impact

- `src/devops_cli/config/constants.py`, `src/devops_cli/github/app_installation.py`, `src/devops_cli/roadmap/run.py`
- `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml`
- `docs/CLUSTER.md`, `docs/adr/0059-github-app-token-sets-and-write-guards.md`
- `tests/github/test_github_app_identity.py`, `tests/github/onboard/test_service_onboard.py`
