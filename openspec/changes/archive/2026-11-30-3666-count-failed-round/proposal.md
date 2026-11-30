# Proposal

## Why

Issue #3666 reports that a round of the roadmap Service that fails before its first row counts no job. #3495 moved the job count into the roadmap run, one count for each row. A round can fail before any row runs: the job cannot get the roadmap store of the repository, or the listing of the changes in `run_due_jobs` fails. The worker then logs `Service job execution failed` and adds to `devops_cli_service_job_seconds_total`, but no series of `devops_cli_service_jobs_total` grows. So `RoadmapServiceJobsFailing` does not fire when each round of a repository fails at that level, and `RoadmapServiceLaneStalled` does not fire either. This change fits one pull request.

## What Changes

- A new counter `devops_cli_service_round_failures_total` with the labels `repo` and `lane` counts each round whose job raised an error that is not the stop of the Service. It counts a batch round of a lane and a scoped round in the same way.
- The Service creates each label set of the counter, each configured repository and each lane of `service.lanes`, at zero when it starts (the pattern of `src/devops_cli/server/counter_series.py`).
- A round that the stop of the Service ends does not count, as the job counter of #3495 does not count it under `error`.
- The alert `RoadmapServiceRoundsFailing` fires when a repository and lane have round failures in the last hour and no row of that lane counted a job in the same hour. A row that runs keeps the alert quiet.
- Promtool cases prove that the alert fires for a round failure with no row, and stays quiet when a row runs.
- `docs/TELEMETRY.md`, `docs/CLUSTER.md` and `src/devops_cli/docs/generator.py` state the new series, its labels and the alert.

This change alters what a consumer observes (a new series and a new alert), so it carries a spec delta. It fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-service-counters`: The Service creates the round failure counter at zero, and the alert `RoadmapServiceRoundsFailing` reads it.

## Impact

- Code: `src/devops_cli/config/constants.py`, `src/devops_cli/server/service.py`, `src/devops_cli/server/counter_series.py`, `src/devops_cli/telemetry/instruments.py`.
- Monitoring: `k8s/devops/monitoring/prometheus-rules-values.yaml`.
- Tests: `tests/telemetry/test_service_counter_series.py`, `tests/server/test_server_service.py`, `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml`, `tests/prometheus/test_k8s_monitoring_alerting.py`.
- Documents: `docs/TELEMETRY.md`, `docs/CLUSTER.md`, `src/devops_cli/docs/generator.py`.
- The change adds no dependency.

## Feasibility

- The batch round catches the error of the job function and logs `Service job execution failed`, without a count. This is confirmed by reading `_execute_batch_round` in `src/devops_cli/server/service.py:767-820` at origin/main, where the `except` branch logs and calls `self.pause.after`, and no counter grows.
- The scoped round has the same branch. This is confirmed by reading `_execute_scoped_round` in `src/devops_cli/server/service.py:704-760` at origin/main.
- The labels `repo` and `lane` are in `self._labels`. This is confirmed at `src/devops_cli/server/service.py:542`.
- A labelled counter emits no sample until its first child exists, so the counter needs priming. This is the reason of `prime_service_counters` in `src/devops_cli/server/counter_series.py`, as #3495 records it.
- The alert `RoadmapServiceJobsFailing` reads `repo_lane_row:devops_cli_service_jobs_total:increase1h`, and no existing alert reads a round failure. This is confirmed at `k8s/devops/monitoring/prometheus-rules-values.yaml:94-104`.
- The premise holds offline: the rules and the counter need no live cluster. The promtool cases and the Python tests run in this repository.

## Existing Tool Considered

The open tool `prometheus_client` covers the counter and its zero series, as #3495 found. The open tool `promtool` checks the alert and runs its unit tests. Both are present, so the change adds no code for the exposition format. The change adds one counter to the existing registry and one alert rule to the existing group.
