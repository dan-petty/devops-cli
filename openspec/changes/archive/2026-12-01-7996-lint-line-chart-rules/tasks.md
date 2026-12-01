# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests of the fill and palette rules
  - Verification: `$ uv run devops ci test tests/grafana/test_grafana_dashboards.py`
- [x] 1.2 Limit the rules and restore the suspension panel
  - Verification: `$ uv run devops ci --check --only k8s`

## 2. Documents

- [x] 2.1 Correct `docs/DESIGN.md` and `k8s/README.md`
  - Verification: `$ uv run devops ci docs`
