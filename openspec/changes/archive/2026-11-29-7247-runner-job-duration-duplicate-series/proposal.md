# Proposal: Collapse duplicate series in runner-jobs-duration SLO

## Issue

Closes #7247.

## Why

The `slo-runner-jobs-duration` `error_query` subtracts `kube_job_status_start_time` from `kube_job_status_completion_time` with `on (job_name)`. When `kube-state-metrics` pods restart or multiple scrapes produce two series for one `job_name`, Prometheus raises `found duplicate series for the match group {job_name="..."}` and evaluates no error-ratio sample. Without aggregation by `job_name`, `total_query` also counts duplicate series twice.

## What Changes

- Collapse each side of the binary subtraction in `error_query` and the completion metric in `total_query` of `k8s/devops/monitoring/slos/runner-jobs-duration.yaml` with `max by (job_name) (...)`.
- Re-render `k8s/devops/monitoring/prometheus-rules-values.yaml` with `src/devops_cli/prometheus/slo_rules.py`.
- Add `promtool` unit test cases with duplicate series per `job_name` to `tests/fixtures/prometheus_rules/slo_runner_jobs_duration_tests.yaml`.

## Capabilities

### Modified Capabilities

- `product-monitoring-content`: `slo-runner-jobs-duration` collapses duplicate series per `job_name` before joining `error_query` and counting `total_query`.

## Impact

- `k8s/devops/monitoring/slos/runner-jobs-duration.yaml`
- `k8s/devops/monitoring/prometheus-rules-values.yaml`
- `tests/fixtures/prometheus_rules/slo_runner_jobs_duration_tests.yaml`
