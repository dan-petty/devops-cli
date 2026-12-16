# Design

## Context

`proposal.md` gives the defect and its measurement. Four facts of this tree shape the approach:

- The alert is one rule of the group `roadmap-service` in `k8s/devops/monitoring/prometheus-rules-values.yaml` (`serverFiles.devops_cli_alerting_rules.yml`), at lines 286-298. It counts `devops_cli_ai_requests_total{job=~"roadmap-service|roadmap-stage", cached!="true"}` over one hour, counts a series that starts in the hour from zero (`last_over_time(...[1h]) unless last_over_time(...[1h] offset 1h)`, then `or increase(...[1h])`, #2505), and compares the sum with the fixed line 352 after `for: 0m`. `devops_cli_ai_requests_total` appears on 3 lines of the values file, all of them this rule.
- `tests/prometheus/test_k8s_monitoring_alerting.py` writes each group to a temporary rule file and runs `promtool test rules` on a copy of its case file. `MAX_PROMTOOL_ROUNDS = 1_000` bounds each case at 1,000 evaluations of the group, and the rounds of a case are its last `eval_time` over the `evaluation_interval` of its file (`test_no_promtool_case_evaluates_more_rounds_than_the_budget`). A group whose cases need two evaluation intervals has one case file for each (line 182), as `roadmap-service-activity` has with `roadmap_service_activity_hourly_tests.yaml`.
- `check_alerting_table` checks only that each active alert of the product rules has a row in the Alerting table of `k8s/README.md`. No check compares a threshold of a rule with `docs/CLUSTER.md`, and `uv run devops docs check` checks the command lines and the path tokens of the hand-written documents.
- The owner comment of 2026-12-16 in #10217 gives the 7 days of Prometheus: the hourly count of the Service has a p50 of 170, a p95 of 427, a p99 of 538 and a maximum of 614, and the alert fired in 13 of 148 hours. The work grew with the number of repositories in `service.repos` (9), and the spend is about 4.7 USD a day on the gateway ledger, so the alert is a volume guard and not a cost guard.

## Goals / Non-Goals

**Goals:**

- The alert stays quiet on the normal work of the Service and its tail: a limit above the p95 of 427.
- The alert fires on a burst that a runaway loop makes, a factor of 5 or more of the baseline.
- The limit follows the load of the installation, because the load grows with the number of repositories in `service.repos`.
- A person who reads the alert, `docs/CLUSTER.md` or the spec sees the limit that the rule computes and the floor under it.

**Non-Goals:**

- No change of the metric, of its labels or of any code under `src/`. The alert keeps the series, the selectors and the `job=~"roadmap-service|roadmap-stage"` of today.
- No per-row label to find the source of the requests, and no change of the dashboard or of the gateway caps.
- No change of the other alerts of the group, and no new tool.

## Decisions

1. **The limit is 3 times the median hourly count of the last 7 days, and at least 352.** The expression is the sum of today's rule on both sides of the comparison:

   ```
   sum(
   (last_over_time(devops_cli_ai_requests_total{job=~"roadmap-service|roadmap-stage", cached!="true"}[1h])
   unless last_over_time(devops_cli_ai_requests_total{job=~"roadmap-service|roadmap-stage", cached!="true"}[1h] offset 1h))
   or increase(devops_cli_ai_requests_total{job=~"roadmap-service|roadmap-stage", cached!="true"}[1h])
   ) > clamp_min(3 * quantile_over_time(0.5,
   (sum(
   (last_over_time(devops_cli_ai_requests_total{job=~"roadmap-service|roadmap-stage", cached!="true"}[1h])
   unless last_over_time(devops_cli_ai_requests_total{job=~"roadmap-service|roadmap-stage", cached!="true"}[1h] offset 1h))
   or increase(devops_cli_ai_requests_total{job=~"roadmap-service|roadmap-stage", cached!="true"}[1h])
   ))[7d:1h]
   ), 352)
   ```

   The median of the last 7 days is 170 on the load of 2026-12-16, so the limit is 510: above the p95 of 427 and the 419 of the incident, below the p99 of 538 and the maximum 614. A runaway of 5 times the baseline (850 an hour) fires. `promtool` 3.17.0 accepts the expression in the group `roadmap-service` (20 rules) and passes the cases that the new case file holds; the limit expression gives 600 for a steady 200 an hour, 504 for a baseline of 168, and 480 for a baseline of 160.

2. **The median is computed inside the rule, with the subquery `[7d:1h]`, and not by a recording rule.** The group `roadmap-service-recording` records the series that more than one consumer reads (`docs/CLUSTER.md`, Roadmap service, Alert rules): this median has one consumer, the alert. The subquery steps once an hour, so a 7-day window is 168 samples of one sum, which the rule evaluates each minute. `promtool test rules` of the whole 20-rule group over the 7 cases of the new file, the longest 190 hours at a 1-hour interval, takes 6 s, so the cost is small.

3. **The wait is `for: 30m`.** The owner comment of 2026-12-16 asks for 30 minutes. The hourly count falls as the burst leaves the window, so a burst that ends inside 30 minutes does not page, and a burst that stays fires 30 minutes after it starts. The cases of the new file use `evaluation_interval: 1h`, so the condition holds at one evaluation and the alert fires at the next: quiet at the 169th hour and firing at the 170th hour in the burst case.

4. **The floor of 352 comes with `clamp_min`, and it applies only to a cold baseline.** On a baseline of 0 the median is 0, so 3 times the median is 0 and any request would fire. `clamp_min(..., 352)` keeps the guard of the quiet Service at the line it has today: the probe shows 200 requests an hour quiet and 400 firing on a series of 0 for 7 days. The floor is the smaller side only while the median is under 117 an hour; above it, the derived limit is the limit.

5. **The summary gives the count, and the description names the derived limit.** An alert carries one value: with `a > b` it is `a`, the count of the last hour. A person who is paged first needs the size of the burst, and `docs/CLUSTER.md` gives the query for the limit. The description reads: "The roadmap Service sent more model requests in one hour than 3 times the median hourly count of the last 7 days, at least 352. A request that the cache answered does not count (docs/CLUSTER.md, Roadmap service)." It keeps the suffix `(docs/CLUSTER.md, Roadmap service)` that each description of the group has.

6. **The cases of the alert move to a new case file with `evaluation_interval: 1h`.** A rule that reads the last 7 days needs 168 hours of data: at 1 minute a case of 190 hours makes 11,400 rounds of the group, over `MAX_PROMTOOL_ROUNDS = 1_000`, and promtool counts the rounds of a file. `roadmap_service_model_requests_tests.yaml` therefore joins `ROADMAP_SERVICE_GROUP_TESTS` as the second case file of the group `roadmap-service`, as `roadmap_service_activity_hourly_tests.yaml` is for the group `roadmap-service-activity`. The 4 cases of the fixed line in `roadmap_service_tests.yaml` go: at 1 minute a case of 90 to 115 minutes gives the subquery fewer than 2 hourly samples, so the rule reads the median of the burst itself and stays quiet, which is the wrong proof for the alert.

7. **The documents state the derived limit, the floor, the wait and the median of 2026-12-16.** `docs/CLUSTER.md` gives the row of the alert the limit rule, the floor, the median of 170 an hour and the limit of 510 that it gives, and the wait of 30 minutes in the `For` column. The Alerting table of `k8s/README.md` moves the `For` range of the shared row of the group from `0–15m` to `0–30m`. The row keeps the runbook step of today, and adds the query that reads the median, with each `|` of a code span escaped as `\|` for the table. `uv run devops docs check` proves that the code spans resolve; a grep proves the number, because no check compares a threshold of a rule with the document.

8. **The metric keeps its labels.** The key question of the issue body asks whether to add a per-row label to find the source of the requests, and decides no: the metric has no row label, the 419 of the incident is the normal load, and the change clears the warning with the rule alone. The alert keeps the labels of today, so an alert that names the same series keeps its history.

## Rejected alternatives

- **Raise the fixed line to 500, as the Proposed design of the issue body says.** The owner comment of 2026-12-16 in #10217 reads the 7 days and records a p99 of 538 and a maximum of 614, so 500 still fires on the tail of normal work, and it goes stale as `service.repos` grows: 9 repositories now, and the work grew with the count. The same comment asks for a limit derived from the baseline.
- **Keep 352.** The incident hour holds 419 requests, and the alert fired in 13 of 148 hours of normal work (owner comment).
- **Use 3 times the p95 of the last 7 days.** The p95 of the 7 days is 427 (owner comment), so 3 times it is 1,281, above the maximum of 614: no hour of the 7 days would fire, and a runaway loop of 5 times the baseline (850 an hour) would stay quiet.
- **Make the threshold a setting, such as `service.model_requests_per_hour`.** The issue key question rejects it: the threshold is a product alert value and no cluster needs a different value. The median already follows the load of each installation. A setting adds a key, its schema entry, its document row and a release of the Service.
- **Add a per-row label to the counter to find the source.** The issue key question rejects it: the observed 419 is normal load and not a leak, the counter has no row label today, and the change would touch code under `src/` for no cause.
- **Alert on the ratio of the count to the limit.** The value of the alert would be a multiple (1.2 times the limit), so the summary would give no number of requests. The count is the number a person needs first.
- **Take the median of the raw counter, `quantile_over_time(0.5, devops_cli_ai_requests_total[7d:1h])`.** The counter is cumulative, so the median of its samples is the count at the middle of the window and not a count in an hour: with a counter that grows at a steady rate, the median is about half of the current value, so 3 times it is 1.5 times the current value and the alert fires on any steady work.
- **Keep the cases in `roadmap_service_tests.yaml` and raise its `evaluation_interval` to 1 hour.** Its other 41 cases (`grep -c '^  - name:'` gives 45, of which 4 are the cases of this alert) assert waits of 15 minutes and 3 hours at a 1-minute interval, so the file would have to be split anyway; the file per interval is the shape that the tree already uses.

## Risks / Trade-offs

- **[Risk] A sustained rise becomes the new baseline after about 3.5 days, because the median of the 7-day window passes it, so the alert stops while the volume stays high.** → The alert is a volume guard for a burst, which is what the owner comment of 2026-12-16 asks for ("a runaway loop is a factor of 5 or more"). The spend alerts of the group `ai-spend` and `RoadmapServiceGitHubRequestsHigh` keep watching a sustained rise, and the runbook row of the alert names the dashboard that holds the count.
- **[Risk] A series with no history in the last 7 days is measured against the burst itself, so its first burst does not fire.** → The floor of 352 covers a baseline of 0, which the probe shows, and after 7 days of samples the median is the baseline. A new installation sends its first hours with no baseline; the burst of the first hours shows on the dashboard and in the spend.
- **[Risk] The rule evaluates 168 subquery steps each minute.** → Measured: `promtool test rules` of the 20-rule group over the 7 cases of the new file takes 6 s, and the inner expression is one sum of one `increase` over the series of 2 jobs.
- **[Risk] The alert names the count and not the limit, so a person must read the document or run the query for the limit.** → The description names the rule of the limit, and the row of `docs/CLUSTER.md` gives the query and the median of 2026-12-16. The alternative would drop the count from the summary.
- **[Risk] The floor of 352 is a fixed number.** → It applies only while the median is under 117 an hour, where 3 times the median is under the line of today; it keeps the quiet Service from firing on a handful of requests after a cold start.
- **[Risk] The cases of the alert now run at a 1-hour evaluation interval, so they prove the alert one hour after the condition, and not the wait of 30 minutes inside the hour.** → The wait is one line of the rule, and `promtool check rules` accepts it; the cases prove the condition, the limit and the floor, which are the parts that this change derives.

## Migration Plan

The rule reaches the cluster through the values of the monitoring release, so the next `uv run devops k8s deploy-stack --stack devops` applies it, with no migration of data and no order between the groups. A rollback is a revert of the commit and the same apply: the file holds no state, and the new case file goes with the expression that it tests. The alert keeps its name and its labels, so a silence, a dashboard query or a recording of the alert history that names it keeps working across the change.

## Open Questions

- **Should a sustained rise page after the median absorbs it?** This change does not: after about 3.5 days the burst is the baseline. If the owner wants a guard that does not adapt, a second rule over a longer window (30 days, or a fixed line above the maximum of the last 30 days) is the follow-up, and it changes no requirement of this change.
