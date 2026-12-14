# Tasks

## 1. Wide child output (behavior)

- [ ] 1.1 Add a failing test to `tests/ai/mcp/test_mcp_dispatcher.py`. The test calls a generated tool through the real dispatcher and the process fake. The fake renders a 120-column Rich table at the width of `COLUMNS` in the child environment. The test asserts `COLUMNS=160`, whole column heads, and no trailing space on an output line.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_dispatcher.py`
- [ ] 1.2 Add `CONST_MCP_CHILD_COLUMNS = 160` to `src/devops_cli/config/constants.py`. Set `COLUMNS` in `_run_child` of `src/devops_cli/ai/mcp/dispatcher.py`, and remove trailing spaces from each line in `_combine_output_parts`. Change the env assertion at `tests/ai/mcp/test_dispatcher_contract.py:97` to `{CONST_MCP_CALL_ENV: "1", "COLUMNS": "160"}`. The old exact match fails when the child env gets `COLUMNS`.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_dispatcher.py tests/ai/mcp/test_dispatcher_contract.py`

## 2. Output bound and finalizer (behavior)

- [ ] 2.1 Add failing tests to `tests/ai/mcp/test_mcp_output_bounds.py`. The tests cover a JSON list over the bound, a JSON object with a list over the bound, a JSON object with no list over the bound, 200 lines of text over the bound, and each hand-written text tool.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_output_bounds.py`
- [ ] 2.2 Change `_bound_output` in `src/devops_cli/ai/mcp/server.py` to parse JSON over the bound, keep valid JSON with `records` and `_meta.dropped`, drop records from an object's list, and cut text at a complete line. JSON that dropping records cannot bring under the bound takes the line cut.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_output_bounds.py`
- [ ] 2.3 Add `_finalize_tool_output` to `src/devops_cli/ai/mcp/server.py`. It masks secrets and then bounds the text. Route `_run_mcp_cmd` and the four hand-written text tools through it. Keep `hydrate_tool_domain` as a structured object.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_output_bounds.py tests/ai/mcp/test_mcp_dispatcher.py`

## 3. Checks

- [ ] 3.1 Run the MCP test suite.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp`
- [ ] 3.2 Run the lint target of the repository.
  Verification: `$ make lint`

## Workflow follow-up

- Pending an agent: run `uv run pytest -n 4 tests/ai/mcp/test_mcp_output_bounds.py tests/ai/mcp/test_mcp_dispatcher.py` on the merged `origin/main` and post the pass count in one comment on the item.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
