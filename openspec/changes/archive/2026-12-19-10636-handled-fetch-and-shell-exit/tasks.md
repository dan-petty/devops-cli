# Tasks

## 1. Behavior

Kind: behavior. Reads: `src/devops_cli/roadmap/agent_run.py`. Changes: `src/devops_cli/roadmap/agent_run.py`, `src/devops_cli/roadmap/page_fetch.py`, `src/devops_cli/roadmap/tool_metrics.py`, `src/devops_cli/telemetry/instruments.py`, `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/roadmap_service_tools_tests.yaml`, `docs/TELEMETRY.md`, `docs/CLUSTER.md`. tests/roadmap/test_roadmap_page_fetch.py, tests/roadmap/test_roadmap_tool_error_classes.py.

- [x] 1.1 Write the failing tests: the fetch failure and limit classes, exit 1 of a search command, and the promtool case.
  - Verification: `$ uv run pytest -n 4 tests/roadmap`
- [x] 1.2 Add the classes, the shell exit rule and the rule selectors.
  - Verification: `$ uv run pytest -n 4 tests/roadmap`
- [x] 1.3 Update `docs/TELEMETRY.md` and `docs/CLUSTER.md`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap`
