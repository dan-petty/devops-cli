# Tasks

## 1. Behavior

- [x] 1.1 Write failing test for shared check-out, check-in, job integration, and poll recovery
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_checkout_recovery.py`
- [x] 1.2 Implement shared check-out keys, poll recovery, job wiring, CLI step, and remove inline stage recovery
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_checkout_recovery.py tests/roadmap/stage/test_roadmap_stage_submit.py`

## 2. Documents

- [x] 2.1 Update documentation and regenerate CLI docs
  - Verification: `$ uv run devops docs check`
