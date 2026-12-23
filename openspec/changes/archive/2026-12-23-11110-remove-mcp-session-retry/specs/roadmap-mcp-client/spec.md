## REMOVED Requirements

### Requirement: Reinitialize after a lost session
**Reason**: The sole caller uses `direct_call_tool` against a stateless MCP server, so the session retry in `call_tool` never runs.
**Migration**: None. A stateless server accepts calls after a restart with no session reinitialization.
