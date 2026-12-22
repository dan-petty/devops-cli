# Design

## Context

See `proposal.md` - Why.

The rule group `roadmap-service-webhooks` in `k8s/devops/monitoring/prometheus-rules-values.yaml` holds three alerts at this commit: `RoadmapServiceWebhooksRejected` (`:391-398`), `RoadmapServiceWebhookDeliveriesFailed` (`:404-411`) and `RoadmapServiceWebhookEventMissing` (`:416-425`). The first reads `devops_cli_service_webhook_deliveries_total{outcome="rejected"}`; the second reads the gauge `devops_cli_service_webhook_delivery_failures` by `repo` and `code`, which the metrics row sets from GitHub's App delivery list (`docs/CLUSTER.md:144`). The group comment at `:382-388` records that every refusal of the route counts under `rejected`, and that a forged delivery counts under the event that it names or `other`.

The route returns the outcome `rejected` for every refusal (`src/devops_cli/server/routes/webhooks.py:624-625`, `:693-734`, `:793-805`) and counts it in `delivery.conclude(reply.outcome)` (`:998-1002`, counter increment at `:644-651`). A missing or wrong signature is one of these refusals (`:793-794`). The local counter is therefore a mixture of forged traffic, unmanaged repositories, invalid payloads and a real secret mismatch. GitHub records only the App's own deliveries, and the gauge by repository and code carries that set.

The fixture `tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml` holds three cases for the rejected alert (lines 17-82), two firing cases for the failed-deliveries alert with codes `403` and `502` (lines 85-132) and one resolving case, and three cases for the missing-event alert. The alert rows and references are `docs/CLUSTER.md:142`, `docs/CLUSTER.md:171-172` and `k8s/README.md:364`.

`promtool` 3.17.0 accepts an `alert_rule_test` entry whose `alertname` is absent from the rule group with `exp_alerts: []`: a probe rule group with only alert `A` and a test with `alertname: B` and `exp_alerts: []` printed `SUCCESS` (exit 0). A quiet case can therefore keep the removed alert name, pass while the rule is absent, and fail if the rule returns with an expression that fires on the series of the case.

## Goals / Non-Goals

**Goals:**

- Remove the alert rule `RoadmapServiceWebhooksRejected` and leave the local rejection counter and the other two alerts in the group.
- Make the fixture prove that a rejected burst with no failed App delivery does not fire an alert, that a code `401` failure above 5 fires `RoadmapServiceWebhookDeliveriesFailed` with its `repo` label, and that the remaining description names `the route` and not the removed alert.
- Update the two spec deltas and the two Alerting documents.

**Non-Goals:**

- No change to the webhook route, `HmacSha256`, the counter, its label sets, its zero start or the log record of each delivery.
- No change to the expression, threshold, `for`, severity or label of `RoadmapServiceWebhookDeliveriesFailed` or `RoadmapServiceWebhookEventMissing`.
- No new alert, dashboard panel, setting, dependency or credential.

## Decisions

### D1: Remove the alert on the local rejection counter and keep the counter

The alert cannot tell a forged delivery from a real failed App delivery, because both increment `devops_cli_service_webhook_deliveries_total{outcome="rejected"}` (`k8s/devops/monitoring/prometheus-rules-values.yaml:385-386`, `src/devops_cli/server/routes/webhooks.py:793-794`). `RoadmapServiceWebhookDeliveriesFailed` already reads GitHub's record of unresolved failed deliveries by repository and code (`k8s/devops/monitoring/prometheus-rules-values.yaml:404-411`) and shows a secret mismatch as code `401`. The change deletes only the `RoadmapServiceWebhooksRejected` rule and keeps `devops_cli_service_webhook_deliveries_total` for debugging, the Service log line that names each delivery and outcome (`src/devops_cli/server/routes/webhooks.py:644-662`), and the counter requirements of `openspec/specs/roadmap-service-counters/spec.md:10-12`.

### D2: Keep a quiet fixture case with the removed alert name

The case uses the local rejection series that rises above 20 in 15 minutes, beside a `devops_cli_service_webhook_delivery_failures` series at zero. It asserts `exp_alerts: []` for `RoadmapServiceWebhooksRejected` and for `RoadmapServiceWebhookDeliveriesFailed` at the evaluation time. With the rule absent, the `promtool` 3.17.0 probe shows the case passes; if a later change adds an alert on the rejected series, the case fails. This keeps the acceptance criterion as a regression guard without a test that reads the rule file.

