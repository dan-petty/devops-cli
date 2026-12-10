# mcp-domain-visibility Specification

## Purpose

The stdio MCP server lists the tools of a few domains at first and adds the others when a client hydrates a domain. This capability keeps that listing in the visibility rules of FastMCP, so each session has its own listing and hears about each change.

## Requirements

### Requirement: A hydration is visible to its own session only
`hydrate_tool_domain` SHALL enable the tools of a lazy domain for the session of the caller through the session visibility rules of FastMCP. A second session on a handshake-era connection SHALL NOT list or call a tool of a domain that only the first session hydrated.

#### Scenario: A second session does not see the domain of the first
- **WHEN** one session hydrates the `k8s` domain and a second session lists the tools
- **THEN** the second session lists no `k8s` tool

### Requirement: A hydration sends one list-changed notification
`hydrate_tool_domain` SHALL make the server send one `notifications/tools/list_changed` for each hydration, related to the request that caused it, on a handshake-era connection and on a 2026-07-28 connection.

#### Scenario: A client of the modern protocol hears about the new tools
- **WHEN** a client of the modern protocol hydrates the `k8s` domain
- **THEN** the client receives one tools list-changed notification

### Requirement: A tool of a domain that is not hydrated is unknown
A call to a tool of a lazy domain that the session did not hydrate SHALL fail with `Unknown tool`. A tool whose prefix is in neither the eager nor the lazy set SHALL stay hidden, and no hydration SHALL enable it.

#### Scenario: A call before the hydration
- **WHEN** a session calls `k8s_tempo_info` before it hydrates `k8s`
- **THEN** the call fails with `Unknown tool`, and it succeeds after the hydration
