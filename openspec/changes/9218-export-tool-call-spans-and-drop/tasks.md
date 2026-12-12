# Tasks

## 1. Export the MCP tool call span

- [ ] 1.1 Add `test_mcp_tool_call_span` to `tests/ai/mcp/test_mcp_telemetry_profile.py`. It resets the OpenTelemetry API set-once guard (`_TRACER_PROVIDER_SET_ONCE._done = False` and `_TRACER_PROVIDER = None`), uses the `otlp` and `mcp_dispatcher` fixtures, replaces `devops_cli.ai.mcp.server.mcp.run` with a fake that calls `config_show` through an in-memory `fastmcp.Client`, calls `run_mcp_server(transport="stdio")`, and asserts the collector holds a span named `tools/call config_show`. Confirm that the test fails on `origin/main`.
  - Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_telemetry_profile.py -k test_mcp_tool_call_span`
- [ ] 1.2 Add `test_run_installs_spans_before_the_transport` to `tests/ai/mcp/test_mcp_server_start.py`. It replaces `devops_cli.ai.mcp.server.install_library_spans` and `devops_cli.ai.mcp.server.mcp` with fakes, calls `run_mcp_server(transport="stdio")`, and asserts that the install runs one time and before the transport. Confirm that the test fails on `origin/main`.
  - Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_server_start.py -k test_run_installs_spans_before_the_transport`
- [ ] 1.3 Import `install_library_spans` in `src/devops_cli/ai/mcp/server.py` and call it one time in `run_mcp_server`, after `check_bind` and `transport_token` and before the transport branch, so stdio, sse and streamable-http all export the FastMCP span.
  - Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_server_start.py tests/ai/mcp/test_mcp_telemetry_profile.py`

- [ ] 1.4 Change the text that says the provider is set only when a process builds its first pydantic-ai model: the module docstring of `src/devops_cli/telemetry/library_spans.py` (lines 3 to 6, which also says that a command that builds no model loads no SDK) and the Library Spans sentence in `src/devops_cli/docs/generator.py` (the source of `docs/TELEMETRY.md`). Both say that `devops mcp serve` also sets the provider at start, with no model, while telemetry export is on. Change no code. The sentence in `generator.py` wraps across lines, so a grep of `src` cannot match it: regenerate `docs/TELEMETRY.md` first, and the grep then checks the generated line.
  - Verification: `$ uv run devops docs generate && ! git grep -n -i -E 'first pydantic-ai model|loads no SDK' -- src docs`

## 2. Remove the unread MCP URL setting

- [ ] 2.1 Replace `test_default_mcp_settings` in `tests/roadmap/test_roadmap_mcp.py` with `test_mcp_settings_drop_the_url`. It builds `RoadmapMcpConfig` from `{}` and from a mapping that holds `url` and `timeout_seconds: 5`, asserts that each build succeeds, that the second gives `timeout_seconds` as 5, and that `"url"` is not in `RoadmapMcpConfig.model_fields`. Confirm that the test fails on `origin/main`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_mcp.py -k mcp_settings`
- [ ] 2.2 Remove the `url` field from `RoadmapMcpConfig` in `src/devops_cli/config/settings.py`, and delete the `DEVOPS_CLI_ROADMAP_MCP_URL` entry from `tests/security/test_config_declarations.py`. Keep `timeout_seconds`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_mcp.py tests/security/test_config_declarations.py`

## 3. Remove the dead MCP block from the product ConfigMaps

- [ ] 3.1 Remove the `roadmap.mcp` block and its comment from `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml`. The comment names `roadmap.implement.mcp`, which no setting declares.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_configmap.py && uv run pre-commit run kubeconform --hook-stage manual --all-files`

## 4. Name the real client in the MCP alert

- [ ] 4.1 Change the `McpServerUnavailable` description in `k8s/devops/monitoring/prometheus-rules-values.yaml` and the expected description in `tests/fixtures/prometheus_rules/mcp_server_tests.yaml` to name the planning-role connection of Open WebUI as the client.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`

## 5. Documents

- [ ] 5.1 Update the MCP server section and the alert row of `docs/CLUSTER.md` to name the planning-role connection of Open WebUI as the client and to state that the caller gives the remote URL.
  - Verification: `$ ! git grep -n -e 'roadmap.mcp.url' -e 'roadmap jobs cannot reach the MCP server' -e 'roadmap jobs fail their MCP calls' -- docs/CLUSTER.md`
- [ ] 5.2 Regenerate `docs/CONFIGURATION.md`, `docs/ENV_VARS.md` and `docs/TELEMETRY.md` with `uv run devops docs generate`, run `uv run devops docs check`, and confirm that no stale setting name remains in `src`, `docs`, `k8s` and `tests`.
  - Verification: `$ ! git grep -n -e 'roadmap.mcp.url' -e 'ROADMAP_MCP_URL' -e 'roadmap.implement.mcp' -- src docs k8s tests`

## 6. Integration checks

- [ ] 6.1 Run every test file that the change touches.
  - Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_telemetry_profile.py tests/ai/mcp/test_mcp_server_start.py tests/prometheus/test_k8s_monitoring_alerting.py tests/roadmap/test_roadmap_mcp.py tests/security/test_config_declarations.py tests/k8s/test_k8s_configmap.py`
- [ ] 6.2 Run the OpenSpec and manifest validation.
  - Verification: `$ uv run pre-commit run openspec-validate --hook-stage manual --all-files && uv run pre-commit run kubeconform --hook-stage manual --all-files`
- [ ] 6.3 Run the repository lint gate.
  - Verification: `$ make lint`

## Workflow follow-up

- Archive the change after every task is ticked: `uv run devops openspec archive 9218-export-tool-call-spans-and-drop`. Then run `! git grep -n -e 'roadmap.mcp.url' -e 'ROADMAP_MCP_URL' -e 'roadmap.implement.mcp' -- src docs k8s tests openspec/specs` and confirm that it exits 0.
- Pending an agent: no earlier than 1 day and no later than 7 days after the release, after at least one tool call through `devops mcp serve` (the planning-role connection of Open WebUI), run `devops prometheus query 'sum(increase(traces_spanmetrics_calls_total{span_name=~"tools/call .+"}[1d]))'` and post one comment on the item with the value. The check passes when the value is greater than 0.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
