# Tasks

## 1. Behavior

- [x] 1.1 Add `GhApiSession` in `src/devops_cli/github/gh_api_session.py` with `rest` and lazy `paginate`
  - Verification: `$ .venv/bin/pytest -n 0 -q tests/github/test_gh_api_session.py`
- [x] 1.2 Route `devops test durations` and `GitHubRenovateArtifactsClient` through `GhApiSession` by default
  - Verification: `$ .venv/bin/pytest -n 0 -q tests/core/test_test_durations.py tests/roadmap/test_renovate_artifacts.py`

## 2. Documents

- [x] 2.1 Add the `gh-api-session` spec and archive the change
  - Verification: `$ uv run devops openspec archive 11148-proxy-scheduled-jobs`
