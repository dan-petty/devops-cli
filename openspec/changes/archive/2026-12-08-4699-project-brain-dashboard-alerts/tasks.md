# Tasks

## 1. Behavior

- [x] 1.1 Register `project-brain.json`, `_VALKEY_SERIES_DASHBOARDS`, and promtool cases in tests
  - Verification: `$ uv run pytest -n 0 tests/prometheus/test_k8s_monitoring_alerting.py -k project_brain`
- [x] 1.2 Author `k8s/devops/dashboards/project-brain.json`, `kustomization.yaml`, `roadmap-pipeline.json` link, and `project-brain` alert group
  - Verification: `$ uv run devops grafana dashboards lint k8s/devops/dashboards && uv run pytest -n 0 tests/grafana/test_grafana_dashboards.py tests/telemetry/test_telemetry_instruments.py tests/prometheus/test_k8s_monitoring_alerting.py`

## 2. Documents

- [x] 2.1 Add alert runbook rows to `k8s/README.md` and pass `make lint`
  - Verification: `$ make lint`
