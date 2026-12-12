# Proposal

## Why

No MCP tool call appears in the traces or the metrics of the cluster, so nobody can tell which MCP tool fails, which tool is slow, or if a client uses the server. FastMCP 4.2.5 opens a `tools/call <tool>` span for each call through the OpenTelemetry API, but `run_mcp_server` never installs the SDK tracer provider, so each span is a no-op (#9218).

## What Changes

- **BREAKING** (pre-1.0): call `install_library_spans()` once at the start of `run_mcp_server`, before the transport branch, so the stdio, sse and streamable-http transports export the native FastMCP `tools/call <tool>` span. The Tempo metrics-generator makes calls, errors and latency for each tool from the span. A process that runs `devops mcp serve` now installs the FastMCP and pydantic-ai instrumentation, and no setting turns it off.
- **BREAKING**: remove the `url` field of `RoadmapMcpConfig` and its `DEVOPS_CLI_ROADMAP_MCP_URL` variable. No code reads the field, and the caller gives the remote URL. A ConfigMap or a user file that still holds `roadmap.mcp.url` loads it as an ignored key. Keep `roadmap.mcp.timeout_seconds`.
- Remove the `roadmap.mcp` block and its comment from `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml`. The comment names `roadmap.implement.mcp`, a setting that does not exist.
- Name the planning-role connection of Open WebUI as the client in the `McpServerUnavailable` description, its promtool fixture and `docs/CLUSTER.md`, and state that the caller gives the remote URL.
- Update the `roadmap-mcp-client` specification: remove the requirement `MCP settings`, and change `Remote tools join the toolset` so that the caller gives the URL.
- Add the MCP server span behavior to the `library-spans` specification.

The change carries a spec delta because a consumer observes its result: traces and span metrics of the MCP server, the settings model and its environment variable, and the text of the alert.

## Capabilities

### New Capabilities

- None.

### Modified Capabilities

- `roadmap-mcp-client`: remove the requirement `MCP settings`, and change `Remote tools join the toolset` so that the caller gives the remote URL.
- `library-spans`: add the install of the SDK provider before the MCP transport and the `tools/call <tool>` span of each tool call.

## Impact

- Code: `src/devops_cli/ai/mcp/server.py`, `src/devops_cli/config/settings.py`.
- Comment text only: the module docstring of `src/devops_cli/telemetry/library_spans.py` and the Library Spans sentence in `src/devops_cli/docs/generator.py`. Both say that the provider is set when a process builds its first pydantic-ai model. After this change `devops mcp serve` also sets it at start, with no model.
- Tests: `tests/ai/mcp/test_mcp_telemetry_profile.py`, `tests/ai/mcp/test_mcp_server_start.py`, `tests/roadmap/test_roadmap_mcp.py`, `tests/security/test_config_declarations.py`, `tests/k8s/test_k8s_configmap.py`, `tests/fixtures/prometheus_rules/mcp_server_tests.yaml`.
- Manifests: `k8s/devops/configmap.yaml`, `k8s/devops/configmap-sandbox.yaml`, `k8s/devops/monitoring/prometheus-rules-values.yaml`.
- Documents: `docs/CLUSTER.md`, and the generated `docs/CONFIGURATION.md`, `docs/ENV_VARS.md` and `docs/TELEMETRY.md`.
- Specifications: `roadmap-mcp-client` and `library-spans`, through this change.
- Dependencies: none. The change uses FastMCP 4.2.5, which the project already pins.

## Feasibility

The premise holds at the plan run. The installed FastMCP is 4.2.5: `uv run python -c "import importlib.metadata as m; print(m.version('fastmcp'))"` prints `4.2.5`. `fastmcp/server/server.py:1692` opens `server_span(f"tools/call {name}", ...)` for each call, and `fastmcp/telemetry.py` reads the tracer with `opentelemetry.trace.get_tracer`; its module text says "telemetry is a no-op unless the user installs an OpenTelemetry SDK and configures exporters". `run_mcp_server` (`src/devops_cli/ai/mcp/server.py:417`) calls `check_bind`, `transport_token` and the transport, and never calls `install_library_spans`. The only callers of `install_library_spans` outside its module are `src/devops_cli/server/service.py:1362` and `src/devops_cli/ai/pydantic_ai_bridge.py:370`.

The census of the stale setting names is 9 lines from `git grep -n -e 'roadmap.mcp.url' -e 'ROADMAP_MCP_URL' -e 'roadmap.implement.mcp' -- src docs k8s tests openspec/specs` at the plan run. None of the 9 lines is in `src`. Each member is removed: the line of the MCP server section of `docs/CLUSTER.md` (`docs/CLUSTER.md:345`), the generated rows (`docs/CONFIGURATION.md:729`, `docs/ENV_VARS.md:270`), the two ConfigMap comments (`k8s/devops/configmap.yaml:189`, `k8s/devops/configmap-sandbox.yaml:185`), the two tests (`tests/roadmap/test_roadmap_mcp.py:38`, `tests/security/test_config_declarations.py:152`) and the two lines of the requirement (`openspec/specs/roadmap-mcp-client/spec.md:9`, `:16`). The grep does not find one more removal: the field `url` of `RoadmapMcpConfig` (`src/devops_cli/config/settings.py:2335`), because the field name is not a full setting name. `roadmap.mcp.timeout_seconds` stays, because `src/devops_cli/roadmap/mcp.py:73` and `src/devops_cli/roadmap/references/mcp_provider.py:237` read it.

The change fits one pull request.

## Existing Tool Considered

FastMCP (https://github.com/PrefectHQ/fastmcp), Apache-2.0, is in use and maintained (alternatives check of 2026-12-12, last activity 2026-12-12). It covers the need: its native OpenTelemetry opens the `tools/call <tool>` SERVER span, and the Tempo metrics-generator makes calls, errors and latency for each tool from it. The change writes no span code and adds no counter. It calls the existing `install_library_spans()`.

The internal code the change deletes is the `url` field of `RoadmapMcpConfig`, the `roadmap.mcp` block of the two product ConfigMaps, the `DEVOPS_CLI_ROADMAP_MCP_URL` entry of the variable test, and the default-url test. It changes no other product code.
