# Tasks

## 1. The sweep and the metrics obey the halt, the pause and the lock

Kind: behavior. Changes: `src/devops_cli/roadmap/sweep.py`, `src/devops_cli/roadmap/shared_state.py`, `src/devops_cli/roadmap/review_row.py`, `src/devops_cli/commands/roadmap_jobs.py`, `src/devops_cli/commands/roadmap_shared.py`, the texts and the tests.

- [x] 1.1 Write `tests/commands/test_roadmap_sweep_guards.py`: an HTTP 401, a run with a halt before and after the clear, a pause between two rows, a manual sweep during the pause and a lock that is gone.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_roadmap_sweep_guards.py` (10 cases fail on the base)
- [x] 1.2 Write and read the halt, run the rows in `service_poll_context`, and check the lock before each row.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_sweep_guards.py tests/commands/test_roadmap_sweep_failures.py tests/roadmap/test_roadmap_sweep.py tests/roadmap/test_roadmap_sweep_sigterm.py tests/roadmap/test_roadmap_sweep_webhook_events.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap src/devops_cli/commands`

## 2. The manifests agree with the sweep

Kind: config. Changes: `k8s/devops/workflowtemplate-roadmap-metrics.yaml`, `k8s/devops/monitoring/prometheus-rules-values.yaml` and the tests of the rule.

- [x] 2.1 Remove `--skip-if-paused` from the metrics Workflow, and the clause of the paused sweep from `RoadmapSweepStalled`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py tests/telemetry/test_roadmap_sweep_gauges.py`
  - Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files`

## 3. The documents

Kind: docs. Changes: `docs/CLUSTER.md`, `docs/roadmap/jobs.md` and the generated command reference.

- [x] 3.1 Correct the steps that clear a halt, and what a sweep does during the pause.
  - Verification: `$ uv run devops docs check`
