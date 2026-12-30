# Spec Delta

## REMOVED Requirements

### Requirement: AgentTool approval survives listing and custom bridges are removed
**Reason**: It demanded the absence of two functions that are gone. A function with another name passes that check.
**Migration**: The requirement "AgentTool approval survives listing" keeps the behavior.

## ADDED Requirements

### Requirement: AgentTool approval survives listing
`AbstractToolset._async_get_tools` SHALL call `fts.add_tool(t)` to preserve `requires_approval` (`kind='unapproved'`), and `DocGenerator._fetch_mcp_tools` SHALL call `asyncio.run(_get_tools())`.

#### Scenario: AgentTool approval and MCP doc introspection
- **WHEN** an `AbstractToolset` lists an `AgentTool(requires_approval=True)` and `DocGenerator._fetch_mcp_tools` runs from sync code
- **THEN** the tool has `kind='unapproved'`, and `_fetch_mcp_tools` uses `asyncio.run` with no `ThreadPoolExecutor`
