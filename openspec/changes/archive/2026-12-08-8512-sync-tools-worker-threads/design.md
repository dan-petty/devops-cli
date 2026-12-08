# Design

## Decisions
- **Framework worker-thread dispatch**: `AbstractToolset.call_tool` delegates to `FunctionToolset[DepsT]().call_tool(name, tool_args, ctx, tool)`, which honors `tool.tool_def.timeout` and runs sync callables via `anyio.to_thread.run_sync` without routing through `tool.toolset` (preventing recursion on `.prefixed(...)` / `.renamed(...)` wrappers).
- **Uniform item registration**: `AbstractToolset._async_get_tools` calls `fts.add_tool(t)` for every returned item so `AgentTool`, `Tool`, native tools, and callables preserve `requires_approval`, and invalid items fail with `ValidationTypeError`.
- **Single-purpose entry points**: Removing `Tool.execute`, `_run_coroutine_sync`, `_run_tool_cmd`'s running-loop bridge, and `DocGenerator._fetch_mcp_tools`'s `ThreadPoolExecutor` leaves sync callers using `_exec()` / `asyncio.run(_get_tools())`.

## Rejected alternatives
- **Dispatching through `tool.toolset.call_tool`**: Rejected because `PrefixedToolset` and `RenamedToolset` bind `toolset=self` on returned tools, causing `RecursionError`.
- **Keeping `Tool.execute` compatibility wrapper**: Rejected because it reintroduces custom `ThreadPoolExecutor` / event-loop bridging.
