# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests in `tests/roadmap/steps/test_roadmap_step_grade_check.py` for setup error logging and dry-run Loki URL
  - Verification: `$ uv run pytest -q tests/roadmap/steps/test_roadmap_step_grade_check.py -k "setup or loki_url"`
- [x] 1.2 Move `run_grade_check` setup into `try` block and build Loki `PlannedRequest` directly in `dry_run_grade_check`
  - Verification: `$ uv run pytest -q tests/roadmap/steps/test_roadmap_step_grade_check.py tests/commands/test_roadmap_step_grade_check.py`

## 2. Documents

- [x] 2.1 Validate OpenSpec, run `make lint`, `diff-cover`, and `devops test fail-to-pass`
  - Verification: `$ npm exec --offline -- openspec validate --all --strict && make lint`
