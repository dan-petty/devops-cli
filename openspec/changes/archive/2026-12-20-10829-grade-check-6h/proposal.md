# Change: Run the grade check every 6 hours

Issue: #10829

## Why

The grade check ran once a day at 05:15 UTC. A fall in the success rate of a job showed up up to a day late.

## What Changes

- CronWorkflow `grade-check` (`k8s/devops/cronworkflow-grade-check.yaml`) runs at `15 */6 * * *`.
- The held-grade rule keeps its 14 daily 7-day snapshots and 3 checks in a row.
- Update `docs/roadmap/job-success.md`, `docs/guidelines/agentic-jobs.md`, `docs/CLUSTER.md`, `docs/commands/roadmap.md`, the help text, the docstring of `grade_check.py` and the spec `roadmap-grade-check`.

## Capabilities

- Modified: `roadmap-grade-check`.

## Impact

- Affected code: `k8s/devops/cronworkflow-grade-check.yaml`, `src/devops_cli/roadmap/steps/grade_check.py` (docstring only).
- The step runs 4 times a day instead of 1.

## Feasibility

The premise holds on `main` (checked 2026-12-20):

- `fetch_daily_snapshots` builds 14 snapshots at each run, 1 day apart, and stores none. A run every 6 hours counts no day twice. A test proves it.
- `_plan_existing_issue` edits an issue only when the grade or the failure classes hash change, so a run with no change writes no comment and no update. The lifecycle test covers it.
- The dashboard panel of the daily ratio is a Loki query with a 1 day interval and does not depend on the check runs.

## Existing Tool Considered

Argo `CronWorkflow` schedules cover the need. No code is built.
