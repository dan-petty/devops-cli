# Design

## Counter and labels

The round failure counter `devops_cli_service_round_failures_total` has the labels `repo` and `lane`. Its name follows the `_total` rule of `docs/CONTRIBUTING.md` (section 5), and the constant is `CONST_SERVICE_METRIC_ROUND_FAILURES` in `src/devops_cli/config/constants.py`. The worker increments it with `self._labels`, which already holds `repo` (the configured name, or the bounded value of `metric_repo_value`) and `lane`.

## Rejected alternatives

- A reserved value of the label `row`, such as `round`, on `devops_cli_service_jobs_total`. Rejected. The issue requires that a failed round is not mixed with the job count of a row, and `RoadmapServiceJobsFailing` and the project review read the job counter by `row`, so a reserved row would appear as a job row of the lane. Evidence: `src/devops_cli/roadmap/project_review/catalog.yaml:206-310` filters `row` in each query.
- A separate `result` value `round_error` on the job counter. Rejected for the same reason: `result` is summed in the success ratio of `catalog.yaml:206-207`, so a round error would lower the job success ratio of each row.

## Which rounds count

Both worker paths count, because both log `Service job execution failed` and both end with no row run:

- The batch round (`_execute_batch_round`) counts when its job function raises an error that is not the stop of the Service. A row that already ran keeps its own count in `devops_cli_service_jobs_total`. The alert below stays quiet when a row of the lane counts a job in the window.
- The scoped round (`_execute_scoped_round`) counts in the same way.

The stop of the Service ends a round through `ended_by_stop(exc)`. That round returns `stopped` from `_end_in_stop` and counts nothing here, as the job counter does not count it under `error`.

## Zero series

`prime_service_counters` creates the label sets `repo` by `lane` for each configured repository and each lane of `service_lanes`, the same sets that `devops_cli_service_job_seconds_total` already has. A pod that starts counts the series at 0, so `increase()` sees the first failure.

## The alert

`RoadmapServiceRoundsFailing` in the group `roadmap-service` of `k8s/devops/monitoring/prometheus-rules-values.yaml`:

- The expression is `sum by (repo, lane) (increase(devops_cli_service_round_failures_total{job="roadmap-service"}[1h])) > 0` unless the same lane has a job count in the same window, `sum by (repo, lane) (increase(devops_cli_service_jobs_total{job="roadmap-service"}[1h])) > 0`. The join is on `repo` and `lane`, because a round failure has no `row`.
- The alert fires for 30 minutes, the `for` of `RoadmapServiceJobsFailing`, so a single transient round failure does not page.
- The labels are `severity: warning`, and the annotations name the repository and the lane, as `RoadmapServiceJobsFailing` does.

## Tests

- `tests/telemetry/test_service_counter_series.py` checks that the counter exists at 0 for each repository and lane after the priming function runs.
- `tests/server/test_server_service.py` checks that a batch round whose job function raises adds 1 to the counter with the repository and the lane, and that a round that the stop ends adds nothing.
- `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml` holds the promtool cases: the alert fires when round failures grow and no job counts in the window, and stays quiet when a row of the lane counts a success.
- `tests/prometheus/test_k8s_monitoring_alerting.py` checks that each `roadmap-service` alert has a row in `docs/CLUSTER.md`.
