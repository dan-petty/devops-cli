# Spec Delta

## REMOVED Requirements

### Requirement: Removed AI command aliases exit 2
**Reason**: The requirement holds only the absence of commands that are gone. Click refuses each unknown command, so a test of a deleted name finds no fault of the product.
**Migration**: None.

### Requirement: The RAG commands hold no collection option and no score cutoff
**Reason**: The requirement holds only the absence of two options and two MCP parameters that are gone. Click refuses each unknown option, so a test of a deleted option finds no fault of the product.
**Migration**: The snapshot of the MCP tool listing in `tests/ai/mcp/test_mcp_tool_listing.py` shows each parameter that `ai_rag_index` or `ai_rag_query` gets.
