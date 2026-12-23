# Tasks

## 1. Behavior

- [x] 1.1 Write failing parametrized test for refused and stopped phased applies in `tests/commands/test_roadmap_step_infra_apply.py`
  - Verification: `$ uv run pytest -n 0 tests/commands/test_roadmap_step_infra_apply.py -k refused_or_stopped`
- [x] 1.2 Add `on_failure` callback to `apply_saved_plan` and handle captured failure reports in `collect_infra_apply`
  - Verification: `$ uv run pytest -n 0 tests/commands/test_roadmap_step_infra_apply.py tests/roadmap/steps/test_roadmap_step_infra_apply.py tests/infra/test_apply.py`
