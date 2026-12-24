# Design

## Context

A row pod runs one of two commands: `devops roadmap sweep --repo <repo>` in the Workflow
`roadmap-sweep` (`k8s/devops/workflowtemplate-roadmap-sweep.yaml:76-80`) and `devops roadmap
metrics` in the Workflow `roadmap-metrics` (`k8s/devops/workflowtemplate-roadmap-metrics.yaml`).
The sweep pod runs the rows of `SWEEP_ROWS` (`src/devops_cli/roadmap/sweep.py:95`), which holds
the rows `stage`, `fix_checks`, `implement`, `refine`, `alternatives`, `task` and the other rows
that call no model; the metrics pod runs the row `metrics`. The two WorkflowTemplates set
`OTEL_SERVICE_NAME` to `roadmap-sweep` (`:118-119`) and `roadmap-metrics` (`:85-86`), and the
collector names the Prometheus `job` label after it. The reproduction query of #11126 found 16 rows
of `devops_cli_roadmap_row_seconds` for `job="roadmap-sweep"` in 24 hours.

The instruments of `src/devops_cli/telemetry/instruments.py` already export over OTLP in these
pods: #11120, closed, moved `devops_cli_roadmap_sweep_last_success_timestamp_seconds`,
`devops_cli_roadmap_run_last_paused_timestamp_seconds` and
`devops_cli_service_webhook_unresolved_deliveries` there. A name that ends in `_total` keeps its
name in Prometheus, as `devops_cli_ai_requests_total` shows: it is a counter of `INSTRUMENTS` and
`k8s/devops/monitoring/prometheus-rules-values.yaml:326` selects it with that name.

## Goals / Non-Goals

**Goals:**
- Each of the 11 series of the table of the issue is sent from the pod that writes it, so
  Prometheus holds it with the job label of that pod.
- Each alert, panel and SLO query of these series reads the job of the pods that send it.
- A gauge that a short-lived pod sets is read as the value of the newest pod.
- `SERVICE_SERIES_NAMES` holds only names that the Service process writes, and a test holds the
  line.
- The series with no writer that runs are gone, with their alerts and panels.

**Non-Goals:**
- Connecting the halt and sentinel checks in the row pods, and keeping the critical alerts on
  them. No module of `src/` calls a method of `RoundPause` (`service.py:553` is the only mention
  of `.pause` in `src/`), so the Service checks no halt and reads no sentinel since #10978
  (closed). That
  is a separate change (open question below).
- The three budget series and `devops_cli_service_job_create_refused`. A row pod and the Service
  process both write them (`shared_state.py:251`, `:278`, `:281`, `:287`; `job_launcher.py:150`,
  `:156`, and `job_probe.py:178`, `:194` in the Service), the Service keeps its own series, and
  the alerts on them read the Service series. They stay in `SERVICE_SERIES_NAMES`.
  `RoadmapServiceGitHubThrottled` keeps its selector `job=~"roadmap-service|roadmap-stage"` and
  `RoadmapServiceGitHubRequestsHigh` keeps `job="roadmap-service"`; the issue asks for no change
  to them.
- No compatibility: the `lane` label and the recorded series name go.

## Decisions

### The 11 series are declared instruments, sent with `emit`

The names stay `devops_cli_service_*`, so each rule, panel and document keeps its name. The kind
of each instrument is the kind of the series: 7 counters and 4 gauges, with the unit `1`:

- counters: `devops_cli_service_jobs_total`, `..._stage_jobs_total`,
  `..._fix_checks_jobs_total`, `..._implement_jobs_total`, `..._implement_failures_total`,
  `..._implement_repair_rounds_total`, `..._implement_tokens_total`;
- gauges: `devops_cli_service_implement_consecutive_failures`, `..._job_suspended`,
  `..._job_retry_after_seconds`, `..._webhook_delivery_failures`.

