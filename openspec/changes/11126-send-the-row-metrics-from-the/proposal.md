# Proposal: #11126

## Why

The roadmap rows moved from the Service process to the pods of the Workflows `roadmap-sweep` and
`roadmap-metrics` (#10978, closed). A row pod still writes its series to `GLOBAL_METRICS`, the
registry that only the Service serves on `/metrics`. Prometheus scrapes no row pod, so each value is
lost when the pod ends (#11126).

`SERVICE_SERIES_NAMES` (`src/devops_cli/telemetry/instruments.py`) holds 27 names. The plan run put
each name in one of three groups:

- 11 names are the series of the issue table. Only a row pod writes them. Six alerts and the SLO
  queries of the rows read them, so these alerts cannot fire.
- 8 names have no writer that Prometheus can see. The issue names them.
- 8 names have a writer in the Service process. They stay.

## What Changes

- Each of the 11 series is a declared `Instrument`, and its writer sends it with `emit`.
- In a cluster pod, a counter sends a zero sample of the label set that it is about to count, right
  before the count. This is the form of `devops_cli_command_total` (#6425). A pod sends no other
  zero sample.
- A new pod sends the reset of a gauge. The ledger reads the class of the old entry from
  `valkey-roadmap`. The metrics row sends a value on each good read, also when nothing failed.
- `devops_cli_service_jobs_total` has no label `lane`. It counts each row that ends, and each
  repository of a metrics run.
- `prime_service_counters` starts only the counters that the Service counts.
- The 8 names with no writer go, with their writes, 3 alerts and 5 panels.
- Six alerts, one recording rule, one SLO and 6 panels read the job of the pods that send the series.
  They read a gauge as the value of the newest pod.
- The 14 panels, 13 review facts and 3 review templates of the 7 counters read an `anchored` range.
  A bare `increase()` gives up to 1.5 times the count of a short pod.
- The project review, the error budget and the incident step count the events of an SLO with an
  `anchored` range too. The SLO files keep the bare range, because Sloth refuses the modifier.
- With no prime in the Service, a result that no pod counted has no series. The rounds SLO, 2 ratio
  facts, the base of 3 facts and 2 dashboard variables change, so that they still show 0, no rows or
  each repository (design, "Each reader of a moved counter and its zero case").
- Two tests hold the result: one fails when a row pod writes an undeclared series, and one fails when
  the row series of a sweep pod pass 150.

Issue #11126 asks for a prime of each bounded label set. This change primes only the label set that
the pod counts, because the full prime breaks the series budget (design, "Series of one sweep pod").

## Capabilities

### Modified Capabilities

- `metric-instruments`: the row pod series, the zero sample, the reset by a new pod and the guard.
- `telemetry-series-budget`: the primed counters of the Service and the limit for a sweep pod.
- `roadmap-service-counters`: the start at zero, the labels of the job counter, the SLO queries, the
  zero of a missing series and the true total.
- `job-counter-panels`: the `anchored` range of the 7 counters and of the event count of an SLO.
- `grafana-design-colors`: the title of the rounds panel names the row.
- `roadmap-service-alerts`: the job selectors, the newest-pod read and the alerts that go.
- `roadmap-service-limits`: a refused identity gives an error line and no count.
- `roadmap-service-telemetry-dashboard`: the Service row excludes no series.
- `roadmap-pipeline-dashboard`: the two repository variables read a series of each sweep.
- `roadmap-stage-size`: the Service no longer starts the implement counters at zero.
- `roadmap-state/store`: the runbook sentence no longer names the removed alert.
- `valkey-cache-alerts`: the list of served series loses the round failure counter.

`product-monitoring-content` needs no delta. The recording rules keep their names and their selector
`job=~"roadmap-service|roadmap-.+"`, which holds the two jobs of the row pods.

## Impact

- Code: `telemetry/instruments.py`, `roadmap/run.py`, `roadmap/sweep.py`,
  `roadmap/stage/stage_submit.py`, `roadmap/fix_checks_row.py`,
  `roadmap/implement/implement_submit.py`, `roadmap/implement/consecutive_failures.py`,
  `roadmap/project_review/catalog.yaml`, `roadmap/project_review/sre_signals.py`,
  `roadmap/project_review/sre.py`, `roadmap/incident.py`, `prometheus/slo_specs.py`,
  `github/hook_deliveries.py`, `server/counter_series.py`, `server/service.py`, `docs/generator.py`
  and `main.py`, all under `src/devops_cli/`.
- Manifests: the product rules, the SLO `roadmap-service-rounds` and three dashboards.
- Alerts that go: `RoadmapServiceIdentityRefused`, `RoadmapServiceRoundsFailing` and
  `ValkeyRoadmapSentinelMissing`. No series feeds them today, so no working signal is lost.
- The change fits one pull request.

## Feasibility

**Premise verdict:** holds

- The Prometheus queries of the issue gave 0 for each counter and no gauge series on 2026-12-23. The
  same 24 hours held 16 rows of `devops_cli_roadmap_row_seconds{job="roadmap-sweep"}`.
- A search for `GLOBAL_METRICS.set_gauge` and `GLOBAL_METRICS.increment_counter` in
  `src/devops_cli/roadmap` and `src/devops_cli/github` gives 21 writes. 14 of them write the 11
  series, 1 writes `roadmap_absent_repositories`, and 6 write the 4 series that the Service process
  writes too. The last 6 stay.
- The zero sample works in a short pod, but a bare `increase()` gives too much. A sweep pod sends one
  count of `devops_cli_command_total{job="roadmap-sweep"}`. In the hour to 2026-12-24T12:00Z, 22 pods
  sent 0 and then 1. The sum of the bare `increase()` was 32.5, and the `anchored` sum was 22.
- No module of `src/` calls a method of `RoundPause`: `grep -rn "\.pause\b" src/` gives only the
  assignment in `server/service.py`. `cleanup_absent_repositories` has a caller, `sweep_cmd`, against
  the text of the issue. That caller runs in a sweep pod, so the gauge does not get to Prometheus,
  and no rule, panel or document reads it.
- The metrics pod counts no job today. `metrics_cmd` calls `run_metrics_sweep`, and only
  `_execute_due_rows` calls `_count_job`.
- `promtool` 3.17.0 gives the results of the design for the newest-pod read and the `anchored` range.

## Existing Tool Considered

The change uses the OpenTelemetry export that each devops process has (`emit` and `prime_counter`).
The alternatives check of #11126 found no other tool. `prometheus-client`
(`https://deps.dev/pypi/prometheus-client`) has no OTLP path for a short pod. The written cost of the
issue to build, keep and fix this code is about 25,000 tokens and 5 hours of agent time.

The change deletes this internal code:

- 8 constants and their names in `SERVICE_SERIES_NAMES`;
- 10 of the 12 prime blocks of `prime_service_counters`, its arguments `lanes` and `identity`, and
  the tuples `_SERVICE_JOB_ERROR_CLASSES`, `_SERVICE_JOB_SERIES`, `_STAGE_JOB_SERIES` and
  `_FIX_CHECKS_JOB_ACTIONS`;
- the 9 metric writes of `RoundPause` and the metric write of `cleanup_absent_repositories`;
- the module dict `_set_codes` of `github/hook_deliveries.py`;
- 3 alert rules and 5 panels, with their promtool and dashboard query cases.
