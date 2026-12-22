# Tasks

## 1. Exclude open dependencies from the stalled predicate

Kind: behavior. Reads: `src/devops_cli/roadmap/phase.py`, `src/devops_cli/roadmap/dependencies.py`, `src/devops_cli/github/metrics.py`, `tests/roadmap/test_roadmap_phase.py`, `tests/support/fakes/roadmap_store.py`. Changes: `src/devops_cli/roadmap/phase.py`, `src/devops_cli/roadmap/dependencies.py`, `src/devops_cli/github/metrics.py`, `tests/roadmap/test_roadmap_stalled_dependency.py` (new).

- [x] 1.1 Write the failing tests first in `tests/roadmap/test_roadmap_stalled_dependency.py`. Use `InMemoryRoadmapStore` and seed one old open item with no dependency, one old open item whose body has a Dependencies section naming an open issue, and one old open item whose Dependencies section names a closed issue. Assert that `is_stalled(item, has_open_dependency=True)` returns false, that `stalled_items` omits the item with the open dependency, that `get_item_age_metrics` counts only the real stall, and that the item with the closed dependency stays stalled. Also cover a quoted dependency title in the same test. On the base the `has_open_dependency` parameter does not exist and the item with the open dependency is counted.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_stalled_dependency.py` (fails before 1.2, passes after)
- [x] 1.2 Add `has_open_dependency: bool = False` to `is_stalled` in `src/devops_cli/roadmap/phase.py` and return false when it is true, next to `waits_for_throttle`. Update the docstring of `is_stalled` with the open-dependency exclusion. Add `items_with_open_dependency(store, items, *, reads=None)` in `src/devops_cli/roadmap/dependencies.py` using the existing `open_dependency` rule with one lazy `DependencyGraph` and one `BlockerReads`, and return the numbers of the open items that have an open dependency. In `src/devops_cli/github/metrics.py`, compute the set once in `stalled_items` and `get_item_age_metrics` from `store.items()`, add `open_dependencies: Collection[int]` to `_stall_state`, and pass `has_open_dependency=item.number in open_dependencies` to `is_stalled`. Update the docstrings of `stalled_items`, `get_item_age_metrics` and `_stall_state`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_stalled_dependency.py tests/roadmap/test_roadmap_phase.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/phase.py src/devops_cli/roadmap/dependencies.py src/devops_cli/github/metrics.py tests/roadmap/test_roadmap_stalled_dependency.py`

## 2. Hold the stalled gauge between phase reads

Kind: behavior. Reads: `src/devops_cli/github/metrics.py`, `tests/github/test_github_metrics.py`. Changes: `src/devops_cli/github/metrics.py`, `tests/github/test_github_metrics.py`.

- [x] 2.1 Write the failing tests first in `tests/github/test_github_metrics.py`. Use the existing `AgesClock`, `InMemoryRoadmapStore`, `_collect` and `otlp` helpers. Cover one successful round that sends `devops_cli_roadmap_stalled_items` 1 for `ready`, a second round where `store.label_changes` raises `GitHubOperationError` and the emitter sends no new stalled sample for `ready` instead of 0, and a third successful round that sends the count again. Keep the existing test that a successful read of an emptied phase sends 0 once, and cover a report collected with `item_ages=False` that sends no phase sample. On the base the failed round sends 0 and the unrequested report calls `_emit_item_phases` with an empty list.
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_metrics.py -k "failed_label or empties or item_ages"` (fails before 2.2, passes after)
- [x] 2.2 Change `ProjectMetricsReport.item_phases` in `src/devops_cli/github/metrics.py` to `list[ItemPhaseMetric] | None = None`. Return `None` for the phase list from `_read_item_ages` on its caught `GitHubOperationError` or `GitOperationError` path, and set `item_phases=None` in `collect_project_metrics_report` when `item_ages` is false. In `_emit_item_ages`, call `_emit_item_phases` only when `report.item_phases is not None`, so a failed or unrequested read leaves `_sent_phase_series` and the last Prometheus sample unchanged. Update the two existing tests that expect `report.item_phases == []` on the failed and unrequested paths to expect `None`.
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_metrics.py`
  - Verification: `$ uv run ruff check src/devops_cli/github/metrics.py tests/github/test_github_metrics.py`

## 3. Update the metric and alert text and the documents

Kind: documents. Reads: `src/devops_cli/telemetry/instruments.py`, `docs/TELEMETRY.md`, `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/roadmap_service_items_tests.yaml`, `docs/CLUSTER.md`, `docs/roadmap/inbox.md`, `tests/telemetry/test_telemetry_instruments.py`. Changes: `src/devops_cli/telemetry/instruments.py`, `docs/TELEMETRY.md`, `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/roadmap_service_items_tests.yaml`, `docs/CLUSTER.md`, `docs/roadmap/inbox.md`, `tests/telemetry/test_telemetry_instruments.py`.

- [x] 3.1 In `src/devops_cli/telemetry/instruments.py`, add to the `ROADMAP_STALLED_ITEMS` description that an item with an open dependency is not stalled. Add an assertion for that text in `tests/telemetry/test_telemetry_instruments.py`. Run `uv run devops docs generate` so `docs/TELEMETRY.md` holds the same text.
  - Verification: `$ uv run devops docs generate`
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_telemetry_instruments.py`
- [x] 3.2 In `k8s/devops/monitoring/prometheus-rules-values.yaml`, change only the `RoadmapServiceItemStuck` description to say that an item with an open dependency does not count. Update the expected description in `tests/fixtures/prometheus_rules/roadmap_service_items_tests.yaml` and add the zero open-dependency case. Do not change the rule expression, `for`, severity, labels or thresholds.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
- [x] 3.3 In `docs/CLUSTER.md:197`, add to the `RoadmapServiceItemStuck` row that an item with an open dependency does not count. In `docs/roadmap/inbox.md:45`, say that an item with an open dependency has no stalled line. Write the prose in ASD-STE100.
  - Verification: `$ uv run devops docs check`
  - Verification: `$ uv run pre-commit run docs-check --hook-stage manual --all-files`

## 4. Integration checks

Kind: other. Reads: `openspec/changes/10259-warning-alert-roadmapserviceitemstuck/.openspec.yaml`. Changes: none.

- [x] 4.1 Run the targeted tests, the repository lint target and the strict OpenSpec validation.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_stalled_dependency.py tests/roadmap/test_roadmap_phase.py tests/github/test_github_metrics.py tests/telemetry/test_telemetry_instruments.py tests/prometheus/test_k8s_monitoring_alerting.py`
  - Verification: `$ make lint`
  - Verification: `$ openspec validate 10259-warning-alert-roadmapserviceitemstuck --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10259-warning-alert-roadmapserviceitemstuck` after every task is ticked and the checks pass.
- Pending an agent: after the release that holds this change is deployed and within the data retention window, run `uv run devops prometheus query 'devops_cli_roadmap_stalled_items'` twice 10 minutes apart and `uv run devops roadmap inbox --kind stalled`, and post in one comment on #10259 the two metric values, that they are equal, that the alert `RoadmapServiceItemStuck` is clear, and that the inbox lists no item with an open dependency.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
