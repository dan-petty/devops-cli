# Spec Delta

## REMOVED Requirements

### Requirement: Legacy pool, exports, constants, and parallel pool wording are removed
**Reason**: The removal is complete. The requirement states only that a module, its names and a phrase of two help texts are absent.
**Migration**: The requirement "Group jobs run on the context thread pool" states how the group jobs run. The hook `docs-check` compares the generated documents with the commands, and `tests/ai/mcp/test_mcp_tool_listing.py` compares the list of the MCP tools with its snapshot.
