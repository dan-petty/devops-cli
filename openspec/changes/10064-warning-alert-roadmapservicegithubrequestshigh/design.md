# Design: #10064

## Context

See `proposal.md` - Why. The recording rule `service:devops_cli_service_budget_requests_per_limit:ratio`
of the group `roadmap-service-recording` adds each side of the division
(`k8s/devops/monitoring/prometheus-rules-values.yaml:44-51`). The spent gauge
`devops_cli_service_budget_spent_requests` arrives over OTLP and the limit gauge
`devops_cli_service_budget_limit_requests` arrives from the scrape of the pod, so the two sides carry
different `instance` labels and each `sum` counts its own set of series. The alert
`RoadmapServiceGitHubRequestsHigh` reads the recorded ratio
(`k8s/devops/monitoring/prometheus-rules-values.yaml:261`) and no other series.

The dashboard panel `Saturation: share of the Service GitHub budget used` reads the same two gauges
with `max` on each side (`k8s/devops/dashboards/devops-cli.json:459`), and
`tests/fixtures/dashboard_queries/devops-cli.yaml:91` runs that query. So the panel and the recorded
ratio already disagree about the same budget.

## Goals / Non-Goals

**Goals:**

- The recorded ratio reduces each gauge with `max` across the matching series before the division,
  as the dashboard panel does.
- The promtool case of the issue holds: two `roadmap-service` spent series of 400 on different
  instances and one `roadmap-service` limit series of 500 record 0.8, not 1.6.
- The comment of the rule and the comment of the alert name the `max` reduction and not the sum.
- The requirement of `product-monitoring-content` that names the sum states the `max` reduction.

**Non-Goals:**

- No change to the alert expression, its 90% threshold or its `for: 0m`. Its cases at 0.8 and 0.95
  exist (`tests/fixtures/prometheus_rules/roadmap_service_tests.yaml:553-559`, `588-601`) and stay
  as they are.
- No change to the job matchers of the rule, its record name or its labels.
- No change to the gauges, to the budget window or to the 304 refund.
- No change to the dashboard panel, which already reduces each gauge with `max`.

## Decisions

- **Reduce each gauge with `max` across the matching series.** The new expression of the rule is
  `max(devops_cli_service_budget_spent_requests{job=~"roadmap-service|roadmap-.+", job!~"roadmap-stage|roadmap-implement|roadmap-fix-checks|roadmap-fix-conflict"}) / max(devops_cli_service_budget_limit_requests{job=~"roadmap-service|roadmap-.+", job!~"roadmap-stage|roadmap-implement|roadmap-fix-checks|roadmap-fix-conflict"})`.
  The shared budget is one value of the installation, so every series of a gauge reports the same
  count at its own observation time: the highest reading is the newest observation, and a series
  whose partner of the other gauge is gone during a rollout no longer changes the denominator. A
  probe with promtool 3.17.0 over both expressions gave 1.6 for the sum and 0.8 for `max` on the
  series of the issue.
- **Keep the matchers, the record name and the dropped `job` label.** Both selectors keep
  `job=~"roadmap-service|roadmap-.+"` and
  `job!~"roadmap-stage|roadmap-implement|roadmap-fix-checks|roadmap-fix-conflict"`, and neither
  aggregation names a `by` clause, so the recorded series keeps the name and holds no label, as the
  case `Each recording rule produces its series and stays quiet on a series of another job` expects
  (`tests/fixtures/prometheus_rules/roadmap_service_recording_tests.yaml:61-65`).
- **Change the rule and its comment, not the alert.** The alert keeps reading
  `service:devops_cli_service_budget_requests_per_limit:ratio`. `docs/CLUSTER.md:164`,
  `k8s/README.md:344` and `k8s/README.md:663` name the recorded series as what the alert reads, and
  the alert cases feed the recorded series (`tests/fixtures/prometheus_rules/roadmap_service_tests.yaml:485`).
  The two comments that name the sum (`k8s/devops/monitoring/prometheus-rules-values.yaml:44-46` and
  the sentence `the recording rule sums each side to one series` at `:253-254`) become false with the
  new expression, so both change in the same task.
- **Add the case to the recording fixture, not to the alert fixture.** The issue's case is about the
  recording rule: the input series are the two gauges, and the case reads the recorded series at
  `eval_time: 60m`. `tests/fixtures/prometheus_rules/roadmap_service_recording_tests.yaml` already
  holds the two cases of the rule, and the header comment of the file says that the ratio matches
  the second job matcher.
