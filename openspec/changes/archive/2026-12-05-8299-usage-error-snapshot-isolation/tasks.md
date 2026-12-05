# Tasks

## 1. Snapshot isolation and regression tests

- [x] 1.1 Add `_assert_usage_error_snapshot` helper, update `test_the_error_box_and_the_exit_code_of_a_usage_error_stay_the_same`, and add regression tests for narrow/color env contamination and prior usage errors in `tests/telemetry/test_usage_errors.py`.
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -q tests/telemetry/test_usage_errors.py::test_the_error_box_and_the_exit_code_of_a_usage_error_stay_the_same`
- [x] 1.2 Verify isolated and mixed pytest runs, `ruff check`, and `uv run devops docs check`.
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 -q tests/roadmap/test_roadmap_resolve_answer.py tests/roadmap/test_roadmap_resolve.py tests/roadmap/test_roadmap_limit_classes.py tests/telemetry/test_usage_errors.py`
