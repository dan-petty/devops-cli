# Spec Delta

## ADDED Requirements

### Requirement: The MCP stdio start goes through an installed runner
`devops mcp serve --transport stdio` and `--transport sse` SHALL start the FastMCP transport through `get_fastmcp_runner`, which gives the runner that `install_fastmcp_runner` installed, and a real runner when none is installed.

#### Scenario: A fake runner records the stdio start
- **WHEN** `uv run pytest -q tests/commands/test_mcp_serve_stdio_and_sse.py -k fake_runner` uses the `fastmcp_runner` fixture and runs `devops mcp serve --transport stdio`
- **THEN** the fake records one call with `transport='stdio'` and `show_banner=False`
