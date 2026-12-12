# Spec Delta

## ADDED Requirements

### Requirement: The MCP server installs the SDK provider before its transport
`devops mcp serve` SHALL install the process's OpenTelemetry SDK tracer provider before it starts the stdio, sse or streamable-http transport, so a FastMCP span is recorded rather than dropped.

#### Scenario: The install precedes the stdio transport
- **WHEN** a test replaces the provider install and the stdio transport with fakes and starts the server
- **THEN** the install runs one time and before the transport

### Requirement: A tool call exports a tool span
While telemetry export is on, a tool call through the MCP server SHALL export a span named `tools/call <tool>` to the collector.

#### Scenario: One tool call exports one tool span
- **WHEN** a client calls one tool through the in-memory MCP server with telemetry export on
- **THEN** the collector holds a span named `tools/call <tool>` for that tool
