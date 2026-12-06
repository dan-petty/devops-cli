# Proposal: #8463

## Why

Concurrent cluster Jobs (`roadmap-implement`, `roadmap-fix-checks`, `roadmap-fix-conflict`, `devops-cli-job`) and concurrent CLI processes on one host share the same `service.instance.id` (`devops-cli-job` from the CronJob templates or bare `<host>` from `platform.node()`). The OpenTelemetry collector's `delta_to_cumulative` processor keys each metric stream by all resource attributes and drops deltas whose start time is older than the stream start or whose timestamp is not later than the last sample in that stream (`otelcol_deltatocumulative_datapoints{error="delta.ErrOutOfOrder"}` = `8.0056` over 24h in live Prometheus on 2026-12-06). Adding per-writer `service.instance.id` adds `(writers_per_day - 1) * series_per_writer` series per day (`#8023`) while eliminating dropped points.

## What Changes

- Extract `otel_instance_env(name)` in `src/devops_cli/k8s/cluster_job.py` returning `{"OTEL_RESOURCE_ATTRIBUTES": f"service.instance.id={name}"}` and reuse it in `stage_job_env`.
- Include `**otel_instance_env(self.name)` in `RunnerUnit.env` (`src/devops_cli/roadmap/job_launcher.py`), propagating `service.instance.id=<job-name>` into every phase container (`prepare`, `agent`, `publish`) of runner Jobs (`implement`, `fix-checks`, `fix-conflict`).
- Add `_job_env` in `src/devops_cli/commands/k8s/cluster_jobs.py` so `execute_job` sets `service.instance.id=<job-name>` via `otel_instance_env(name)` on `devops-cli` and `roadmap-implement` Jobs as well as stage Jobs.
- Change the fallback `service.instance.id` in `src/devops_cli/telemetry/tracer.py` from `self.host_name` to `f"{self.host_name}-{os.getpid()}"`.
- Update YAML comments in `k8s/devops/cronjob.yaml` and `k8s/devops/cronjob-runner.yaml` (keeping `service.instance.id=devops-cli-job` as the fallback) and update `src/devops_cli/docs/generator.py` / `docs/TELEMETRY.md`.

## Capabilities

- `command-telemetry`

## Impact

- Concurrent cluster Jobs and concurrent workstation CLI commands write disjoint collector metric streams and stop hitting `delta.ErrOutOfOrder` / `delta.ErrOlderStart` drops.
- Prometheus daily series increase follows `(writers_per_day - 1) * series_per_writer` per workload (tracked against `#8023`).
- `k8s/devops/roadmap-service/admissionpolicy.yaml` already permits plain `OTEL_RESOURCE_ATTRIBUTES` env vars on runner and stage phase containers.

## Feasibility

- Live Prometheus (`2026-12-06`): `sum by (error) (increase(otelcol_deltatocumulative_datapoints[24h]))` returned `delta.ErrOutOfOrder: 8.0056`, `delta.ErrOlderStart: 0`; `count by (job, instance) (count_over_time(target_info[24h]))` confirmed `devops-cli-job` shared across `roadmap-implement`, `roadmap-fix-checks`, `roadmap-fix-conflict` plus 18 instances under `devops-cli` (baseline measurement posted on `#8463`).
- Source inspection of `src/devops_cli/k8s/cluster_job.py`, `src/devops_cli/roadmap/job_launcher.py`, `src/devops_cli/commands/k8s/cluster_jobs.py`, and `src/devops_cli/telemetry/tracer.py` confirmed all four writer paths.

## Existing Tool Considered

Uses the standard `OTEL_RESOURCE_ATTRIBUTES` environment variable parsed by `OTELResourceDetector()` from `opentelemetry-sdk` and the existing `stage_job_env` pattern in `src/devops_cli/k8s/cluster_job.py`. No external package is needed (~0 extra dependencies; ~2k tokens to update tests, code, and docs).
