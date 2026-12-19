# Tasks

## 1. Share the selection verdicts with the stalled check

Kind: behavior. Reads: `src/devops_cli/roadmap/stage/stage.py`, `src/devops_cli/roadmap/implement/implement.py`, `src/devops_cli/roadmap/explain.py`, `src/devops_cli/roadmap/due.py`, `src/devops_cli/roadmap/phase.py`, `tests/support/roadmap_implement.py`, `tests/roadmap/test_roadmap_explain.py`. Changes: `src/devops_cli/roadmap/stage/stage.py`, `src/devops_cli/roadmap/implement/implement.py`, `src/devops_cli/roadmap/explain.py`, `src/devops_cli/roadmap/phase.py`, `tests/roadmap/test_roadmap_throttle_wait.py` (new).

- [x] 1.1 Write the failing tests first in `tests/roadmap/test_roadmap_throttle_wait.py` with the `JobWorld` or planned-world fixture and real git. Cover a Ready item behind the stage run limit, a Ready item behind `roadmap.stage.planned_limit`, a Planned item behind the implement run limit, a Ready item that a stage rule leaves out, and a Ready item with `stage.failed_at` inside its retry wait. Assert that `waits_behind_throttle` returns the throttled item numbers only for the limit cases and that `is_stalled(..., waits_for_throttle=True)` returns false while the rule-failure and failed-unit cases stay true. Use the existing helpers `seed_staged`, `push_staged_branch`, `route_pull_status` and `write_change` where they fit. On the base the test file fails because `waits_behind_throttle` and the `waits_for_throttle` parameter do not exist.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_throttle_wait.py` (fails before 1.2, passes after)
- [x] 1.2 Add the optional `probes: Collection[int] = ()` parameter to `walk_named`, `select_stageable`, `read_stage_selection`, `_walk_passes` and `plan_implement`, so a walk judges every item in `probes` after the limit and records it in `left_out` or `beyond`. Add `waits_behind_throttle` in `src/devops_cli/roadmap/explain.py`: read `_Reads` once, use `due_jobs` for each item, run one stage selection and one implement plan with the due candidate numbers as probes, classify a due job as a throttle wait only for `beyond` or stage `LeftOutKind.QUEUE_FULL`, and return an item only when it has at least one due stage or implement job and every such job is a throttle wait. Add `waits_for_throttle: bool = False` to `is_stalled` in `src/devops_cli/roadmap/phase.py` and return false when it is true. Keep `explain_item` output and rule order unchanged.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_throttle_wait.py`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_explain.py tests/roadmap/stage/test_roadmap_stage_selection.py tests/roadmap/implement/test_roadmap_implement_selection.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/stage/stage.py src/devops_cli/roadmap/implement/implement.py src/devops_cli/roadmap/explain.py src/devops_cli/roadmap/phase.py tests/roadmap/test_roadmap_throttle_wait.py`

## 2. Use the throttle check in the metric and the stalled list

Kind: behavior. Reads: `src/devops_cli/github/metrics.py`, `src/devops_cli/roadmap/run.py`, `src/devops_cli/roadmap/request_plan.py`, `src/devops_cli/commands/roadmap_items.py`, `tests/github/test_github_metrics.py`, `tests/roadmap/test_roadmap_inbox_requests.py`, `tests/roadmap/test_roadmap_inbox_stalled.py`. Changes: `src/devops_cli/github/metrics.py`, `src/devops_cli/roadmap/run.py`, `src/devops_cli/roadmap/request_plan.py`, `src/devops_cli/commands/roadmap_items.py`, `tests/roadmap/test_roadmap_throttle_wait.py`, `tests/github/test_github_metrics.py`, `tests/roadmap/test_roadmap_inbox_requests.py`, `tests/roadmap/test_roadmap_inbox_stalled.py`.

- [x] 2.1 Add failing tests for the metric and list. In `tests/roadmap/test_roadmap_throttle_wait.py`, seed one old Ready item behind the stage run limit and one old Ready item that a stage rule leaves out, pass the clone to `stalled_items` and `get_item_age_metrics`, and assert that the list holds only the rule-failed item and that its length equals the phase stalled count. In `tests/github/test_github_metrics.py`, cover the metrics row with `source` and the same two items. In `tests/roadmap/test_roadmap_inbox_requests.py`, assert that `inbox_requests(REPO, stalled=True)` lists the clone and selection reads and still writes nothing. On the base `stalled_items` and `get_item_age_metrics` have no `source` parameter and the inbox request plan has no clone read.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_throttle_wait.py tests/github/test_github_metrics.py tests/roadmap/test_roadmap_inbox_requests.py` (fails before 2.2, passes after)
- [x] 2.2 Add `source: Path | None = None` to `stalled_items` and `get_item_age_metrics`, compute the throttle set once through `waits_behind_throttle` when `source` is given, and pass `item.number in throttled` to `is_stalled`. Extract one parked/stalled decision helper for both loops so the list and the metric use the same check. Add an explicit `source` parameter to `collect_project_metrics_report` and `_read_item_ages`, and pass `source=clone` from `_run_metrics_adapter` in `src/devops_cli/roadmap/run.py`. In `inbox_cmd`, pass `source=model_clone(target)` to `stalled_items` for `--kind stalled`. Extend `inbox_requests(..., stalled=True)` with the clone and selection reads. Do not change any limit setting or job count.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_throttle_wait.py tests/github/test_github_metrics.py tests/roadmap/test_roadmap_inbox_requests.py tests/roadmap/test_roadmap_inbox_stalled.py`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_inbox_command.py tests/roadmap/test_roadmap_phase.py`
  - Verification: `$ uv run ruff check src/devops_cli/github/metrics.py src/devops_cli/roadmap/run.py src/devops_cli/roadmap/request_plan.py src/devops_cli/commands/roadmap_items.py`

