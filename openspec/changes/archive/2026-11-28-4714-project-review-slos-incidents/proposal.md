# Proposal: #4714

## Why
The project review currently gathers isolated metrics through the catalog without reporting SLO compliance (events, bad events, SLI, error budget, budget used/left, burn rate, status) or generating a structured postmortem incident section when an SLO burns too quickly, uses half its budget, hits a critical alert / `NodeNotReady` for 30 minutes or more, or sees a revert commit on `main`. Without computing window-length SLO math from the Sloth specs and reading incident trigger thresholds from settings, the project review cannot show SRE performance or explain incidents in UTC chronological order.

## What Changes
- Add `RoadmapIncidentTriggersConfig` under `roadmap.project_review.incident_triggers` with the 2026-11-11 owner defaults (`burn_rate=14.4`, `burn_rate_hours=1.0`, `min_events=20`, `budget_used_percent=50.0`, `critical_alert_minutes=30.0`, `revert_on_main=True`), and regenerate `docs/CONFIGURATION.md` and `docs/ENV_VARS.md`.
- Add `QueriedNumber`, `SloRow`, `IncidentTimelineEntry`, `IncidentActionItem`, `IncidentImpact`, `IncidentSection`, and `SreReview` frozen Pydantic models in `src/devops_cli/roadmap/project_review/data.py` and attach optional SRE data to `ReviewData` so every SRE number in `data.json` carries its PromQL query beside it.
- Implement `src/devops_cli/roadmap/project_review/sre.py` to load Sloth specs (`load_slo_specs`), query Prometheus `query_range` for the review window (plus 1 h series, 7-day stage counts, and `ALERTS` series), apply the low-sample rule (`< 20` events), determine status words (`met`, `at risk`, `breached`, `low sample`), evaluate incident triggers, and assemble T10-compatible timeline (in UTC order) and action items.
- Wire SRE evaluation into `run_review` and `render_review` in `src/devops_cli/roadmap/project_review/review.py`.

## Capabilities
- `roadmap-project-review`: Add Sloth-based SLO math for arbitrary review windows, 7-day stage SLI calculation, incident trigger evaluation from `roadmap.project_review.incident_triggers`, query attribution beside every SRE number, and T10 postmortem incident sections.

## Impact
- `src/devops_cli/config/defaults.py` & `src/devops_cli/config/settings.py`
- `docs/CONFIGURATION.md` & `docs/ENV_VARS.md`
- `src/devops_cli/roadmap/project_review/{data.py,sre.py,review.py}`
- `tests/roadmap/project_review/test_review_sre.py` & `tests/config/test_project_review_namespaces_setting.py`

## Feasibility
Verified against existing `load_slo_specs` (`src/devops_cli/prometheus/slo_rules.py`), `k8s/devops/monitoring/slos/*.yaml` (4 Sloth specs), `PrometheusClient.query_range`, `PrometheusQueryResult.from_range_response`, `docs/guidelines/sre.md`, and `docs/DESIGN.md` (C12, T10).

## Existing Tool Considered
slok/sloth (`https://github.com/slok/sloth`, Apache-2.0) is already in use for SLO specs and fixed-window rules; no open library computes error budgets, status words, low-sample rules, incident triggers, and T10 timelines over arbitrary past review windows (~250 lines with tests, ~1 day).
