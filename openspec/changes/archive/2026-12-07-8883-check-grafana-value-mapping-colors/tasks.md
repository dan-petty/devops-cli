# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests in `tests/grafana/test_grafana_dashboards.py` for disallowed colors in `value` and `range` mappings
  - Verification: `$ uv run pytest tests/grafana/test_grafana_dashboards.py`
- [x] 1.2 Add `mappings` to `FieldDefaults` and `_check_mappings_block` to `src/devops_cli/grafana/linter.py`, and fix all eight mapping colors in `k8s/devops/dashboards/project-metrics.json` and `k8s/devops/dashboards/roadmap-service-telemetry.json`
  - Verification: `$ uv run devops grafana dashboards lint k8s/devops/dashboards && uv run pytest tests/grafana -q`

## 2. Documents

- [x] 2.1 Validate OpenSpec and lint checks
  - Verification: `$ npm exec --offline -- openspec validate --all --strict && make lint`
