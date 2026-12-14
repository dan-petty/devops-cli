# Tasks

## 1. Wide child output (behavior)

- [ ] 1.1 Add a failing test to `tests/ai/mcp/test_mcp_dispatcher.py`. The test calls a generated tool through the real dispatcher and the process fake. The fake renders a 120-column Rich table at the width of `COLUMNS` in the child environment. The test asserts `COLUMNS=160`, whole column heads, and no trailing space on an output line.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_dispatcher.py`
- [ ] 1.2 Add `CONST_MCP_CHILD_COLUMNS = 160` to `src/devops_cli/config/constants.py`. Set `COLUMNS` in `_run_child` of `src/devops_cli/ai/mcp/dispatcher.py`, and remove trailing spaces from each line in `_combine_output_parts`. Change the env assertion at `tests/ai/mcp/test_dispatcher_contract.py:97` to `{CONST_MCP_CALL_ENV: "1", "COLUMNS": "160"}`. The old exact match fails when the child env gets `COLUMNS`.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_dispatcher.py tests/ai/mcp/test_dispatcher_contract.py`

## 2. Output bound and finalizer (behavior)

- [ ] 2.1 Add failing tests to `tests/ai/mcp/test_mcp_output_bounds.py`, one per scenario of `specs/mcp-tool-output/spec.md`: a JSON list, a JSON object with one list, a JSON object with two lists, 200 lines of text, one line of 5000 characters, a JSON object with no list, and two lists that are each over the bound (each over-bound JSON text printed with an indent of 2 where the scenario says so). The hand-written tests stub `scan_osv`, `check_threat_intel` and the uv audit function in `devops_cli.ai.tools.builtin_tools` with a result that holds a GitHub token for the three tools that call them, and replace `devops_cli.security.sanitizer.mask_secrets` with a stub for all four hand-written text tools (`k8s_tempo_info` takes no argument, so only the stub mask covers it). The resource test uses the dispatcher fake and reads `get_config_resource`.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_output_bounds.py`
- [ ] 2.2 Change `_bound_output` in `src/devops_cli/ai/mcp/server.py` to parse JSON over the bound, keep valid JSON with `records` and `_meta.dropped`, drop records from the longest list of an object, and cut text at a complete line. JSON that dropping records cannot bring under the bound takes the line cut of the original text.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_output_bounds.py`
- [ ] 2.3 Add `_finalize_tool_output` to `src/devops_cli/ai/mcp/server.py`. It masks secrets and then bounds the text. Route `_run_mcp_cmd` and the four hand-written text tools through it. The resources that call `_run_mcp_cmd` need no edit. Leave `resource://libraries/indexed`, `resource://mcp/tools` and `hydrate_tool_domain` as they are.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_output_bounds.py tests/ai/mcp/test_mcp_dispatcher.py`

## 3. Checks

- [ ] 3.1 Run the MCP test suite.
  Verification: `$ uv run pytest -n 4 tests/ai/mcp`
- [ ] 3.2 Run the lint target of the repository.
  Verification: `$ make lint`

## Workflow follow-up

- Pending an agent: run `uv run pytest -n 4 tests/ai/mcp/test_mcp_output_bounds.py tests/ai/mcp/test_mcp_dispatcher.py` on the merged `origin/main` and post the pass count in one comment on the item.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
