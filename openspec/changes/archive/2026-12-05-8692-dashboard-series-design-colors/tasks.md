# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests of the series color rule and the pinned range window
  - Verification: `$ uv run pytest tests/grafana/test_grafana_dashboards.py tests/prometheus/test_promql_analysis.py`
- [x] 1.2 Add the rules, and give the product time series the colors and the ranked queries
  - Verification: `$ uv run devops grafana dashboards lint k8s/devops/dashboards`
- [x] 1.3 Update the promtool cases of the changed queries, and test that each case reads its panel query
  - Verification: `$ uv run pytest tests/prometheus/test_dashboard_queries.py`

## 2. Documents

- [x] 2.1 Correct `docs/DESIGN.md` and `k8s/README.md`
  - Verification: `$ uv run pre-commit run --files docs/DESIGN.md k8s/README.md`
