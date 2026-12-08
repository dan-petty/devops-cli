# Tasks

## 1. Runtime, Lockfiles, and Dockerfiles

- [x] 1.1 Bump `pyproject.toml`, `.python-version`, `uv.lock`, `python/copier.txt`, `Dockerfile`, `.devcontainer/Dockerfile`, `.pre-commit-config.yaml`, and GitHub workflows/actions to Python 3.15.2 and `uv 0.13.13`
  - Verification: `$ uv sync --locked --all-groups --all-extras --no-build && hadolint Dockerfile .devcontainer/Dockerfile smoke.Dockerfile && actionlint && uv run zizmor --offline .github/`

## 2. Valkey and Test Updates

- [x] 2.1 Rewrite `unlink_if_expiring` to `WATCH`/`MULTI/EXEC`, remove `lupa`-dependent Lua tests, and update sandbox test fixtures and MCP snapshot for Python 3.15
  - Verification: `$ uv run pytest tests/valkey/ tests/roadmap/test_shared_state.py tests/roadmap/stores/test_listing_shared.py tests/commands/test_valkey.py tests/commands/test_sandbox_dry_run.py tests/commands/test_test_runner.py tests/sandbox/test_sandbox_deploy_pull.py tests/sandbox/test_sandbox_trace_context.py tests/ai/mcp/test_mcp_tool_listing.py -q`

## 3. Documents and Verification

- [x] 3.1 Update hand-written docs, regenerate generated docs, and verify `ruff`, `mypy --strict`, and `devops docs check`
  - Verification: `$ uv run ruff check src/ tests/ && uv run mypy --python-version 3.15 --strict src/ && uv run devops docs check`
