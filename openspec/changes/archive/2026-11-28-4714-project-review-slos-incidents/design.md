# Design: #4714 — Project Review SLOs and Incidents

## Overview
Compute window-length SRE tables and postmortem-style incident sections inside `devops_cli.roadmap.project_review.sre` and attach them to `ReviewData.sre` (`SreReview`), reusing `load_slo_specs`, `PrometheusClient.query_range`, `PrometheusQueryResult.from_range_response`, and `window_placeholders`.

## Decisions
1. **Query attribution**: Represent numeric SRE metrics in `data.json` with `QueriedNumber(value: float, query: str)` so every SLO number (`events`, `bad_events`, `sli`, `budget`, `budget_used`, `budget_left`, `burn_rate`, `max_1h_burn_rate`), `stage_sli`, and `IncidentImpact` (`sli`, `budget_used`) carries its exact PromQL expression next to its value.
2. **Sloth window substitution and repo scoping**: Replace `{{.window}}` in each spec's `error_query` and `total_query` with the review window range (`{range}`, e.g. `{seconds}s`) for full-window counts and `[1h]` for hourly burn-rate series. Substitute `{repo}` if present, and filter series carrying a `repo` label to match `repo` (while aggregating series without a `repo` label). Query `step` equals the window span for window totals (taking the end-of-window value) and `1h` (or smaller step present in fixtures) for 1 h burn-rate and `ALERTS` series.
3. **Math and low-sample rules**:
   - `error_ratio = bad_events / events` when `events > 0`, `sli = 1 - error_ratio`
   - `budget = (1 - objective) * events` (with `objective` normalized from percent to fraction in `(0, 1]`)
   - `budget_used = bad_events / budget` (ratio; `0.5` = 50% used), `budget_left = 1 - budget_used`
   - `burn_rate = error_ratio / (1 - objective)`
   - If `events < triggers.min_events` (default `20`), `status = "low sample"` and no burn-rate or budget-used trigger fires from that SLO.
   - Otherwise `status` follows `docs/DESIGN.md` C12(a): `"breached"` (`budget_left < 0`), `"at risk"` (`0 <= budget_left <= 0.25`), or `"met"` (`budget_left > 0.25`).
4. **Incident triggers from settings**:
   Read all trigger thresholds from `settings.roadmap.project_review.incident_triggers`:
   - 1 h burn rate `>= burn_rate` (`14.4`) continuously for `>= burn_rate_hours` (`1.0`) with `events >= min_events` (`20`)
   - `budget_used * 100 >= budget_used_percent` (`50.0`) with `events >= min_events` (`20`)
   - Critical alert or `NodeNotReady` (`ALERTS{alertstate="firing"}` series with `severity="critical"` or `alertname="NodeNotReady"`) firing for `>= critical_alert_minutes` (`30.0`)
   - Revert commit on `main` (`revert_on_main=True` and any commit in window matches revert on `main` or `Revert "..."`)
5. **7-day stage SLI**: Evaluate good/total counts for the stage window via `query_range` (`devops_cli_roadmap_stage_total{repo="{repo}", result=~"staged|needs_split"}` and `result!="skipped"`), yielding `stage_sli = good / total` (e.g. `0.372`) alongside a `stage` SLO row.
6. **T10 Incident Section**: Build `IncidentSection` containing `summary`, `impact` (`sli`, `budget_used` as `QueriedNumber`), `timeline` (`IncidentTimelineEntry(time_utc, event)` sorted chronologically in UTC from `ALERTS` changes, releases, `k8s/` commits, revert commits, and ERROR lines), `root_cause`, and `action_items` (`IncidentActionItem` following T10 columns `item`, `type`, `owner_role`, `issue`, `state`, each linking an issue or candidate).
