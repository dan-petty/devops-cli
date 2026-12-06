# Design

## Decisions

1. **Match `alertname == "CIJobTimeOverBudget"` first in `_evaluate_single_alert`**: Running the CI job-time branch before `critical_alert` guarantees a `CIJobTimeOverBudget` alert carrying `severity: critical` returns a single `ci_job_time` `IncidentSignal` with key `ci-job-time:<ci_workflow>:<ci_job>:<ci_branch>`.
2. **Add `labels: tuple[str, ...] = _INCIDENT_LABELS` to `IncidentSignal`**: Preserves existing `scope/monitoring` labels for all existing incident classes while letting `ci_job_time` pass `("type/bug", "scope/ci", "status/new", "priority/p0-critical")`.
3. **Extend `ALLOWED_ALERT_LABELS` with `ci_workflow`, `ci_job`, and `ci_branch`**: Ensures `allowlisted_alert_labels` keeps the three CI job labels in public text while dropping any unallowlisted alert labels.
4. **Reuse `raise_incident_alarm` and `is_alert_silenced`**: Inherits Alertmanager silence suppression, single-issue deduplication via `<!-- devops-incident-class: ci-job-time:... -->`, and comment posting on repeated alerts.

## Rejected alternatives

- **Match on `ci_job` label alone**: Rejected because other non-budget alerts could carry `ci_job`; matching `alertname == "CIJobTimeOverBudget"` restricts the class in `src/devops_cli/roadmap/incident.py`.
- **Add an Alertmanager webhook endpoint in the Service router**: Rejected because `run_incident_job` in `src/devops_cli/roadmap/incident.py` already polls Alertmanager API v2 and calls `raise_incident_alarm`.
- **Put the PromQL alert rule in `k8s/devops/monitoring/prometheus-rules-values.yaml`**: Rejected because that file holds `devops_cli_*` Service rules, whereas collector/githubreceiver rules belong in the environment tree (`#8722`).