The writer of each calls `emit(instrument, value, attributes)` with the same labels it writes
today, and its name leaves `SERVICE_SERIES_NAMES`. The description of each instrument names its
labels and the series bound, as the other instruments of the file do.

### Each moved counter primes its bounded label sets in the pod that counts

`increase()` loses the first count of a labelled series (`prime_counter`,
`instruments.py:1468`), so the row pod primes the label sets of the counter it is about to use,
for the repositories that this pod runs rows for (`roadmap sweep --repo` names one; a sweep of all
repositories names each of `service.repos`):

- `jobs_total`: `repo`, `row`, `result`, `severity`, `class` of `_SERVICE_JOB_SERIES`
  (`counter_series.py:51`), for the rows that this pod runs. No `lane`.
- `stage_jobs_total`: `repo`, `result`, `class` of `_STAGE_JOB_SERIES` (`counter_series.py:66`).
- `fix_checks_jobs_total`: `repo`, `result` of `_FIX_CHECKS_JOB_ACTIONS` and `FixChecksResult`
  (`counter_series.py:78`).
- `implement_jobs_total`: `repo`, `item_class` of `CONST_BRANCH_TYPES`, `size_bucket` of
  `SIZE_BUCKETS`, `result`.
- `implement_failures_total`: `class` of `FailureClass`, `repo`.
- `implement_repair_rounds_total` and `implement_tokens_total`: `repo`, `item_class`.

The tuples `_STAGE_JOB_SERIES`, `_FIX_CHECKS_JOB_ACTIONS` and `_SERVICE_JOB_SERIES` move with the
prime to a module that the row pods and `counter_series.py` both import (the module stays
`src/devops_cli/roadmap/`, and `counter_series.py` keeps reading `SERVICE_JOB_SERIES` for
`webhook_deliveries_total` only if it needs it; it does not). `prime_service_counters` loses its
`lanes` argument, its `lane_rows` local and the six prime blocks of the moved counters
(`counter_series.py:121-197`), and keeps `webhook_deliveries_total`, `triggers_total` and
`budget_holds_total`. Its caller `service.py:569` passes no `config.lanes`.

### The job counter counts each row that the pod runs, with no lane

`_count_job` (`run.py:1988`) drops the `lane` parameter and writes with `emit` for each outcome,
whatever the caller. `devops_cli_service_jobs_total` keeps the labels `repo`, `row`, `result`,
`severity` and `class` (`_SERVICE_JOB_SERIES`). The recording rule
`repo_lane_row:devops_cli_service_jobs_total:increase1h` becomes
`repo_row:devops_cli_service_jobs_total:increase1h`, sums by `(repo, row, result)` over
`job=~"roadmap-sweep|roadmap-metrics"`, and `RoadmapServiceJobsFailing` keeps its join on
`repo` and `row` (`prometheus-rules-values.yaml:115-120`). The SLO queries of the review catalog
and of `sre_signals.py` select `job=~"roadmap-sweep|roadmap-metrics"` and drop
`container="service"`.

### A gauge of a short-lived pod is read as the value of the newest pod

A row pod sends its gauges once and ends. The collector gives each pod its own series (the pod
and instance labels differ), so `max by (...) (last_over_time(g[1h]))` keeps the 1 of an old pod
after a later pod sent 0. The read is:

```
max by (<group>) (
  last_over_time(<g>[1h])
  and (
    max_over_time(timestamp(<g>)[1h:1m])
    == on (<group>) group_left ()
    max by (<group>) (max_over_time(timestamp(<g>)[1h:1m]))
  )
)
```

`timestamp(<g>)` gives the time of the sample of each series (not the evaluation time), and the
`==` keeps the series of each group whose last sample is the newest. Proof with `promtool` 3.17.0:
with `devops_cli_service_job_suspended{job="roadmap-sweep", pod="a", repo="example/app",
row="stage", class="timeout"}` at 1 at t=1m and the same series with `pod="b"` at 0 at t=4m, the
expression gives 0 at t=6m, and `max by (repo, row, class) (last_over_time(...[1h]))` gives 1. The
step `1m` of the subquery keeps every sample inside the 5-minute lookback of the instant
selector (60 inner steps for the 1-hour window).

