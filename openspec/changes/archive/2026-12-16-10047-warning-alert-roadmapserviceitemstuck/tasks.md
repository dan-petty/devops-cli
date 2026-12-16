# Tasks

## 1. Parked predicate of the metrics row (behavior)

- [x] 1.1 In `tests/github/test_github_metrics.py`, add tests for the implement row's effort set: with the bug-only row filters and `roadmap.implement.effort` of `low,medium`, a Planned `type/bug` item 30 hours old with `effort/high` is parked (stalled 0, parked 1), a Planned `type/bug` item with no `effort/*` label is parked, a Planned `type/bug` item with `effort/low` is stalled (stalled 1, parked 0), and a Ready `type/bug` item with `effort/high` is stalled. Watch the high-effort and no-effort tests fail before the implementation.
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_metrics.py -k "effort or parked"`
- [x] 1.2 In `src/devops_cli/github/metrics.py`, import `effort_filter` from `devops_cli.roadmap.implement.implement`, combine the parsed implement filter with `settings.roadmap.implement.effort` in `get_item_age_metrics`, and update the docstrings of `_is_parked` and `get_item_age_metrics`. Update the descriptions of `ROADMAP_STALLED_ITEMS` and `ROADMAP_PARKED_ITEMS` in `src/devops_cli/telemetry/instruments.py` to name the effort set of the implement row, then regenerate `docs/TELEMETRY.md` with `uv run devops docs generate`.
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_metrics.py tests/telemetry/test_telemetry_instruments.py`
  - Verification: `$ uv run devops test fail-to-pass --base origin/main`

## 2. Prometheus fixture (test-only)

- [x] 2.1 In `tests/fixtures/prometheus_rules/roadmap_service_items_tests.yaml`, update the header comment, add a `devops_cli_roadmap_parked_items` series at 0 to the "A planned stalled item fires at 1 hour and names its count" case, and add a "Three parked planned items stay quiet" case with `devops_cli_roadmap_stalled_items` at 0 and `devops_cli_roadmap_parked_items` at 3 for phase `planned` over 1 hour that expects no alert.
  - Verification: `$ uv run pytest -n 0 tests/prometheus/test_k8s_monitoring_alerting.py -k "test_promtool_accepts_every_alert_rule or roadmap_service_items_tests"`

## 3. Documents (documents)

- [x] 3.1 Correct the `RoadmapServiceItemStuck` row of the Alerting table in `docs/CLUSTER.md`: an item stayed in one phase for more than 24 hours, and a parked item that neither the stage row nor the implement row takes does not count.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Archive the change as the last commit of the pull request, after every task is ticked: `uv run devops openspec archive 10047-warning-alert-roadmapserviceitemstuck`.
- Pending an agent: after the release that carries this change is deployed to homelab, run `uv run devops prometheus alerts list --state all` and `uv run devops prometheus query 'max by (repo, phase) (last_over_time(devops_cli_roadmap_stalled_items{job="roadmap-service", repo="dan-petty/homelab", phase="planned"}[30m]))' --format json`, and post in one comment that `RoadmapServiceItemStuck` is not active for dan-petty/homelab in phase `planned` and the gauge is 0.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
