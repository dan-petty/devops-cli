# Alert when the MCP server has no available replica

## Why

Closes #3600. No alert watches the availability of Deployment `devops/mcp-server`. The live rules (`k8s/devops/monitoring/prometheus-rules-values.yaml`) hold no alert for a Deployment with no available replica. When the MCP server is down, the roadmap jobs fail their MCP calls and no alert names the cause.

## What Changes

- The product rules file adds the rule group `mcp-server` with one alert, `McpServerUnavailable`. It fires when Deployment `devops/mcp-server` wants a replica (`kube_deployment_spec_replicas` above 0) and has had no available replica (`kube_deployment_status_replicas_available` below 1) for 10 minutes. Its form follows `BrowserUnavailable` in the same file.
- A promtool unit test file `tests/fixtures/prometheus_rules/mcp_server_tests.yaml` covers the firing case, a Deployment set to 0 replicas, and a replica that comes back within 10 minutes. The group and the file join `RULE_GROUP_TESTS` in `tests/prometheus/test_k8s_monitoring_alerting.py`.
- `docs/CLUSTER.md`, section MCP server, adds an Alerts table with the alert, its condition and the commands to run.
- The capability `mcp-server-cluster-settings` gains the requirement that an unavailable MCP server warns.

This change alters a rule that an operator observes, so it carries a spec delta. It fits one pull request.

## Feasibility

- Deployment `mcp-server` exists in `k8s/devops/mcp-server/deployment.yaml` with one replica. Confirmed by reading the directory on `origin/main` at `3d539e0a1`.
- No scrape target exists for the pod (`k8s/devops/mcp-server/` has no PodMonitor, ServiceMonitor or scrape annotation), so a series `up{job="mcp-server"}` does not exist. The rule uses the kube-state-metrics series, as `BrowserUnavailable` does (`k8s/devops/monitoring/prometheus-rules-values.yaml:509`).
- `promtool` is installed (`/usr/local/bin/promtool`), so the unit tests run.

## Existing Tool Considered

The kubernetes-mixin library ships a deployment replica-mismatch alert. The repository already uses the same kube-state-metrics series for `BrowserUnavailable` and `RoadmapServiceUnavailable`. The library renders no rules file for this repository, no promtool test and no docs table, so the rule is written here. Build cost: about 10k tokens and 1 hour.
