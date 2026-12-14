## Tasks
- [x] Add `CONST_GRAFANA_UNIT_IDS` in `src/devops_cli/config/constants.py` and the C4 unit table in `docs/DESIGN.md`
- [x] Add default/override unit-table and value-axis-title lint rules in `src/devops_cli/grafana/linter.py`
- [x] Convert `devops-ai-rag.json` (`ms` -> `s`), `project-metrics.json` (`d` -> `s`), and update axis labels across all product dashboards
- [x] Update `tests/fixtures/dashboard_queries/devops-ai-rag.yaml` with seconds duration cases and add unit/axis lint tests
