## Why

After `devops roadmap step fix-conflict` (`#5019`) and the `fix-checks` Job launcher (`#5027`), an unclaimed bot pull request whose verdict is `CONFLICT` still stops a delivery draft or gets no Job in the watch row (`docs/ROADMAP_WORKFLOW.md`). The Service needs the watch row to launch a `fix-conflict` step Job via the shared `job_launcher` seam using a due predicate in `due_steps` (with no due mark, per owner decision 2026-11-13 and `#5482` Phase 3).

Note on runner size: `#5028` originally cited the small row of `RUNNER_SIZES` (`implement_size.py`), which was `1 CPU / 2Gi` at refine time and was later raised to `1 CPU / 5Gi` in `#7422` (`admissionpolicy.yaml` admits `1 CPU / 5Gi` or `4 CPU / 11Gi`). Reusing `RUNNER_SIZES[0]` preserves the small runner row while passing `tests/gate/k8s_checks/job_admission_policy.py`.

## What Changes

- **ADDED** `RoadmapFixConflictConfig.mode` (`plan` default, `off` kill switch, `on` with `--confirm`), `token_budget` (`2_000_000`), and `max_wait_minutes` (`360`), plus `FixConflictRecordKey.UNITS` (`fix_conflict.units`), `FIX_CONFLICT_COMPONENT`, and `RoadmapJob.FIX_CONFLICT`.
- **MODIFIED** `due_steps` and `watch_round` to evaluate the `CONFLICT` predicate (`DueStep.FIX_CONFLICT`) for unclaimed bot pull requests with no live unit, keep `DueStep.COMMENT_CONFLICT` for person pull requests, and keep `DueStep.STOP` for unowned delivery drafts outside `on` mode or after a unit ends (`#6559`).
- **MODIFIED** `fix_checks_row` and `job_launcher` so `run_fix_conflict_round` shares the queue, attempt retry, outcome reporting, and `roadmap.model_jobs` (`agent` semaphore) logic with `fix-checks`, naming units `<pr>:<base>:<head>` and deleting stale waiting `fix-conflict` Jobs in `admissionpolicy.yaml`.
- **MODIFIED** `docs/ROADMAP_WORKFLOW.md` and `CONTEXT.md` to document the `fix-conflict` Job path and its due predicate.

## Capabilities

### Modified Capabilities
- `roadmap-watch-row`: Start `fix-conflict` Jobs for unclaimed bot pull requests with `CONFLICT` verdicts via the shared `job_launcher` seam, respecting `roadmap.fix_conflict.mode` (`plan`/`off`/`on`), `<pr>:<base>:<head>` unit identity, 409 deduplication, and person PR comment-only routing.

## Impact

- Affected code: `config/defaults.py`, `config/settings.py`, `k8s/cluster_job.py`, `roadmap/job_launcher.py`, `roadmap/job_result.py`, `roadmap/fix_checks_row.py`, `roadmap/steps/watch.py`, `roadmap/watch_row.py`, `roadmap/stores/store.py`, `k8s/devops/roadmap-service/admissionpolicy.yaml`.
- Affected docs: `docs/ROADMAP_WORKFLOW.md`, `CONTEXT.md`.
- Affected tests: `tests/gate/k8s_checks/job_admission_policy.py`, `tests/roadmap/steps/test_roadmap_due_steps.py`, `tests/roadmap/test_job_result.py`, `tests/roadmap/test_roadmap_limit_classes.py`, and new `tests/roadmap/test_roadmap_watch_fix_conflict.py`.
