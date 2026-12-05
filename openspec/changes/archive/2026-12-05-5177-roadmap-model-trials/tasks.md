# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for settings, share routing, shadow recording, result lines, and decision rules
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_model_trials.py`
- [x] 1.2 Add `scipy` dependency, `roadmap.model_trials` settings, `model_trials.py` router and statistical evaluator, `AttemptContext` trial recording, `get_task_model` routing, and decision-point `shadow` recording
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_model_trials.py`

## 2. Documents and Checks

- [x] 2.1 Regenerate generated docs (`docs/CONFIGURATION.md`) and run `make lint`
  - Verification: `$ make lint`
