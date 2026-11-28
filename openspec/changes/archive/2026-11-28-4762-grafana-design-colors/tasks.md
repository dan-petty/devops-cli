# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/grafana/test_grafana_dashboards.py` verifying `FieldDefaults()` defaults to `{"mode": "fixed", "fixedColor": "text"}` and `unit=None`, missing unit errors on `timeseries`/`stat` panels, foreign hex/rgb/color-name/palette-classic/fillOpacity errors, and 3:1 contrast on `#ffffff`, `#f4f5f5`, `#181b1f`, `#111217`
  - Verification: `$ uv run pytest -n 0 tests/grafana/test_grafana_dashboards.py`
- [x] 1.2 Update `src/devops_cli/grafana/schema.py` and `src/devops_cli/grafana/linter.py`, and migrate `k8s/devops/dashboards/*.json` (`ai-spend.json`, `devops-ai-rag.json`, `devops-cli.json`, `project-metrics.json`, `roadmap-pipeline.json`, `roadmap-service-telemetry.json`) to satisfy all design rules
  - Verification: `$ uv run pytest -n 0 tests/grafana/`

## 2. Documents

- [x] 2.1 Validate OpenSpec and pass static + Kubernetes CI gates
  - Verification: `$ uv run devops ci --check --only format,lint,docs,openspec,k8s,test-tree,startup-imports,security,swallowed-failures,constructs,domain,deps`
