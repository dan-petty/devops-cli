## RENAMED Requirements

- FROM: `### Requirement: One command runs at a time by default`
- TO: `### Requirement: Two commands run at the same time by default`

## MODIFIED Requirements

### Requirement: Two commands run at the same time by default
The dispatcher SHALL run at most `DEFAULT_MCP_MAX_CONCURRENT_COMMANDS` commands at once, and that value SHALL be 2, so one slow call does not hold back the calls of other clients.

#### Scenario: The default concurrency
- **WHEN** a reader reads `DEFAULT_MCP_MAX_CONCURRENT_COMMANDS` in `src/devops_cli/config/defaults.py`
- **THEN** the value is 2.

#### Scenario: Two calls run at the same time
- **WHEN** `uv run pytest -q tests/ai/mcp/test_mcp_dispatcher.py -k same_time` dispatches two commands whose children wait on one barrier for two parties
- **THEN** both calls return their output, and the barrier does not break.
