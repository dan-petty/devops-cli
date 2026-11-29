# Proposal: #5477

## Why
The SRE guideline (`docs/guidelines/sre.md`) defines five incident trigger classes—SLO burn, 50% spent budget, critical/NodeNotReady alerts, red required checks on `main`, and revert commits on `main`—with no automated job opening deduplicated incident records or honoring Alertmanager silences.

## What Changes
- Add `RoadmapIncidentConfig` and `RoadmapIncidentJobTriggersConfig` in `src/devops_cli/config/settings.py` with SRE guideline defaults and default mode `plan`.
- Generalize `raise_alarm` in `src/devops_cli/ci/job_time.py` via `raise_incident_alarm` so repeated incident classes post one comment on the single open issue while keeping CI job-time body-replacement behavior unchanged.
- Add `src/devops_cli/roadmap/incident.py` implementing Alertmanager v2 polling (honoring silences), SLO burn and spent-budget evaluation, required check-run inspection on `main`, revert-commit detection, allowlisted label/RFC-1918/security masking, and alert/release/`k8s/` timeline generation with zero mitigation calls.
- Register the `incident` row in `STATUS_LANE_ROWS` (`src/devops_cli/roadmap/run.py`) and add `.github/workflows/incident-drill.yml` running a weekly drill in mode `plan`.

## Capabilities
- Automated detection and single-issue tracking of all five SRE incident trigger classes with safe public text masking and no Alertmanager webhook/route additions.

## Impact
`src/devops_cli/ci/job_time.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/roadmap/incident.py`, `src/devops_cli/roadmap/run.py`, `.github/workflows/incident-drill.yml`, and test suites.

## Feasibility
Reuses `raise_alarm` (`src/devops_cli/ci/job_time.py`), `mask_secrets` / `mask_private_hosts` (`src/devops_cli/security/sanitizer.py`), `read_required_check_names` / `read_check_runs` (`src/devops_cli/github/check_verdict.py`), and `http_client` (`EgressLevel.PRIVATE`). Supervise job and error-budget hold are deferred to `#7804` and `#7805`, and post-merge drill execution is a person gate.

## Existing Tool Considered
Alertmanager v2 API, Sloth/Prometheus metrics, and generalized `raise_alarm` over GitHub REST APIs; builds only glue logic atop existing project primitives.
