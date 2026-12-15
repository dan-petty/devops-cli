# Tasks

## 1. Manifests

- [x] 1.1 Wrap `devops_cli_brain_task_last_success_timestamp_seconds` in `last_over_time(...[$__range])` on panel `id=2` and add `|= "devops_cli.roadmap.brain"` before `| json` on panel `id=27` in `k8s/devops/dashboards/project-brain.json`
  - Verification: `$ uv run devops grafana dashboards lint --live k8s/devops/dashboards/project-brain.json && uv run pytest -n 4 tests/grafana/test_grafana_dashboards.py tests/telemetry/test_telemetry_instruments.py`
- [x] 1.2 Validate kustomize rendering, OpenSpec artifacts, and linters
  - Verification: `$ kubectl kustomize k8s/devops/dashboards >/dev/null && make lint`
