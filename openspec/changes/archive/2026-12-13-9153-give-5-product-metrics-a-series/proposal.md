# Proposal

## Why

#9153: five product alert rules read metrics that Prometheus holds no series for until the first event, so the rules cannot fire and cannot show that the exporter works. `pint` reports the rules in the environment watch, and that watch ignores the five metrics.

## What Changes

- The brain process starts `devops_cli_brain_task_runs_total` at 0 for each task and result pair that the code of that task records, sets `devops_cli_brain_task_last_success_timestamp_seconds` to the process start time for each task that it runs, and sets `devops_cli_brain_undurable_entries` to 0 for its repository.
- The premise step (in mode `on` only) and the watch row start `devops_cli_roadmap_person_cause_inflow_total` at 0 for the one cause that each can emit.
- The Service starts `devops_cli_service_identity_refused_total` at 0 for the identity of its configured GitHub App.
- The summary and the description of `BrainTaskLate`, and the instrument description of `devops_cli_brain_task_last_success_timestamp_seconds`, say that the gauge holds the process start time until the first successful run, because the gauge now holds the process start time when no success exists.
- The title and the description of the panel `Task time since last success` in `k8s/devops/dashboards/project-brain.json` say that the value is the time since the last start or success, because the gauge holds the process start time when no task has succeeded.
- The documents and the comment in `tests/telemetry/test_telemetry_instruments.py` that state that the identity refusal counter has no zero series say that it starts at zero.
- The change uses the existing `prime_counter` helper for OTLP counters and `GLOBAL_METRICS.prime_counter` for the Service `/metrics` counters. It adds no dependency.
- The five `ignoreMetrics` entries of `k8s/monitoring/pint-watch-config.yaml` in dan-petty/homelab stay with dan-petty/homelab#1369, because this repository does not hold that file.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `metric-instruments`: the brain task series and the person cause inflow series start at zero, and the description of the last success gauge names the process start time.
- `roadmap-service-counters`: the identity refusal counter starts at zero for the known identity.
- `product-monitoring-content`: the `BrainTaskLate` text and the project brain dashboard panel name the last start or success.

## Impact

- Code: `src/devops_cli/roadmap/brain_audit.py`, `src/devops_cli/commands/roadmap_brain.py`, `src/devops_cli/roadmap/steps/premise.py`, `src/devops_cli/roadmap/watch_row.py`, `src/devops_cli/server/counter_series.py`, `src/devops_cli/server/service.py`, `src/devops_cli/telemetry/instruments.py` (the description of the last success gauge only), `src/devops_cli/docs/generator.py`.
- Manifest: `k8s/devops/monitoring/prometheus-rules-values.yaml`, `k8s/devops/dashboards/project-brain.json` (the title and the description of one panel).
- Tests: `tests/roadmap/test_roadmap_brain_daily.py`, `tests/roadmap/steps/test_roadmap_step_premise.py`, `tests/roadmap/test_roadmap_run_scoped_update.py`, `tests/server/test_counter_series.py`, `tests/prometheus/test_k8s_monitoring_alerting.py`, `tests/fixtures/prometheus_rules/project_brain_tests.yaml`, `tests/telemetry/test_telemetry_instruments.py` (one comment).
- Documents: `docs/TELEMETRY.md`, `docs/CLUSTER.md`, `k8s/README.md`.
- No new dependency, no new service, no schema change.

## Feasibility

The premise is confirmed from the source of this checkout:

- `record_task_metrics` emits `devops_cli_brain_task_runs_total` and `devops_cli_brain_task_last_success_timestamp_seconds` only when a task ends (`src/devops_cli/roadmap/brain_audit.py:240-245`); `run_repair` emits `devops_cli_brain_undurable_entries` only after its scan (`src/devops_cli/roadmap/brain_upkeep.py:408`).
- The person cause inflow counter is emitted only on a reject (`src/devops_cli/roadmap/steps/premise.py:518`) and on a draft-cap stop (`src/devops_cli/roadmap/watch_row.py:752`). The other four causes in the instrument text have no emit call.
- The Service increments the identity refusal counter only in `_record_halt_state` and `_halt` (`src/devops_cli/server/service.py:289` and `:332`).
- The five alert rules are at `k8s/devops/monitoring/prometheus-rules-values.yaml:77, 669, 1163, 1172, 1216`. The count is 5, the set that the issue names.
- The existing zero-sample helpers are `prime_counter` (`src/devops_cli/telemetry/instruments.py:1232`, #5210) and `GLOBAL_METRICS.prime_counter` (`src/devops_cli/telemetry/metrics.py:103`, #3495). The Service calls the second at start (`src/devops_cli/server/service.py:935`).
- The environment watch config is not in this checkout: `find / -name pint-watch-config.yaml` finds no file. The local `pint --offline lint` uses the relaxed parser of `.pint.hcl` and reports no missing-series finding. So the `ignoreMetrics` claim is unverified here, and the removal is dan-petty/homelab#1369.

## Existing Tool Considered

The change uses `prometheus-client` (Apache-2.0, in use; the `/metrics` registry of the Service) and the OpenTelemetry Python SDK (in use; the OTLP exporter), through the existing `GLOBAL_METRICS.prime_counter` and `prime_counter` helpers. No new tool or dependency is needed, because both clients already create a series when code sets a gauge or calls `labels()`, and the repository already wraps that behavior in the two helpers. The change deletes no code; it removes the identity-refusal exception from `src/devops_cli/docs/generator.py` and `docs/CLUSTER.md`, and from the generated `docs/TELEMETRY.md`.

The change fits one pull request.
