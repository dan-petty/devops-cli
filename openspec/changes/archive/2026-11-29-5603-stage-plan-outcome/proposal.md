# Proposal: #5603

## Why
`devops roadmap eval grades` currently scores `stage` attempts only by whether a plan pull request was opened (`result=staged`), so unbuildable plans still yield a high stage grade while wasting implement token budgets later.

## What Changes
- Emit `plan=<n>` on `stage` result lines whenever `StageWriter` opens or updates a plan pull request.
- Add `src/devops_cli/roadmap/plan_outcome.py` with `stage_plan_query` (capturing `plan=(?P<plan>\S+)` and grouping `by (plan)`), deterministic `plan_outcome` classification, `plan_funnel` aggregation, and Loki range line loading with zero model calls.
- Extend `WorkflowGrade` and text rendering in `src/devops_cli/roadmap/job_grade_report.py` and `src/devops_cli/lang/en/messages.py` with `plan_outcome` funnel counts and failed implement tokens.
- Update `docs/roadmap/job-success.md` to document `plan` on `stage` lines and the stage plan outcome funnel.

## Capabilities

### New Capabilities
- `stage-plan-outcome`: Tracks plan buildability outcomes and failed implement token cost per staged plan in `devops roadmap eval grades`.

### Modified Capabilities
- None.

## Impact
- `src/devops_cli/roadmap/stage/stage.py`: `StageApplied.pulls` and `plan=<n>` field in `log_job_result` calls for staged items.
- `src/devops_cli/roadmap/plan_outcome.py`: new module for query building, line joining, classification, and funnel aggregation.
- `src/devops_cli/roadmap/job_grade_report.py`, `src/devops_cli/lang/en/messages.py`, `docs/roadmap/job-success.md`: JSON and text report integration plus documentation.
- `tests/roadmap/test_plan_outcome.py`, `tests/roadmap/stage/test_roadmap_stage_job_entry.py`: unit and integration tests.

## Feasibility
Confirmed against `src/devops_cli/roadmap/stage/stage.py:3822-3832,4127-4195,4834-4856`, `src/devops_cli/roadmap/job_result.py:350-401`, `src/devops_cli/roadmap/pr_verdict.py:183-209`, `src/devops_cli/roadmap/failure.py:75-100`, and `src/devops_cli/roadmap/job_grade_report.py:290-338,1164-1360`.

## Existing Tool Considered
Alternatives check of 2026-11-26 recorded `none` (Apache DevLake cannot join `plan=` result lines to plan pull-request labels or sum failed implement tokens). Extends existing `job_grade_report.py` and `pr_verdict.py` with zero new dependencies.
