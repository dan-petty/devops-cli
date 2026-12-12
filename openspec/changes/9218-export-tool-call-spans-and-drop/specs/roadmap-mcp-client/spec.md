# Spec Delta

## MODIFIED Requirements

### Requirement: Remote tools join the toolset
When a job opens the MCP client with the remote URL, the job MUST add its role's remote tools through the pydantic-ai MCP client.

#### Scenario: A job with the MCP client
- **WHEN** a job opens the MCP client with the URL and the fake MCP server offers a tool.
- **THEN** The agent of the job can call that remote tool beside its local tools.

## REMOVED Requirements

### Requirement: MCP settings
**Reason**: No code reads `roadmap.mcp.url`. The caller of the MCP client gives the remote URL, and the setting only names a value that nothing uses.
**Migration**: Pass the remote URL to the MCP client at the call site, such as `RoadmapMcpToolset(url)`. No setting replaces `roadmap.mcp.url`. `roadmap.mcp.timeout_seconds` stays.
