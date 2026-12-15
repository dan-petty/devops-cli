# Tasks

## 1. Wide child output (behavior)

- [x] 1.1 Add a failing test to `tests/ai/mcp/test_mcp_dispatcher.py`. The test calls a generated tool through the real dispatcher and the process fake. The fake renders a 120-column Rich table at the width of `COLUMNS` in the child environment. The test asserts `COLUMNS=160`, whole column heads, and no trailing space on an output line.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_dispatcher.py`
- [x] 1.2 Add `CONST_MCP_CHILD_COLUMNS = 160` to `src/devops_cli/config/constants.py`. Set `COLUMNS` in `_run_child` of `src/devops_cli/ai/mcp/dispatcher.py`, and remove trailing spaces from each line in `_combine_output_parts`. Change the env assertion at `tests/ai/mcp/test_dispatcher_contract.py:97` to `{CONST_MCP_CALL_ENV: "1", "COLUMNS": "160"}`.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_dispatcher.py tests/ai/mcp/test_dispatcher_contract.py`

## 2. Output bound and finalizer (behavior)

- [x] 2.1 Add failing tests to `tests/ai/mcp/test_mcp_output_bounds.py`, one per scenario of `specs/mcp-tool-output/spec.md`. The tests call `_bound_output` with text built in the test. The hand-written tests replace `scan_osv`, `check_threat_intel` and `scan_uv_audit` in `devops_cli.ai.tools.builtin_tools` with stubs, pass the arguments that the scenario names, and replace `devops_cli.security.sanitizer.mask_secrets` where the scenario says so. No test opens a network or process edge.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_output_bounds.py`
- [x] 2.2 Change `_bound_output` in `src/devops_cli/ai/mcp/server.py` to parse JSON over the bound, keep valid JSON with `records` and `_meta.dropped`, drop records from the longest list of an object, and cut other text at a complete line.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_output_bounds.py`
- [x] 2.3 Add `_finalize_tool_output` to `src/devops_cli/ai/mcp/server.py`. It masks secrets and then bounds the text. Route `_run_mcp_cmd` and the four hand-written text tools through it.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_output_bounds.py tests/ai/mcp/test_mcp_dispatcher.py`

## 3. Checks

- [x] 3.1 Run the MCP test suite.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp`
- [x] 3.2 Run the lint target of the repository.
  Verification: `$ make lint`
