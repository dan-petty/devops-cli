# Design: runner Job duration SLI window filter

## Context

`kube_job_status_completion_time` is a gauge that holds the Unix time at which a Job ended, or 0 while the Job has no end (`k8s/devops/monitoring/slos/runner-jobs-duration.yaml:6-8`). kube-state-metrics exposes it while the Job object exists. `last_over_time(...[{{.window}}])` therefore returns the completion time of every Job object that has a sample in the window, regardless of when the Job ended. The `> 0` guard only drops Jobs with no completion time. Sloth replaces `{{.window}}` with each SLO window (`5m`, `30m`, `1h`, `2h`, `6h`, `1d`, `3d`, `4w` for the 28-day period). `time()` at evaluation is the end of the window, so `time() - {{.window}}` is the start of the window.

## Decisions

### Compare the completion time value with the window start in both queries

The changed `error_query` compares the completion time with the window start inside the `max by (job_name)` aggregation, then subtracts the start time as before:

```
count((max by (job_name) (last_over_time(kube_job_status_completion_time{job_name=~"devops-cli-(implement|runner)-.+"}[{{.window}}]) >= time() - {{.window}})
- on (job_name)
max by (job_name) (last_over_time(kube_job_status_start_time{job_name=~"devops-cli-(implement|runner)-.+"}[{{.window}}]))) >= 3600)
or vector(0)
```

The changed `total_query` applies the same comparison and keeps the `> 0` guard:

```
count(max by (job_name) (last_over_time(kube_job_status_completion_time{job_name=~"devops-cli-(implement|runner)-.+"}[{{.window}}]) >= time() - {{.window}}) > 0)
or vector(1)
```

- The comparison is inside `max by (job_name)`, so duplicate series of one Job collapse before the count, as the existing `max by (job_name)` does. It also keeps the `job_name` label that the `- on (job_name)` join uses.
- `>=` keeps a Job whose completion time is exactly the start of the window, matching the requirement "at or after the start of the window".
- `total_query` keeps the `> 0` comparison on the collapsed value. `error_query` gets the same effect because a completion time of 0 is earlier than `time() - {{.window}}`, which is positive for any real Unix evaluation time.
- The `or vector(0)` and `or vector(1)` fallbacks stay, so a window with no completed runner Job still records an error ratio of 0.
- Proof: with the changed spec, `sloth generate --default-slo-period 28d` (sloth v0.16.0) writes `time() - 5m`, `time() - 30m`, `time() - 1h`, `time() - 2h`, `time() - 6h`, `time() - 1d`, `time() - 3d` and `time() - 4w`, and `promtool check rules` (promtool 3.17.0) exits 0. `promtool test rules` passes the three new cases on the changed groups, while on the base groups the 7-hour-old Job case fires the `page` and `ticket` alerts and the mixed case records `slo:sli_error:ratio_rate5m` 1 instead of 0.

### Keep the two existing cases meaningful

The filter removes a Job from a window that starts after its completion time. Two cases of `slo_runner_jobs_duration_tests.yaml` then pass without their Jobs in the windows that they test:

- "Moderate burn (3 of 10 slow Jobs)" holds completion times 5000 and 1500 and reads the alerts at 175m (10500 s). No Job is in the 5 m, 30 m or 1 h window, so no page alert fires for each ratio, and the case no longer tests the page threshold. The case uses completion time 10400, start 6000 for the slow Jobs and start 9900 for the fast Jobs.
- "Every runner Job of the window ends in under 3,600 s" reads the 1 h ratio at 90m (5400 s) with completion time 1500. No Job is in the window. The case uses start 4500 and completion time 5000.

Proof: with these values `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` passes on the changed groups (promtool 3.17.0).

### Keep the SLO objective, threshold, alerting and incident guard unchanged

The issue asks to filter the completion time to each window. It does not ask to change the 90 % objective, the 3,600 s threshold, the burn-rate alerting or the incident step. The filter removes old Jobs from the short windows that drive the page alert, so the alert and the incident guard now see only Jobs that ended in their window. Proof: the objective and threshold at `k8s/devops/monitoring/slos/runner-jobs-duration.yaml:18` and `:31` and the alerting block at `:36-38` are not changed by this plan.

### Update the spec comment, description and the SLO 2 sentence

The comment at `k8s/devops/monitoring/slos/runner-jobs-duration.yaml:8` says the two counts read the Jobs that still exist in the window. After the filter that is wrong. The description at `:19-25` and the SLO 2 sentence at `k8s/README.md:301` say only that the runner Jobs that end count; they should say that each window counts only the Jobs that ended in it, that is whose completion time is at or after the start of the window. The sentence about a window with no completed runner Job and an error ratio of 0 stays true because `total_query` keeps `or vector(1)`.

### Correct each text that describes the old count

The incident step counts the failed events with the `error_query` of the spec (`_EventReads.count` in `src/devops_cli/roadmap/incident.py` puts the window in place of `{{.window}}`). After the filter, its count for `runner-jobs/duration` holds only the slow Jobs that ended in the last `burn_rate_hours`. #10347 added sentences that say the count holds each slow Job object that still exists. The plan corrects them in the same pull request. Proof: `git grep -nE "slow Job( objects?)? that still|objects that still exist, not only" -- src docs/CLUSTER.md docs/guidelines k8s tests/commands` lists them, and `openspec/specs/roadmap-incident/spec.md:329` holds the same statement.

### Read the period record on the Runner Jobs SLI and budget panels

