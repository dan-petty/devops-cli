# Tasks

## 1. Behavior

- [x] 1.1 Write the failing test with a Loki that refuses the `[7d]` count
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_grade_check.py -k splits_each_count`
- [x] 1.2 Split the efficiency counts and keep only `item` in the samples query
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_grade_check.py`
