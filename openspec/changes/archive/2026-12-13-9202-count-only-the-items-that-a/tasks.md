# Tasks

## 1. Count parked items apart from stalled items (behavior)

- [x] 1.1 Add a failing test in `tests/github/test_github_metrics.py`: with `DEVOPS_CLI_ROADMAP_STAGE_FILTER=status=ready,type=bug,type=security` and `DEVOPS_CLI_ROADMAP_IMPLEMENT_FILTER=status=ready,status=planned,type=bug,type=security`, a Ready `type/feature` item older than the stall limit has a parked count of 1 and a stalled count of 0.
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_metrics.py -k parked`
- [x] 1.2 Add a failing test in `tests/github/test_github_metrics.py`: with the same filters, a Ready `type/bug` item older than the stall limit has a stalled count of 1 and a parked count of 0.
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_metrics.py -k parked`
- [x] 1.3 Add a failing test in `tests/github/test_github_metrics.py`: with the same filters, a Planned `type/feature` item older than the stall limit has a parked count of 1 and a stalled count of 0.
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_metrics.py -k parked`
- [x] 1.4 In `src/devops_cli/github/metrics.py`, add `parked_count` to `ItemPhaseMetric`, build the stage and implement filters with `parse_filters` from `load_settings().roadmap.stage.filter` and `load_settings().roadmap.implement.filter`, and count an open Ready or Planned item that neither filter matches as parked and not stalled.
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_metrics.py -k parked`

## 2. Send the parked items gauge (behavior)

- [x] 2.1 Add a failing test in `tests/telemetry/test_telemetry_instruments.py`: `INSTRUMENTS` holds `devops_cli_roadmap_parked_items` as a gauge with the unit `1`, and `docs/TELEMETRY.md` lists it.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_telemetry_instruments.py -k parked`
- [x] 2.2 Add `ROADMAP_PARKED_ITEMS` to `src/devops_cli/telemetry/instruments.py` and to its `__all__`, with a description that names the labels `repo` and `phase` and says that a parked item is one that neither the stage row nor the implement row takes. Then run `uv run devops docs generate`, so that `docs/TELEMETRY.md` holds the new row before the test of task 2.1 runs and before the `devops docs check` hook runs on the commit.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_telemetry_instruments.py -k parked`
- [x] 2.3 In `src/devops_cli/telemetry/instruments.py`, append to the description of `ROADMAP_STALLED_ITEMS` that a Ready or Planned item that neither the stage row nor the implement row selects is parked and is not stalled. A test in `tests/telemetry/test_telemetry_instruments.py` reads the description and finds the word `parked`. Run `uv run devops docs generate` again, so that `docs/TELEMETRY.md` holds the same text.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_telemetry_instruments.py -k stalled`
- [x] 2.4 Add a failing test in `tests/github/test_github_metrics.py`: `_emit_item_phases` sends `devops_cli_roadmap_parked_items{repo, phase}` for a phase with a parked item, and sends 0 once for a phase that empties.
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_metrics.py -k parked`
- [x] 2.5 Emit `ROADMAP_PARKED_ITEMS` in `_emit_item_phases` in `src/devops_cli/github/metrics.py` for each phase that holds items, and 0 once for a phase that emptied.
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_metrics.py -k parked`

## 3. Change the alert rule (manifest)

- [x] 3.1 In `k8s/devops/monitoring/prometheus-rules-values.yaml`, change the `RoadmapServiceItemStuck` expression from `sum by (repo, phase)` to `max by (repo, phase)`, change the summary to `Count of stalled items of {{ $labels.repo }} in phase {{ $labels.phase }}: {{ printf "%.0f" $value }}`, and say in the description that a parked item does not count.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
- [x] 3.2 In `tests/fixtures/prometheus_rules/roadmap_service_items_tests.yaml`, add the case of two pod series of 28 for one repository and phase that must give 28, and update the expected summaries to the count form. After task 3.1 the summary no longer reads `devops_cli_roadmap_oldest_item_number`, so also:
  - rewrite the header comment (lines 3-4), which says that the alert names the item from the oldest item number series, so that it says that the alert names the count of stalled items;
  - remove the `devops_cli_roadmap_oldest_item_number` input series from the cases of the group `RoadmapServiceItemStuck` (the cases that name an item number and the case of another job);
  - rename the case `A stalled item with no number series is named without a number` and the case `A stalled item fires at 1 hour and names its item number, but not before`, so that each name says that the summary holds the count, and give the Planned case the count form of the summary;
  - keep the cases of `RoadmapIssueTwoBranches` as they are.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`

## 4. Update the documents (documents)

- [x] 4.1 Update the `RoadmapServiceItemStuck` row of `docs/CLUSTER.md`: the summary names the count of stalled items, and a parked item does not count.
  - Verification: `$ uv run devops docs check`
- [x] 4.2 Update the `RoadmapServiceItemStuck` row of `k8s/README.md`: the row says that the phase holds a stalled item, and that a parked item does not count.
  - Verification: `$ uv run devops docs check`
- [x] 4.3 Check that `docs/TELEMETRY.md` is up to date. Tasks 2.2 and 2.3 regenerate it, and the new row for `devops_cli_roadmap_parked_items` goes in the same commit as the instrument.
  - Verification: `$ uv run devops docs generate --check`

## 5. Run the integration checks (checks)

- [x] 5.1 Run the lint target of the repository.
  - Verification: `$ make lint`
- [x] 5.2 Run the three test files of the change together.
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_metrics.py tests/telemetry/test_telemetry_instruments.py tests/prometheus/test_k8s_monitoring_alerting.py`

## Workflow follow-up

- Pending an agent: after the release, run `uv run devops prometheus query 'count(max by (repo, phase) (last_over_time(devops_cli_roadmap_stalled_items{job="roadmap-service", phase="ready"}[30m])) > 0)'` no earlier than 30 minutes after the release and no later than 7 days after the release, and post the result in one comment on the item; the result is at most 1.
- Archive the change with `uv run devops openspec archive 9202-count-only-the-items-that-a` after every task is ticked.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