The gauges read this way are `devops_cli_service_job_suspended`,
`devops_cli_service_job_retry_after_seconds`,
`devops_cli_service_implement_consecutive_failures`,
`devops_cli_service_webhook_delivery_failures`, and the recording rule
`repo_row_class:devops_cli_service_job_suspended:max` that reads the first
(`prometheus-rules-values.yaml:41-43`). The recording rule selects `job="roadmap-sweep"`, the job
of the sweep pods that write the gauge.

### The job label of each alert and panel is the job of the pods that send the series

`job="roadmap-sweep"` for the series of the sweep rows: the job counter, the stage jobs counter,
the fix-checks jobs counter, the four implement counters, the consecutive failures gauge, the two
FailureLedger gauges. `job="roadmap-metrics"` for `devops_cli_service_webhook_delivery_failures`,
which the metrics row writes (`run.py:1006`). A counter is read with `increase()` over a window
and summed, so no pod label enters the sum. A selector that a workstation, `job="devops-cli"`,
must not count keeps its job matcher.

### Series with no writer that runs are removed

8 names leave `SERVICE_SERIES_NAMES` and their constants, writes and zero samples go:

| Series | Proof that no writer runs | What goes with it |
| --- | --- | --- |
| `devops_cli_service_job_seconds_total` | only `prime_service_counters` starts it (`counter_series.py:191`) | the prime, the constant |
| `devops_cli_service_round_failures_total` | only `prime_service_counters` starts it (`counter_series.py:195`) | `RoadmapServiceRoundsFailing`, the round failure requirement, the constant |
| `devops_cli_service_job_start_timestamp_seconds` | no writer in `src/` | the constant, the panel at `roadmap-service-telemetry.json:613` |
| `devops_cli_service_halted`, `devops_cli_service_clock_skew_seconds`, `devops_cli_service_shared_state_sentinel_missing`, `devops_cli_service_identity_refused_total` | the writers are methods of `RoundPause`, which no module of `src/` calls (`grep -rn "\.pause\b" src/`) | their writes in `service.py`, `RoadmapServiceIdentityRefused`, `ValkeyRoadmapSentinelMissing`, the row of `k8s/README.md:341`, 4 panels, the requirement `The Service starts the identity refusal counter at zero` |
| `roadmap_absent_repositories` | the write at `sweep.py:617` runs in a sweep pod, which Prometheus does not scrape, and no rule, panel or document reads the gauge | the write, the constant, the sentence of `sweep.py:568` |

### The guard test

`tests/telemetry/test_row_pod_series.py`:

1. The guard reads each `*.py` file below `src/devops_cli/roadmap/` and `src/devops_cli/github/`
   with `ast`. The code of these two folders runs in the row pods. The guard has no list of
   modules, because a list omits each module that a later change adds: an earlier form of this
   plan omitted `roadmap/shared_state.py` and `roadmap/job_launcher.py`. The guard collects every
   call of a method of `GLOBAL_METRICS`, with the name of the constant of its first argument. A
   case fails for each name that is not in `SERVICE_SERIES_NAMES` (a series that only a row pod
   writes must be a declared instrument), and for a first argument that is no constant of
   `config/constants.py`. The message names the file, the line and the series. A second assertion
   says that the walk found a write in `roadmap/shared_state.py` and one in
   `roadmap/job_launcher.py`, so a walk that reads no file cannot pass.
2. A case walks `SERVICE_SERIES_NAMES` and asserts that each name is written by a module of the
   Service process: the `GLOBAL_METRICS` calls of `server/counter_series.py`,
   `server/service.py`, `server/routes/webhooks.py`, `server/routes/telemetry.py`,
   `roadmap/shared_state.py` and `roadmap/job_launcher.py` (which `roadmap/job_probe.py` calls).
