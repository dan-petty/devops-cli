# Tasks

## 1. Behavior

- [x] 1.1 Write failing unit tests covering `--dry-run`, fake `GitHubSession.rest` (`204` and `404`), end-to-end HTTP transport, keyring auth without `GH_TOKEN`, and key/JWT non-leakage.
  - Verification: `UV_COMPILE_BYTECODE=0 uv run pytest -q tests/commands/test_gh_app_suspend.py`
- [x] 1.2 Implement `src/devops_cli/github/app_suspension.py`, export `service_app` in `hook_deliveries.py`, add CLI commands in `src/devops_cli/commands/gh.py`, and add help/message strings.
  - Verification: `UV_COMPILE_BYTECODE=0 uv run pytest -q tests/commands/test_gh_app_suspend.py tests/github/test_hook_deliveries.py tests/commands/test_gh_app_token.py`

## 2. Documents

- [x] 2.1 Update `docs/CLUSTER.md` Stop switch Step 1 and regenerate `docs/CLI_REFERENCE.md`.
  - Verification: `UV_COMPILE_BYTECODE=0 uv run devops docs check && grep -n "app-suspend" docs/CLI_REFERENCE.md`
