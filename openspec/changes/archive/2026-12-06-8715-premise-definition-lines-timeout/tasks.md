# Tasks

## 1. Behavior

- [x] 1.1 Add failing timeout tests for `definition_lines`
  - Verification: `uv run pytest -n 0 -q tests/roadmap/test_premise.py` (4 failed before fix)
- [x] 1.2 Forward `timeout` keyword from `definition_lines` to `git_result` with 15 s default
  - Verification: `uv run pytest -n 0 -q tests/roadmap/test_premise.py tests/roadmap/stage/test_roadmap_stage_probe.py`

## 2. Verification

- [x] 2.1 Run `make lint` and validate OpenSpec archive
  - Verification: `make lint && uv run devops openspec validate --all --strict`
