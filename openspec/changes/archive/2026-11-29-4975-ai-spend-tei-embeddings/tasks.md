# Tasks

## 1. Tests and Fixtures

- [x] 1.1 Add failing savings query assertions in `tests/prometheus/test_dashboard_queries.py` and `hosted_vllm` promtool fixture cases in `tests/fixtures/dashboard_queries/ai-spend.yaml`
  - Verification: `$ uv run pytest tests/prometheus/test_dashboard_queries.py`

## 2. Dashboard Updates

- [x] 2.1 Update all six local-savings queries and panel descriptions in `k8s/devops/dashboards/ai-spend.json` to select `hosted_vllm` and map `ollama|hosted_vllm` to `operation="embeddings"`
  - Verification: `$ uv run pytest tests/prometheus/test_dashboard_queries.py tests/telemetry/test_telemetry_instruments.py && uv run devops ci --check --only k8s,lint,format,typecheck,docs,openspec,constructs,test-tree,startup-imports,uv-check,security`
