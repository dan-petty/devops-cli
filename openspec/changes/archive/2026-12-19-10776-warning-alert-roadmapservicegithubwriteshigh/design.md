# Design: #10776

## Context

See `proposal.md` - Why. The alert `RoadmapServiceGitHubWritesHigh` is in the group
`roadmap-service-activity` of `k8s/devops/monitoring/prometheus-rules-values.yaml:431-451`. Its
expression sums the last hour of `devops_cli_github_requests_total{job=~"roadmap-service|roadmap-stage",
method=~"POST|PUT|PATCH|DELETE", resource!="graphql"}`, counts the first value of a series that starts
in the hour (`last_over_time(...[1h]) unless last_over_time(...[1h] offset 1h) or increase(...[1h])`),
and compares the sum with the literal `> 300`. It has `for: 0m`, the label `severity: warning`, the
summary `The roadmap Service sent {{ printf "%.0f" $value }} GitHub writes in the last hour`, and the
description `The roadmap Service sent more than 300 GitHub writes, such as comments, labels and issue
edits, in one hour (docs/CLUSTER.md, Roadmap service).`.

The comment above `RoadmapServiceSelfDeliveriesHigh` at line 452-460 names the same threshold:
`RoadmapServiceGitHubWritesHigh watches such a loop, above 300 writes an hour` (line 458). That rule
repeats the write-count expression as its denominator (line 466-470), so the expression itself does
not change.

The write counter `devops_cli_github_requests_total` counts each paced attempt
(`src/devops_cli/github/rate_limiter.py:1654-1665`). The Service and the cluster Jobs of one
installation share the hourly request window `service.github_requests_per_hour`, which admits at
most its limit in an hour (`src/devops_cli/roadmap/shared_state.py:214-221` and `:265-268`), and the
default limit is 500 (`src/devops_cli/config/defaults.py:1391`, `docs/CONFIGURATION.md:591`).

## Goals / Non-Goals

**Goals:**

- Fire `RoadmapServiceGitHubWritesHigh` above 600 REST writes of the Service and the stage Jobs in
  1 hour, and state 600 in its description.
- Prove with `promtool test rules` that 307 writes in an hour stay quiet, that a series above 600
  fires, and that the other cases of the fixture keep their behavior above the new threshold.
- Name the new threshold in the comment above `RoadmapServiceSelfDeliveriesHigh`, the two Alerting
  tables, and the `roadmap-service-alerts` requirement.

**Non-Goals:**

- No change to the write expression, its selectors, the group `roadmap-service-activity`,
  `for: 0m`, the labels, the summary or the runbook action.
- No change to `RoadmapServiceSelfDeliveriesHigh`, its ratio or its 50-write floor; its denominator
  keeps the form of the write-count expression and has no threshold.
- No change under `src/`, no setting for the threshold and no second alert. The numeric thresholds
  of this group stay literals, as the merged plan of #2919 (closed) decided for this rule.
- No change to `service.github_requests_per_hour`, its default or the live override.

## Decisions

- **Raise the threshold to the literal 600 in the one comparison.** A probe with `promtool test
  rules` on the group shows that the 307-write series of the incident fires the current rule with the
  summary `307`, and stays quiet with `) > 600`. The owner probe of 2026-12-16 in the merged plan of
  #10065 (closed) recorded own deliveries, one or two for each write (ratio p50 1.13), above 150 in 49 of 168
  hours with a maximum of 310 an hour, and states that an absolute count follows the work load. So
  600 is about twice the 307 writes of the incident. The threshold stays a literal, so a later change
  edits one rule line, its fixture cases and the two documentation rows.
- **Change only the number and its description text.** The replacement is `) > 300` to `) > 600`
  at line 445 and `more than 300` to `more than 600` at line 451. The expression, `for`, labels,
  summary, description tail `(docs/CLUSTER.md, Roadmap service)` and alert name stay as they are, so
  the runbook requirement of the group holds and `pint` has no new finding.
