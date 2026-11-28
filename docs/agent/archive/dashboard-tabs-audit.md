# Archived Dashboard Tab Audits (Kubernetes and Logs)

Completed dashboard tab removal audits (`#4263`) moved from [`docs/DASHBOARD_TABS_AUDIT.md`](../../DASHBOARD_TABS_AUDIT.md).

## Kubernetes

The open tool is k9s. The devtools image installs it (#4363).

### Gap Analysis

k9s covers pods, deployments, services, nodes, events and container logs. The `K8sPanel` provides an embedded view inside `devops dashboard`. k9s does not integrate into the unified five-domain status header of `devops dashboard`. k9s covers all operational and troubleshooting features of the tab.

### Deleted Code

Replacing the Kubernetes tab deletes the following lines:
- `src/devops_cli/ui/widgets.py:379-563` (`K8sPanel`)
- `src/devops_cli/ui/data_providers.py:205-244` (`fetch_k8s_status` and `fetch_pod_events`)
- Test files `tests/ui/test_ui_k8s_provider.py`, `tests/ui/test_ui_k8s_filters.py` and `tests/ui/test_ui_k8s_stable_selection.py`

### Configuration and Pin

The devtools image pins k9s. No custom configuration file is required. The tool uses standard kubeconfig settings.

### Request Cost

The tab fetchers send two to four Kubernetes REST requests every three seconds. k9s opens streaming informers and watch connections. It sends an initial list request and then streams delta updates.

### Person-Run Steps

1. Run `k9s` against a development cluster.
2. Inspect pod statuses and view pod events.
3. Compare the interactive controls against `devops dashboard`.

## Logs

The open tool is the Grafana Loki datasource. `k8s/argocd/apps/loki.yaml` pins the chart version.

### Gap Analysis

`LokiLogSource` and `LogPane` provide an in-terminal log viewer with filtering. Grafana Loki Explore provides log querying, label selectors and time range filtering. Grafana does not provide an interactive terminal widget. Grafana covers all log exploration workflows.

### Deleted Code

Replacing the Logs tab deletes the following lines:
- `src/devops_cli/ui/widgets.py:200-246` (`LokiLogSource`)
- `src/devops_cli/ui/widgets.py:668-964` (`LogPane`)
- `src/devops_cli/ui/log_buffer.py:1-250`
- Test file `tests/ui/test_ui_log_pane.py`

### Configuration and Pin

`k8s/argocd/apps/loki.yaml` pins the Loki chart. Values are in `k8s/logging/loki-values.yaml`.

### Request Cost

`LokiLogSource` polls the Loki HTTP API every second. Grafana queries Loki on demand or streams logs with WebSocket connections.

### Person-Run Steps

1. Deploy the logging stack with `devops k8s deploy-stack --stack logging`.
2. Open Grafana Explore in a web browser.
3. Select the Loki datasource and run `{app="devops"}`.
4. Verify that log streams match the output in `LogPane`.
