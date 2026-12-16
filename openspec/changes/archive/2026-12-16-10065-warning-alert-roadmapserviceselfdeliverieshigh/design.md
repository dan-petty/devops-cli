# Design: #10065

## Context

See `proposal.md` - Why. The alert `RoadmapServiceSelfDeliveriesHigh` is in the group
`roadmap-service-activity` of `k8s/devops/monitoring/prometheus-rules-values.yaml:426-433`. It
reads the counter `devops_cli_service_webhook_deliveries_total` with `outcome="self"`. The webhook
router counts that outcome only for a refusal whose sender login equals the App bot login:
`_own_write_refusal` (`src/devops_cli/server/routes/webhooks.py:413-422`) returns
`CONST_SERVICE_STATUS_OWN_WRITE`, and `_REFUSAL_OUTCOMES` maps that status alone to
`CONST_SERVICE_OUTCOME_SELF` (`src/devops_cli/server/routes/webhooks.py:76-77`). The counter starts
each label set at zero (`openspec/specs/roadmap-service-counters/spec.md:60`), so `increase()`
without an offset is correct for the numerator.

The write count of the Service is the expression of `RoadmapServiceGitHubWritesHigh`
(`k8s/devops/monitoring/prometheus-rules-values.yaml:410-422`). It selects
`job=~"roadmap-service|roadmap-stage"`, `method=~"POST|PUT|PATCH|DELETE"` and
`resource!="graphql"`, and it adds the last value of a series that starts in the hour through
`last_over_time(...[1h]) unless last_over_time(...[1h] offset 1h)`. A `promtool test rules` probe
of `increase()` alone on the existing first-flush fixture `_x12 250+10x11` at 115 minutes gave
120, not 360, so a plain `increase()` undercounts the first hour of a new write stream.

## Correction of the delivery

The review of the pull request (2026-12-16) found two faults of the plan.

- The plan said that a loop through another bot or workflow raises the ratio. That is false. The outcome `self` counts only the deliveries that the App bot sent, so the deliveries of the other bot are not counted, and the ratio of such a loop stays at 1 to 2. A high ratio means deliveries of the App bot with no counted write: a writer that the counter does not see, events that fan out, or redeliveries. Only `RoadmapServiceGitHubWritesHigh` watches a loop, above 300 writes of the Service and the stage Jobs in an hour. A loop of 150 to 300 writes an hour, which the fixed line of 150 saw, raises no alert.
- The plan counted the writes of `roadmap-service` and `roadmap-stage`. The other roadmap Jobs write as the App too, and their deliveries are `self`. The write count reads `job=~"roadmap-service|roadmap-.+"`. In the 7 days to 2026-12-16, with at least 50 writes, the highest ratio was 3.95 with the two jobs and 2.59 with each roadmap Job (5-minute steps).

## Goals / Non-Goals

**Goals:**

- Fire `RoadmapServiceSelfDeliveriesHigh` when the ratio of `self` deliveries to REST writes in
  the last hour is above 4 for 30 minutes while the Service made at least 50 writes in that hour.
- Keep the denominator equal to the write count of `RoadmapServiceGitHubWritesHigh`, including
  the first value of a series that starts in the hour.
- Prove the quiet case at ratio 1.2 with 250 writes an hour, the firing case at ratio 5 after 30
  minutes, and the quiet case below 50 writes in the `promtool` fixture.
- Keep the alert name, the group, the runbook action and the `self` outcome.

**Non-Goals:**

- No change to the webhook router, the poll, the `self` outcome or a new `bot` outcome. The
  premise that refusing other-bot deliveries lowers this alert fails, as `proposal.md` -
  Feasibility shows.
- No change to `RoadmapServiceGitHubWritesHigh`, its threshold of 300 writes, or the
  `roadmap-service-counters` requirement that the alert reads its counter with `increase()` and
  no offset.
- No per-repository ratio or new recording rule. The alert stays a global sum, as the current
  rule and the runbook row are.

## Decisions

- **Use the ratio of self deliveries to writes, with a write floor.** The expression is:

  ```promql
  (
  sum(increase(devops_cli_service_webhook_deliveries_total{job="roadmap-service", outcome="self"}[1h]))
  /
  sum(
  (last_over_time(devops_cli_github_requests_total{job=~"roadmap-service|roadmap-.+", method=~"POST|PUT|PATCH|DELETE", resource!="graphql"}[1h])
  unless last_over_time(devops_cli_github_requests_total{job=~"roadmap-service|roadmap-.+", method=~"POST|PUT|PATCH|DELETE", resource!="graphql"}[1h] offset 1h))
  or increase(devops_cli_github_requests_total{job=~"roadmap-service|roadmap-.+", method=~"POST|PUT|PATCH|DELETE", resource!="graphql"}[1h])
  )
  ) > 4
  and on ()
  sum(
  (last_over_time(devops_cli_github_requests_total{job=~"roadmap-service|roadmap-.+", method=~"POST|PUT|PATCH|DELETE", resource!="graphql"}[1h])
  unless last_over_time(devops_cli_github_requests_total{job=~"roadmap-service|roadmap-.+", method=~"POST|PUT|PATCH|DELETE", resource!="graphql"}[1h] offset 1h))
  or increase(devops_cli_github_requests_total{job=~"roadmap-service|roadmap-.+", method=~"POST|PUT|PATCH|DELETE", resource!="graphql"}[1h])
  ) >= 50
  ```

  Both sides of `and on ()` are single unlabeled sums, so the join matches one sample and keeps
  the ratio as the alert value. `for: 30m` holds the condition for 30 minutes. The write
  expression repeats the exact expression of `RoadmapServiceGitHubWritesHigh` so the first hour
  of a new write series counts its first flush. A `promtool test rules` probe of this expression
  passed the three fixture cases of `proposal.md` - Feasibility.