- **Raise the fixture cases above 600 and add the 307-write quiet case.** Each case of
  `tests/fixtures/prometheus_rules/roadmap_service_activity_tests.yaml` keeps its name purpose and
  its other series, with these series, probed with `promtool test rules`:
  - firing case of the Service: POST `'0+7x90'` and PATCH `'0+4x90'` with interval 1m give 660 in
    the hour, beside the existing GET, GraphQL and `devops-cli` series `'0+20x90'`; summary 660;
  - quiet case of 360 writes in an hour: the old firing series POST `'0+4x90'` and PATCH
    `'0+2x90'` beside the same GET, GraphQL and `devops-cli` series `'0+20x90'` stay quiet under
    `> 600`;
  - firing case of the stage Jobs: POST `'0+6x90'` of `job="roadmap-service"` and POST `'0+6x90'`
    of `job="roadmap-stage"` give 720; summary 720;
  - firing case of a write stream that starts in the hour: `'_x12 550+10x11'` at 115m gives 660;
    summary 660;
  - series with no `method` label: `'0+11x90'` gives 660 requests and stays quiet;
  - quiet case of 307 writes in an hour: POST `'0+5x90'` of `row="refine"`, POST `'_x60 0+7x1'` of
    `row="intake"` and the `kubernetes-pods` series `'0+20x90'` at 90m stay quiet under `> 600`, and
    the same two `roadmap-service` series fire the old threshold with the summary 307;
  - the 240-write quiet case stays as it is, and stays quiet under `> 600`.
- **Name the request budget in the runbook row.** `docs/CLUSTER.md` states that the shared hourly
  request window of the installation (`service.github_requests_per_hour`, 500 by default) admits at
  most that many requests of the Service and the cluster Jobs in an hour, so the rule fires only
  when that budget is above 600. The proof is `src/devops_cli/config/defaults.py:1391`,
  `src/devops_cli/roadmap/shared_state.py:265-268` and `docs/CONFIGURATION.md:591`. An operator who
  raises the budget to watch for runaway writes gets the warning; at the default budget
  `RoadmapServiceGitHubRequestsHigh` fires at 90% of the same window first.
- **Keep the fixture and the rule in the existing files.** `promtool test rules` runs on this
  fixture through `test_promtool_accepts_every_alert_rule`
  (`tests/prometheus/test_k8s_monitoring_alerting.py:779`) and the `pint` hook validates the rule
  file. No new test module is needed.

## Rejected alternatives

- **Keep 300 writes and lower the count of writes that the Service sends.** No evidence shows a
  Service defect: the alert counts paced REST writes of the tool's own work, an absolute count
  follows the work load (merged plan of #10065 (closed), `design.md:106-110`), and the issue asks to fix the
  warning alert, not the Service.
- **Add a second sustained-write alert, or a setting for the threshold.** A second rule duplicates
  the group, and a setting needs a configmap key, a served series, two reference documents and a
  constant, as the merged plan of #2919 (closed) found for the thresholds of this group
  (`openspec/changes/archive/2026-11-05-2919-stuck-item-age-metrics-and-one/design.md:12`). The
  issue fixes one number.
- **Leave the threshold inside the default hourly request budget, for example at 450.** It would
  pass through the shared window (`src/devops_cli/roadmap/shared_state.py:265-268`), but it sits
  just above the 307 writes of the incident and below no measured peak of a busy hour; the issue
  and its acceptance criteria fix the value at 600.
- **Drop the alert above the request budget.** The rule stays valid when an owner raises
  `service.github_requests_per_hour` above 600, and the issue keeps the alert.
- **Change the write expression to count only content-generating requests.** Content requests have
  their own window of 400 an hour by default (`k8s/devops/configmap.yaml:182`), and the rule watches
  every write, including labels and issue edits, as the requirement states.

## Risks / Trade-offs

- **[At the default budget of 500 requests an hour, 600 writes in an hour cannot pass the shared
  window, so the alert cannot fire at the default setting.]** → The plan names this relation in the
  runbook row of `docs/CLUSTER.md`. The live override may raise the budget; `tasks.md` ends with an
  agent check that reads the live limit. `RoadmapServiceGitHubRequestsHigh` watches 90% of the same
  window when the budget stays at 500.
- **[A loop of 300 to 600 writes an hour raises no warning from this rule.]** → An echo loop with
  another bot or workflow that writes at that rate returns deliveries of the other bot, which are
  not `self`, so `RoadmapServiceSelfDeliveriesHigh` does not see it either. The 600 writes also sit
  above the default request budget of 500, so at the default setting the loop stops at the budget
  and `RoadmapServiceGitHubRequestsHigh` fires at 450 requests in an hour.
- **[The 307 writes of the incident come from the alert text, not from a probe of this checkout.]**
  → The value shapes the fixture case and the choice of 600. The `promtool` probe shows that this
  count fires the current rule and stays quiet above 600.

## Open Questions

- **What is the live `service.github_requests_per_hour` of the installation?** The override is in
  `dan-petty/homelab`, which this checkout cannot read. The answer changes no task: the threshold of
  the issue is 600, and the agent check in `tasks.md` reads
  `devops_cli_service_budget_limit_requests{job="roadmap-service"}` after the merge. If the owner
  wants the alert to fire at the default setting, a later change picks a threshold below 500.
