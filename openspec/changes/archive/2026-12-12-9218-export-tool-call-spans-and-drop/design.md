# Design

## Context

See `proposal.md` for the motivation. The current state that shapes the approach:

- FastMCP 4.2.5 opens a `tools/call <tool>` SERVER span at `fastmcp/server/server.py:1692` through the OpenTelemetry API. `fastmcp/telemetry.py` uses `opentelemetry.trace.get_tracer`, and its module text says the span is a no-op until the process installs an SDK provider.
- `install_library_spans()` in `src/devops_cli/telemetry/library_spans.py:110` is the project's one seam that installs the global SDK provider and returns it. `src/devops_cli/server/service.py:1362` and `src/devops_cli/ai/pydantic_ai_bridge.py:370` call it. `run_mcp_server` (`src/devops_cli/ai/mcp/server.py:417`) does not.
- The OpenTelemetry API sets the global provider once for each process (`opentelemetry.trace._TRACER_PROVIDER_SET_ONCE`). `reset_library_spans()` resets the module state but not that guard. A probe in one process shows the second install exports no FastMCP span: `first spans: ['tools/call ping', ...]`, `second spans: []`.
- `RoadmapMcpConfig` (`src/devops_cli/config/settings.py:2332`) sets `extra="ignore"`, so a mapping with a removed key still loads.
- The `mcp-server` Deployment stays. The change only makes its spans export.

## Goals / Non-Goals

**Goals:**

- Export a `tools/call <tool>` span for each MCP tool call on the stdio, sse and streamable-http transports.
- Remove the unread `roadmap.mcp.url` field, its environment variable and the stale text that names it or the removed roadmap job clients.
- Make the new test fail on `origin/main` and pass after the change.

**Non-Goals:**

- No custom Prometheus counter and no FastMCP middleware.
- No change to `roadmap.mcp.timeout_seconds`, `roadmap.alternatives.references_mcp_url`, the `mcp-server` Deployment or its token.
- No change to the child CLI trace context injection in `core/process.py`.

## Decisions

1. Call `install_library_spans()` once in `run_mcp_server`, after `check_bind` and `transport_token` and before the transport branch. One call covers stdio, sse and streamable-http. A refused bind or a missing token still stops the start before any instrumentation runs.
2. Put the ordering test in `tests/ai/mcp/test_mcp_server_start.py` and the span test `test_mcp_tool_call_span` in `tests/ai/mcp/test_mcp_telemetry_profile.py`. The ordering test replaces the provider install and the transport with fakes and asserts the order. The span test replaces `mcp.run` with a fake that calls one tool through an in-memory `fastmcp.Client`, uses the `otlp` fake collector and the dispatcher fake, calls `run_mcp_server(transport="stdio")`, and asserts the collector holds `tools/call config_show`.
3. The span test resets the OpenTelemetry set-once guard before it starts, in test code only, so the provider that the server installs is the global one and the test does not depend on test order. The reset is a test seam for a process-wide API, not product behavior.
4. Remove the `url` field and keep `extra="ignore"`. Keep `timeout_seconds`.
5. Name the planning-role connection of Open WebUI as the client in the alert, its fixture and `docs/CLUSTER.md`. State that the caller gives the remote URL.
6. Remove the whole `roadmap.mcp` block and its comment from both product ConfigMaps.

## Rejected alternatives

- **Install in `serve_streamable_http` and in each transport branch.** `serve_streamable_http` (`src/devops_cli/ai/mcp/remote.py:150`) serves only streamable-http; the stdio and sse branches of `run_mcp_server` would each need their own call, and the stdio branch is easy to miss. One call before the branch is simpler.
- **Add a FastMCP middleware counter.** FastMCP already opens the span at `fastmcp/server/server.py:1692`, and the Tempo metrics-generator makes calls, errors and latency from it. A counter duplicates the series and adds product code.
- **Let the span test install the provider itself.** It would pass on `origin/main`, because the test, not `run_mcp_server`, installs the provider. The acceptance says the test fails on main.
- **Rely on the first global provider of the process.** The probe shows the second install exports no FastMCP span (`second spans: []`), so the test would depend on test order.
- **Add a new file `tests/ai/mcp/test_mcp_tool_call_span.py`.** The existing `tests/ai/mcp/test_mcp_telemetry_profile.py` already holds the MCP telemetry tests, and a new file splits them.
- **Keep the `url` field.** `git grep` finds 9 stale lines at the plan run, no code reads the field, and the specification names a setting that nothing uses.
- **Name the roadmap implement job as the client.** The setting `roadmap.implement.mcp` does not exist; the only two lines that name it are the ConfigMap comments (`k8s/devops/configmap.yaml:189`, `k8s/devops/configmap-sandbox.yaml:185`). The job clients are gone.
- **Keep the ConfigMap comment and remove only the `url` line.** The comment describes `roadmap.implement.mcp`, which no setting declares, so it would still be wrong.

## Risks / Trade-offs

- [The install adds pydantic-ai instrumentation to the MCP server process] -> It is the same call the Service makes, and the MCP server runs no agent, so the added setup is small and exports no agent span.
- [The span test resets a private OpenTelemetry set-once guard] -> The reset is in test code only, with a comment; no product code reads the guard.
- [A user file that still holds `roadmap.mcp.url`] -> `extra="ignore"` keeps the load working, and the generated documents no longer list the key.

## Migration Plan

One release. Remove the setting, the two ConfigMap blocks and the stale text. A file that still holds `roadmap.mcp.url` loads and ignores the key. No data migration. A rollback restores the field, the blocks and the text.

## Open Questions

None.
