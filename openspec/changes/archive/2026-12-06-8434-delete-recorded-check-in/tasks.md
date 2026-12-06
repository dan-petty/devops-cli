# Tasks

## 1. Behavior

- [x] 1.1 Add check-in public-surface assertion and replace `recorded_check_in` usages with `JobCheckIn.model_validate_json` in stage tests
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/stage`
- [x] 1.2 Remove `recorded_check_in`, `__all__` entry, and unused `logger` from `src/devops_cli/roadmap/stage/stage_job.py`
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/stage && ! git grep -n recorded_check_in -- src tests`

## 2. Documents

- [x] 2.1 Archive change and verify `openspec validate --all --strict`, `devops docs check`, and `make lint`
  - Verification: `$ uv run devops docs check && make lint`
