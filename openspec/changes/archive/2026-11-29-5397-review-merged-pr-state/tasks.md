# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests in `tests/commands/test_review_scope.py` and `tests/commands/test_analyze.py` for merged PRs with empty compare, squash-merged PRs, and open PRs
  - Verification: `$ uv run pytest tests/commands/test_review_scope.py tests/commands/test_analyze.py -k merged`
- [x] 1.2 Add `GitHubClient.get_pull_comparison` in `src/devops_cli/github/client.py` and wire `_prepare_pr_content` (`src/devops_cli/ai/review/runner.py`) and `pr` (`src/devops_cli/commands/analyze.py`)
  - Verification: `$ uv run pytest tests/commands/test_review_scope.py tests/commands/test_analyze.py tests/ai/review/test_review_runner.py tests/github/test_github_client.py`

## 2. Verification

- [x] 2.1 Archive OpenSpec and verify `fail-to-pass` plus CI quality gates
  - Verification: `$ uv run devops ci fail-to-pass --base origin/main && uv run devops ci --check --no-cache --only lint,format,typecheck,docs,openspec,test-tree`
