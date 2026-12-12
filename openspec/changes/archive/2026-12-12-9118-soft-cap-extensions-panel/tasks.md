# Tasks

## 1. Behavior

- [x] 1.1 Write a failing test for the two panels
  - Verification: `$ uv run pytest tests/grafana/test_grafana_dashboards.py -k soft_cap`
- [x] 1.2 Add the panels to the row `Roadmap job success`
  - Verification: `$ uv run devops grafana dashboards lint k8s/devops/dashboards`

## 2. Documents

- [x] 2.1 Add the requirement to the capability
  - Verification: `$ uv run devops openspec validate --strict 9118-show-the-soft-cap-extensions-and-their`
