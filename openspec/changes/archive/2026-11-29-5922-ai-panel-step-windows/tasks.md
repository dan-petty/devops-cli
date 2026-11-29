# Tasks

## 1. Behavior

- [x] 1.1 Add failing dashboard panel tests and promtool fixture cases in `tests/grafana/test_grafana_dashboards.py`, `tests/fixtures/dashboard_queries/ai-spend.yaml`, and `tests/fixtures/dashboard_queries/devops-ai-rag.yaml`
  - Verification: `$ uv run pytest tests/grafana/test_grafana_dashboards.py tests/prometheus/test_dashboard_queries.py -k "ai-spend or devops-ai-rag or step_and_gateway"`
- [x] 1.2 Update `k8s/devops/dashboards/ai-spend.json`, `k8s/devops/dashboards/devops-ai-rag.json`, and `tests/telemetry/test_telemetry_instruments.py`
  - Verification: `$ uv run pytest tests/grafana/test_grafana_dashboards.py tests/prometheus/test_dashboard_queries.py tests/telemetry/test_telemetry_instruments.py -k "ai-spend or devops-ai-rag or step_and_gateway"`

## 2. Documents

- [x] 2.1 Update OpenSpec specs for `gateway-caller-telemetry` and `llm-slot-wait`
  - Verification: `$ uv run devops ci --check --only openspec`
