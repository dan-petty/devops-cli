## ADDED Requirements

### Requirement: The brain domain lists its tools by role
The stdio MCP server SHALL list `brain_search`, `brain_show`, `brain_add` and `brain_update` after `hydrate_tool_domain brain`, the `ops` role SHALL hold all four, and each job role SHALL hold `brain_search` and `brain_show` only.

#### Scenario: Hydrate the brain domain and build a role server
- **WHEN** A test hydrates `brain` on the stdio server, asks `tools_for_role` for the `ops` role, and builds the implementation role server.
- **THEN** The stdio server and the `ops` role hold the four brain tools, and the implementation server holds `brain_search` and `brain_show` only.