The panels "Runner Jobs SLI: Jobs that end in time", "Runner Jobs error budget: left over 28 days" and "Runner Jobs error budget: left over the rolling 28 days" of `k8s/devops/dashboards/roadmap-pipeline.json` take `1 - max(avg_over_time((ratio_rate1h == ratio_rate1h)[28d:1h]))`, the mean of hourly ratios. `total_query` ends in `or vector(1)`, so an hour with no ended Job records 0 and not NaN. On the base rules a slow Job stays in each hourly ratio while its object exists. After the filter it stays in one hour or so, and each idle hour counts as a good sample. The three panels read the period record in place of the mean:

- SLI: `1 - max(slo:sli_error:ratio_rate4w{sloth_service="runner-jobs", sloth_slo="duration"})`
- Budget left, tile and chart: `1 - max(slo:sli_error:ratio_rate4w{...}) / max(slo:error_budget:ratio{...})`

Since #10475 Sloth records `ratio_rate4w` from the events of the period, and not from the mean of the 5-minute ratios. With the filter it divides the slow Jobs that ended in 28 days by the Jobs that ended in 28 days, among the Jobs whose series Prometheus holds. The record is in `SLO_RECORD_NAMES`. The two tile descriptions drop the sentences about the mean and about an hour with no run. The two burn-rate panels keep their queries, because they read the current window.

Proof: a `promtool test rules` case with one slow Job each day for 4 days, each object held 24 h, and the filtered rules. The panel expression over `[4d:1h]` reads 0.958, although each Job failed. `1 - max(ratio_rate4w)` reads 0.

The `rounds` panels keep the mean of the hourly ratios, because this change does not change their records.

## Rejected alternatives

- **Compare `timestamp(kube_job_status_completion_time)` with the window start.** Rejected because `timestamp()` returns the scrape time of the sample, not the completion time held in the gauge. Proof: with a series whose `kube_job_status_completion_time` value is 7200 sampled every minute, at `eval_time` 9h (32400 s) `timestamp(kube_job_status_completion_time)` is 32400 while the value is 7200, and `timestamp(...) >= time() - 1h` is true (32400 >= 28800) for a Job that ended 7 hours ago. Command: `promtool test rules` (3.17.0) with rules recording `max(timestamp(...))`, `max(kube_job_status_completion_time)` and the comparison; the expected values are 32400, 7200 and 1.
- **Use `increase(kube_job_status_completion_time[{{.window}}])`.** Rejected because `kube_job_status_completion_time` is a gauge, not a counter. Proof: `increase(kube_job_status_completion_time[1h])` returns 0 for a Job whose completion time holds the constant value 7200 over the hour (`promtool test rules` 3.17.0), so it counts no Job.
- **Use `changes(kube_job_status_completion_time[{{.window}}]) > 0`.** Rejected because a Job that completed before the window has no change in the window either: `changes(kube_job_status_completion_time[1h])` returns 0 for the constant 7200 series (`promtool test rules` 3.17.0). It would also count no Job whose object appears in the window already completed, and it would not match the existing promtool cases whose series hold a constant completion time from the start of the test.
- **Keep the `> 0` filter alone.** Rejected because the base rules pass a Job that ended 7 hours ago into every window. Proof: the new promtool case fails on the base rule groups with the `RunnerJobsDuration` `page` and `ticket` alerts at `eval_time` 9h.
- **Filter only `error_query` and leave `total_query` unchanged.** Rejected because the 1 h ratio with one old and one recent slow Job would become 0.5 (one error event, two total events) instead of 1. Proof: the two queries at `k8s/devops/monitoring/slos/runner-jobs-duration.yaml:28-35` divide the error count by the total count; the new mixed case asserts `slo:sli_error:ratio_rate1h` is 1 and `slo:sli_error:ratio_rate5m` is 0.

## Risks / Trade-offs

- The completion time is a Unix timestamp in seconds, and `time() - {{.window}}` is evaluated at each rule evaluation. A Job whose completion time is exactly the start of the window counts in that window; a Job that ended one second earlier does not. This matches the requirement and avoids an extra scrape delay.
- The filter only excludes Jobs that ended before the window start. A Job that ended inside the 1 d, 3 d or 4 w window still counts there, which is intended: those windows cover that time range. The page alert uses (5 m and 1 h) or (30 m and 6 h). The first pair needs a ratio above 13.44 * 0.1 = 1.344, which a ratio cannot reach at a 90 % objective. Only the second pair can fire, above 0.56, so a page needs a slow Job that ended in the last 30 minutes. A slow Job that ended 30 minutes to 1 hour before evaluation gives no page alert. For this reason the requirement and the promtool case say 30 minutes, and not the last hour of issue #10339.
- `time() - {{.window}}` uses a PromQL duration literal in arithmetic. Prometheus 3.x accepts it; promtool 3.17.0 of the devtools image accepts it and `promtool check rules` passes. The deployed Prometheus version is pinned by the environment repository, which is not in this checkout.

- The filter does not change which Jobs the SLI counts. While no `devops-cli-(implement|runner)-*` Job ends, the SLI reads no event. #10492 holds that defect; the live cluster held no Job of this pattern on 2026-12-17 (`kubectl get jobs -n devops`).

## Open questions

- The deployed Prometheus version is not in this checkout. The post-merge check reads the health of the three `runner-jobs-duration` rule groups to confirm that the deployed server loads the duration arithmetic.
