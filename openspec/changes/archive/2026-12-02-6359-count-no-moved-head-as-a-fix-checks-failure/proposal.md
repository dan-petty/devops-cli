# Proposal: #6359

## Why

The `fix_checks` job grade is depressed by moved-head races: `open_checkout` in `fix_checks_repair.py` raises `RoadmapImplementError` (failing the Job instead of skipping with exit 0), `_report` in `fix_checks_row.py` emits a `roadmap job result:` line with `success=false` even when a step returns `skipped` with reason `Head has moved`, and the watch row starts new fix-checks Jobs from a stale watch-verdict head without re-reading the pull request head first.

## What Changes

- Raise `HeadMovedError` (a subclass of `RoadmapImplementError`) from `open_checkout` in `src/devops_cli/roadmap/steps/fix_checks_repair.py` when a cloned remote head branch exists and its tip differs from `status.head_sha`.
- Catch `HeadMovedError` in `prepare_round` (`src/devops_cli/roadmap/steps/fix_checks_phases.py`) and return `FixChecksReport` with `result=FixChecksResult.SKIPPED` and `reason="Head has moved"` with exit 0 across `prepare_phase` and `repair_round`.
- Preserve `reason` from pod result JSON in `src/devops_cli/roadmap/fix_checks_row.py`: when a Job ends with `skipped` and reason starting with `Head has moved`, emit no `roadmap job result:` line while still incrementing `devops_cli_service_fix_checks_jobs_total` with `result="skipped"`, recording the unit, and annotating the Job.
- Re-read the current pull request head (when `spec.check_head` is enabled) right before creating a fix-checks Job in `fix_checks_row.py`, and skip Job creation when the head moved or the pull request is not open.
- Update `docs/roadmap/job-success.md` to record that a moved-head `fix_checks` skip writes no result line and increments the counter.

## Capabilities

- `roadmap-fix-checks`: Moved-head handling in repair checkout phases, watch-row head re-read before Job creation, and moved-head skip result reporting.

## Impact

- Affected modules: `src/devops_cli/roadmap/steps/fix_checks_repair.py`, `src/devops_cli/roadmap/steps/fix_checks_phases.py`, `src/devops_cli/roadmap/fix_checks_row.py`.
- Affected tests: `tests/roadmap/steps/test_roadmap_step_fix_checks_repair.py`, `tests/roadmap/test_roadmap_fix_checks_row.py`, `tests/roadmap/test_roadmap_watch_row.py`.
- Affected docs and specs: `docs/roadmap/job-success.md`, `openspec/specs/roadmap-fix-checks/spec.md`.

## Feasibility

Confirmed in source and test runs on `origin/main`:
- `open_checkout` in `src/devops_cli/roadmap/steps/fix_checks_repair.py:116-120` currently raises `RoadmapImplementError` when `clone.lease != status.head_sha`.
- `_report` in `src/devops_cli/roadmap/fix_checks_row.py:511-552` currently calls `log_job_result` for every ended Job including `skipped` with `"Head has moved"`.
- `_run_fix_round` in `src/devops_cli/roadmap/fix_checks_row.py:668-711` creates fix-checks Jobs directly from `due` without re-reading the pull request head.

## Existing Tool Considered

No open, maintained external tool exists for skipping this repository's internal `fix-checks` repair step, omitting Loki `roadmap job result:` lines on moved-head skips, or re-reading pull request heads before launching `fix_checks` runner Jobs (recorded alternatives verdict: `none`). Updating the existing roadmap modules reuses `GitHubClient.get_pull_status` and `GLOBAL_METRICS.increment_counter` with zero new dependencies.
