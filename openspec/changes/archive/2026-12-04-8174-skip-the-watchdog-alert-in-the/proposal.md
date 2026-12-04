# Proposal: #8174

## Why

The SRE review counts firing alerts in two places with no filter: the incident timeline of `src/devops_cli/roadmap/project_review/sre.py` and the fact `prometheus.alerts_firing_hours` of `src/devops_cli/roadmap/project_review/catalog.yaml` (#8174). Both read `ALERTS{alertstate="firing"}`. The homelab cluster now fires the `Watchdog` dead man's switch on purpose, so that alert fires in every window. The review lists a `Watchdog` alert that never ends, and the firing series-hours of `Watchdog` grow with the length of each window. Prometheus and kube-prometheus-stack both define `Watchdog` as an always-firing dead man's switch, so a skip by that name is the convention.

## What Changes

- `src/devops_cli/roadmap/project_review/sre.py` gains the module constant `_SKIPPED_ALERT_NAMES`, which holds `Watchdog`. `_evaluate_alert_series` skips a series whose `alertname` the constant holds, before `_trace_alert_series` traces it. So the incident timeline and the incident triggers of the review hold no `Watchdog` alert.
- The query of `prometheus.alerts_firing_hours` in `src/devops_cli/roadmap/project_review/catalog.yaml` gains the matcher `alertname!="Watchdog"`, and its `definition` names the skip. So the firing series-hours hold no `Watchdog` row.
- The review keeps each firing alert that is not `Watchdog`, at each severity, and it keeps the incident trigger of a critical alert and of `NodeNotReady`.
- The change carries a spec delta because the report of the review is behavior that a consumer observes: four requirements join `roadmap-project-review`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-project-review`: The SRE review leaves the Watchdog alert out of the incident timeline, The SRE review keeps each firing alert that is not the Watchdog, A critical alert raises an incident trigger at its threshold, The firing series-hours leave out the Watchdog alert

## Impact

- Code: `src/devops_cli/roadmap/project_review/sre.py`, `src/devops_cli/roadmap/project_review/catalog.yaml`
- Tests: `tests/roadmap/project_review/test_review_sre.py`, `tests/roadmap/project_review/test_review_catalog.py`
- The review of a cluster that fires `Watchdog` lists no such alert and no series-hours row of it. Each other alert of the window stays in the timeline and in the triggers.
- The alert queries of the incident job and of the dashboard annotations keep their `severity="critical"` filter and do not change.

## Feasibility

- The probe line of the issue names the module word for word: The path `src/devops_cli/roadmap/project_review/sre.py` is a file of the staging commit. The module holds the query of the review at `src/devops_cli/roadmap/project_review/sre.py:41:_ALERTS_QUERY: Final = 'ALERTS{alertstate="firing"}'`, with no severity and no name matcher.
- The probe line of the issue names the fact file word for word: The path `catalog.yaml` is no file at the root of the staging commit. These files of the commit are candidates: `src/devops_cli/roadmap/project_review/catalog.yaml`. No commit in the history deleted or renamed it. The fact `prometheus.alerts_firing_hours` holds its query at `src/devops_cli/roadmap/project_review/catalog.yaml:451:query: sum by (alertname) (count_over_time(ALERTS{alertstate="firing"}[{range}:5m])) / 12`.
- The census of the places that count firing alerts is `git grep -n 'alertstate="firing"' src/`, which gave 4 lines: `src/devops_cli/roadmap/project_review/sre.py:41:_ALERTS_QUERY: Final = 'ALERTS{alertstate="firing"}'`, `src/devops_cli/roadmap/project_review/catalog.yaml:451:query: sum by (alertname) (count_over_time(ALERTS{alertstate="firing"}[{range}:5m])) / 12`, `src/devops_cli/grafana/service_dashboard.py:208:'ALERTS{alertstate="firing", severity="critical"}',` and `src/devops_cli/infra/nodes.py:70:CRITICAL_ALERTS_QUERY: Final[str] = 'ALERTS{alertstate="firing",severity="critical"}'`. The last 2 already filter on `severity="critical"`, so the review counts firing alerts in 2 places, and both change in this plan. Each alert name that is not `Watchdog` stays: the skip list holds one name.
- The census of the name in the repository is `git grep -n "Watchdog" src/ tests/`, which gave 1 line, `src/devops_cli/config/env.py:181:"Ping URL of the outside Healthchecks check for the Alertmanager Watchdog heartbeat "`. That text describes the credential `healthchecks.ping_url` and is no filter of an alert series, so the change leaves it as it is.
- The skip keeps the trigger rules of the review: `src/devops_cli/roadmap/project_review/sre.py:289:is_critical = severity == "critical" or alertname == "NodeNotReady"` raises a trigger at severity warning for `NodeNotReady`, so a `severity="critical"` matcher would drop that trigger, and the filter reads the alert name only.
- The function under test is `src/devops_cli/roadmap/project_review/sre.py:275:def _evaluate_alert_series(`. It reads each series at `src/devops_cli/roadmap/project_review/sre.py:287:alertname = series.labels.get("alertname", "alert")` and extends the timeline at `src/devops_cli/roadmap/project_review/sre.py:291:timeline.extend(events)`, so one test of that function covers the timeline and the triggers with no Prometheus client.
- The first checks against the real system are `uv run devops ci test tests/roadmap/project_review/test_review_sre.py` and `uv run devops ci test tests/roadmap/project_review/test_review_catalog.py`, which run the tests of the two groups against the real module and the real catalog. After the merge, the first live check is `uv run devops roadmap review run --last 7d` on the homelab cluster, whose report must hold no `Watchdog` alert and no `Watchdog` series-hours row.
- No open pull request of the snapshot changes a path of the review, and no open issue creates a path that this plan needs.

## Existing Tool Considered

No open, maintained tool or library covers the need. The alternatives check of 2026-12-03 in the issue body ran 10 searches and found none: Alertmanager routes and silences alerts, and it does not change the `ALERTS` series that the review reads. The change builds its own code at about 3,000 tokens to write the filter and its test, about 500 tokens for each later fix, about 300 tokens a year to keep it, and about 1 hour of elapsed time. It deletes no internal code.

## Dependencies

None.
