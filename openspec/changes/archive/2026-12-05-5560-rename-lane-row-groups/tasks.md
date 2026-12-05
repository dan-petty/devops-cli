# Tasks

## 1. Behavior & Specs

- [x] 1.1 Add failing invariant test for `_LANE_ROWS` removal, clean source/spec/doc wording, and row lane labels in `roadmap_service_tests.yaml`
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_no_removed_lane_names.py`
- [x] 1.2 Rename row-group constants in `src/devops_cli/roadmap/run.py` and all tests, update Prometheus fixture, and update `openspec/specs/` and `docs/roadmap/stage.md`
  - Verification: `$ uv run pytest tests/roadmap/ tests/prometheus/test_k8s_monitoring_alerting.py tests/invariants/test_no_removed_lane_names.py`

## 2. Documents & Lint

- [x] 2.1 Verify `openspec validate`, `promtool` rules, and `make lint`
  - Verification: `$ make lint`