## 3. Update the metric and alert text and the documents

Kind: documents. Reads: `src/devops_cli/telemetry/instruments.py`, `docs/TELEMETRY.md`, `docs/CLUSTER.md`, `docs/roadmap/inbox.md`, `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/roadmap_service_items_tests.yaml`, `tests/telemetry/test_telemetry_instruments.py`. Changes: `src/devops_cli/telemetry/instruments.py`, `docs/TELEMETRY.md`, `docs/CLUSTER.md`, `docs/roadmap/inbox.md`, `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/roadmap_service_items_tests.yaml`.

- [x] 3.1 In `src/devops_cli/telemetry/instruments.py`, add to the `ROADMAP_STALLED_ITEMS` description that an item that waits behind the stage or implement limit is not stalled. Run `uv run devops docs generate` so `docs/TELEMETRY.md` holds the same text. Keep the existing parked and effort sentences.
  - Verification: `$ uv run devops docs generate`
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_telemetry_instruments.py`
- [x] 3.2 In `k8s/devops/monitoring/prometheus-rules-values.yaml`, change the `RoadmapServiceItemStuck` description to say that a parked item and an item that waits behind the stage or implement limit do not count. Update the expected description in `tests/fixtures/prometheus_rules/roadmap_service_items_tests.yaml` and add the zero throttle-wait case. Do not change the rule expression, `for`, severity, labels or thresholds.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
- [x] 3.3 In `docs/CLUSTER.md:195`, add to the `RoadmapServiceItemStuck` row that an item that waits behind the stage or implement limit does not count. In `docs/roadmap/inbox.md:45` and the "What the inbox reads" table, say that `--kind stalled` reads the model clone and the stage and implement selection, and that a throttle wait has no line. Write the prose in ASD-STE100.
  - Verification: `$ uv run devops docs check`
  - Verification: `$ uv run pre-commit run docs-check --hook-stage manual --all-files`

## 4. Integration checks

Kind: other. Reads: `openspec/changes/10771-the-stuck-alert-skips-items-in/.openspec.yaml`. Changes: none.

- [x] 4.1 Run the targeted tests, the limit-setting tests, the repository lint target and the strict OpenSpec validation.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_throttle_wait.py tests/github/test_github_metrics.py tests/roadmap/test_roadmap_inbox_requests.py tests/roadmap/test_roadmap_inbox_stalled.py tests/roadmap/test_roadmap_phase.py tests/telemetry/test_telemetry_instruments.py tests/prometheus/test_k8s_monitoring_alerting.py tests/roadmap/stage/test_roadmap_stage_settings.py`
  - Verification: `$ make lint`
  - Verification: `$ openspec validate 10771-the-stuck-alert-skips-items-in --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10771-the-stuck-alert-skips-items-in` after every task is ticked and the checks pass.
- Pending an agent: after the release that holds this change is deployed and the Service metrics row has run at least once, run `uv run devops prometheus query 'sum by (repo, phase) (last_over_time(devops_cli_roadmap_stalled_items{job="roadmap-service"}[30m]))' --json` and `uv run devops prometheus query 'ALERTS{alertname="RoadmapServiceItemStuck",alertstate="firing"}' --json`, and post in one comment on #10771 the values for the `ready` and `planned` phases and the firing alerts, and that no item behind the stage or implement limit is counted.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
