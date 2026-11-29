# Tasks

## 1. Behavior

- [x] 1.1 Add failing test for refused `request_pull_reviewers` in `tests/roadmap/steps/test_roadmap_step_open.py`
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_open.py`
- [x] 1.2 Catch `GitHubOperationError` around `request_pull_reviewers` in `src/devops_cli/roadmap/steps/open.py`
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_open.py && uv run devops ci fail-to-pass --base origin/main`
- [x] 1.3 Read PR author and requested reviewers via `gh api` in `.github/workflows/release.yml`
  - Verification: `$ uv run devops ci --check --no-cache --only actionlint,zizmor`

## 2. Documents

- [x] 2.1 Validate specs and checks
  - Verification: `$ uv run devops openspec check`
