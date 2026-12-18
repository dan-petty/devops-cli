# Tasks

## 1. Count only unresolved failed App deliveries

Kind: behavior. Reads: `src/devops_cli/github/hook_deliveries.py`, `src/devops_cli/github/hook_redelivery.py`, `tests/support/fakes/github.py`. Changes: `tests/github/test_hook_deliveries.py`, `src/devops_cli/github/hook_deliveries.py`, `src/devops_cli/roadmap/run.py`.

- [x] 1.1 Write the failing tests in `tests/github/test_hook_deliveries.py`: the fake `_AppHookDeliveriesFake.seed` takes the `guid` of each delivery and each existing case keeps a distinct `guid` for each delivery; the first test serves the documented item of `GET /app/hook/deliveries` (the `Sample source` of the design), so the read proves that `HookDelivery` validates the documented shape; one test seeds a failed 403 delivery with the `guid` `g1`, a failed 403 delivery with the `guid` `g2` and a later 202 delivery with the `guid` `g2` and asserts that the gauge of `example/app` and code `403` is 1; one test seeds a 202 delivery with the `guid` `g1` and a later failed 502 delivery with the `guid` `g1` and asserts that the gauge of `example/app` and code `502` is 1.
  - Verification: `$ uv run pytest -n 4 tests/github/test_hook_deliveries.py`
- [x] 1.2 Add the field `guid: str` to `HookDelivery`, and count in `_failures_of` a failed delivery only when the list holds no delivery of the same `guid` at a newer position with a 2xx status code. Name the unresolved deliveries in the docstring of `_run_metrics_adapter` of `src/devops_cli/roadmap/run.py`.
  - Verification: `$ uv run pytest -n 4 tests/github/test_hook_deliveries.py`

## 2. Name the unresolved deliveries in the alert

Kind: manifests. Changes: `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml`.

- [x] 2.1 Change the `description` of `RoadmapServiceWebhookDeliveriesFailed` to name the unresolved App webhook deliveries and the redeliver row, and keep the ending `(docs/CLUSTER.md, Roadmap service)`. Keep the expression `sum by (repo) (devops_cli_service_webhook_delivery_failures{job="roadmap-service"}) > 5` and the `summary` as they are, and say unresolved in the comment above the alert. Change the expected `description` of the two alert cases and the header comment of the promtool case file of the group `roadmap-service-webhooks` to the same text.
  - Verification: `$ uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -k test_promtool_accepts_every_alert_rule`

## 3. Documents

Kind: documents. Changes: `docs/CLUSTER.md`.

- [x] 3.1 Name the unresolved failed deliveries of a repository in the description of `devops_cli_service_webhook_delivery_failures` (step 12), in the Webhook route paragraph, and in the row of `RoadmapServiceWebhookDeliveriesFailed` of the Alerts table.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release that holds this change runs in the Service and the metrics row has run one interval after a round of the `redeliver` row, run `uv run devops prometheus query 'sum by (repo) (devops_cli_service_webhook_delivery_failures{job="roadmap-service"}) > 5'` and post its value in one comment on #10480. The check passes when the query returns no repository, because a failed delivery that a later 2xx attempt of the same `guid` resolves no longer counts.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