### D3: Add a code 401 fixture case and change the remaining description

The route answers HTTP 401 `invalid signature` when no secret in `service.github_app.webhook_secret` made the signature (`src/devops_cli/server/routes/webhooks.py:793-794`, `docs/CLUSTER.md:142`). The new fixture case puts `devops_cli_service_webhook_delivery_failures{job="roadmap-service", repo="example/app", code="401"}` above 5 and expects `RoadmapServiceWebhookDeliveriesFailed` with `severity: warning` and `repo: example/app`. The rule description at `k8s/devops/monitoring/prometheus-rules-values.yaml:411` currently says a Cloudflare 403 comes from the Cloudflare edge, "which `RoadmapServiceWebhooksRejected` cannot see". Change that sentence to "comes from the Cloudflare edge, so the route does not see the delivery": it states the same fact, holds `the route`, and drops the removed alert name. The expression `sum by (repo) (devops_cli_service_webhook_delivery_failures{job="roadmap-service"}) > 5` stays.

### D4: Update the two spec deltas and the two Alerting documents

The delta of `roadmap-service-alerts` removes the requirement `A burst of rejected webhook deliveries warns`, changes the group requirement to list the two remaining alerts and no alert on `outcome="rejected"`, and changes the `RoadmapServiceWebhookDeliveriesFailed` requirement for the new description and the code `401` case. The delta of `roadmap-service-counters` removes `RoadmapServiceWebhooksRejected` from the `increase()` requirement and keeps the `RoadmapServiceSelfDeliveriesHigh` scenario. `docs/CLUSTER.md` drops the row at `:171`, replaces the alert sentence at `:142` with a statement that the local counter has no alert and a pointer to `RoadmapServiceWebhookDeliveriesFailed`, and changes the failed-repository row at `:172` to drop its reference to the removed alert. `k8s/README.md` drops the row at `:364`. The table check `tests/prometheus/test_k8s_monitoring_alerting.py:1190-1193` reads the remaining alerts, which keep their rows.

## Rejected alternatives

- **Keep `RoadmapServiceWebhooksRejected` and raise its threshold.** A forged flood of any size still increments the local counter (`k8s/devops/monitoring/prometheus-rules-values.yaml:385-386`), so a higher threshold moves the false warning and does not remove it. The issue incident reached 64 rejections in 15 minutes with no failed App delivery reported.
- **Change `RoadmapServiceWebhooksRejected` to read the GitHub-recorded gauge.** The expression would duplicate `sum by (repo) (devops_cli_service_webhook_delivery_failures{job="roadmap-service"}) > 5` of `RoadmapServiceWebhookDeliveriesFailed` (`k8s/devops/monitoring/prometheus-rules-values.yaml:406`), and the two alerts would fire for the same deliveries.
- **Remove the local rejection counter too.** `openspec/specs/roadmap-service-counters/spec.md:10-12` requires the Service to create each webhook counter label set, including the outcome `rejected`, at zero, and `src/devops_cli/server/routes/webhooks.py:960-977` builds those label sets. The counter still records the Service's refused deliveries for the log and for debugging. The issue names the alert, not the counter.
- **Delete the alert rule and its docs rows but leave the firing fixture cases.** `tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml:29-82` expects a firing series of an alert that no longer exists, so `promtool test rules` fails at the missing expectation, and the docs table check `tests/prometheus/test_k8s_monitoring_alerting.py:1190-1193` fails on a row for no active alert.

## Risks / Trade-offs

- **[A forged burst is no longer an alert.]** → The counter keeps each refusal and the Service log names the delivery and outcome (`src/devops_cli/server/routes/webhooks.py:644-662`). A failed secret mismatch is still a failed App delivery in GitHub's record and fires `RoadmapServiceWebhookDeliveriesFailed`. The post-merge check reads the counter and the alert series.
- **[Alertmanager keeps the alert until Prometheus loads the new rule.]** → The rule goes with the release of this change to the cluster. The post-merge check reads `ALERTS{alertname="RoadmapServiceWebhooksRejected"}` after the release and posts that the series is absent.
- **[The 64 rejected deliveries of the incident were not inspected in this planning checkout.]** → The alert text of #10923 is the reported count; this checkout has no Prometheus credential. The fixture cases and the rule text prove the behavior of the rule on a forged burst and on a code `401` failure.

## Open Questions

None.
