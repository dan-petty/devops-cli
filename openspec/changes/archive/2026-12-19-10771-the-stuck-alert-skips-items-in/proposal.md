# Proposal

## Why

`RoadmapServiceItemStuck` counts an item that stays in one phase for 24 hours with no unit running, but it also counts an item that the Service holds back on purpose behind the stage or implement limit (#10771). The issue reports about 50 items that fire the alert, most of them in `ready` or `planned`, and `devops roadmap explain` reports for the cited case that the item passes every rule and waits behind 3 higher-priority items. An item that waits its turn is not stuck, so the alert must omit it while it still fires for a rule failure or a failed unit.

## What Changes

- The stalled-item check uses the same stage and implement selection as `devops roadmap explain`. It omits an item that the due job leaves out only because higher-priority items fill the stage run limit, the Planned queue is at `roadmap.stage.planned_limit`, or higher-priority items fill the implement run limit.
- An item that the due job leaves out because a rule fails stays stalled. A stage unit that failed (`stage.failed_at`) and no running unit keeps the item stalled.
- The stalled list of `devops roadmap inbox --kind stalled` and the gauge `devops_cli_roadmap_stalled_items` use one check. The metrics row passes its repository clone, and the inbox command reads the model clone for the selection.
- The metric description, the alert description, `docs/TELEMETRY.md`, `docs/CLUSTER.md` and `docs/roadmap/inbox.md` say that a throttle wait does not count.
- The change does not change the stage limit, `roadmap.stage.planned_limit`, the number of stage or implement Jobs, or any other throttle setting.
- The behavior of the metric, the alert, the inbox list and the reads of the inbox command changes, so the change carries spec deltas for `roadmap-phases`, `project-metrics-dashboard`, `roadmap-inbox`, `metric-instruments` and `roadmap-service-alerts`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-phases`: adds the stalled-check rules for a stage throttle wait, an implement throttle wait, a rule failure and a failed unit.
- `project-metrics-dashboard`: adds the requirement that the metrics row omits an item that waits behind a throttle.
- `roadmap-inbox`: changes the stalled class to use the same selection and throttle check as the metric.
- `metric-instruments`: adds the requirement that the stalled-items description names a throttle wait.
- `roadmap-service-alerts`: changes the description requirement of `RoadmapServiceItemStuck` to say that a throttle wait does not count.

## Impact

- Source: `src/devops_cli/roadmap/stage/stage.py`, `src/devops_cli/roadmap/implement/implement.py`, `src/devops_cli/roadmap/explain.py`, `src/devops_cli/roadmap/phase.py`, `src/devops_cli/github/metrics.py`, `src/devops_cli/roadmap/run.py`, `src/devops_cli/roadmap/request_plan.py`, `src/devops_cli/commands/roadmap_items.py`, `src/devops_cli/telemetry/instruments.py`.
- Tests: `tests/roadmap/test_roadmap_throttle_wait.py` (new), `tests/roadmap/test_roadmap_phase.py`, `tests/roadmap/test_roadmap_explain.py`, `tests/roadmap/stage/test_roadmap_stage_selection.py`, `tests/roadmap/implement/test_roadmap_implement_selection.py`, `tests/github/test_github_metrics.py`, `tests/roadmap/test_roadmap_inbox_requests.py`, `tests/roadmap/test_roadmap_inbox_command.py`, `tests/telemetry/test_telemetry_instruments.py`, `tests/prometheus/test_k8s_monitoring_alerting.py`.
- Documents and manifests: `docs/TELEMETRY.md` (generated), `docs/CLUSTER.md`, `docs/roadmap/inbox.md`, `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/roadmap_service_items_tests.yaml`.
- No new dependency, setting, manifest resource, egress or credential. No change to the limits or the number of Jobs.

## Dependencies

None.

## Feasibility

**Premise verdict:** holds

- `is_stalled` decides only from the phase age, running units, owner, person cause, tracker and task (`src/devops_cli/roadmap/phase.py:283-329`). It has no input for the stage or implement selection and no input for a limit.
- Both `stalled_items` (`src/devops_cli/github/metrics.py:835-868`) and `get_item_age_metrics` (`src/devops_cli/github/metrics.py:871-958`) skip only a parked item and call `is_stalled`. `_is_parked` checks only the stage and implement filters (`src/devops_cli/github/metrics.py:771-779`), so an old Ready or Planned item that passes a filter is counted even when the job selection leaves it out behind the limit.
- `devops roadmap explain` reports the run limit from `beyond` (`src/devops_cli/roadmap/explain.py:96-106`), which `walk_named` fills after the limit (`src/devops_cli/roadmap/stage/stage.py:328-359`). The stage Planned limit is the left-out kind `QUEUE_FULL` (`src/devops_cli/roadmap/stage/stage.py:466`, `:619-628`). The implement limit uses the same `beyond` field (`src/devops_cli/roadmap/implement/implement.py:625-656`).
- The metrics row has the clone of the repository: `clone = _job_clone("metrics", clone_path)` (`src/devops_cli/roadmap/run.py:1151`) and `collect_project_metrics_report(root=clone, ..., item_ages=True)` (`src/devops_cli/roadmap/run.py:1153-1160`). The inbox command currently calls `stalled_items(store, target, clock)` with no clone (`src/devops_cli/commands/roadmap_items.py:177`).
- Baseline commands run in this checkout: `uv run pytest -n 4 tests/roadmap/test_roadmap_explain.py -k limit -q` printed `4 passed`, and `uv run pytest -n 4 tests/github/test_github_metrics.py -k "stalled or parked" -q` printed `12 passed`. The count of about 50 items that the issue reports is not re-measured in this checkout because it has no live GitHub credential; the source proves the check omits no throttle wait today.
- The change fits one pull request.

## Existing Tool Considered

The alternatives check of 2026-12-19 in the issue body records the verdict `none` and names no tool. No open tool covers the Service's own stalled-item check, and the change needs no external library: it reuses the existing selection functions `read_stage_selection` and `plan_implement` and the due-job predicate `due_jobs`. Because no tool covers the need, the change builds its own code. The written cost is about 20,000 tokens to build, about 5,000 tokens to keep and fix, and about 1 hour of elapsed time. Internal code deleted: none.
