# Proposal

## Why

The warning alert `RoadmapServiceItemStuck` fires for roadmap items that wait on other work, and its gauge `devops_cli_roadmap_stalled_items` flaps between 0 and the real count from hour to hour (#10259). The alert hides real stalls and does not clear for an item that a dependency holds.

Cause: `is_stalled` does not exclude an item that names an open issue as a dependency, and a metrics round whose item-age read fails sends 0 for every phase that the last successful round sent instead of holding the last value.

The merged change `7278d0e15` (PR #10785, merged) fixed the throttle-wait cause of #10771 (closed). It does not change the open-dependency check or the phase-gauge emission, so the remaining two causes are not fixed.

## What Changes

- `is_stalled` excludes an item whose Dependencies section or quoted dependency title names an open issue, by the shared `open_dependency` rule that the stage and implement jobs use. An item with no open dependency, no running unit, no claim and no person cause stays stalled after `roadmap.stall.hours`.
- The stalled list of `devops roadmap inbox --kind stalled` and the gauge `devops_cli_roadmap_stalled_items` use one open-dependency check, so an item with an open dependency appears in neither.
- The metrics row keeps the last `devops_cli_roadmap_stalled_items` value for a repository when a round reads no phase metrics, such as a failed label-event or selection read. It sends 0 for a phase only when a successful read finds that the phase has no open item.
- The description of `devops_cli_roadmap_stalled_items`, the description of `RoadmapServiceItemStuck`, `docs/TELEMETRY.md`, `docs/CLUSTER.md` and `docs/roadmap/inbox.md` say that an item with an open dependency does not count. The alert expression, `for` duration and severity do not change.
- The behavior of the stalled predicate, the metric, the alert description and the inbox list changes, so the change carries spec deltas for `roadmap-phases`, `project-metrics-dashboard`, `roadmap-inbox`, `metric-instruments` and `roadmap-service-alerts`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-phases`: adds the rule that an open dependency is not a stall.
- `project-metrics-dashboard`: adds the open-dependency exclusion to the stalled count and the rule that the stalled gauge holds its last value when a round reads no phase metrics.
- `roadmap-inbox`: changes the stalled class to use the same open-dependency check as the metric.
- `metric-instruments`: adds the requirement that the stalled-items description names an open dependency.
- `roadmap-service-alerts`: adds the requirement that the stuck-alert description names an open dependency.

## Impact

- Source: `src/devops_cli/roadmap/phase.py`, `src/devops_cli/roadmap/dependencies.py`, `src/devops_cli/github/metrics.py`, `src/devops_cli/telemetry/instruments.py`.
- Tests: `tests/roadmap/test_roadmap_stalled_dependency.py` (new), `tests/roadmap/test_roadmap_phase.py`, `tests/github/test_github_metrics.py`, `tests/telemetry/test_telemetry_instruments.py`, `tests/prometheus/test_k8s_monitoring_alerting.py`.
- Documents and manifests: `docs/TELEMETRY.md` (generated), `docs/CLUSTER.md`, `docs/roadmap/inbox.md`, `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/roadmap_service_items_tests.yaml`.
- No new dependency, setting, manifest resource, egress or credential. No change to the alert rule expression, `for` duration, severity or any limit.

## Feasibility

**Premise verdict:** holds

- The merged change `7278d0e15` (PR #10785, merged) added the throttle-wait exclusion to `is_stalled` for #10771 (closed). The current `is_stalled` (`src/devops_cli/roadmap/phase.py:283-329`) checks phase age, running units, owner, person cause, tracker, task and `waits_for_throttle`. It has no input for an open dependency.
- `open_dependency` (`src/devops_cli/roadmap/dependencies.py:202-233`) is the shared check of the stage and implement jobs for a blocker in the Dependencies section, a quoted dependency title or another configured repository. `stalled_items` and `get_item_age_metrics` call `_stall_state` (`src/devops_cli/github/metrics.py:865-894`) without that check.
- `_read_item_ages` catches a failed label-event or selection read and returns `([], None, [], {})` (`src/devops_cli/github/metrics.py:1105-1124`). `_emit_item_ages` then calls `_emit_item_phases(repo, [])` (`src/devops_cli/github/metrics.py:1565-1576`), which emits 0 for each phase in `_sent_phase_series` (`src/devops_cli/github/metrics.py:1527-1549`). The docstring of `_emit_item_ages` already says that a report that read no label events sends none and not 0. This path makes the 0 samples between successful counts.
- Baseline commands in this checkout: `uv run pytest -n 4 tests/roadmap/test_roadmap_phase.py tests/github/test_github_metrics.py -q` printed `133 passed`. The live hourly series and the live inbox examples are not re-measured here because this checkout has no live credential. The issue comment of 2026-12-21 records the hourly sums `0, 0, 5, 7, 0, 0, 7, 1, 0, ..., 10, 8` and the stalled items that name other work.
- The change fits one pull request.

## Existing Tool Considered

The alternatives check in #10259 records the verdict `none` and names no tool. No open maintained tool covers the Service's own stalled-item check and phase-gauge emission, and the change reuses the existing `open_dependency` rule and telemetry emitter. Because no tool covers the need, the change builds its own code. The written cost is about 8,000 tokens to build, about 3,000 tokens to keep and fix, and about 1 hour of elapsed time. Internal code deleted: none.
