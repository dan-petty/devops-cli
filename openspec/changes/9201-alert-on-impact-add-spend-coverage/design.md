# Design

## Context

`proposal.md` gives the defect and its evidence. Four facts of this tree shape the approach:

- The product rules are one values file, `k8s/devops/monitoring/prometheus-rules-values.yaml` under `serverFiles.devops_cli_alerting_rules.yml`. Three groups change (`roadmap-service-tools`, `roadmap-service`, `ai-spend`) and one group is new (`valkey-cache`). The group `roadmap-service-tools` holds `RoadmapToolErrorsRise`, the group `roadmap-service` holds `RoadmapServiceGitHubThrottled` (beside `RoadmapServiceJobCreateRefused`, which #9598 added and which stays critical), and the group `ai-spend` holds the two spend alerts. This design names each alert and each constant by name, not by line, because the file changes with each pull request.
- `tests/prometheus/test_k8s_monitoring_alerting.py` writes each group to a temporary rule file and runs `promtool test rules` on a copy of its case file. `MAX_PROMTOOL_ROUNDS` bounds each case at 1,000 evaluations, `SERVED_SERIES` lists the metrics that an expression may select, and `test_every_active_product_alert_has_a_row_in_the_alerting_table` runs `check_alerting_table` over the real tree, so each new alert needs a row in `k8s/README.md`.
- The AI spend dashboard already reads both counters with the shapes that this change gives the alerts: the panel "Cloud spend in range" is `(sum(increase(litellm_spend_metric_total[$__range])) or vector(0)) + (sum(increase(devops_cli_ai_spend_usd_total{provider!="gateway"}[$__range])) or vector(0))`, and "devops-cli coverage of gateway spend" is `sum(increase(devops_cli_ai_spend_usd_total{provider="gateway"}[$__range])) / sum(increase(litellm_spend_metric_total[$__range]))`. Both are #4724.
- The gauges that the throttle rule divides carry the same labels: `devops_cli_github_rate_limit_remaining` and `devops_cli_github_rate_limit_limit` are emitted with `{"resource": subcommand}` (`emit(...)` in `src/devops_cli/github/rate_limiter.py`), so a division matches each series with its own `instance` and its own `resource`.

## Goals / Non-Goals

**Goals:**

- The two alerts that fire on no-action events fire on the budget and the impact instead: about 300 alert-hours become under 30 over 7 days.
- Two failures that fire nothing get a warning: a spend coverage under 0.8 of the gateway spend, and more than 100 refused cache commands in 30 minutes.

**Non-Goals:**

- No change of a counter, of a label or of any code under `src/`. The instruments already carry the labels that the new expressions read.
- No change of the dashboard: the devops-cli dashboard keeps the throttle wait count, and the AI spend dashboard keeps its panels.
- No change of the thresholds of the other alerts of the file, and no new tool.

## Decisions

1. **`RoadmapToolErrorsRise` keeps the 2-times rule and gains two floors and a 1-hour wait.** The floors are `and on (row, tool)` over the 24-hour errors `>= 10` and the 24-hour ratio `>= 0.05`; the 50-call floor stays. The reported case is `implement`/`read_file` at 3 refused calls in 313 calls (0.96 %) against a 7-day ratio of 0.48 %, which is 2 times, so no floor on the ratio of the comparison stops it: only an absolute floor does. On the 7 days of the issue the floors keep 21.5 of 287 alert-hours, on 3 series.

2. **`RoadmapServiceGitHubThrottled` reads the budget that remains, not the wait.** `min by (job, resource) (last_over_time(remaining{job=~"roadmap-service|roadmap-stage", resource=~"core|graphql"}[30m]) / last_over_time(limit{...}[30m])) < 0.1`, `for: 10m`, `severity: warning`. Each gauge is read with `last_over_time` because an OTLP series gets about 4 samples an hour (`openspec/specs/devops-cli-dashboard/spec.md`) and Prometheus finds a plain selector only within 5 minutes of a sample (`docs/TELEMETRY.md`): with samples 15 minutes apart a plain selector has no value for 10 of each 15 minutes, so the condition is never true for 10 minutes in a row and the alert stays pending. The window of 30 minutes is 2 send intervals, so one missed send does not break the wait of 10 minutes. The price is that the alert holds up to 30 minutes after the last sample of a Service that stops, which is right for a warning about a budget that GitHub reports slowly. The panel of the devops-cli dashboard that reads `devops_cli_github_rate_limit_used` and `devops_cli_github_rate_limit_limit` uses `last_over_time` for the same reason. The issue records 80 waits of `core` for 117 s, the longest 2.35 s, at a lowest ratio of 0.161: a pacing wait happens while the budget is healthy. A budget under 0.1 for 10 minutes is the state that stops the work. `code_search` stays out because its normal low is 0.1, so a 0.1 line over it would fire on a normal day. The alert keeps the labels `job` and `resource` and no `instance`, so two pods of the Service give one alert, and the summary names the job and the resource.

3. **The spend alerts read the gateway counter, and a new alert watches the coverage.** `HostedSpendDailyHigh` takes the sum that the dashboard's "Cloud spend in range" panel uses, and `ClaudeSpendDailyHigh` takes `litellm_spend_metric_total{model="claude-sonnet-5-5"}`. `AiSpendTelemetryCoverageLow` is the alert of the dashboard's coverage stat over 6 hours with the line 0.8 and the floor 0.5 USD. The floor keeps the alert quiet while the gateway spends almost nothing: a ratio of 0 against 0.3 USD is no telemetry defect that an operator can act on, and the acceptance case of the issue asks for it. `for: 1h` smooths the 6-hour window, which moves slowly.

4. **The numerator of the coverage alert falls back to 0 with `or vector(0)`, and the denominator does not.** A missing devops-cli series is the defect that the alert exists for (the issue records 0.52 to 0.62 with no `roadmap-stage` series from 12-04 to 12-08), so it must fire. A missing gateway series gives no denominator and no result, which is right: with no gateway spend there is nothing to cover. On 12-01 to 12-09 the expression is true only from 12-03 11:30 to 12-08 00:30 UTC, which is the window of the missing series.

5. **`ValkeyCacheCommandsRefused` counts `reply` and `auth` errors only.** `sum by (job, error) (increase(devops_cli_valkey_cache_errors_total{error=~"reply|auth"}[30m])) > 100`, `for: 15m`, `severity: warning`. The normal rate is 10 to 20 reply errors an hour, so 100 in 30 minutes is 10 times the normal; the stale ACL refused 278,000 commands in 4 days, about 1,450 in 30 minutes. The `increase` window is 30 minutes because a series of the Service gets about 4 samples an hour (the Service sends each 15 minutes, as #4724 records), so a 5-minute `rate` would have no two samples. `for: 15m` makes the alert need the burst to hold, and 30 minutes at the stale-ACL rate always does.

6. **The Valkey alert is a group of its own.** The group `valkey-cache` holds one alert and sits beside `valkey-roadmap` (the store's availability) and `project-brain` (the fallback of the brain reads), because the case file, the runbook row and the severity of the cache tier's refusals are separate from both. The description names `devops k8s push-secrets --plan` as the first check, because the refusal of the 4 days came from a stale ACL: the plan reads the keyring and the live Secrets read-only and prints each key's state.

7. **The four metric names join `SERVED_SERIES`.** `devops_cli_valkey_cache_errors_total`, `litellm_spend_metric_total`, `devops_cli_github_rate_limit_remaining` and `devops_cli_github_rate_limit_limit` are served, by the OTLP receiver of the Service and by the gateway's ServiceMonitor, and `product-monitoring-content` requires the set to hold each metric that a rule selects. A test pins the four names, as `test_the_pending_work_series_are_served` pins the Argo Workflows pair.

8. **The case files keep one evaluation interval each.** The coverage cases use `interval: 1h` in `ai_spend_tests.yaml`, whose `evaluation_interval` is 1h: the condition is true from the 2nd hour and the alert fires at the 3rd hour, 3 rounds of the group. A 1-minute interval would make 420 rounds for the same proof, and the file's other cases keep 24.

## Rejected alternatives

- **Keep `for: 0m` on `RoadmapToolErrorsRise` and raise only the floors.** The issue records about 50 episodes in 7 days, so the rule fires on short spikes that end before an operator reads them; the 1-hour wait is the part that removes the episodes, and the floors are the part that removes the small samples. Both are needed.
- **Raise only the 50-call floor.** The reported series has 313 calls, so any call floor under 313 keeps it firing. A floor above 313 calls would silence a row whose traffic is low all the same.
- **Compare the 24-hour ratio with a fixed line instead of the 7-day ratio.** The line would need one value for every row and tool, and the rows differ by more than an order of magnitude. The issue asks to keep the 2-times rule.
- **Keep the per-wait count of `RoadmapServiceGitHubThrottled` and only add a wait.** The issue records 50 episodes in about 14 hours with a longest wait of 2.35 s, so a longer wait still pages on pacing. The budget ratio is the state that needs a person.
- **Include `code_search` in the budget rule.** Its normal low is 0.1 (issue), so the rule would fire on a normal day.
- **Alert on `devops_cli_github_rate_limit_used` above 0.9.** The used gauge is the complement of the remaining ratio and needs the same division by the limit for no other result, and no rule of the file reads it today (`grep -c devops_cli_github_rate_limit_used` gives 0).
- **Sum the two gauges before the division.** `sum(remaining) / sum(limit)` mixes the budgets of the Service and of a stage Job, so one exhausted identity hides behind the other. `min by (job, resource)` keeps each identity apart.
- **Keep `devops_cli_ai_spend_usd_total` for the two daily alerts and add a coverage alert only.** The devops-cli counter holds 0.52 to 0.62 of the gateway spend on 12-04 to 12-07 and no series at all for `roadmap-stage` on 12-04 to 12-08, so the daily totals understate the spend exactly when a path breaks. The gateway counter holds the spend of every caller and the `end_user` label that the descriptions name.
- **Add both counters for a gateway call.** #4724 rejects it: the fixture would count a gateway call twice, and the dashboard reads the gateway counter for a gateway call and `provider!="gateway"` for the rest.
- **Fire the coverage alert on `absent(devops_cli_ai_spend_usd_total)`.** A series can exist and lag, which is the case of 0.52 to 0.62 on 12-04 to 12-07; `absent()` sees neither a low ratio nor a stale series.
- **Count every `error` value of the cache counter.** A `connection` error and an `open` breaker mean the store does not answer, which `ValkeyRoadmapDown` and `BrainValkeyFallback` already report; a `budget` error is the end of a snapshot load, which the brain handles. Only `reply` and `auth` are the refusals of a live store, which nothing else watches.
- **Read the gauges of the budget rule with a plain selector.** The alert would stay pending when the samples are more than 5 minutes apart; the promtool case with samples 15 minutes apart proves it.
- **Use `rate(...[5m])` for the cache errors.** A series of the Service gets about 4 samples an hour (#4724), so a 5-minute window holds no two samples and the rule would give no value. `increase(...[30m])` reads several.

## Risks / Trade-offs

- **[Risk] The tool-error floors hide a rise of a rarely used tool, because a row that calls a tool fewer than 10 times a day cannot fire.** → The issue accepts the trade: the floors keep 21.5 alert-hours on 3 series, and `devops roadmap eval grades` and the dashboards keep the counts. The 7-day target also assumes no change of the outcome classes of a tool: a change that starts to count failed `shell` commands as errors raises the `shell` ratio of the Coder rows for up to 7 days (the issue's note).
- **[Risk] The budget rule sees no budget that GitHub does not report, because the division of two absent gauges gives nothing.** → `RoadmapServiceGitHubRequestsHigh` still watches the request volume of the Service, and a budget that returns after a gap alerts again within 10 minutes.
- **[Risk] The coverage alert pages when the devops-cli counter stops.** → That is its purpose, and the runbook row of `k8s/README.md` names the counter, the labels `provider` and `job`, and the path of #9034 that the stage Jobs needed.
- **[Risk] The 0.1 line of the budget rule is a judgement of one week of data, and the issue records a lowest `core` ratio of 0.161, a margin of about 40 %.** → The line is one value in one expression: a week of the deployed rule shows whether it fires on a normal day, and a change of the line is one edit and one case.

- **[Risk] The cache rule has 2 samples in its window of 30 minutes, because the series gets a sample each 15 minutes, so a late send leaves 1 sample and `increase` gives no value for that round.** → `for: 15m` makes the alert need the burst to hold, and the stale-ACL rate gives 1,450 errors in 30 minutes, so one missed round does not hide it for long. A promtool case with samples 15 minutes apart proves that the alert fires at that cadence. If it flaps on the real cluster, the window moves to 1 hour with the line at 200.

## Migration Plan

The rules reach the cluster through the values of the monitoring release, so a deploy is the next `devops k8s` apply of the `devops` namespace, with no migration of data and no order between the groups. A rollback is a revert of the commit and the same apply: the file holds no state, and the four case files go with the expressions that they test. The alert history of `RoadmapServiceGitHubThrottled` keeps its name, so a silence or a dashboard query that names it keeps working across the change.

## Open Questions

None. Each question of the refine block of #9201 has its decision in Decisions above.
