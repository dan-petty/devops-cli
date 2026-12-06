# Proposal: #7513

## Why

In `#7513`, the old CI job-time alarm module `src/devops_cli/ci/job_time.py` and workflow job were removed in earlier changes, leaving `src/devops_cli/roadmap/incident.py` without handling for firing `CIJobTimeOverBudget` alerts from Alertmanager API v2. Adding a CI job-time incident trigger class to `src/devops_cli/roadmap/incident.py` enables automated single-issue P0 filing and repeat commenting while respecting silences and label allowlisting.

## What Changes

- Add `"ci_workflow"`, `"ci_job"`, and `"ci_branch"` to `ALLOWED_ALERT_LABELS` in `src/devops_cli/roadmap/incident.py`.
- Add `labels` field (defaulting to `_INCIDENT_LABELS`) to `IncidentSignal` and add `_CI_INCIDENT_LABELS = ("type/bug", "scope/ci", "status/new", "priority/p0-critical")`.
- Evaluate `alertname == "CIJobTimeOverBudget"` in `_evaluate_single_alert` before the critical-alert fallback check so critical severity does not file a duplicate issue, reading `ci_workflow`, `ci_job`, and `ci_branch` labels plus `mean_seconds` and `limit_seconds` annotations, and using key `ci-job-time:<ci_workflow>:<ci_job>:<ci_branch>`.
- Pass `labels=signal.labels` from `run_incident_job` to `raise_incident_alarm`.
- Add tests in `tests/roadmap/test_roadmap_incident.py` covering first alert, repeated alert comment deduplication, critical severity deduplication, silenced alert suppression, and allowlisted labels in public text.

## Capabilities

### New Capabilities

- `roadmap-incident`: Automated incident evaluation and single-issue deduplication over Alertmanager v2 alerts, including `CIJobTimeOverBudget` trigger handling and allowlisted label filtering.

## Impact

- Modified source: `src/devops_cli/roadmap/incident.py`.
- Modified tests: `tests/roadmap/test_roadmap_incident.py`.

Does this change fit one pull request? Yes, all changes live inside the incident evaluator and its tests, while cluster Alertmanager/OpenTelemetry `githubreceiver` configuration stays in deferred item `#8722`.

## Feasibility

Verified directly in `src/devops_cli/roadmap/incident.py` and `tests/roadmap/test_roadmap_incident.py`:
- `ALLOWED_ALERT_LABELS` currently lists 10 labels (`alertname`, `severity`, `namespace`, `service`, `slo`, `node`, `job`, `component`, `env`, `tier`) and omits `ci_workflow`, `ci_job`, `ci_branch`.
- `_evaluate_single_alert` checks `slo_burn` then `critical_alert` and can match `CIJobTimeOverBudget` ahead of `critical_alert`.
- `evaluate_alertmanager_triggers` already filters out silenced alerts via `is_alert_silenced`.

## Existing Tool Considered

Uses the OpenTelemetry Collector `githubreceiver` (Apache-2.0, v0.166.0), PromQL alerting rules, and Alertmanager API v2 for detection/routing (deferred to `#8722`), extending only the existing `raise_incident_alarm` workflow in `src/devops_cli/roadmap/incident.py`. Estimated cost to build: ~10k tokens; maintenance ~2k tokens/year.
