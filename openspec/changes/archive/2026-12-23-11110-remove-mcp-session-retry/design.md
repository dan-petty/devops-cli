# Design

## Decisions
Delete only the session retry helpers and their test file. Keep the rest of `RoadmapMcpToolset` (`call_tool` timeout/error wrapping, `get_tools`, and local tool filtering) because removing them is an owner decision.

## Rejected alternatives
Removing the whole `RoadmapMcpToolset` class would end the planned remote MCP tool support for stage and implement agents without owner approval.
