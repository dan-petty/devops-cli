# Proposal: #9769

## Why

A chat user of Open WebUI cannot read the title and body of one pull request through `/planning/mcp`. The planning tools give `pr_list`, `pr_diff` and `pr_checks`, but no tool shows the body. The planning role also has no Grafana search: `grafana_dashboards_list` lists each dashboard, with no filter.

## What Changes

- New read-only tool `pr_view` for `devops pr view`, in the planning role only.
- New read-only tool `grafana_search` for `devops grafana search`, in the planning role only.
- One row for each in `CONST_MCP_EXPOSURE_TABLE`, and one `_read` entry for each in `TOOLS` of `src/devops_cli/roadmap/tools.py`.
- The issue also asks for a Grafana alert rules tool and a Kubernetes events tool. Neither is in this change:
  - On the homelab cluster, Grafana has no alert rules of its own. The alert rules are Prometheus rules. #9957 tracks a tool for the alerts that fire.
  - No `devops k8s events` command exists. #9903 tracks the command and its tool.

## Capabilities

- Modified: `mcp-role-endpoint-tools` (2 new planning tools, and the tool count of the cost limit).

## Impact

- The planning role holds 27 tools. The implementation and review roles do not change.
- The cost limit of #9767 still holds with the 2 new tools.
- This change fits one pull request.

## Feasibility

- `devops pr view <number> --repo dan-petty/devops-cli` on an open pull request prints the title, the state and the body.
- The MCP server pod reads Grafana with no credentials when it has no Grafana token. Read in that way on 2026-12-14, `/api/search?type=dash-db` returns 31 dashboards. `/api/v1/provisioning/alert-rules` returns an empty list, and `/api/prometheus/grafana/api/v1/rules` returns 0 groups.
- `pr_view` reads GitHub as `gh_issue_view` does, so the pod can serve it.

## Existing Tool Considered

- grafana/mcp-grafana (Apache-2.0, maintained) has a dashboard search tool. It is a second server with its own endpoint and credential. The planning server already serves `grafana_dashboards_list`, so one more row costs less than a second server for a chat client.
