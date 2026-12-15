# Proposal: #7350

## Why
The weekly SRE project review lacks the four golden signals, container memory and CPU headroom facts, recorded toil sources, and Alertmanager silence matching for critical alerts.

## What Changes
- Add four golden-signal catalog facts (`latency`, `traffic`, `errors`, `saturation`), six container capacity facts, and `listing.toil_pending_person_steps` to `catalog.yaml`.
- Compute integer `pending_person_count` from `record.body` in `read_listing` while keeping `body` out of serialized listing records.
- Add `sre_signals.py` to compute latency percentiles (omitting p95 below 20 samples and p99 below 100), golden signals, capacity headroom, and toil review using optional `roadmap.project_review.toil_minutes`.
- Extract shared `fetch_alertmanager_silences` in `roadmap/incident.py`, subtract matching silence intervals from alert firing intervals before checking the 30-minute critical trigger, and record `SilenceReadFact`.
- Update `docs/guidelines/sre.md`, `docs/CONFIGURATION.md`, and `docs/ENV_VARS.md`.

## Capabilities
- `roadmap-project-review`: SRE golden signals, capacity headroom, recorded toil sources, and Alertmanager silence matching.

## Impact
- `src/devops_cli/config/settings.py`, `src/devops_cli/roadmap/incident.py`, `src/devops_cli/roadmap/project_review/` (`catalog.yaml`, `data.py`, `readers.py`, `review.py`, `sre.py`, `sre_signals.py`), `docs/guidelines/sre.md`, `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`.

## Feasibility
Confirmed against `src/devops_cli/roadmap/project_review/`, `src/devops_cli/roadmap/incident.py`, and `k8s/devops/configmap.yaml` (which already sets `roadmap.incident.alertmanager_url`).

## Existing Tool Considered
Alertmanager already tracks silences and Prometheus already stores golden-signal and container metrics; no open tool assembles this project-review JSON report with DESIGN C9/C12 rules, so we extend `project_review` directly (about 25k tokens and 2 hours).
