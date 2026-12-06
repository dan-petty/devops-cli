# Tasks

## 1. Fail-first tests

- [x] 1.1 Add callback exception, prior-output preservation, and `typer.Exit(code=2)` tests in `tests/ai/mcp/test_mcp_dispatch_logging.py`
  - Verification: `$ uv run pytest -n 0 -q tests/ai/mcp/test_mcp_dispatch_logging.py`

## 2. Implementation

- [x] 2.1 Handle non-`SystemExit` `res.exception` in `InProcessDispatcher._dispatch_typer` via shared `_dispatch_error_response` helper in `src/devops_cli/ai/mcp/dispatcher.py`
  - Verification: `$ uv run pytest -n 0 -q tests/ai/mcp/ tests/telemetry/test_usage_errors.py tests/invariants/ && make lint`
