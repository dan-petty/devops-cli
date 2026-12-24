# Proposal: #11126

## Why

The roadmap rows moved from the Service process to the pods of the Workflows `roadmap-sweep` and
`roadmap-metrics` (#10978, closed). Each row pod still writes its series to
`GLOBAL_METRICS`, the prometheus-client registry that only the Service serves on `/metrics`
(`src/devops_cli/server/service.py`, `src/devops_cli/server/counter_series.py`). Prometheus
scrapes no row pod, so a value that a row pod writes is lost when the pod ends (#11126).

The plan run measured the set of series that the Service declares but that a row pod writes:

- `SERVICE_SERIES_NAMES` holds 27 names (`src/devops_cli/telemetry/instruments.py:1696`).
- 16 of the 27 are written by a module that a row pod runs: 10 by
  `stage_submit._count`, `fix_checks_row._count`, `implement_submit._emit_implement_metrics`,
  `consecutive_failures`, `run._count_job` and `run.FailureLedger._set_gauges`, 1 by
  `hook_deliveries._set_gauge` (the metrics pod) and 5 that a row pod and the Service both write
  (`job_launcher.refusal_noted`, `shared_state.RequestWindows`).
- 11 of the 16 are the series of the table of the issue. Each is lost today, so
  `RoadmapServiceJobsFailing`, `RoadmapFixChecksJobWithoutResult`,
  `RoadmapServiceImplementConsecutiveFailures`, `RoadmapServiceRowSuspended`,
  `RoadmapProviderKeySpendLimit` and `RoadmapServiceWebhookDeliveriesFailed` cannot fire, and the
  SLO records of the rows (`src/devops_cli/roadmap/project_review/catalog.yaml`, 11 queries, and
  `src/devops_cli/roadmap/project_review/sre_signals.py`) read a series with no input.
- 8 of the 27 have no writer that runs: 4 in `RoundPause` (`service.py:242`), whose methods no
  module of `src/` calls, 2 that only `prime_service_counters` starts at zero
  (`counter_series.py:191`, `:195`), 1 with no writer in `src/`, and `roadmap_absent_repositories`,
  which the sweep pod writes and no rule or panel reads.

## What Changes

- Capability `metric-instruments`: each of the 11 row-pod series becomes a declared `Instrument`
  and is sent with `emit`. A counter that a row pod sends primes its bounded label sets with
  `prime_counter`, so `increase()` keeps the first count. `SERVICE_SERIES_NAMES` holds only names
  that the Service process writes, and a test fails when a row-pod module writes a series that is
  not a declared `Instrument` or a name of `SERVICE_SERIES_NAMES`.
- Capability `roadmap-service-counters`: the Service stops priming the counters that moved to the
  row pods; `devops_cli_service_jobs_total` carries no `lane` label and counts each row that the
  row pod runs; the round failure counter, the identity refusal counter and their zero samples go.
- Capability `roadmap-service-alerts`: each alert selects the job of the pods that send its series
  (`roadmap-sweep`, or `roadmap-metrics` for the webhook delivery gauge), reads a gauge with the
  value of the newest pod, and the alerts of the removed series go. The recording rule of the job
  counter drops the `lane` label and is renamed `repo_row:devops_cli_service_jobs_total:increase1h`.
- Capability `roadmap-fix-checks`: the watch row primes its counter, sends it with `emit`, and
  `RoadmapFixChecksJobWithoutResult` fires from `job="roadmap-sweep"`.
- Capabilities `roadmap-service-telemetry-dashboard`, `roadmap-service-limits`,
  `roadmap-state/store`: the panel, document and refusal requirements follow the series that the
  change moves or removes.
- Manifest and document changes: `k8s/devops/monitoring/prometheus-rules-values.yaml`, the
  dashboards of `k8s/devops/dashboards/`, the promtool and dashboard-query fixtures, the SLO
  queries of the review catalog, `docs/TELEMETRY.md`, `docs/CLUSTER.md` and `k8s/README.md`.
  A service's behavior is observable, so the change carries spec deltas.

## Capabilities

### Modified Capabilities

- `metric-instruments`: the row-pod Service series are declared instruments, primed and guarded.
- `roadmap-service-counters`: the moved counters leave `prime_service_counters`, the job counter
  loses its lane, and the round failure and identity refusal counters go.
- `roadmap-service-alerts`: selectors, the newest-pod read of each gauge, and the alerts that go.
- `roadmap-fix-checks`: the watch row primes its counter, sends it with `emit`, and its alert
  reads the sweep pods.
- `roadmap-service-telemetry-dashboard`: the panels and the recording rules it names.
- `roadmap-service-limits`: the refused identity is reported by a log line only.
- `roadmap-state/store`: the `ValkeyRoadmapSentinelMissing` alert and row go with the series that
  the alert read.

## Impact

- 11 series move from `GLOBAL_METRICS` to OTLP; 8 series go.
- Each sweep pod adds the zero samples of the bounded label sets of the rows it runs, and the
  labels `row`, `result`, `class`, `repo` of its counters.
- `devops_cli_service_jobs_total` loses the labels `lane` (and keeps `repo`, `row`, `result`,
  `severity`, `class`); the recording rule `repo_lane_row:...:increase1h` becomes
  `repo_row:...:increase1h`.
- 3 alerts go (`RoadmapServiceIdentityRefused`, `RoadmapServiceRoundsFailing`,
  `ValkeyRoadmapSentinelMissing`), 6 alerts and 6 panels change their selector or their read of a
  gauge, and 6 panels of the removed series go.
- The change fits one pull request.

## Feasibility

**Premise verdict:** holds

- `SERVICE_SERIES_NAMES` holds 27 names, and a probe over `src/devops_cli/roadmap` and
  `src/devops_cli/github` lists 16 series that a module a row pod runs writes to `GLOBAL_METRICS`
  (`run.py` `increment_counter(CONST_SERVICE_METRIC_JOBS, ...)` at `run.py:2001`,
  `stage_submit.py:176`, `fix_checks_row.py:438`, `implement_submit.py:691`, `:701`, `:707`,
  `:714`, `consecutive_failures.py:80`, `:105`, `:119`, `:146`, `hook_deliveries.py:202`,
  `run.py:1804`, `:1806`,
  `job_launcher.py:150`, `:156`, `shared_state.py:251`, `:278`, `:281`, `:287`,
  `sweep.py:617`).
- No module of `src/` calls a method of `RoundPause`: `grep -rn "\.pause\b" src/` prints only the
  assignment `self.pause = RoundPause(` (`service.py:553`); the tests call `manager.pause.after`,
  `halted` and `holds` (`tests/github/test_service_limits.py:239`, `:252`, `:253`). The writers of
  `devops_cli_service_halted`, `..._clock_skew_seconds`, `..._shared_state_sentinel_missing` and
  `..._identity_refused_total` are its methods (`service.py:281`, `:318`, `:371`, `:387`, `:402`,
  `:419`, `:421`), so no value of the four series reaches Prometheus.
- `cleanup_absent_repositories` has a caller: `_run_absent_repo_cleanup`
  (`src/devops_cli/commands/roadmap_jobs.py:1587`, called from the `roadmap sweep` command), so the
  issue's sentence "which has no caller" is wrong. The defect holds all the same: the caller runs
  in a sweep pod, whose `GLOBAL_METRICS` is not scraped, and no rule, panel or document reads
  `roadmap_absent_repositories` (`git grep -n roadmap_absent_repositories k8s/ docs/` prints
  nothing). The change removes the write with the series.
- `devops_cli_service_jobs_total` counts nothing today: no caller of `run_due_jobs` gives a lane
  (`roadmap_jobs.py:1639`: `run_due_jobs(target, store, batch=row_batch(selected[0], event),
  table=selected)`), `run_scoped_update` has no caller in `src/` (`grep -rn run_scoped_update
  src/`), and `_count_job` writes only when `lane is not None` (`run.py:1996`).
- The collector names the job of a row pod after `OTEL_SERVICE_NAME`:
  `value: roadmap-sweep` (`k8s/devops/workflowtemplate-roadmap-sweep.yaml:118-119`) and
  `value: roadmap-metrics` (`k8s/devops/workflowtemplate-roadmap-metrics.yaml:85-86`). The
  reproduction query of the issue found 16 rows of `devops_cli_roadmap_row_seconds` for
  `job="roadmap-sweep"` in the same 24 hours.
- The newest-pod read is proven with `promtool` 3.17.0: with a series of `pod="a"` at 1 at t=1m
  and a series of `pod="b"` at 0 at t=4m, the expression of the design returns 0 at t=6m while
  `max by (repo, row, class) (last_over_time(...[1h]))` returns 1.
- The four series `job_create_refused` and the three budget series are written by a row pod and
  by the Service process, so they stay in `SERVICE_SERIES_NAMES`; the guard test of the change
  permits them (design, Your decisions).

## Existing Tool Considered

The change uses `prometheus-client` (`https://deps.dev/pypi/prometheus-client`, the client the
project already uses) and the OpenTelemetry export that each devops process already has through
`src/devops_cli/telemetry/instruments.py` `emit` and `prime_counter`. The search of the
alternatives check of #11126 found no other tool, and the client has no OTLP path for a
short-lived pod. The alternative of scraping the row pods is rejected: a pod can end between two
scrapes (design, Rejected alternatives). The written cost to build, keep and fix the emit path of
this change is the one of the issue's refine block: about 25,000 tokens and 5 hours of agent time.

The change deletes this internal code:

- the 8 constants `CONST_SERVICE_METRIC_JOB_SECONDS`, `CONST_SERVICE_METRIC_ROUND_FAILURES`,
  `CONST_SERVICE_METRIC_JOB_START_TIMESTAMP`, `CONST_SERVICE_METRIC_HALTED`,
  `CONST_SERVICE_METRIC_CLOCK_SKEW_SECONDS`, `CONST_SERVICE_METRIC_SENTINEL_MISSING`,
  `CONST_SERVICE_METRIC_IDENTITY_REFUSED` and `CONST_ROADMAP_ABSENT_REPOSITORIES`, and their 8
  names in `SERVICE_SERIES_NAMES`;
- the 6 `prime_counter` blocks of `prime_service_counters` that start the moved counters at zero,
  and its `lanes` argument (`src/devops_cli/server/counter_series.py:121-197`);
- the `GLOBAL_METRICS` writes of `RoundPause` (`service.py:281`, `:318`, `:371`, `:387`, `:402`,
  `:419`, `:421`), of `cleanup_absent_repositories` (`sweep.py:617`) and the `lane` parameter of
  `_count_job`;
- the 3 alert rules, the 6 dashboard panels, and their promtool, dashboard-query and catalog
  cases.
