# Design

## Context

A row pod runs `devops roadmap sweep` or `devops roadmap metrics`. The WorkflowTemplates set
`OTEL_SERVICE_NAME` to `roadmap-sweep` and `roadmap-metrics`
(`k8s/devops/workflowtemplate-roadmap-sweep.yaml`,
`k8s/devops/workflowtemplate-roadmap-metrics.yaml`), and the collector uses that name for the label
`job`. A sweep pod runs the 16 rows of `SWEEP_ROWS` (`src/devops_cli/roadmap/sweep.py`). The metrics
pod runs `run_metrics_sweep`. Each pod is a new process, and it lives for minutes.

An `Instrument` goes out over OTLP in these pods already (#11120, closed).

## Goals / Non-Goals

**Goals:**
- Prometheus holds the 11 series of the issue with the job of the pod that sends them.
- Each alert, panel and SLO query of these series reads that job, and it gives the value of the
  newest pod for a gauge.
- Each panel, each review fact and each event count of an SLO shows the true count of a counter.
- One sweep pod adds at most 150 series of the 11 names.
- `SERVICE_SERIES_NAMES` holds only names that the Service process writes.

**Non-Goals:**
- A halt check or a sentinel check in the row pods. No process does these checks since #10978.
- The 3 budget series and `devops_cli_service_job_create_refused`. The Service process writes them
  too, and their alerts read the Service.
- A new name for the recorded series `repo_lane_row:devops_cli_service_jobs_total:increase1h`. It has
  no label `lane` already.
- A job count for the 2 status pages of a metrics run. They belong to no repository.

## Decisions

### The 11 series are instruments with their present names

- Counters: `devops_cli_service_jobs_total`, `devops_cli_service_stage_jobs_total`,
  `devops_cli_service_fix_checks_jobs_total`, `devops_cli_service_implement_jobs_total`,
  `devops_cli_service_implement_failures_total`,
  `devops_cli_service_implement_repair_rounds_total` and
  `devops_cli_service_implement_tokens_total`.
- Gauges: `devops_cli_service_implement_consecutive_failures`, `devops_cli_service_job_suspended`,
  `devops_cli_service_job_retry_after_seconds` and `devops_cli_service_webhook_delivery_failures`.

Each label set stays, but `devops_cli_service_jobs_total` loses `lane`. `_count` of
`fix_checks_row.py` gets its series as an argument (`metric`), so that argument and each field that
gives it change from a name to `Instrument | None`.

### A counter sends a zero sample of the label set that it counts

`increase()` does not see the first count of a new series. `_count_command` in
`src/devops_cli/main.py` solves this for a cluster pod: `prime_counter(COMMAND_TOTAL, [labels])`
sends a point of value 0 and flushes it, then `emit` sends the count (#6425). The change moves these
two calls and the test `runs_in_cluster()` to one function `emit_primed(instrument, value, labels)`
in `src/devops_cli/telemetry/instruments.py`. `_count_command`, `_count_job`, the two `_count`
functions and `_emit_implement_metrics` call it. A workstation sends the count only, as today.

The zero sample and the count are in one series. Thus the zero sample adds no series.

### A panel and a review query read a counter with an `anchored` range

The series of a short pod holds 0 and N, some milliseconds apart. `increase()` and `rate()`
extrapolate past the two samples, so N reads as 1.5 N. In the 24 hours to 2026-12-24T12:00Z, 986 of
1,002 sweep pods sent `devops_cli_command_total` as 0 and then 1, and the bare sum was 1.47 times the
`anchored` sum. The zero sample of #6425 came with a query form for this (`job-counter-panels`).

Each `increase()` and each `rate()` of the 7 counters in a panel or in a review query uses the
modifier `anchored`, for example `increase(S[$__range] anchored)`. It takes the difference of real
samples. The alert `AiSpendTelemetryCoverageLow` uses it already (#11104). A search of the plan run
found 49 ranges in 14 panels, 17 in 13 facts of `catalog.yaml` and 5 in 3 templates of
`sre_signals.py`. The zero fill of 2 facts (below) adds 2 ranges. `promtool` 3.17.0 gave these
results for the changed queries of the 14 panels and of 9 facts, with 2 sweep pods that each send 0
and N:

| Query | Bare | `anchored` | True |
| --- | ---: | ---: | ---: |
| A count of 1 for each pod (panel 47, `prometheus.implement_failures`) | 3 | 2 | 2 |
| Tokens, 1,200 for each pod (panel 71) | 3,600 | 2,400 | 2,400 |
| A ratio (panels 4, 6, 61 and 75, `prometheus.service_slo1`) | the same | the same | the same |
| One pod that counts 3, then a new pod that counts 2 | 5.03 | 5 | 5 |

A ratio uses the form too, so that one test holds one rule. The recorded series of the SLO keep the bare
range, because Prometheus records the SLO as a ratio. The rules of the row pod counters use the form
too. The record `repo_lane_row:devops_cli_service_jobs_total:increase1h` gives 2 for two pods that
count 1 each, and 3 with a bare range. The alerts are the same with a bare range, because an alert
compares the value with 0.

An `anchored` range takes the start value from a sample less than 5 minutes before the window. The
present cases of panels 36 and 69 hold one sample each 15 minutes, which no row pod sends, so their
values change (372 becomes 348.75). Their new cases hold the samples of a pod.

### A Python reader counts the events of an SLO with an `anchored` range

Three readers fill `{{.window}}` of the SLO queries and read the result as a count, not as a ratio:

- `roadmap/project_review/sre.py`: the events and the bad events of the review. It gives `low sample`
  below 20 events.
- `roadmap/error_budget.py`: the events of the budget state, from the rows of `sre.py`.
- `roadmap/incident.py`: the events (20 or more) and the failed events (2 or more) of a page alert.

For the rounds SLO and 14 sweep pods that count 1 run each, `promtool` 3.17.0 gives 21 events with the
bare range and 14 with the `anchored` range. One failed run gives 1.5 and 1, and 1.5 rounds to 2. So a
bare range can open an incident for 14 events with 1 failure.

The spec files stay bare, because `sloth generate` v0.16.0 refuses `anchored`. The new function
`event_count_query(template, window)` of `prometheus/slo_specs.py` fills the window and makes each
`increase()` range `anchored`. `_render_sloth_query` and `_EventReads.count` call it. It keeps the
`last_over_time()` ranges of `runner-jobs-duration.yaml`, because Prometheus refuses the modifier there.

The function applies to each SLO. `promtool` reads the filled queries of the 6 spec files. On the live
Prometheus of 2026-12-24, the 28-day counts of the two gateway SLOs differ by about 0.1 % or less (8,363
and 8,356 slow requests). The two brain MCP totals have no series yet.

### Series of one sweep pod

The budget of `docs/TELEMETRY.md` is 150 OTLP series for one short pod and 300,000 new series a day
for all short pods. The table gives the series that this change adds for 9 repositories:

| Prime | One repository | One sweep of 9 repositories |
| --- | ---: | ---: |
| Each bounded label set (issue text) | 529 | 4,761 |
| Only the counted label set | 16 rows | 144 rows + 5 = 149 |

- 529 is 208 for the job counter (13 results by 16 rows), 220 for the implement Jobs, 34 for the
  stage Jobs, 28 for the failure classes, 17 for the fix-checks Jobs, 11 for the repair rounds and 11
  for the tokens. A sweep each 5 minutes would add 288 x 4,761 = 1.37 million series a day.
- The 5 series are one result of a stage Job, one result of a fix-checks Job, and 3 series of one
  delivered implement Job (Jobs, repair rounds, tokens).
- 144 needs each row to be due for each repository. In the 24 hours to 2026-12-24, the largest pod
  ran 96 of them and the median pod ran 7.
- A suspended row sends 2 gauge series and no count. A failed row sends its count and 2 gauge series,
  and 2 more when its class changes. So a pod can pass 150 while many rows fail.
- All sweep and metrics pods add about 15,700 series of the job counter a day. That is 5 % of the
  300,000. The Service pods stop 57,798 zero series of this counter a day.

A sweep pod is over the budget today for other series: 320 of 1,009 pods held more than 150 series
in 24 hours (median 120, largest 370). A metrics pod holds about 2,950. This change does not repair
that. Its test counts only the 11 names, so other series do not change its result.

### The job counter counts each row, and each repository of a metrics run

`_count_job` loses the argument `lane` and its guard, so `run_due_jobs` counts each row that ends.
`run_metrics_sweep` does not use `run_due_jobs`. Inside its `keep_going` block of a repository, it
calls `_count_job` with the row `metrics`: `success`, with the severity of `counted_warnings`, or the
result, severity and class of the error from `work_span.py`. It then raises the error again, so
`keep_going` keeps its rules.

A run of `devops roadmap run` on a workstation now counts its rows too, with `job="devops-cli"`. Each
reader below has a job selector, so no alert and no SLO reads it.

### A new process sends the reset of a gauge

- **Ledger.** `FailureLedger` knows the class of the last sample only from `_labels`, which is empty
  in a new pod. `succeeded` must read the entry with `read_failure_entry` before
  `clear_failure_entry`. `failed` reads the entry already. Both give the class of the old entry to
  `_report_locked`, which sends 0 for it when the class changes or the entry goes.
- **Webhook deliveries.** Each good read sends one sample for each code that it finds. When it finds
  no failed delivery, it sends one sample of 0 with `code="none"`. The dict `_set_codes` goes. A
  reader takes the newest pod of the repository, and not of the code, so a code that the newest pod
  does not send has no value.
- **Consecutive failures.** `ConsecutiveFailures` reads the old class from `valkey-roadmap` already.
  Only its 4 writes change.

### A gauge is read as the value of the newest pod

Each pod has its own series, so `max(last_over_time(g[1h]))` keeps the 1 of an old pod after a later
pod sent 0. The read is, for the gauge `g` with its job selector and the labels `L` of the group:

```
last_over_time(g[1h])
and (
  max_over_time(timestamp(g)[1h:1m])
  == on (L) group_left ()
  max by (L) (max_over_time(timestamp(g)[1h:1m]))
)
```

`L` is `repo, row, class` for the two ledger gauges, `repo, class` for the consecutive failures and
`repo` for the webhook deliveries. The reader puts `max by (L)` around it, or `sum by (repo)` for the
webhook alert. Panel 60 keeps `max by (repo, code)` around it, because its legend shows the code. The
points of one export have one timestamp, so two codes of one
pod both stay. `promtool` 3.17.0 gave these results in the plan run:

- A webhook gauge of 8 with code 403, then a later pod with 0 and code `none`: the alert stops.
- 4 with code 403, then 4 with code 500 from a later pod: no alert, because the sum is 4.
- A row that 4 pods in turn report as suspended: quiet at 175 minutes, an alert at 185 minutes.
- A suspended gauge of 1, then 0 from a later pod: the read gives 0, and the maximum gives 1.

The window is 1 hour. A sweep pod starts each 5 minutes and reports each suspended row that is due.
A metrics pod starts each 15 minutes. The consecutive failures gauge gets a sample only when an
implement Job ends, so its alert stops 1 hour after the third stop, and the next stop fires it again.

### Each reader names the job of the pods

| Reader | Change |
| --- | --- |
| `repo_lane_row:...:increase1h`, `RoadmapServiceJobsFailing` | the selector stays: `job=~"roadmap-service\|roadmap-.+"` holds both jobs |
| `repo_row_class:devops_cli_service_job_suspended:max` | newest-pod read, same selector |
| `RoadmapServiceRowSuspended` | none: it reads the recorded gauge |
| `RoadmapProviderKeySpendLimit` | the 2 counters read `job="roadmap-sweep"`; the gauge is the recorded gauge |
| `RoadmapFixChecksJobWithoutResult` | `job="roadmap-sweep"` |
| `RoadmapServiceImplementConsecutiveFailures` | `job="roadmap-sweep"`, newest-pod read |
| `RoadmapServiceWebhookDeliveriesFailed` | `job="roadmap-metrics"`, newest-pod read by `repo`; the `kured` condition stays |
| `slos/roadmap-service-rounds.yaml` | `job=~"roadmap-sweep\|roadmap-metrics"` in both queries and the zero fill, then a new render |
| 10 facts of `catalog.yaml`, 3 templates of `sre_signals.py` | the same selector for the job and stage counters, no `container="service"`, and an `anchored` range |
| `sre.py`, `error_budget.py` and `incident.py` | the selector of the SLO file, and an `anchored` range from `event_count_query` |
| `prometheus.implement_runner_jobs`, `prometheus.implement_failures`, `prometheus.implement_jobs_failed` | an `anchored` range; they select no job |
| Panels 36, 37, 47, 61, 67 to 71 and 75 of `roadmap-service-telemetry.json`, panels 4 to 6 of `roadmap-pipeline.json` | an `anchored` range |

The SLO has no job selector today. With one error of `job="devops-cli"`, `promtool` fires
`RoadmapServiceRounds` with the present queries, and the alert stays quiet with the selector.

The panels of `roadmap-service-telemetry.json` select `job=~"$job"`, and that variable lists the row
pods already. Panels 43, 54, 60 and 72 get the newest-pod read. Panel 36 groups by `row` and not by
`lane`, and its title and legend name the row. Target C of panel 69 in `devops-cli.json` gets the
selector of the SLO and an `anchored` range.

### Each reader of a moved counter and its zero case

The Service primes each label set at 0 today. After this change, a result that no pod counted has no
series, and an empty operand makes a ratio empty. A search of `k8s/`, `src/` and `tests/` for the 7
names, their constants, the recorded series and the SLO series gave these readers:

| Reader | No event in the window | Change |
| --- | --- | --- |
| `repo_lane_row:...:increase1h`, `RoadmapServiceJobsFailing` | no recorded series: with no error the alert is quiet, and with errors and no success it fires. The recorded series of the successes ends 1 hour after the last success, and a read over 1 hour keeps its last value for 1 more hour | **the alert reads the recorded series over 5 minutes**, not over 1 hour |
| `RoadmapFixChecksJobWithoutResult`, `RoadmapProviderKeySpendLimit` | no series, so `> 0` is quiet | none |
| `slos/roadmap-service-rounds.yaml`: its records and alert, panels 103 to 107 of `roadmap-pipeline.json`, `project_review/sre.py`, `roadmap/error_budget.py` | a row with no failed run has no error ratio, so a mean over hours holds only the hours with a failure | **zero fill** of the error query |
| `roadmap/incident.py` (error query of the SLO) | the sum of no series is 0 | none for the zero case |
| Variables `repo` and `insight_repo` of `roadmap-pipeline.json` | a repository with no Job in the range is not in the list | **read `devops_cli_roadmap_row_seconds` too** |
| Variable `job` of `roadmap-pipeline.json` | the row `metrics` and the sweep rows give both jobs | none |
| Variable `repo` of `roadmap-service-telemetry.json` | it reads `devops_cli_roadmap_row_seconds` already | none |
| Panels 5, 37, 47, 70 and 71 | the text `0` (`noValue`) | none |
| Panel 4 | a class with Jobs and no success gives 0 (`or ... * 0`), and a class with no Job has no bar | none |
| Panels 6 and 75 | a class or a repository with no delivered item or no ready pull request has no value, and today `x / 0` | none |
| Panel 61 | rounds with no error give 0 (`or ... * 0`) | none |
| Panels 36, 67, 68 and 69, target C of panel 69 in `devops-cli.json` | no line, and the `noValue` text when no line stays | none |
| `prometheus.service_slo1`, `prometheus.service_rows_below_objective` | a row with only errors has no ratio, so the worst row is not in the list | **zero fill** of the success sum |
| `prometheus.stage_successes`, `stage_errors`, `stage_peak_hour`, `alternatives_rounds` | 0 when the row ended a round (`base`), else `skipped` | none |
| `prometheus.implement_failures` | `skipped`, because its `base` is its own counter | **base** `devops_cli_service_implement_jobs_total`: 5 Jobs and no failure give 0, and no Job gives `skipped` |
| `prometheus.implement_jobs_failed` | the same results with its present `base` | none |
| `prometheus.implement_runner_jobs`, `prometheus.stage_jobs` | `skipped`, because the `base` is their own counter | **base** the rounds of the row `implement` or `stage`: no Job gives 0 or no rows |
| `prometheus.service_golden_traffic`, `_errors`, `_saturation` and the 3 templates of `sre_signals.py` | the row `metrics` counts each repository each 15 minutes, and the error ratio has `or ... * 0` | none |
| `roadmap/failure.py`, `k8s/check.py`, `grafana/pipeline_dashboard.py` | they read the text of a query and no series | none |
| `tests/server/test_counter_series.py`, `test_server_service.py`, `tests/telemetry/test_service_counter_series.py` | they expect the primes | tasks 4.1 and 4.2 |

The zero fill of a sum `S` with the sum `V` of the runs with result `success` or `error` is
`S or V * 0`. `promtool` 3.17.0 gave these results in the plan run, and a probe test of the dispatcher
gave the results of the facts:

- 96 sweep pods in 48 hours, of which 1 failed: the mean of the 1-hour error ratio is 40 % with no
  fill and 0.85 % with the fill. The budget is 1 %.
- A row with only errors: `prometheus.service_rows_below_objective` gives no row with no fill, and the
  row at 0 with the fill.

On the live Prometheus of 2026-12-24, `devops_cli_roadmap_row_seconds` gave the 9 managed
repositories as values of the label `repo` in 1 hour. The two counters that the variables read today
gave 7 of them in 7 days and 3 in 24 hours, without the primes of the Service. The 3 changed bases
need a `base_reason`, because the loader refuses a base that the query does not name.

### Series with no writer go

| Series | Why Prometheus holds no value | What goes with it |
| --- | --- | --- |
| `devops_cli_service_job_seconds_total` | only the start at zero | its prime |
| `devops_cli_service_round_failures_total` | only the start at zero | its prime, `RoadmapServiceRoundsFailing`, panel 902 |
| `devops_cli_service_job_start_timestamp_seconds` | no writer in `src/` | panel 41 |
| `devops_cli_service_identity_refused_total` | written by `RoundPause`, which no module calls | its prime, 2 writes, `RoadmapServiceIdentityRefused`, panel 44 |
| `devops_cli_service_halted` | the same | 2 writes, one query of panel 909 |
| `devops_cli_service_shared_state_sentinel_missing` | the same | 4 writes, `ValkeyRoadmapSentinelMissing`, one query of panel 909 |
| `devops_cli_service_clock_skew_seconds` | the same | 1 write, panel 910 |
| `roadmap_absent_repositories` | written in a sweep pod, and no rule, panel or document reads it | 1 write in `cleanup_absent_repositories` |

These 5 panels hold 6 queries. `prime_service_counters` keeps the triggers and the budget holds. The
webhook router starts `devops_cli_service_webhook_deliveries_total` and
`devops_cli_service_roadmap_items_closed_total` at zero, and it does not change.

### The guard test

`tests/telemetry/test_row_pod_series.py` reads each `*.py` file below `src/devops_cli/roadmap/` and
`src/devops_cli/github/` with `ast`. It has no list of modules, because a list omits a later module.

1. Each write to `GLOBAL_METRICS` must name a constant of `config/constants.py` whose value is in
   `SERVICE_SERIES_NAMES`. The message gives the file, the line and the name. The test must find the
   writes of `shared_state.py` and `job_launcher.py`, so a walk that reads no file fails.
2. Each of the 8 names of `SERVICE_SERIES_NAMES` must have a write in `src/devops_cli/server/`,
   `roadmap/shared_state.py` or `roadmap/job_launcher.py`. This proves that a write is in the code. It
   does not prove that the write runs.
3. A sample module that writes an undeclared gauge must give the message of case 1.

## Rejected alternatives

- **Scrape the row pods.** A pod can end between two scrapes, and only the Service pod has the
  annotation `prometheus.io/scrape` (`k8s/devops/roadmap-service/deployment.yaml:41`).
- **Prime each bounded label set.** One sweep pod would send 4,761 series, and the limit is 150.
- **Prime only the label sets that an alert reads.** The alert and the SLO read the results `success`
  and `error`, which are 11 of the 13 label sets of a row. One sweep pod would send 1,584.
- **Prime in the Service.** The zero samples would be series of `job="roadmap-service"`, and
  `increase()` would still not see the first count of a row pod.
- **Keep the codes of the last read in `valkey-roadmap`.** It needs a new key and a new failure case.
  One 0 sample and a read by `repo` give the same result.
- **Read `max by (...) (last_over_time(g[1h]))`.** It gives 1 after a later pod sent 0 (`promtool`
  3.17.0).
- **Read `g` with no window.** Prometheus drops a series 5 minutes after its last sample, so
  `for: 3h` of `RoadmapServiceRowSuspended` can start again between two pods.
- **Read a counter with the present form of `job-counter-panels`** (`last_over_time()` for a new
  series, else `increase()`). It needs 3 reads in place of 1 and has no form for `rate()`. It also
  loses a count when the window starts between the 0 and the count (`promtool` 3.17.0).
- **Give each recorded series a new name and a narrow selector.** The present selector holds both
  jobs. New names would change 3 specs, 2 documents and the fixtures, and give no new result.

## Risks / Trade-offs

- `emit_primed` flushes one time for each count. The flush waits at most 1 second
  (`DEFAULT_OTEL_DRAIN_TIMEOUT_SECONDS`). When the collector does not answer, a sweep of 144 rows
  loses at most 144 seconds of its 600.
- When a periodic export falls between two codes of one webhook read, the newest-pod read gives only
  the second code until the next read, 15 minutes later.
- No alert tells of a refused identity or a missing sentinel. This is so since #10978: the two alerts
  read series that no process writes. The follow-up below brings the checks back.
- `devops_cli_service_state_unkept` stays, because the Service sets it to 0 at start. No process
  sets it to 1, so `RoadmapServiceStateUnkept` cannot fire (follow-up).
