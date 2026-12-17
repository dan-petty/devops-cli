# Proposal: #10480

## Why

The warning alert `RoadmapServiceWebhookDeliveriesFailed` fires when more than 5 App webhook deliveries of one repository got no 2xx answer since the last read of the metrics row (#10480). The metrics row counts each failed delivery of its window, also one that a later 2xx attempt of the same delivery resolved. The `redeliver` row asks GitHub to send a failed App delivery again (#4560), so the alert can fire for failures that are already fixed. Alertmanager reported the alert as not firing when this run started; the cause stays.

Cause: the metrics row counts every failed App webhook delivery attempt of its window in `devops_cli_service_webhook_delivery_failures`, also a delivery that a later 2xx attempt of the same `guid` resolved, so the gauge of a repository stays above 5 after the `redeliver` row fixes the deliveries.

## What Changes

- The metrics row counts a failed App webhook delivery in `devops_cli_service_webhook_delivery_failures` only when no later delivery of the same `guid` got a 2xx answer. A failed delivery whose `guid` has an earlier 2xx answer and no later one counts. `HookDelivery` reads the `guid` of each item of `GET /app/hook/deliveries`.
- The description of `RoadmapServiceWebhookDeliveriesFailed` names the unresolved App webhook deliveries and the redeliver row, and still ends with `(docs/CLUSTER.md, Roadmap service)`. The expression `sum by (repo) (devops_cli_service_webhook_delivery_failures{job="roadmap-service"}) > 5` stays, so the alert fires only for unresolved failures of one repository and names the repository.
- The promtool case file of the group `roadmap-service-webhooks` expects the new description of the alert.
- `docs/CLUSTER.md` names unresolved deliveries for the gauge `devops_cli_service_webhook_delivery_failures`, in the Webhook route paragraph and in the row of the alert.
- The change alters a gauge that a person reads and an alert manifest that a consumer observes, so it carries a spec delta to `roadmap-service-alerts`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-service-alerts`: the metrics row counts only unresolved failed deliveries, and the description of `RoadmapServiceWebhookDeliveriesFailed` names the unresolved deliveries and the redeliver row.

## Impact

- Changed source: `src/devops_cli/github/hook_deliveries.py` (`HookDelivery`, `_failures_of`) and the docstring of `_run_metrics_adapter` in `src/devops_cli/roadmap/run.py`.
- Changed tests: `tests/github/test_hook_deliveries.py` and `tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml`.
- Changed manifest: `k8s/devops/monitoring/prometheus-rules-values.yaml`, the alert `RoadmapServiceWebhookDeliveriesFailed` and the comment above it.
- Changed document: `docs/CLUSTER.md`.
- No new dependency, setting, metric, alert, dashboard panel or credential. The gauge name, its `repo` and `code` labels and the alert expression stay.

## Feasibility

**Premise verdict:** holds

- `_failures_of` (`src/devops_cli/github/hook_deliveries.py:151`) counts each delivery of the repository with a status code outside 200-299 and reads no `guid`, and `HookDelivery` (`src/devops_cli/github/hook_deliveries.py:38`) holds `id`, `delivered_at`, `status_code` and `repository_id` only. A failure that a later 2xx attempt of the same `guid` resolved therefore still counts.
- The rule `RoadmapServiceWebhookDeliveriesFailed` holds the expression `sum by (repo) (devops_cli_service_webhook_delivery_failures{job="roadmap-service"}) > 5` (`k8s/devops/monitoring/prometheus-rules-values.yaml:384`), and its description says "got no 2xx answer since the last read of the metrics row" (`k8s/devops/monitoring/prometheus-rules-values.yaml:390`).
- GitHub documents `guid` on each item of `GET /app/hook/deliveries`, and the `redeliver` row of this repository already reads it from the same route (`src/devops_cli/github/hook_redelivery.py:49`, `AppDelivery.guid`). Sample source: https://docs.github.com/en/rest/apps/webhooks#list-deliveries-for-an-app-webhook
- The two validators of this change ran on this tree with the setup commands of `CONTRIBUTING.md`: `uv run pytest -n 4 tests/github/test_hook_deliveries.py` passed 8 tests, and `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -k test_promtool_accepts_every_alert_rule` passed 1 test.
- Census of the change folders on this tree: `git grep -l RoadmapServiceWebhookDeliveriesFailed -- openspec/changes/archive | wc -l` gives 11 archived changes, and the newest of them is `openspec/changes/archive/2026-12-14-7038-remove-repo-hook-text-perm`, which renames the alert requirement and removes the hooks token and changes no counting rule. None of the 11 fixes the cause. `ls openspec/changes/*/specs/roadmap-service-alerts/spec.md` gives 1 file, the delta of this change, so no other active change holds a delta of `roadmap-service-alerts`.

## Existing Tool Considered

The alternatives check of 2026-12-17 found no open tool or library that monitors GitHub App webhook delivery failures or retries failed deliveries. The change builds no tool and adds no code of its own: it edits `_failures_of` and `HookDelivery` of `src/devops_cli/github/hook_deliveries.py`, one annotation of `k8s/devops/monitoring/prometheus-rules-values.yaml`, and their tests and documents. Written cost of the build: none, because the change adds no tool to keep. Internal code deleted: none.
