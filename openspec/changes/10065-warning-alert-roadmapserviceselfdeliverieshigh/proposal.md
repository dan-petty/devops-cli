# Proposal: warning alert RoadmapServiceSelfDeliveriesHigh (#10065)

## Why

The warning alert `RoadmapServiceSelfDeliveriesHigh` fires on healthy traffic because it counts a fixed 150 deliveries of the Service's own writes in 1 hour (`k8s/devops/monitoring/prometheus-rules-values.yaml:426-433`). The owner read-only Prometheus probe of 2026-12-16 (7 days, 1 hour steps) shows that count above 150 in 49 of 168 hours (29%), with a maximum of 310 an hour, while the ratio of `self` deliveries to Service writes stays stable: p50 1.13, p95 1.97, maximum 3.72. An absolute count follows the work load, not a loop; a loop through another bot or workflow raises the ratio. The bot-refusal design of the issue cannot lower this alert, because the outcome `self` counts only deliveries that the App bot sent itself (`src/devops_cli/server/routes/webhooks.py:408-421`, `src/devops_cli/server/routes/webhooks.py:74-77`).

## What Changes

- Replace the fixed `> 150` threshold of `RoadmapServiceSelfDeliveriesHigh` with the ratio of deliveries with outcome `self` to REST writes of the Service in the last hour. The alert fires when the ratio is above 4 for 30 minutes and the Service made at least 50 writes in that hour. It reads the write count with the same expression as `RoadmapServiceGitHubWritesHigh`, including the first value of a series that starts in the hour.
- Update the rule comment, `for: 30m`, summary and description of `RoadmapServiceSelfDeliveriesHigh` in `k8s/devops/monitoring/prometheus-rules-values.yaml`.
- Replace the two self-delivery cases of `tests/fixtures/prometheus_rules/roadmap_service_activity_tests.yaml` with ratio cases: a ratio of 1.2 at 250 writes an hour stays quiet, a ratio of 5 fires after 30 minutes, and a ratio above 4 with fewer than 50 writes stays quiet.
- Update the `RoadmapServiceSelfDeliveriesHigh` row of the Alerting table in `docs/CLUSTER.md` and its row in `k8s/README.md`: ratio above 4, at least 50 writes, 30 minutes, and `For` set to `30m`. Keep the alert name, the rule group `roadmap-service-activity`, the runbook action and the `self` outcome.
- Update the `roadmap-service-alerts` requirement "A burst of writes or of own deliveries warns" and its scenarios.
- Do not change the webhook router, the poll, the `self` outcome or the specifications `github-app-identity`, `roadmap-service-webhooks` and `roadmap-service-counters`: the issue's bot-refusal acceptance criteria rest on a premise that does not lower this alert. The alert rule is observable behavior of the monitoring manifest, so the change carries a spec delta.

## Capabilities

### New Capabilities

### Modified Capabilities

- `roadmap-service-alerts`: the `RoadmapServiceSelfDeliveriesHigh` requirement changes from a fixed count of 150 deliveries in 1 hour to a ratio above 4 self deliveries for each write, held for 30 minutes, with at least 50 writes in the hour.

## Impact

- `k8s/devops/monitoring/prometheus-rules-values.yaml` (alert expression, `for`, annotations and comment).
- `tests/fixtures/prometheus_rules/roadmap_service_activity_tests.yaml`.
- `docs/CLUSTER.md` and `k8s/README.md` (Alerting table rows).
- `openspec/specs/roadmap-service-alerts/spec.md` through this change delta.
- No change under `src/`, no dependency, API or message change, and no change to the alert name or its runbook action.

Fits one pull request.

## Feasibility

Confirmed against the source at devops-cli 0.370.6 (commit ce1565227, current branch with the scaffold commit) and the owner read-only Prometheus probe of 2026-12-16 (7 days, 1 hour steps). This planning checkout has no Prometheus credential, so the live counts below come from the owner probe and were not repeated here.

- The original premise fails. `_own_write_refusal` (`src/devops_cli/server/routes/webhooks.py:408-421`) refuses a delivery only when the sender login equals the App bot login and returns `CONST_SERVICE_STATUS_OWN_WRITE`. `_REFUSAL_OUTCOMES` maps that status alone to `CONST_SERVICE_OUTCOME_SELF` (`src/devops_cli/server/routes/webhooks.py:74-77`), and `refuse_comment` calls it first (`src/devops_cli/server/routes/webhooks.py:552-561`). A delivery from another bot never increments `outcome="self"`, so refusing it cannot lower the metric that the alert reads.
- The current rule is `sum(increase(devops_cli_service_webhook_deliveries_total{job="roadmap-service", outcome="self"}[1h])) > 150` with `for: 0m` (`k8s/devops/monitoring/prometheus-rules-values.yaml:426-433`). The owner probe reported self deliveries above 150 in 49 of 168 hours (29%), maximum 310 an hour, and a ratio of self deliveries to writes of p50 1.13, p95 1.97, maximum 3.72.
- The existing write rule counts REST writes with `job=~"roadmap-service|roadmap-stage"`, `method=~"POST|PUT|PATCH|DELETE"` and `resource!="graphql"`, and keeps the first value of a series that starts in the hour (`k8s/devops/monitoring/prometheus-rules-values.yaml:410-422`). A probe with `promtool test rules` showed that a plain `increase()` on the existing first-flush fixture `_x12 250+10x11` at 115 minutes gives 120, not 360, so the ratio must reuse the write rule's expression.
- A probe of the planned expression with `promtool test rules` passed three cases: ratio 1.2 with 300 self deliveries and 250 writes an hour stayed quiet; ratio 5 with 300 self deliveries and 60 writes an hour stayed quiet at 60 minutes and fired at 90 minutes with summary `5.0`; ratio 10 with 300 self deliveries and 30 writes an hour stayed quiet.
- The re-scope is the ratio alert, its fixture cases, its runbook rows and the `roadmap-service-alerts` spec requirement. No compensating router or poll code is made.

## Existing Tool Considered

The alternatives check of 2026-12-15 in #10065 gives verdict `none` and names no tool; no maintained library covers this need. The change edits the existing Prometheus alert rule and uses the existing `promtool` unit tests and `pint` hook, adds no dependency and deletes no internal code. The fixed-threshold expression is replaced in place. Written cost to build, keep and fix this rule change: under 30 minutes and under 2,000 tokens, because it is one PromQL expression, its fixture cases, two documentation rows and one spec delta.
