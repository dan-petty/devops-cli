# Tasks

## 1. Tests and Implementation

- [x] 1.1 Add failing regression tests in `tests/roadmap/test_roadmap_status_sync.py` verifying `clear_closed_issues` reads `fresh=True` when cached state disagrees with live state
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/roadmap/test_roadmap_status_sync.py -k fresh`
- [x] 1.2 Pass `fresh=True` to `store.issue(number, fresh=True)` in `clear_closed_labels` (`src/devops_cli/roadmap/status_sync.py`)
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/roadmap/test_roadmap_status_sync.py`

## 2. Documents and Validation

- [x] 2.1 Validate OpenSpec change strictly, run `ruff`, `mypy`, `devops docs check`, and archive `7945-cached-issue-clear-closed`
  - Verification: `$ unset VIRTUAL_ENV && uv run openspec validate 7945-cached-issue-clear-closed --strict && uv run ruff check src/ tests/ && uv run devops docs check`
