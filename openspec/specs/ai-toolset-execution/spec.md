# ai-toolset-execution Specification

## Purpose

Dispatch sync tools through pydantic-ai worker threads, preserve `AgentTool` approval metadata, and remove custom async/sync bridge loops and executors.

## Requirements

### Requirement: Builtin tools run without a running-loop bridge
`_run_tool_cmd` SHALL execute via `_exec()` without calling `asyncio.run_coroutine_threadsafe`.

#### Scenario: Async call to argo_apps returns
- **WHEN** an async test calls `argo_apps()` on the loop thread with `process_fake` under a 5 s timeout
- **THEN** the call returns and records `('argocd', 'app', 'list')`

### Requirement: AbstractToolset dispatches through FunctionToolset
`AbstractToolset.call_tool` SHALL delegate to `FunctionToolset[DepsT]().call_tool`, running sync tools off the loop thread and async tools on it, including under `.prefixed("p")`.

#### Scenario: Sync and async tools run on their expected threads
- **WHEN** an agent runs a sync tool and an async tool through an `AbstractToolset` directly and under `.prefixed("p")`
- **THEN** the sync tool runs off the loop thread and the async tool runs on the loop thread

### Requirement: AgentTool approval survives listing and custom bridges are removed
`AbstractToolset._async_get_tools` SHALL call `fts.add_tool(t)` to preserve `requires_approval` (`kind='unapproved'`), `Tool.execute` and `_run_coroutine_sync` SHALL be removed, and `DocGenerator._fetch_mcp_tools` SHALL call `asyncio.run(_get_tools())`.

#### Scenario: AgentTool approval, Tool API removal, and MCP doc introspection
- **WHEN** an `AbstractToolset` lists an `AgentTool(requires_approval=True)`, tests inspect `Tool`/`devops_cli.ai.tools`, and `DocGenerator._fetch_mcp_tools` runs from sync code
- **THEN** the tool has `kind='unapproved'`, `execute` and `_run_coroutine_sync` do not exist, and `_fetch_mcp_tools` uses `asyncio.run` with no `ThreadPoolExecutor`