- **Leave the two existing recording cases as they are.** Under `max` the case `Each recording rule
  produces its series and stays quiet on a series of another job` gives 0.8 from one spent series of
  400 over one limit series of 500, and the case `A Job reading does not change the Service budget
  ratio` gives 0.5 from one spent series of 250 over one limit series of 500. Both expected values
  hold, so the fixture change is one added case and its comment.
- **Change no document.** `docs/CLUSTER.md:146` and `k8s/README.md:314` name the recorded ratio and
  the matchers of its rule and say nothing about the sum, and `docs/CLUSTER.md:164` names the ratio
  as the series of the alert. Nothing in either document is false after the change. The sum is named
  in the two comments of the values file and in the scenario of
  `openspec/specs/product-monitoring-content/spec.md:42`, and those three places change.

## Rejected alternatives

- **Keep the `sum` of each gauge.** The probe with promtool 3.17.0 recorded 1.6 where the shared
  budget was 0.8 for two spent series of 400 on different instances and one limit series of 500. The
  incident timeline has release v0.357.0 at 2026-12-14T20:32:26Z and the alert at
  2026-12-14T20:35:39Z, which is the window in which a stopped pod's spent series stays without its
  limit series, and the comment at `k8s/devops/monitoring/prometheus-rules-values.yaml:46` names the
  sum as the reason for the inflation.
- **Reduce each gauge with `max by (job)`.** The aggregation drops the `job` label today
  (`k8s/devops/monitoring/prometheus-rules-values.yaml:49-51`, `docs/CLUSTER.md:146`), and the case
  at `tests/fixtures/prometheus_rules/roadmap_service_recording_tests.yaml:61-65` expects the
  recorded sample with no label. `max by (job)` keeps the label and emits one ratio for each job of
  the group, so the alert compares several series and the case fails.
- **Read the two gauges in the alert and leave the recording rule as it is.** The alert expression is
  `service:devops_cli_service_budget_requests_per_limit:ratio > 0.9`
  (`k8s/devops/monitoring/prometheus-rules-values.yaml:261`), `docs/CLUSTER.md:164` and the
  requirement `A high request volume warns` of `openspec/specs/roadmap-service-alerts/spec.md:110`
  name the recorded series as what the alert reads, and the alert cases at
  `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml:485-601` feed that series. The change
  would duplicate the ratio and break the contract that the alert, the documents and the specs share.
- **Keep the `sum` and cap the recorded ratio at 1.** The alert reports the overspend in its summary:
  the case `600 GitHub requests in an hour fire` expects `120%` of the budget
  (`tests/fixtures/prometheus_rules/roadmap_service_tests.yaml:480-495`). A cap hides a real
  overspend and still gives a wrong ratio above the truth below the cap.

## Risks / Trade-offs

- **[The spent gauge of a stopped pod stays in Prometheus for up to an hour, so `max` can hold a
  reading of the stopped pod.]** → The collector starts a stream again from zero after an hour with
  no sample (`k8s/devops/monitoring/prometheus-rules-values.yaml:65-67`), and the spent gauge is the
  shared count of the hour, so the reading of the stopped pod is at most the count the window
  reached. The ratio errs toward the alert that fired, not toward silence, and the same series also
  counted under the `sum`.
- **[The ratio now depends on the newest reading of either gauge, so a stale spent series and a
  fresh limit series of different pods can still disagree by the time between their observations.]**
  → Both gauges report the one shared window of the installation, and the time between two
  observations is one request round. The `max` reduction removes the count of series from the ratio,
  which is the error that the incident shows.
- **[The issue names three acceptance criteria and the change adds a spec delta for one of them.]** →
  The alert criteria at 0.8 and 0.95 hold today: the cases and the requirement exist and the alert
  expression does not change. Adding a requirement for behavior that no change alters is what the
  planning rules refuse.

## Open Questions

- Whether the ratio of the incident was inflated by a rollout is not in the issue snapshot: the
  snapshot holds the timeline and the alert text and no query result. After the release that carries
  this change, `uv run devops prometheus query 'service:devops_cli_service_budget_requests_per_limit:ratio' --format json`
  and the same query on the two gauges show whether a spent series and a limit series of different
  instances exist. The approach and the specs do not depend on the answer.
