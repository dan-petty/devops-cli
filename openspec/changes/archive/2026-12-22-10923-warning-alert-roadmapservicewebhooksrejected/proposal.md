# Proposal

## Why

The warning alert `RoadmapServiceWebhooksRejected` fired on 2026-12-21 for 23 minutes with 64 rejected webhook deliveries in 15 minutes (#10923). The alert counts every refusal of the public webhook route in `devops_cli_service_webhook_deliveries_total{outcome="rejected"}` (`k8s/devops/monitoring/prometheus-rules-values.yaml:391-398`). A forged or unsigned delivery also counts as `rejected` (`src/devops_cli/server/routes/webhooks.py:693-734`, `:793-794`, `:998-1002`), and GitHub does not record it. A flood of forged deliveries can also start a new label set of the counter (`k8s/devops/monitoring/prometheus-rules-values.yaml:382-388`).

Cause: forged or unsigned deliveries to the public webhook route increment the local rejection counter, which GitHub does not record, so `RoadmapServiceWebhooksRejected` fires even while GitHub App deliveries succeed. The existing `RoadmapServiceWebhookDeliveriesFailed` alert in the same group fires on GitHub's record of unresolved failed deliveries of one repository, which shows a secret mismatch or another failed App delivery (`k8s/devops/monitoring/prometheus-rules-values.yaml:404-411`). The change removes the alert on the local counter and keeps the counter.

## What Changes

- Remove the alert rule `RoadmapServiceWebhooksRejected` from the rule group `roadmap-service-webhooks` in `k8s/devops/monitoring/prometheus-rules-values.yaml`. Keep the group, the alerts `RoadmapServiceWebhookDeliveriesFailed` and `RoadmapServiceWebhookEventMissing`, and the counter `devops_cli_service_webhook_deliveries_total` with its `rejected` outcome. Change the group comment to state why the local counter has no alert.
- Change the description of `RoadmapServiceWebhookDeliveriesFailed` to say that the Cloudflare edge answers before the route, and remove its reference to `RoadmapServiceWebhooksRejected`. Its expression, threshold `> 5`, `for: 0m`, severity and label `repo` stay.
- Update `tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml`: replace the firing cases of `RoadmapServiceWebhooksRejected` with a case that has the local rejection counter above 20 in 15 minutes and `devops_cli_service_webhook_delivery_failures` at zero, and expects no firing series for `RoadmapServiceWebhooksRejected`; add a case with `devops_cli_service_webhook_delivery_failures` above 5 with code `401` for one repository that expects `RoadmapServiceWebhookDeliveriesFailed` with the label `repo`; update the expected description in the firing cases.
- Update the spec deltas of `roadmap-service-alerts` and `roadmap-service-counters`: remove the `RoadmapServiceWebhooksRejected` requirement, change the rule group requirement to hold the remaining alerts and no alert on the local rejection counter, change the `RoadmapServiceWebhookDeliveriesFailed` requirement for the new description, and drop the removed alert from the `increase()` requirement.
- Update `docs/CLUSTER.md` and `k8s/README.md` to drop the row and each reference to `RoadmapServiceWebhooksRejected`, and state that the local rejection counter has no alert and that `RoadmapServiceWebhookDeliveriesFailed` watches the failed App deliveries that GitHub records.
- The change alters a Prometheus manifest, its unit-test fixture, two spec requirements and two documents, which consumers observe, so it carries spec deltas. It fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-service-alerts`: the rule group `roadmap-service-webhooks` no longer holds an alert on the local rejection counter; the `RoadmapServiceWebhookDeliveriesFailed` requirement no longer names the removed alert and describes the Cloudflare refusal before the route.
- `roadmap-service-counters`: the `increase()` requirement names only `RoadmapServiceSelfDeliveriesHigh`.

## Impact

- Changed manifest: `k8s/devops/monitoring/prometheus-rules-values.yaml`.
- Changed fixture: `tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml`.
- Changed documents: `docs/CLUSTER.md`, `k8s/README.md`.
- Changed capabilities through this change's spec deltas: `openspec/specs/roadmap-service-alerts/spec.md` and `openspec/specs/roadmap-service-counters/spec.md`.
- No change under `src/`, no change to the webhook route, the counter, the metric labels, the remaining alerts, the dashboard, a setting, a dependency or a credential.

## Feasibility

**Premise verdict:** holds

- Confirmed against this checkout at `origin/main` (`3154497f454a0a294ffffe78d061dae9fa7a8f3`) with `promtool, version 3.17.0` and the setup commands `uv sync --all-groups --all-extras`, `npm ci --ignore-scripts` and `uv run pre-commit install`.
- The alert and group are at `k8s/devops/monitoring/prometheus-rules-values.yaml:389-411`. `RoadmapServiceWebhooksRejected` is at `:391-398` with `sum(increase(devops_cli_service_webhook_deliveries_total{job="roadmap-service", outcome="rejected"}[15m])) > 20`. The group comment at `:382-388` states that a forged delivery counts under the event that it names or `other`, and that a flood can start a new label set. `RoadmapServiceWebhookDeliveriesFailed` at `:404-411` selects `devops_cli_service_webhook_delivery_failures{job="roadmap-service"}` and sums by `repo`.
- The local counter counts each refusal, including forged and unsigned deliveries: `_rejected` returns `CONST_SERVICE_OUTCOME_REJECTED` (`src/devops_cli/server/routes/webhooks.py:624-625`); `_refuse_before_reading` returns it for a wrong content type, a missing event or delivery header, a missing signature, preview mode, drain and an oversized declared length (`:693-734`); `_authenticated_payload` returns it for an invalid signature and other refusals (`:793-805`); the receiver calls `delivery.conclude(reply.outcome)` (`:998-1002`), which increments `devops_cli_service_webhook_deliveries_total` with `outcome` (`:644-651`). GitHub records the App's own deliveries, which the metrics row reads into `devops_cli_service_webhook_delivery_failures` (`docs/CLUSTER.md:144`).
- The existing rule tests pass on this tree before the change: `uv run pytest -n 0 tests/prometheus/test_k8s_monitoring_alerting.py -k "test_promtool_accepts_every_alert_rule or test_every_active_product_alert_has_a_row_in_the_alerting_table"` printed `2 passed, 94 deselected`.
- The spec requirements that bind the alert are `openspec/specs/roadmap-service-alerts/spec.md:192-219` and `openspec/specs/roadmap-service-counters/spec.md:59-64`. The remaining alert requirement is `openspec/specs/roadmap-service-alerts/spec.md:506-523`. `git grep -n RoadmapServiceWebhooksRejected -- openspec/changes ':!openspec/changes/archive'` prints no line, and the active delta `openspec/changes/10259-warning-alert-roadmapserviceitemstuck/specs/roadmap-service-alerts/spec.md` adds only the requirement `The stuck alert description names an open dependency`.
- `git grep -n RoadmapServiceWebhooksRejected` finds the alert in the rule, the fixture, the two specs and the rows and references of `docs/CLUSTER.md` and `k8s/README.md` only; no file under `src/` names it. The run reports no merged change names the alert.
- Alertmanager reported the alert firing when this run started. This planning checkout has no Prometheus or cluster credential, so the 64 rejected deliveries of the issue text and the live counter were not re-measured here.

## Existing Tool Considered

The alternatives check in #10923 records verdict `none` and no tool. The open tool `promtool` 3.17.0 (`promtool --version`) checks and unit-tests the Prometheus rules; it is already in the repository checks (`uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` and the hook `pint`). No open tool covers checking the GitHub App webhook secret or removing a false alert rule. The change builds no tool: it deletes one alert rule and its firing fixture cases and edits one description, two documents, one fixture and two spec deltas. Written cost to build, keep and fix: under 30 minutes and under 2,000 tokens. Internal code deleted: the `RoadmapServiceWebhooksRejected` rule in `k8s/devops/monitoring/prometheus-rules-values.yaml` and its firing cases in `tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml`; no source code.
