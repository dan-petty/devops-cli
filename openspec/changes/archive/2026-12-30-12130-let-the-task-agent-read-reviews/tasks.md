# Tasks

## 1. Reviews and search filters

Kind: behavior.

- [x] 1.1 Write the tests in `tests/roadmap/test_roadmap_task_github.py` and `tests/github/test_github_client_issue_reads.py`
  - Verification: `uv run pytest -n 4 tests/roadmap/test_roadmap_task_github.py tests/github/test_github_client_issue_reads.py` fails before 1.2 and passes after
- [x] 1.2 Add the part "Reviews" and the parameters `state`, `since`, `until` and `label`
  - Verification: `uv run mypy src/devops_cli/github/client.py src/devops_cli/roadmap/task_github.py`
- [x] 1.3 Describe both in `docs/roadmap/task.md`
  - Verification: `uv run devops docs check`
