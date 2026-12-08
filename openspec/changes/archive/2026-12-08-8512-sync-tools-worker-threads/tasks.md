# Tasks

## 1. Tests First (RED)

- [x] 1.1 Add failing RED tests in `tests/ai/toolsets/test_toolset_authoring.py` (sync off-loop vs async on-loop threads directly and under `.prefixed("p")`, `AgentTool(requires_approval=True)` yielding `kind='unapproved'`), `tests/security/test_builtin_tools.py` (async `argo_apps()` under timeout), `tests/ai/tools/test_tool_definition.py` (no `Tool.execute` or `_run_coroutine_sync`), and `tests/docs/test_docs.py` (`_fetch_mcp_tools` without `ThreadPoolExecutor`)
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/ai/toolsets/test_toolset_authoring.py tests/security/test_builtin_tools.py -k argo_apps -q`

## 2. Implementation

- [x] 2.1 Remove running-loop branch in `src/devops_cli/ai/tools/builtin_tools.py:_run_tool_cmd`, update docstrings, and remove `Tool.execute` and `_run_coroutine_sync` from `src/devops_cli/ai/tools/__init__.py`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/ai/tools tests/security/test_builtin_tools.py -q`
- [x] 2.2 Route `AbstractToolset.call_tool` through `FunctionToolset[DepsT]().call_tool`, switch `_async_get_tools` to `fts.add_tool(t)`, and switch `DocGenerator._fetch_mcp_tools` to `asyncio.run(_get_tools())`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/ai/toolsets tests/ai/tools tests/security/test_builtin_tools.py tests/ai/agents/test_ai_agent_capabilities.py tests/docs/test_docs.py -q`

## 3. Documents and Gates

- [x] 3.1 Verify tests with `diff-cover >= 90%`, run `UV_COMPILE_BYTECODE=0 make lint`, and validate `openspec validate 8512-sync-tools-worker-threads --strict`
  - Verification: `$ UV_COMPILE_BYTECODE=0 make lint`
