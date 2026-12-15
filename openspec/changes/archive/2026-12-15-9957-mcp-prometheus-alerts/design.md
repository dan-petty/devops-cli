## Context

On the homelab cluster, alerting rules live in Prometheus rather than Grafana provisioning. Querying `/api/v1/alerts` returns only active alerts (`firing` and `pending`) with their labels, annotations, state, and `activeAt` timestamp — a compact response well suited for chat clients.

## Goals / Non-Goals

- **Goals:**
  - Provide `devops prometheus alerts list` reading `/api/v1/alerts` and defaulting to `--state firing`.
  - Expose `prometheus_alerts_list` as a read-only planning MCP tool with a minimal input schema so the planning tool list stays under the two-thirds stdio cost limit (#9767).
- **Non-Goals:**
  - Adding Alertmanager silence mutation tools or modifying `devops prometheus rules list`.

## Decisions

- **Dedicated `prometheus alerts list` command over `/api/v1/alerts`:** Returns only active alerts instead of fetching and filtering all ~320 recording and alerting rules from `/api/v1/rules`.
- **Default `--state firing`:** Calling `prometheus_alerts_list()` with no arguments returns only firing alerts, matching what chat users ask for ("what fires now"), while `--state pending` and `--state all` remain available when requested.

## Risks / Trade-offs

- **New MCP tool adds schema tokens to `/planning/mcp`:** Kept to one optional `state` string parameter and a short registry purpose; verified directly by `test_the_planning_tool_list_costs_at_most_two_thirds_of_the_stdio_form_of_its_tools`.