- **Set the thresholds to 4, 50 writes and 30 minutes.** The owner probe of 2026-12-16 gives a
  7-day ratio of p50 1.13, p95 1.97 and maximum 3.72, so 4 is about twice the p95. The 50-write
  floor keeps a small denominator from making a quiet ratio fire, and 30 minutes suppresses a
  short burst. The owner approves these numbers in the pull request.
- **Keep the alert name and update the annotations to the ratio.** The summary uses
  `{{ printf "%.1f" $value }}` so the ratio is readable, and the description names the ratio
  above 4, the 50-write floor, the 30-minute hold and ends with
  `(docs/CLUSTER.md, Roadmap service)` as the runbook requirement asks. The comment above the
  rule explains the healthy baseline and why the write floor exists.
- **Move the loop action to the writes alert.** A high ratio does not mean a loop, so the row of
  this alert asks for the redeliveries and for the writer that the counter does not see. The
  removal of the repository from the App installation (#7038) is in the row of
  `RoadmapServiceGitHubWritesHigh`.
- **Keep the fixture and rule in the existing files.** The `promtool` fixture
  `tests/fixtures/prometheus_rules/roadmap_service_activity_tests.yaml` already runs in
  `test_promtool_accepts_every_alert_rule`, and the `pint` hook validates the rule file. No new
  test module or recording rule is needed.

## Rejected alternatives

- **Refuse other-bot deliveries in the router and the poll (the issue's original design).** The
  outcome `self` counts only App-bot deliveries: `_own_write_refusal`
  (`src/devops_cli/server/routes/webhooks.py:413-422`) matches only `sender.login == bot_login`,
  and `_REFUSAL_OUTCOMES` maps only `CONST_SERVICE_STATUS_OWN_WRITE` to
  `CONST_SERVICE_OUTCOME_SELF` (`src/devops_cli/server/routes/webhooks.py:76-77`). A refusal of
  another bot would count as another outcome and never lower `outcome="self"`. The owner probe
  also shows the alert fires in healthy hours: 49 of 168 hours (29%) above 150, maximum 310 an
  hour, ratio p95 1.97. The premise fails, so the change makes no router or poll edit.
- **Raise the fixed threshold.** The owner probe shows a healthy maximum of 310 deliveries an
  hour and a stable ratio; no source gives a count above busy periods. The absolute count follows
  the work load, and `RoadmapServiceGitHubWritesHigh` already watches the writes above 300 an
  hour. Raising the fixed count still fires on healthy traffic and does not distinguish a loop.
- **Remove the alert, its tests and its runbook rows.** A ratio above 4 with at least 50 writes
  still shows deliveries of the App bot that no counted write explains.
- **Use a plain `increase()` for the write denominator.** A `promtool test rules` probe of
  `increase()` on `_x12 250+10x11` at 115 minutes printed 120, not 360, so a series that starts
  in the hour loses its first flush and the ratio would falsely rise. Reusing the write rule's
  expression keeps the denominator equal to the write count that the Service already reports.
- **Keep only the fixed threshold and add a ratio recording rule.** A recording rule adds a new
  product series to `SERVED_SERIES` and the monitoring contract for no consumer besides this one
  alert. The alert expression is one rule and reuses the existing series.

## Risks / Trade-offs

- **[The ratio is a global sum, so a loop in one repository can be diluted by writes in another
  repository.]** → The alert remains global as the current rule and runbook row are; the runbook
  finds the repository in the `outcome` `self` log lines. A per-repository ratio would need a new
  recording rule or a label on the alert, which is outside this issue.
- **[`for: 30m` delays the alert.]** → This is intentional to suppress a short burst; the writes
  alert still fires immediately above 300 writes an hour.
- **[A series that starts in the hour has no offset sample, so the write count uses its last
  value until a full hour of samples exists.]** → This is the existing `#2505` behavior of
  `RoadmapServiceGitHubWritesHigh`, and the 50-write floor keeps the early window quiet until the
  Service made at least 50 writes.
- **[The thresholds are literals in the rule and the fixture.]** → The owner approves them in the
  pull request; a later change of the numbers edits one rule line, its fixture case and the two
  documentation rows together.

## Open Questions

No open question blocks the plan. The owner approves the thresholds 4, 50 writes and 30 minutes
in the pull request; if the owner chooses other numbers, the rule, fixture, documentation rows and
spec delta change together.
