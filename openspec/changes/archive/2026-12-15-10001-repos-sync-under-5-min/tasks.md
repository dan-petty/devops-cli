# Tasks

## 1. Behavior

- [x] 1.1 Write failing-first tests for `--verbose` timing, compact default summary, constant git call count across branch counts, bounded parallel pool with input order, and failure isolation
  - Verification: `$ uv run pytest -q tests/commands/test_repos.py`
- [x] 1.2 Implement `--verbose` timing, buffered `sync_repo_to_gitea` messages, and bounded 4-worker parallel clone sync in `src/devops_cli/commands/repos.py` and `src/devops_cli/gitea/remotes.py`
  - Verification: `$ uv run pytest -q tests/commands/test_repos.py tests/gitea/`

## 2. Documents and measurement

- [x] 2.1 Regenerate generated CLI and MCP documentation and verify docs check passes
  - Verification: `$ uv run devops docs generate && uv run devops docs check`
- [x] 2.2 Measure `devops repos sync` before and after on the same 13 workspace clones and include both wall-clock times in the pull request
  - Verification: `$ time uv run devops repos sync --verbose`
