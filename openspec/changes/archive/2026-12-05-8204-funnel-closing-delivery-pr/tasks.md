# Tasks

## 1. Behavior

- [x] 1.1 Add failing unit tests in `tests/roadmap/test_job_funnel.py` and test helper support in `tests/support/roadmap_funnel.py`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_job_funnel.py`
- [x] 1.2 Query `closedByPullRequestsReferences` in `_SEARCH_QUERY` and pass `closing_pulls` through `read_repo_funnel_items` to `parse_issue_timeline` in `src/devops_cli/roadmap/job_funnel.py`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_job_funnel.py`

## 2. Documents

- [x] 2.1 Update module docstring in `src/devops_cli/roadmap/job_funnel.py` and verify documentation checks pass.
  - Verification: `$ uv run devops docs check`
