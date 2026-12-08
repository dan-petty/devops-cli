# Proposal: #8512

## Why
Four AI code paths bridge sync and async execution by hand: `_run_tool_cmd` schedules `asyncio.to_thread` on the running loop and blocks the same loop thread for up to 1805 s; `Tool.execute` and `_run_coroutine_sync` spawn one-worker thread pools with `asyncio.run`; `AbstractToolset.call_tool` executes sync tools on the event loop thread; and `_async_get_tools` skips non-`Tool`, non-callable items such as `AgentTool`, while `DocGenerator._fetch_mcp_tools` also creates a dedicated `ThreadPoolExecutor`.

## What Changes
- Remove the running-loop branch in `src/devops_cli/ai/tools/builtin_tools.py:_run_tool_cmd` and keep `return _exec()`.
- Dispatch `AbstractToolset.call_tool` through `FunctionToolset[DepsT]().call_tool(name, tool_args, ctx, tool)` so `pydantic-ai` runs sync tools in anyio worker threads and async tools on the loop, avoiding wrapper recursion on `.prefixed(...)` / `.renamed(...)`.
- Update `AbstractToolset._async_get_tools` to add each item with `fts.add_tool(t)`, preserving `AgentTool` instances and `requires_approval` (`kind='unapproved'`).
- Remove `Tool.execute` and `_run_coroutine_sync` (plus unused `asyncio` and `inspect` imports) from `src/devops_cli/ai/tools/__init__.py`.
- Replace the `ThreadPoolExecutor` fallback in `src/devops_cli/docs/generator.py:_fetch_mcp_tools` with `asyncio.run(_get_tools())`.

## Capabilities
- `ai-toolset-execution`: Worker-thread execution of sync tools via `pydantic-ai` `FunctionToolset`, `AgentTool` approval preservation, and removal of custom sync/async bridges.

## Impact
- Prevents 1805 s self-deadlocks when sync builtin tools run from async contexts, runs `AbstractToolset` sync tools off the loop thread, and keeps `AgentTool` approvals active.
- Removes direct `Tool.execute(...)` calls from two tests; callers use `Tool(...)` or agent runs.

## Feasibility
Confirmed against `src/devops_cli/ai/tools/builtin_tools.py`, `src/devops_cli/ai/tools/__init__.py`, `src/devops_cli/ai/toolsets/__init__.py`, `src/devops_cli/docs/generator.py`, and installed `pydantic-ai` `FunctionToolset.call_tool`.

## Existing Tool Considered
Uses `pydantic-ai` `FunctionToolset.call_tool` (`anyio.to_thread.run_sync` / `anyio.fail_after`) and `asyncio.run`, requiring no new dependency or custom thread pool.
