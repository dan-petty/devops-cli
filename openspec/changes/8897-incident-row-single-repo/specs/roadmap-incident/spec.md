## ADDED Requirements

### Requirement: Cluster-wide incident triggers run in one repository
The `incident` row SHALL evaluate Alertmanager and SLO-budget triggers only for the first repository in `service.repos`, while keeping per-repository required-check and revert-commit evaluation for every configured repository.

#### Scenario: Active CI job-time alert across two repositories
- **WHEN** the `incident` row runs in mode `on` for `repos[0]` and `repos[1]` of `service.repos` while Alertmanager serves one unsilenced `CIJobTimeOverBudget` alert
- **THEN** one P0 issue is created in `repos[0]` and zero issues are created from Alertmanager or SLO-budget triggers in `repos[1]`

### Requirement: Cluster manifest enables incident polling and egress
`k8s/devops/configmap.yaml` SHALL set `roadmap.incident.alertmanager_url` to `http://prometheus-alertmanager.monitoring.svc.cluster.local:9093` and `roadmap.incident.mode` to `"on"`, and `k8s/devops/roadmap-service/networkpolicy-egress.yaml` SHALL admit TCP `9093` egress to Alertmanager in namespace `monitoring`.

#### Scenario: Cluster configuration validation
- **WHEN** `devops k8s lint k8s/devops` and `tests/k8s/test_k8s_configmap.py` run against the manifests
- **THEN** both pass with `roadmap.incident.mode` set to `"on"` and egress limited to TCP `9093` of namespace `monitoring`
