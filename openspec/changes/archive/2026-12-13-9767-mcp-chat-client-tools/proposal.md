# Proposal: #9767

## Why

#9767 and #9741: Open WebUI uses the endpoint `/planning/mcp` of Deployment `devops/mcp-server` as a tool server, and its models call tools that cannot give data in the pod. The tool list also costs 21,188 characters in each chat (descriptions 2,617, input schemas 18,571).

- 5 tools give no data in the pod: `k8s_audit` (no `polaris` binary), `gh_project_list` (HTTP 403 for the token of the GitHub App), `k8s_tempo_info` (fixed `localhost` URLs), `telemetry_profile` ("No Tempo URL configured") and `telemetry_logfire` (only "Inactive").
- The LogQL mode of `k8s_logs` cannot reach Loki: `mcp-server-egress` admits no port of Loki (SECURITY.md, MCP Server on the Network). A `pod` that starts with `{` also selects that mode (`src/devops_cli/commands/k8s/cluster_context.py:286`).
- The `gh_*`, `pr_*` and `brain_*` tools fail when a call gives no `repo`, because the pod has no git checkout.
- 8 options only change the form of the output or hold the call open: `dry_run`, `json_fields`, `jq_expr`, `template`, `follow`, `watch`, `interval` and `color`. A 9th, `json_output`, does nothing on `brain_search` and `brain_show`, and repeats `output_format` on `prometheus_query`.
- The descriptions are CLI help text, such as "devops argo cd applications list: …" and "Without --watch…".

## What Changes

- The registry `TOOLS` (`src/devops_cli/roadmap/tools.py`) no longer holds `k8s_audit`, `gh_project_list`, `k8s_tempo_info`, `telemetry_profile` and `telemetry_logfire`. So no job role holds them. `gh_project_list` leaves all three job roles, because the same pod serves the three endpoints.
- `role_tool` (`src/devops_cli/ai/mcp/remote.py`) publishes each tool of a job role through FastMCP tool transformation:
  - The description is the purpose of the registry entry.
  - The 9 options above and the LogQL options of `k8s_logs` (`query_arg`, `query`, `limit`, `since`) are hidden. A call that gives one is refused before the tool runs.
  - `pod` of `k8s_logs` is required and must match `CONST_K8S_SUBDOMAIN_RE` (an RFC 1123 subdomain of at most 253 characters), so a LogQL selector cannot select the LogQL mode.
  - `repo` is a required owner/name string of at most `REPO_MAX_LENGTH` (200) characters, with no host and no dot in the owner, and the description "The GitHub repository as owner/name. The server has no default repository." `REPO_MAX_LENGTH` in `src/devops_cli/ai/mcp/generator.py` is the one bound of the `repo` options of the generator and of the role endpoints.
- The purposes of `argo_cd_applications_list`, `argo_cd_applications_get` and `k8s_logs` now tell what the tool gives on a role endpoint.
- The stdio server and the `ops` role keep the full tools and options.
- The change is observable on each role endpoint, so it carries a spec delta. It fits one pull request.

## Capabilities

### New Capabilities

- `mcp-role-endpoint-tools`: the form of each tool that a role endpoint publishes, and the tools that a job role cannot hold because the pod cannot serve them.

### Modified Capabilities

- `mcp-role-server`: the implementation role holds 16 tools.
- `k8s-logs`: the requirement of the tool schema of `k8s_logs` applies to the stdio server; a role endpoint has no LogQL mode.

## Impact

- `src/devops_cli/ai/mcp/remote.py`, `src/devops_cli/ai/mcp/generator.py` (`REPO_MAX_LENGTH`), `src/devops_cli/roadmap/tools.py`, `src/devops_cli/lang/en/help.py`, and `SECURITY.md` (MCP Server on the Network).
- Tests: `tests/ai/mcp/test_mcp_roles.py`, and the role counts in `tests/ai/mcp/test_mcp_http.py`.
- The tool list of `/planning/mcp` drops from 21,188 to 13,129 characters (38%), with 25 tools. `/implementation/mcp` drops from 16,067 to 11,687 characters, and `/review/mcp` from 15,139 to 10,855. A test holds the planning list at two thirds of the stdio form of its tools or less.
- No roadmap job client holds the MCP token now (SECURITY.md, MCP Server on the Network), and no job prompt names a tool or an option that this change removes. A client that calls a GitHub or brain tool must now give `repo`. A call with no `repo` failed in the pod before this change.

## Feasibility

Read on 2026-12-13 (devops-cli v0.342.1, FastMCP 4.2.5):

- The probe of all 30 tools of `/planning/mcp` in #9767 and #9741 gives the failures above. The `gh_*` tools give data with `repo: dan-petty/devops-cli`.
- `build_role_server("planning")` in process, serialized with `fastmcp.Client.list_tools`, gives the descriptions plus the compact input schemas as 21,188 characters, the number of #9767. 25 tools publish `dry_run`, 7 `json_fields`, 7 `jq_expr`, 5 `template`, 4 `json_output`, 2 `watch`, 2 `interval`, 1 `follow` and 1 `color`. 14 tools publish `repo`. After the change, the counts of the 9 options are 0, and the 14 tools require `repo`.
- A probe with `DispatcherFake` on the stdio tools: `brain_search` with `json_output` dispatches `brain search x --repo o/r --json --json`, because the tool always sends `--json`. `prometheus_query` with `json_output` dispatches `--format table --json`, and with `output_format: json` it dispatches `--format json`.
- `ArgTransform(hide=True)` takes an option out of the schema, and the schema keeps `additionalProperties: false`. So `ArgumentContractMiddleware` refuses a call with `dry_run` as `HALLUCINATED_PARAM`, and a call with no `repo` as `MISSING_PARAM`, before the dispatcher gets a command (scratch probe with `DispatcherFake`).
- `grep` of `src/devops_cli/roadmap` and `src/devops_cli/ai` finds no prompt that names a removed tool or option. `devops k8s mcp-server-check` calls only `k8s_status`, `k8s_pods`, `argo_cd_applications_list`, `grafana_dashboards_list` and `prometheus_query` (`src/devops_cli/k8s/mcp_server_check.py:23-29`).

## Existing Tool Considered

FastMCP tool transformation (`Tool.from_tool` with `ArgTransform`, in `fastmcp.tools.tool_transform`) covers the need: it hides an option, makes an option required with a new type and description, and sets the description of a tool. The transformed tool forwards each call to the parent tool. The change builds no new mechanism. It deletes the 5 registry entries of the removed tools.
