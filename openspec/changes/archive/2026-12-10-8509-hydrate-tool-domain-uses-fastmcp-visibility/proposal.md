# Proposal: #8509

## Why

`hydrate_tool_domain` kept the hydrated domains in one set for the whole process and sent its notification from a worker thread. On a 2026-07-28 connection the server dropped that notification, so the client did not learn about the new tools. Every session shared the set, so one client's hydration changed what another client listed. A call to a withheld tool also ran, because the gate filtered only the listing (#8509).

## What Changes

The change replaces the home-made gate with the component visibility of FastMCP 4:

- Each tool of a lazy domain carries its domain as a tag, and one `mcp.disable` rule hides those tags. A tool of no known domain carries the tag `withheld`, which no hydration enables.
- `hydrate_tool_domain` is an `async` tool that calls `ctx.enable_components(tags={domain})`. FastMCP keeps the rule for the session, and sends the notification with the id of the request.
- `DomainGateMiddleware`, `_HYDRATED_DOMAINS`, `_is_advertised`, `_notify_tool_list_changed` and `_BACKGROUND_TASKS` are removed. `reset_hydrated_domains` empties the session state store that the server now owns.
- The in-process bridge leaves `hydrate_tool_domain` out. An agent gets every tool, and the tool needs the context of an MCP request.
- A call to a tool of a domain that the session did not hydrate fails with `Unknown tool`. Before, it ran.

Limits: on a 2026-07-28 stdio or in-memory connection the scope is the server process, which serves one client. FastMCP forgets the rules 24 hours after the last hydration of a scope. `devops mcp serve --transport sse` has no client identity on a 2026-07-28 connection, so a hydration there returns a tool error.

## Capabilities

### New Capabilities

- `mcp-domain-visibility`: the hydration of a domain is visible to its own session, it sends one notification, and a tool of a domain that is not hydrated is unknown.

## Impact

- `src/devops_cli/ai/mcp/server.py`, `src/devops_cli/ai/mcp/generator.py`, `src/devops_cli/ai/tools/mcp_bridge.py`, `src/devops_cli/config/constants.py`
- `tests/ai/mcp/`, `tests/support/mcp_client.py` and the tests that read a lazy tool

## Feasibility

Confirmed with a run on main with FastMCP's in-memory client: an `auto` connection got 0 notifications and a `legacy` connection got 1. After the change both get 1. A second `legacy` session no longer lists a domain that the first session hydrated, and a call to `k8s_tempo_info` before the hydration fails with `Unknown tool`.

## Existing Tool Considered

FastMCP component visibility (`mcp.disable`, `Context.enable_components`) covers the need. It is already a dependency (ADR 0051). The change deletes the home-made gate and adds no library.
