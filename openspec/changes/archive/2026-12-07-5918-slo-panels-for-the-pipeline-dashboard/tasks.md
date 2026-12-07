# Tasks

## 1. The SLO blocks (behavior)

- [x] 1.1 Write the failing cases for both SLOs in `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml`, and the check that the dashboard reads only recorded `slo:*` names in `tests/telemetry/test_telemetry_instruments.py`.
  - Verification: `$ uv run pytest tests/prometheus/test_dashboard_queries.py tests/telemetry/test_telemetry_instruments.py -q`
- [x] 1.2 Add the two SLO blocks to `k8s/devops/dashboards/roadmap-pipeline.json`, before the row `Roadmap Pipeline`.
  - Verification: `$ uv run devops grafana dashboards lint k8s/devops/dashboards/roadmap-pipeline.json && uv run pytest tests/grafana tests/prometheus/test_dashboard_queries.py -q`

## 2. The documents (documents)

- [x] 2.1 Validate the change artifacts.
  - Verification: `$ uv run devops openspec validate 5918-slo-panels-for-the-pipeline-dashboard --strict`

Pending a person after the merge: after the release and after Argo CD syncs the dashboard, an agent runs each new query on the live Prometheus, renders each new panel from Grafana (`/render/d-solo`), posts the images on #5918, and a second agent checks that each query returns data and that no new panel is blank or shows NaN.