3. A case gives the guard a synthetic module that writes `GLOBAL_METRICS.set_gauge` of a series
   that no `Instrument` declares, and asserts that it reports the finding. This is the case that
   fails when a row pod writes a series that is not a declared `Instrument`.

The 4 series that a row pod and the Service both write (`job_create_refused`,
`budget_holds_total`, `budget_limit_requests`, `budget_spent_requests`) are in
`SERVICE_SERIES_NAMES`, so case 1 permits them without an allowlist of its own.

## Rejected alternatives

- **Keep `GLOBAL_METRICS` and scrape the row pods.** Rejected: a row pod lives for minutes and can
  end between two scrapes, the annotation `prometheus.io/scrape: "true"` is on the Service pod
  only (`k8s/devops/roadmap-service/deployment.yaml:41`), and the sweep pods carry
  `app.kubernetes.io/name: devops-cli-job` (`workflowtemplate-roadmap-sweep.yaml:15`), which is
  not the job of any of their series.
- **Read a gauge with `max by (...) (last_over_time(g[1h]))`.** Rejected: a later pod's reset to 0
  is another series, so the maximum keeps the old value. Proof: `promtool` 3.17.0 gives 1 for the
  input of the probe above.
- **Read a gauge with `timestamp(last_over_time(g[1h]))`.** Rejected: `last_over_time` stamps its
  result at the evaluation time, so both series of the probe have the timestamp 360 at t=6m and
  the comparison keeps both.
- **Read a gauge with a plain selector (`g` with the default 5-minute lookback).** Rejected: the
  series of a pod ends about 5 minutes after its last sample, so a condition that must hold for 3
  hours (`RoadmapServiceRowSuspended`, `for: 3h`) would reset between two pods.
- **Keep the `lane` label on `devops_cli_service_jobs_total` with one constant value.** Rejected:
  the Service runs no lanes since #10978 (closed), so the label would carry no
  information and would break the rule join on `repo`, `row` and `result`.
- **Connect the writers of the 8 removed series again.** Rejected: no round runs in the Service
  since #10978 (closed), so `RoundPause` has no caller to connect; `cleanup_absent_repositories` runs in a
  sweep pod and no rule reads its gauge; `job_seconds_total` duplicates
  `devops_cli_roadmap_row_seconds`, which the rows send over OTLP already.
- **Drop `devops_cli_service_jobs_total` and the SLO records with it.** Rejected: the SLO records
  of the roadmap rows read the counter (`src/devops_cli/roadmap/project_review/catalog.yaml`:
  10 of the 11 entries that select `job="roadmap-service"`; the eleventh reads
  `devops_cli_roadmap_row_seconds`) and the counter has a clear writer, the row that ends.
- **Prime the bounded label sets in the Service, as before.** Rejected: the Service no longer
  counts these series, so its zero samples would be another series with `job="roadmap-service"` and
  `increase()` would still lose the first count of the row pod's series.

## Risks / Trade-offs

- A sweep pod of the whole installation primes the label sets of 9 repositories for each counter of
  the rows it runs. The Service held the same sets in one process before; each row pod now holds
  the sets of the rows that it runs. `docs/TELEMETRY.md` gives the series budget per short pod
  (at most 100 cluster-monitoring series and 150 OTLP series) and the test
  `tests/telemetry/test_telemetry_instruments.py` holds the documented bounds of the instruments.
- Removing `RoadmapServiceIdentityRefused` and `ValkeyRoadmapSentinelMissing` leaves no alert on a
  refused identity or a missing sentinel until the row pods check them again.

## Open question

- Which pod must fail closed on a refused identity and on a missing `roadmap:v1:sentinel` now that
  no round runs in the Service, and which alert must return with it. This change removes the two
  alerts because no series feeds them; the follow-up issue is named under "Workflow follow-up" of
  the tasks.
