# Proposal: #8897

## Why

The incident row of the roadmap Service starts in mode `plan` with no `alertmanager_url` (`src/devops_cli/config/settings.py:2208`, `src/devops_cli/config/defaults.py:939`) and no egress rule for TCP `9093` in `k8s/devops/roadmap-service/networkpolicy-egress.yaml`. In mode `on`, `_run_incident_adapter` (`src/devops_cli/roadmap/run.py:1234-1247`) runs for every repository of `service.repos` with no primary-repository guard, so one Alertmanager or SLO-budget signal opens one P0 issue in every managed repository instead of one issue (`docs/guidelines/sre.md:92`).

## What Changes

- Update `_run_incident_adapter` (`src/devops_cli/roadmap/run.py`) and `run_incident_job` (`src/devops_cli/roadmap/incident.py`) so Alertmanager and SLO-budget triggers evaluate only in the first repository of `service.repos`, while later repositories keep per-repository `red_required_check` and `revert_on_main` triggers.
- Set `roadmap.incident.alertmanager_url` (`http://prometheus-alertmanager.monitoring.svc.cluster.local:9093`) and `roadmap.incident.mode: "on"` in `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml`.
- Add an egress rule in `k8s/devops/roadmap-service/networkpolicy-egress.yaml` admitting `roadmap-service` pods to TCP `9093` on `alertmanager` pods in namespace `monitoring`.

## Capabilities

- `roadmap-incident`: Evaluate cluster-wide Alertmanager and SLO-budget incident triggers only for the first configured repository, and enable `roadmap.incident` in the cluster Service configuration and egress policy.

## Impact

- Enables live `roadmap.incident` alerting in `dan-petty/devops-cli` without duplicating cluster-wide incident issues across sibling repositories.
- Keeps `test_the_sandbox_config_is_the_base_config_without_its_credentials` passing by mirroring non-secret `configmap.yaml` settings into `configmap-sandbox.yaml`.

## Feasibility

- **Premise verified:** `src/devops_cli/config/defaults.py:939` defaults `mode` to `plan`, `src/devops_cli/config/settings.py:2208` defaults `alertmanager_url` to `None`, `_run_redeliver_adapter` (`src/devops_cli/roadmap/run.py:1181-1196`) already models the first-repo guard on `service.repos`, and `kubectl -n monitoring get svc` + `devops grafana datasources list` confirm Service `prometheus-alertmanager` in namespace `monitoring` on TCP `9093` with pod labels `app.kubernetes.io/name: alertmanager`.
- **Render and apply path:** `devops k8s deploy-stack` renders `k8s/devops/configmap.yaml` (and `configmap-sandbox.yaml`), applies `devops-cli-config` to namespace `devops`, annotates `roadmap.devops-cli/changed-settings` without secret values, updates the 30-day audit ConfigMap `devops-cli-config-changes`, and logs `configmap_changed` at `INFO` on `devops_cli.k8s.configmap`.
- **Live Alertmanager check:** `kubectl port-forward -n monitoring svc/prometheus-alertmanager 19093:9093` + `GET /api/v2/alerts` returned 49 active alerts and 0 silences (`06:10Z`), with 0 alerts currently firing a `run_incident_job` signal (`RoadmapServiceGitHubThrottled` critical started `06:03:39Z`, under the 30 min threshold).

## Existing Tool Considered

Alertmanager API v2 polling (`fetch_alertmanager_state`), Kubernetes `NetworkPolicy`, and `devops_cli.roadmap.incident` cover the need; no new tool or service is built.
