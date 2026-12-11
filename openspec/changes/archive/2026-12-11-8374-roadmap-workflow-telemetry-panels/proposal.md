# Proposal: Read runs in flight from roadmap pods (#8374)

## Why

The `Roadmap Service` row of `k8s/devops/dashboards/roadmap-service-telemetry.json` shows running work only for the Service lanes through `devops_cli_service_job_start_timestamp_seconds`. As roadmap rows run in their own Jobs and Argo Workflow pods, operators cannot see which row pods are running or for which repository.

## What Changes

- Add instant `stat` panel `Runs in flight: running row pods by repository and row` to `k8s/devops/dashboards/roadmap-service-telemetry.json` joining `kube_pod_labels` and `kube_pod_status_phase{phase="Running"} == 1` on `pod`, formatting `repo` from owner/repo labels (defaulting to `all`), and summing by `label_app_kubernetes_io_component` and `repo`.
- Keep existing panel 41 while Service lanes run.
- Add promtool test coverage in `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml`.

## Existing Tool Considered

kube-state-metrics (`kube_pod_labels`, `kube_pod_status_phase`), PromQL, and Grafana cover the metric series, join/label replacement, and display. No new exporter or Python code is added.

## Impact

- Affected files: `k8s/devops/dashboards/roadmap-service-telemetry.json`, `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml`, `openspec/specs/roadmap-service-telemetry-dashboard/spec.md`
